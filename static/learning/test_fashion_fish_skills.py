"""原书召唤泡泡鱼及六个原交互技能的离线 Coordinator 回归。"""
import copy
import struct
import unittest
from unittest.mock import patch

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_fish_skills as fish
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(spell, flow, target, *, explicit=None):
    union = b'' if explicit is None else struct.pack('>Q', explicit)
    body = struct.pack('>IIHB', spell, spell, flow, 3 if explicit is None else 1) + union
    body += struct.pack('>ffQB', 0., 0., target, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, fixture.ACTOR, 0x172) + body


class FishSkillsTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample
    queue = fixture.PandaSummonTests.queue
    height = fixture.PandaSummonTests.height
    space = fixture.PandaSummonTests.space

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, gender=0):
        fixture.PandaSummonTests.start(self, gender, book=2490635)

    def summon(self):
        self.queue(spell=fish.ROOT)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        out = self.m.poll()
        actor = self.m.groups[fish.ROOT]['actors'][0]
        self.assertIn(build_buff_add(actor, fish.BUFF, fixture.ACTOR, 1, fish.LEASE_MS), out)
        return actor, out

    def check_rejected(self, packet):
        state = copy.deepcopy(self.e.state)
        disk = self.store.path.read_bytes()
        cooldowns = self.m.cooldowns.copy()
        out = self.c.handle_request(0x172, packet)
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertNotIn(0x15f, list(map(operation, out)))
        self.assertEqual(self.e.state, state)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.m.cooldowns, cooldowns)

    def test_actual_book_casts_both_actions_for_each_authored_model(self):
        for gender, (buff, distance, spells) in enumerate(fish.VARIANTS):
            with self.subTest(gender=gender):
                self.start(gender)
                actor, out = self.summon()
                own = self.e.state['buffs'][str(fixture.ACTOR)]
                self.assertIn(build_buff_add(fixture.ACTOR, buff, fixture.ACTOR,
                                             own[str(buff)]['serial'], fish.OWNER_LEASE_MS), out)
                self.assertNotIn(0x10cf, list(map(operation, out)))
                spawn = next(p[12:] for p in out if operation(p) == 0x58d)
                delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], fish.NPC)
                self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
                for index, spell in enumerate(spells):
                    self.sample(x=10020 + distance)
                    packet = request(spell, 2 + index, actor)
                    out = self.c.handle_request(0x172, packet)
                    player, npc = [p for p in out if operation(p) == 0x15f]
                    self.assertEqual(struct.unpack_from('>IQQBQ', player, 12),
                                     (spell, fixture.ACTOR, 0, 1, actor))
                    self.assertEqual(struct.unpack_from('>IQ', npc, 12), (20182606 + index, actor))
                    own = self.e.state['buffs'][str(fixture.ACTOR)]
                    self.assertIn(build_buff_add(fixture.ACTOR, fish.LOCK, fixture.ACTOR,
                                                 own[str(fish.LOCK)]['serial'], 5000, statuses=((54, 1),)), out)
                    rows = decode_cooldown(next(p for p in out if operation(p) == 0x4269))[1]
                    self.assertEqual(rows, [CooldownRow(1, spell, 30000, 30000), CooldownRow(0, 52, 30000, 30000)])
                    self.assertEqual(self.c.handle_request(0x172, packet), [])
                    self.check_rejected(request(spells[1 - index], 9, actor))
                    self.now += 30
                self.assertEqual(self.c.profile['_literal_book_skills'], [fish.ROOT])

    def test_ownership_model_range_battle_and_write_failure_gate_interaction(self):
        self.start()
        spell = fish.VARIANTS[0][2][0]
        self.check_rejected(request(spell, 2, 2 << 48))
        actor, _ = self.summon()
        self.check_rejected(request(spell, 2, actor + 1))
        self.check_rejected(request(spell, 2, actor, explicit=actor + 1))
        self.check_rejected(request(fish.VARIANTS[1][2][0], 2, actor))
        self.sample(x=10179)
        self.check_rejected(request(spell, 2, actor))
        self.sample(battle=2)
        self.check_rejected(request(spell, 2, actor))
        self.sample(known=False)
        self.check_rejected(request(spell, 2, actor))
        self.sample()
        self.e.add_buff(self.e.state, fixture.ACTOR, 1102, 20000, [])
        meditation = self.e.state['buffs'][str(fixture.ACTOR)]['1102']
        packet = request(spell, 2, 0, explicit=actor)
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            self.check_rejected(packet)
        out = self.c.handle_request(0x172, packet)
        self.assertIn(0x15f, list(map(operation, out)))
        self.assertIn(build_buff_remove(fixture.ACTOR, 1102, meditation['serial']), out)
        self.assertNotIn('1102', self.e.state['buffs'][str(fixture.ACTOR)])

    def test_original_fish_death_clears_only_tagged_male_buff_early(self):
        for gender, (buff, _, spells) in enumerate(fish.VARIANTS):
            with self.subTest(gender=gender):
                self.start(gender)
                actor, _ = self.summon()
                own = self.e.state['buffs'][str(fixture.ACTOR)]
                removal = build_buff_remove(fixture.ACTOR, buff, own[str(buff)]['serial'])
                self.now += fish.LEASE_MS / 1000
                out = self.m.poll()
                self.assertEqual(out, ([removal] if gender == 0 else []) +
                                 [build_buff_remove(actor, fish.BUFF, 1), build_npc_leave(actor)])
                self.assertEqual(self.m.poll(), [])
                self.check_rejected(request(spells[0], 5, actor))
                if gender != 0:
                    self.assertIn(str(buff), own)
                    self.now += 1
                    self.assertIn(removal, self.e.poll())
                self.assertNotIn(str(buff), own)

    def test_rejected_placement_and_failed_root_commit_leave_no_role_buff_or_summon(self):
        self.start()
        for flow in (1, 2):
            self.queue(flow=flow, spell=fish.ROOT)
            self.height()
            self.assertEqual(self.m.poll(), [])
            self.space(cylinder=(flow == 2))
            with patch.object(self.store, '_commit', side_effect=OSError('disk')) as writer:
                out = self.m.poll()
            self.assertEqual(writer.call_count, int(flow == 2))
            self.assertIn(0x17d, list(map(operation, out)))
            self.assertIsNone(self.e.state)
            self.assertNotIn(fish.ROOT, self.m.groups)
            self.assertEqual(self.m.cooldowns, {})
