"""时钟与兔的原书入口、三类演出和轮盘生命周期。"""
import struct
import unittest
from unittest.mock import patch

from cooldown_protocol import CooldownRow, decode_cooldown
from fashion_clock_rabbit import NPC, OWNER_BUFF, ROOT
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe
import test_fashion_panda_summons as fixture


def request(flow=1):
    body = struct.pack('>IIHBffQB', ROOT, ROOT, flow, 3, 1.25, 0., 0, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, fixture.ACTOR, 0x172) + body


class ClockRabbitTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, gender=1):
        fixture.PandaSummonTests.start(self, gender, book=2020310)

    def test_original_models_publish_their_own_durations_and_self_animation(self):
        for gender, (owner_ms, npc_ms, effect) in enumerate((
                (31000, 31000, 402101), (29200, 31000, 402101), (20000, 20000, 402109))):
            with self.subTest(gender=gender):
                self.start(gender)
                self.assertEqual(self.c.profile['_literal_book_skills'], [ROOT])
                sent = len(self.sent)
                packets = self.c.handle_request(0x172, request())
                self.assertEqual(len(self.sent), sent)
                group = self.m.groups[ROOT]
                actor, = group['actors']
                self.assertEqual(group['until'], self.now + npc_ms / 1000)
                spawn, = [p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == 0x58d]
                delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], NPC)
                self.assertEqual(struct.unpack_from('>iiiB', spawn, 0x19), (10000, 20000, 1500, 0))
                serial = group['owned_buff'][2]
                self.assertIn(build_buff_add(fixture.ACTOR, OWNER_BUFF, fixture.ACTOR, serial, owner_ms), packets)
                self.assertIn(build_buff_add(actor, effect, actor, 1, 0, run_forever=True), packets)
                default = build_cast_visual_probe(ROOT, fixture.ACTOR, 1, routine=0x101, caster_direction=1.25)
                self.assertIn(default, packets)
                self.assertGreater(packets.index(default), next(i for i, p in enumerate(packets) if p[4:8] == b'\0\0\x05\x8d'))
                timers = [decode_cooldown(p)[1] for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269]
                self.assertEqual(timers, [[CooldownRow(1, ROOT, 60000, 60000)],
                                          [CooldownRow(0, 0, 1000, 1000)]])
                self.assertEqual(self.c.handle_request(0x172, request()), [])
                if owner_ms < npc_ms:
                    self.now += owner_ms / 1000
                    self.assertIn(build_buff_remove(fixture.ACTOR, OWNER_BUFF, serial), self.e.poll())
                    self.assertEqual(self.m.poll(), [])
                    self.now += (npc_ms - owner_ms) / 1000
                    expected = []
                else:
                    self.now += npc_ms / 1000
                    expected = [build_buff_remove(fixture.ACTOR, OWNER_BUFF, serial)]
                self.assertEqual(self.m.poll(), [*expected, build_buff_remove(actor, effect, 1), build_npc_leave(actor)])
                self.assertEqual(self.m.poll(), [])

    def test_original_battle_gate_and_failed_commit_leave_no_performance(self):
        self.start()
        self.sample(battle=2)
        denied = self.c.handle_request(0x172, request())
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.sample()
        with patch.object(self.store, '_commit', side_effect=OSError('write failure')):
            denied = self.c.handle_request(0x172, request(2))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), 0x17d)
        self.assertIsNone(self.e.state)
        self.assertFalse(self.m.groups)
        self.assertFalse(self.m.cooldowns)
        self.assertTrue(self.c.handle_request(0x172, request(2)))
        self.assertIn(ROOT, self.m.groups)
