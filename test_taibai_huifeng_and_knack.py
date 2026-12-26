"""Regression tests for Taibai Huifeng Luoyan (16108001 -> 161081 instant cast) and Knack auto-switch."""
import os
import struct
import unittest

import knack_protocol
import knack_state
import native_knack
from native_local_server import wire
from native_taibai_mechanics import HUIFENG
from static.skill_semantics import test_taibai_huifeng_contract as pub
from static.skill_semantics.test_taibai_fenglei_bind import binding


class TestTaibaiHuifengInstantCastAndKnack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pub.HuifengContractTests.setUpClass()

    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'

    def tearDown(self):
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def test_01_huifeng_uses_original_161081_instant_behavior_without_charge(self):
        for label, gid in (('base', None), ('wuqu', 16108100), ('qisha', 16108200), ('pojun', 16108300)):
            with self.subTest(variant=label):
                case = pub.HuifengContractTests()
                helper, f, w, e = case.ready(gid)
                try:
                    mobs_before = {a: m['hp'][0] for a, m in w.state['mobs'].items()}
                    t = f.f.clock()
                    pkts = f.route(HUIFENG, 9201)

                    # Instant hit at t=0ms (no 20ms/1s charge)
                    mobs_after = {a: m['hp'][0] for a, m in w.state['mobs'].items()}
                    damaged = [a for a in mobs_before if mobs_after[a] < mobs_before[a]]
                    self.assertEqual(len(damaged), 2)

                    # All 0x15F frames carry ChangeSkillBehavior(161081, ST_DEFAULT) and NO 0x21 CHANT_ALTERNATE
                    p15f = [
                        p for p in pkts
                        if len(p) >= 46
                        and int.from_bytes(p[4:8], 'big') == 0x15F
                        and int.from_bytes(p[12:16], 'big') == HUIFENG
                    ]
                    self.assertGreaterEqual(len(p15f), 2)
                    routines = []
                    beh_tag = bytes([59]) + struct.pack('>i', 161081)
                    for p in p15f:
                        self.assertIn(beh_tag, p)
                        routines.append(struct.unpack_from('>H', p, 35 + 8 * p[32])[0])
                    self.assertNotIn(0x21, routines)
                    self.assertIn(0x101, routines)

                    # Self-root 1002 matches 161081's 500ms duration
                    b = binding(e.state, e.actor)
                    self.assertIsNotNone(b)
                    self.assertAlmostEqual(b['until'] - t, 0.5, places=6)

                    # Mob hitstun 1011 (300ms) and sword intent (+1) intact
                    for a in damaged:
                        m1011 = e.state['buffs'].get(str(a), {}).get('1011')
                        self.assertIsNotNone(m1011)
                        self.assertAlmostEqual(m1011['until'] - t, 0.3, places=6)
                    self.assertEqual(f.effect.powers[9], (1, 5))

                    # Wuqu 5s CD vs 6s base CD
                    expected_cd = 5.0 if gid == 16108100 else 6.0
                    self.assertAlmostEqual(w.cooldowns.get(HUIFENG, 0) - t, expected_cd, places=6)

                    # No deferred 0x15F on subsequent poll
                    f.f.clock.now = t + 0.05
                    extra = w.accepted(f.skills.poll_replies())
                    self.assertFalse(any(len(p) >= 46 and int.from_bytes(p[4:8], 'big') == 0x15F for p in extra))
                finally:
                    case.doCleanups()

    def test_02_knack_select_on_recommended_page_auto_switches_to_custom_page(self):
        role = {'actor_id': 281475032260660, 'career': 1, 'level': 170}
        defaults = [{'name': p['name'], 'is_default': 1} for p in knack_state.catalog().default_plans(1)]
        prog = knack_state.change(role, {}, {'action': 'batch_create', 'pages': defaults + [{'name': '诀要配置1', 'is_default': 0}]})
        prog = knack_state.change(role, prog, {'action': 'switch', 'page': 1})  # 论剑配置 (is_default=1)

        # Selecting 七杀 (36103) while on 论剑配置 auto-switches to 诀要配置1, seeds other slots, and applies 36103
        q = native_knack.quote(role, prog, {'action': 'select', 'slot': 0, 'knack_id': 36103}, 1798266700)
        new_state = q['progress']
        self.assertEqual(new_state['active'], 3)
        self.assertEqual(new_state['pages'][3]['knack_ids'], [36103, 36302, 36502, 36702, 36902, 37002])
        self.assertEqual(new_state['pages'][1]['knack_ids'][0], 36102)  # Recommended page remains untouched

        for pkt in [q['response'], *q['notifications']]:
            wire(pkt)
        mids = [int.from_bytes(p[4:8], 'big') for p in q['notifications']]
        self.assertIn(0x1968, mids)
        self.assertIn(0x1966, mids)
        decoded = knack_protocol.decode_info(next(p for p in q['notifications'] if int.from_bytes(p[4:8], 'big') == 0x1966))
        self.assertEqual(decoded['active'], 3)
        self.assertIn(16108200, decoded['deco_group_ids'])

        # Auto-creates 诀要配置1 if no custom page exists
        only_defaults = {'active': 0, 'pages': prog['pages'][:3]}
        q2 = native_knack.quote(role, only_defaults, {'action': 'select', 'slot': 0, 'knack_id': 36102}, 1798266700)
        ns2 = q2['progress']
        self.assertEqual(ns2['active'], 3)
        self.assertEqual(ns2['pages'][3]['name'], '诀要配置1')
        self.assertEqual(ns2['pages'][3]['knack_ids'], [36102, 36303, 36503, 36703, 36903, 37003])

    def test_03_knack_strict_rejection_preserved_when_fast_movement_off(self):
        os.environ.pop('TD_FAST_MOVEMENT', None)
        role = {'actor_id': 281475032260660, 'career': 1, 'level': 170}
        defaults = [{'name': p['name'], 'is_default': 1} for p in knack_state.catalog().default_plans(1)]
        prog = knack_state.change(role, {}, {'action': 'batch_create', 'pages': defaults})
        with self.assertRaises(ValueError):
            knack_state.change(role, prog, {'action': 'select', 'slot': 0, 'knack_id': 36103})


if __name__ == '__main__':
    unittest.main()
