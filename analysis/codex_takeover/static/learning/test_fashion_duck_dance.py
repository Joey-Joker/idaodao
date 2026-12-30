"""鸭鸭舞由原动作书、角色Buff和同场召唤处理器执行。"""
import struct
import unittest
from unittest.mock import patch

from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_duck_dance import ACTION, OWNER_BUFF, ROOT
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
import test_fashion_panda_summons as fixture


def request(spell, flow):
    body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0.8, 0., 0, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, fixture.ACTOR, 0x172) + body


class DuckDanceTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self):
        fixture.PandaSummonTests.start(self, book=2020295)

    def prepare(self, spell, flow, *, cylinder=True):
        self.sample()
        self.assertEqual(self.c.handle_request(0x172, request(spell, flow)), [])
        query = self.sent[-1]
        self.assertEqual(query['type'], 'fashion_placement_query')
        payload = query['payload']
        self.assertEqual((payload['skill_id'], payload['position']), (spell, [10000., 20000., 3000.]))
        self.assertTrue(self.terrain.receive(dict(self.sample(), placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
            cylinder_ok=cylinder, summon_ok=None, sample_sequence=2)))

    def check_spawn(self, spell, template, birth, cooldown, packets, *, shared=False):
        spawn, = [p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == 0x58d]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], template)
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
        actor, = self.m.groups[spell]['actors']
        self.assertIn(build_buff_add(actor, birth, actor, 1, 0, run_forever=True), packets)
        rows = [row for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269
                for row in decode_cooldown(p)[1]]
        expected = [CooldownRow(1, spell, cooldown, cooldown)]
        if shared:
            expected.append(CooldownRow(0, 0, 1000, 1000))
        self.assertEqual(rows, expected)
        return actor

    def test_book_grants_action_and_both_original_entities_expire(self):
        self.start()
        self.assertEqual(self.c.profile['_literal_book_skills'], [ROOT])
        self.assertFalse(self.e.handles(ACTION))
        denied = self.c.handle_request(0x172, request(ACTION, 1))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.prepare(ROOT, 1)
        packets = self.m.poll()
        box = self.check_spawn(ROOT, 20186123, 401976, 300000, packets, shared=True)
        serial = self.e.state['buffs'][str(fixture.ACTOR)][str(OWNER_BUFF)]['serial']
        self.assertIn(build_buff_add(fixture.ACTOR, OWNER_BUFF, fixture.ACTOR, serial, 300000), packets)
        self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), packets)
        self.assertTrue(self.e.handles(ACTION))
        self.prepare(ACTION, 2)
        duck = self.check_spawn(ACTION, 20186124, 401977, 45000, self.m.poll())
        self.assertNotEqual(box, duck)
        self.assertEqual(self.c.handle_request(0x172, request(ACTION, 2)), [])
        self.now += 45
        self.assertEqual(self.m.poll(), [build_buff_remove(duck, 401977, 1), build_npc_leave(duck)])
        self.assertTrue(self.e.handles(ACTION))
        self.now += 255
        self.assertEqual(self.m.poll(), [
            build_buff_remove(fixture.ACTOR, OWNER_BUFF, serial),
            build_skill_change(ACTION, forget=True, source_type=1),
            build_buff_remove(box, 401976, 1), build_npc_leave(box)])
        self.assertFalse(self.e.handles(ACTION))
        self.assertEqual(self.m.poll(), [])

    def test_failed_summon_and_retired_parent_do_not_create_entities(self):
        self.start()
        self.prepare(ROOT, 1, cylinder=False)
        self.assertEqual(int.from_bytes(self.m.poll()[0][4:8], 'big'), 0x17d)
        self.prepare(ROOT, 2)
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            self.assertEqual(int.from_bytes(self.m.poll()[0][4:8], 'big'), 0x17d)
        self.assertFalse(self.m.groups)
        self.assertFalse(self.m.cooldowns)
        self.assertFalse(self.e.handles(ACTION))
        self.prepare(ROOT, 3)
        self.m.poll()
        self.prepare(ACTION, 4)
        self.m.clear_group(ROOT)
        self.assertEqual(int.from_bytes(self.m.poll()[0][4:8], 'big'), 0x17d)
        self.assertNotIn(ACTION, self.m.groups)
        self.assertNotIn((fixture.ACTOR, ACTION), self.m.cooldowns)

    def test_reopened_music_box_publishes_remaining_action_cooldown(self):
        self.start()
        self.prepare(ROOT, 1)
        self.m.poll()
        self.now += 299
        self.prepare(ACTION, 2)
        self.m.poll()
        self.now += 1
        self.m.poll()
        self.assertFalse(self.e.handles(ACTION))
        self.prepare(ROOT, 3)
        packets = self.m.poll()
        cooldowns = [row for p in packets if p[4:8] == b'\0\0\x42\x69' for row in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(1, ACTION, 44000, 45000), cooldowns)
        self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), packets)
        rejected = self.c.handle_request(0x172, request(ACTION, 4))
        self.assertEqual(int.from_bytes(rejected[0][4:8], 'big'), 0x17d)
