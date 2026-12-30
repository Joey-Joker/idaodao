"""玉轮动作书、原圆柱观察、玉兔朝向目标及角色演出状态。"""
import copy
import math
import struct
import unittest
from unittest.mock import patch

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_yulun_resources as yulun
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(flow=1, *, actor=fixture.ACTOR):
    body = struct.pack('>IIHBffQB', yulun.ROOT, yulun.ROOT, flow, 3, math.pi / 2, 0., (2 << 48) | 33, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, actor, 0x172) + body


class YulunSummonsTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, gender=0, *, other_book=None):
        return fixture.PandaSummonTests.start(self, gender, book=1801077, other_book=other_book)

    def begin(self, flow=1):
        self.assertEqual(self.c.handle_request(0x172, request(flow)), [])
        job = self.m.pending
        self.assertIsNotNone(job)
        self.assertFalse(any(p['type'] == 'npc_height_query' for p in self.sent))
        payload = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'fashion_placement_query')
        self.assertEqual((payload['skill_id'], payload['position']), (yulun.ROOT, [10000., 20000., 3000.]))
        return payload

    def reply(self, payload, *, cylinder=True, known=True, sequence=2, sample_sequence=2, x=10000):
        point = self.sample(x=x)
        self.assertTrue(self.terrain.receive(dict(point, placement_sequence=sample_sequence)))
        answer = dict(payload, kind='fashion_placement_result', known=known,
                      cylinder_ok=cylinder if known else None, summon_ok=None)
        if known:
            answer['sample_sequence'] = sequence
        else:
            answer['reason'] = 'test native terrain unavailable'
        self.assertTrue(self.terrain.receive(answer))

    def summon(self):
        payload = self.begin()
        self.assertEqual(self.m.poll(), [])
        self.reply(payload)
        out = self.m.poll()
        actor, = self.m.groups[yulun.ROOT]['actors']
        return actor, out

    def test_three_original_templates_and_role_state_share_committed_visual_target(self):
        for gender, (template, duration) in enumerate(yulun.VARIANTS):
            with self.subTest(gender=gender):
                self.start(gender)
                p = self.begin()
                self.assertEqual(self.c.handle_request(0x172, request()), [])
                self.reply(p)
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    out = self.m.poll()
                self.assertEqual(writer.call_count, 1)
                actor, = self.m.groups[yulun.ROOT]['actors']
                spawn, = [p[12:] for p in out if operation(p) == 0x58d]
                delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20030, 1500, 0))
                self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], template)
                self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
                visual, = [p for p in out if operation(p) == 0x15f]
                self.assertEqual(struct.unpack_from('>IQQBQHH', visual, 12),
                                 (yulun.ROOT, fixture.ACTOR, 0, 1, actor, 1, 0x101))
                codes = list(map(operation, out))
                self.assertLess(codes.index(0x58d), codes.index(0x15f))
                buff = self.e.state['buffs'][str(fixture.ACTOR)]['20716']
                self.assertIn(build_buff_add(fixture.ACTOR, 20716, fixture.ACTOR, buff['serial'],
                                             duration, statuses=((12, 1), (54, 1))), out)
                self.assertEqual(codes.count(0x161), 1)
                self.assertEqual(decode_cooldown(next(p for p in out if operation(p) == 0x4269))[1],
                                 [CooldownRow(1, yulun.ROOT, 51000, 51000)])
                self.assertEqual(self.c.handle_request(0x172, request()), [])
                self.now += duration / 1000
                removal = build_buff_remove(fixture.ACTOR, 20716, buff['serial'])
                self.assertEqual(self.m.poll(), [removal, build_npc_leave(actor)])
                self.assertNotIn(removal, self.e.poll())
                self.assertEqual(self.m.poll(), [])

    def test_native_space_false_unknown_old_sample_movement_and_scope_are_rejected(self):
        for options in (dict(cylinder=False), dict(known=False), dict(sample_sequence=1), dict(x=10100)):
            with self.subTest(options=options):
                self.start()
                self.reply(self.begin(), **options)
                out = self.m.poll()
                self.assertIn(0x17d, list(map(operation, out)))
                self.assertFalse(any(operation(p) in (0x58d, 0x161, 0x4269) for p in out))
                self.assertIsNone(self.e.state)
                self.assertEqual(self.m.groups, {})
                self.assertEqual(self.m.cooldowns, {})
        self.start()
        self.reply(self.begin())
        self.c.npcs.scene = 'e' * 32
        self.assertEqual(self.m.poll(), [])
        self.assertEqual(self.m.groups, {})

    def test_battle_and_original_map_gate_before_native_query(self):
        self.start()
        self.assertEqual(self.c.handle_request(0x172, request(actor=fixture.ACTOR + 1)), [])
        for status in (dict(battle=2), dict(known=False)):
            self.sample(**status)
            self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.c.npcs.map_id = 260003
        self.terrain.activate(fixture.SCENE, fixture.ACTOR, 260003)
        self.sample(map_id=260003)
        self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.assertFalse(any(p['type'] == 'fashion_placement_query' for p in self.sent))

    def test_store_failure_no_effect_and_authored_stance_blocks_other_cast_until_cleanup(self):
        self.start(other_book=fixture.ROOT)
        disk = self.store.path.read_bytes()
        snapshot = copy.deepcopy(self.e.state)
        self.reply(self.begin())
        with patch.object(self.store, '_commit', side_effect=OSError('disk')):
            out = self.m.poll()
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.e.state, snapshot)
        self.assertEqual(self.m.groups, {})
        self.assertEqual(self.m.cooldowns, {})
        actor, _ = self.summon()
        gcd_end = self.now + .6
        self.now = gcd_end - .001
        self.sample()
        out = self.c.handle_request(0x172, fixture.request())
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertIsNone(self.m.pending)
        self.assertIn('公共冷却', self.events[-1][1]['reason'])
        self.now = gcd_end
        self.sample()
        out = self.c.handle_request(0x172, fixture.request())
        self.assertIn(0x17d, list(map(operation, out)))
        self.assertIsNone(self.m.pending)
        serial = self.e.state['buffs'][str(fixture.ACTOR)]['20716']['serial']
        self.assertEqual(self.m.clear(),
                         [build_buff_remove(fixture.ACTOR, 20716, serial), build_npc_leave(actor)])
        self.assertEqual(self.c.handle_request(0x172, fixture.request()), [])
        self.assertEqual(self.m.pending['spell'], fixture.ROOT)
