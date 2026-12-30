"""痛快一醉的真实学习、自身空间双判定和范围隔离。"""
import copy
import struct
import unittest
from unittest.mock import patch

import test_fashion_fuzhao_summons as fuzhao
import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_bonfire_resources as fire
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(flow=1):
    body = struct.pack('>IIHBffQB', fire.ROOT, fire.ROOT, flow, 3, 0.8, 0., (2 << 48) | 77, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, fixture.ACTOR, 0x172) + body


class BonfireTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, *, other_book=None):
        fixture.PandaSummonTests.start(self, book=2020006, other_book=other_book)

    def begin(self, flow=1):
        self.assertEqual(self.c.handle_request(0x172, request(flow)), [])
        self.assertIsNotNone(self.m.pending)
        self.assertFalse(any(p['type'] == 'npc_height_query' for p in self.sent))
        payload = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'fashion_placement_query')
        self.assertEqual((payload['skill_id'], payload['position']), (fire.ROOT, [10000., 20000., 3000.]))
        return payload

    def reply(self, payload, *, cylinder=True, summon=True, sequence=2, sample_sequence=2):
        point = self.sample()
        self.assertTrue(self.terrain.receive(dict(point, placement_sequence=sample_sequence)))
        return self.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
                                         cylinder_ok=cylinder, summon_ok=summon, sample_sequence=sequence))

    def summon(self, flow=1):
        self.assertTrue(self.reply(self.begin(flow)))
        out = self.m.poll()
        actor, = self.m.groups[fire.ROOT]['actors']
        return actor, out

    def test_actual_book_preserves_permanent_birth_and_timed_fire_until_exact_cleanup(self):
        self.start()
        before = copy.deepcopy(self.store.state)
        actor, out = self.summon()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.c.profile['_literal_book_skills'], [fire.ROOT])
        spawn, = [p[12:] for p in out if operation(p) == 0x58d]
        delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
        self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
        self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], fire.NPC)
        self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
        self.assertEqual([p for p in out if operation(p) == 0x161], [
            build_buff_add(actor, fire.HIDE_NAME, actor, 1, 0, run_forever=True),
            build_buff_add(actor, fire.FIRE, actor, 2, 300000),
        ])
        cooldowns = [row for packet in out if operation(packet) == 0x4269
                     for row in decode_cooldown(packet)[1]]
        self.assertEqual(cooldowns, [CooldownRow(1, fire.ROOT, 300000, 300000),
                                     CooldownRow(0, 0, 1000, 1000)])
        self.assertEqual(self.c.handle_request(0x172, request()), [])
        self.now += 299
        self.assertEqual(self.m.poll(), [])
        self.now += 1
        self.assertEqual(self.m.poll(), [build_buff_remove(actor, fire.HIDE_NAME, 1),
                                        build_buff_remove(actor, fire.FIRE, 2), build_npc_leave(actor)])
        self.assertEqual(self.m.poll(), [])
        self.sample()
        new_actor, _ = self.summon(2)
        self.assertNotEqual(new_actor, actor)

    def test_required_native_results_and_caster_sample_are_verified_before_publication(self):
        for options in (dict(cylinder=False), dict(summon=False), dict(sample_sequence=1)):
            with self.subTest(options=options):
                self.start()
                payload = self.begin()
                self.assertFalse(self.reply(payload, summon=None))
                self.assertFalse(self.reply(payload, sequence=None))
                self.assertTrue(self.reply(payload, **options))
                out = self.m.poll()
                self.assertIn(0x17d, list(map(operation, out)))
                self.assertFalse(any(operation(p) in (0x58d, 0x161, 0x4269) for p in out))
                self.assertIsNone(self.e.state)
                self.assertEqual(self.m.groups, {})
                self.assertEqual(self.m.cooldowns, {})

    def test_battle_map_and_write_failure_leave_no_campfire_or_cooldown(self):
        self.start()
        for status in (dict(battle=2), dict(known=False)):
            self.sample(**status)
            self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.c.npcs.map_id = 260003
        self.terrain.activate(fixture.SCENE, fixture.ACTOR, 260003)
        self.sample(map_id=260003)
        self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.assertFalse(any(p['type'] == 'fashion_placement_query' for p in self.sent))
        self.c.npcs.map_id = 10001
        self.terrain.activate(fixture.SCENE, fixture.ACTOR, 10001)
        self.sample()
        self.assertTrue(self.reply(self.begin()))
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            out = self.m.poll()
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertIsNone(self.e.state)
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})
        self.summon()

    def test_other_summon_stays_independent_of_campfire_and_hero_death_cleans_both_effects(self):
        self.start(other_book=20164144)
        actor, _ = self.summon()
        denied = self.c.handle_request(0x172, fuzhao.request())
        self.assertIn(0x17d, list(map(operation, denied)))
        self.assertEqual(set(self.m.groups), {fire.ROOT})
        self.now = self.m.cooldowns[(fixture.ACTOR, 0)]
        self.sample()
        out = self.c.handle_request(0x172, fuzhao.request())
        self.assertIn(0x58d, list(map(operation, out)))
        other, = self.m.groups[fuzhao.FUZHAO]['actors']
        self.assertEqual(set(self.m.groups), {fire.ROOT, fuzhao.FUZHAO})
        self.now += 35
        self.assertEqual(self.m.poll(), [build_buff_remove(other, 300099, 1), build_npc_leave(other)])
        self.assertIn(fire.ROOT, self.m.groups)
        self.store.state.powers[0] = (0, self.store.state.powers[0][1])
        self.assertEqual(self.m.poll(), [build_buff_remove(actor, fire.HIDE_NAME, 1),
                                        build_buff_remove(actor, fire.FIRE, 2), build_npc_leave(actor)])
        self.assertEqual(self.m.poll(), [])
