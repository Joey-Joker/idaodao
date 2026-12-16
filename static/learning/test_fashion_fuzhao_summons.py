"""浮照动作书自施放、鹊桥原状态及生命周期回归。"""
import copy
import struct
import unittest
from unittest.mock import patch

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_pendant_resources import FUZHAO
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(flow=1, *, actor=fixture.ACTOR, direction=1.25, selected=0):
    body = struct.pack('>IIHBffQB', FUZHAO, FUZHAO, flow, 3, direction, 0., selected, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, actor, 0x172) + body


class FuzhaoSummonsTests(unittest.TestCase):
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

    def start(self, gender=1, *, other_book=None):
        return fixture.PandaSummonTests.start(self, gender, book=20164144, other_book=other_book)

    def test_original_book_uses_current_point_birth_effect_and_cooldown_for_three_models(self):
        for gender in range(3):
            with self.subTest(gender=gender):
                self.start(gender)
                # 浮照没有选点召唤的地图白名单。
                self.c.npcs.map_id = 10352
                self.terrain.activate(fixture.SCENE, fixture.ACTOR, 10352)
                self.sample(map_id=10352)
                profile = copy.deepcopy(self.c.profile)
                before = copy.deepcopy(self.store.state)
                messages_before = len(self.sent)
                cast = request(selected=(2 << 48) | 101)
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    out = self.c.handle_request(0x172, cast)
                self.assertEqual(writer.call_count, 1)
                self.assertEqual(self.c.profile, profile)
                self.assertEqual(self.store.state, before)
                self.assertEqual(len(self.sent), messages_before)
                self.assertIsNone(self.m.pending)
                actor, = self.m.groups[FUZHAO]['actors']
                spawn, = [p[12:] for p in out if operation(p) == 0x58d]
                delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
                self.assertEqual(struct.unpack_from('>ifB', spawn, 0x41 + delta), (20161051, 1.25, 90))
                self.assertEqual(struct.unpack_from('>ii', spawn, 0x5c + delta), (9, 3))
                self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
                self.assertIn(build_buff_add(actor, 300099, actor, 1, 35000), out)
                cooldowns = [decode_cooldown(p)[1] for p in out if operation(p) == 0x4269]
                self.assertEqual(cooldowns, [[CooldownRow(1, FUZHAO, 45000, 45000)],
                                             [CooldownRow(0, 0, 1000, 1000)]])
                self.assertEqual(self.c.handle_request(0x172, cast), [])

    def test_cooldown_replay_exact_expiry_recast_and_scene_clear(self):
        self.start()
        self.c.handle_request(0x172, request())
        first, = self.m.groups[FUZHAO]['actors']
        self.now += 35
        self.assertEqual(self.m.poll(), [build_buff_remove(first, 300099, 1), build_npc_leave(first)])
        self.assertEqual(self.m.poll(), [])
        self.assertEqual(decode_cooldown(self.m.sync_cooldown()[0])[1],
                         [CooldownRow(1, FUZHAO, 10000, 45000)])
        self.sample()
        self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request(2)))))
        self.now += 10
        self.sample(x=10100)
        out = self.c.handle_request(0x172, request(2))
        second, = self.m.groups[FUZHAO]['actors']
        self.assertNotEqual(first, second)
        self.assertIn(build_buff_add(second, 300099, second, 1, 35000), out)
        self.assertEqual(self.m.clear(), [build_buff_remove(second, 300099, 1), build_npc_leave(second)])
        self.assertEqual(self.m.clear(), [])

    def test_original_status_ownership_and_failed_commit_leave_no_effects(self):
        self.start()
        self.assertEqual(self.c.handle_request(0x172, request(actor=fixture.ACTOR + 1)), [])
        for sample in (dict(battle=2), dict(known=False)):
            self.sample(**sample)
            out = self.c.handle_request(0x172, request())
            self.assertIn(0x17d, list(map(operation, out)))
        self.sample()
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            out = self.c.handle_request(0x172, request())
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertIsNone(self.e.state)
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})
        out = self.c.handle_request(0x172, request())
        self.assertIn(0x58d, list(map(operation, out)))

    def test_success_invalidates_pending_other_summon_at_its_existing_store_gate(self):
        self.start(other_book=fixture.ROOT)
        self.queue()
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.assertIn(0x58d, list(map(operation, self.c.handle_request(0x172, request()))))
        out = self.m.poll()
        self.assertEqual(set(self.m.groups), {FUZHAO})
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertNotIn(0x58d, list(map(operation, out)))
