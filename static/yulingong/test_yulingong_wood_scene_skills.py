"""震木本地场景技能授予与真实原生请求准入回归。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.yulingong import test_yulingong_session as fixture
from static.dungeons.test_dungeon_runtime import request as cast_request
from skill_protocol import decode_learn_all
import yulingong_protocol as wire


ROOTS = {341009, 341015, 341017, 341019}


class WoodSceneSkillsTests(unittest.TestCase):
    setUp = fixture.YulingongSessionTests.setUp
    bind_clocks = fixture.YulingongSessionTests.bind_clocks
    req = fixture.YulingongSessionTests.req
    load = fixture.YulingongSessionTests.load
    enter = fixture.YulingongSessionTests.enter
    sample = fixture.YulingongSessionTests.sample

    def learned(self):
        packets = self.c.handle_request(0x1ca, self.req(0x1ca, b''))
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x187]
        actor, entries = decode_learn_all(packet)
        self.assertEqual(actor, self.actor)
        return {e.skill_id for e in entries}

    def test_scene_grant_real_cast_cooldown_replay_and_exit(self):
        self.load(self.c, self.c.travel.location['map_id'])
        self.assertFalse(ROOTS & self.learned())
        packets = self.c.handle_request(wire.CHALLENGE, self.req(
            wire.CHALLENGE, struct.pack('>4iB', 1, 4, 0, 0, 0)))
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x187]
        self.assertTrue(ROOTS <= {e.skill_id for e in decode_learn_all(packet)[1]})
        self.load(self.c, 41001)
        self.assertTrue(ROOTS <= self.learned())
        runtime = self.c.yulingong_dungeon
        self.sample(self.c, 90000, 90000, 41001)
        runtime.poll_replies()
        before = copy.deepcopy(runtime.context['yulingong']['wood'])
        request = cast_request(341015, 1801, actor=self.actor)
        ticks = iter(range(1, 100))
        with patch.object(runtime, 'clock', side_effect=lambda: self.clock() + next(ticks) / 1000000):
            self.c.handle_request(0x172, request)
        cast = runtime.casts[(341015, 1801)]
        self.assertTrue(cast['accepted'] and cast['charged'] and cast['hit'])
        self.assertEqual(runtime.context['yulingong']['wood']['rings'], before['rings'] - 1)
        after = runtime.store.path.read_bytes()
        self.c.handle_request(0x172, request)
        self.c.handle_request(0x172, cast_request(341015, 1802, actor=self.actor))
        self.assertEqual(runtime.store.path.read_bytes(), after)
        self.assertNotIn((341015, 1802), runtime.casts)
        self.assertFalse(ROOTS & self.c.active[0].spells)
        self.c.handle_request(0x172, cast_request(341009, 1803, actor=self.actor))
        self.assertEqual(runtime.context['yulingong']['wood']['phase'], 'boss')
        self.assertFalse(ROOTS & self.learned())
        before = runtime.store.path.read_bytes()
        self.c.handle_request(0x172, cast_request(341017, 1804, actor=self.actor))
        self.assertEqual(runtime.store.path.read_bytes(), before)
        packets = self.c.handle_request(wire.QUIT, self.req(wire.QUIT, struct.pack('>i', 0)))
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x187]
        self.assertFalse(ROOTS & {e.skill_id for e in decode_learn_all(packet)[1]})

    def test_no_world_wrong_actor_unreserved_or_stale_scene_permission(self):
        self.load(self.c, self.c.travel.location['map_id'])
        skills = self.c.active[0]
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in
                            self.c.handle_request(0x172, cast_request(341015, 1810, actor=self.actor))))
        self.enter(self.c, camp=5)
        runtime = self.c.yulingong_dungeon
        self.sample(self.c, 90000, 90000, 41001)
        runtime.poll_replies()
        before = runtime.store.path.read_bytes()
        self.c.handle_request(0x172, cast_request(341015, 1811, actor=self.actor + 1))
        self.assertEqual(runtime.store.path.read_bytes(), before)
        self.assertNotIn((341015, 1811), runtime.casts)
        packets = skills.handle_request(0x172, cast_request(341015, 1812, actor=self.actor))
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in packets))
        self.assertIsNone(runtime.preflight(0x172, cast_request(341015, 1813, actor=self.actor)))
        for changes in ({'scene': runtime.scene + ':stale'}, {'instance': runtime.instance + 1}):
            with patch.multiple(runtime, **changes):
                packets = skills.handle_request(0x172, cast_request(341015, 1813, actor=self.actor))
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in packets))
        with patch.object(self.c, 'scene_ready', False):
            self.assertFalse(ROOTS & self.learned())
        self.assertEqual(runtime.store.path.read_bytes(), before)
        self.assertFalse(ROOTS & skills.spells)


if __name__ == '__main__':
    unittest.main()
