"""Regression tests for Taibai Tianfeng (16101001) live-mode feel and TianXinZhuPanel (0x4383/0x4385)."""
import copy
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/mall'))

import fumo_protocol as fp
import native_fumo as nf
import native_longzhu as nl
import native_taibai_mechanics as tb
from cooldown_protocol import decode_cooldown
from emulate_empty_actor import CPU, OUTPUT
from skill_support import build_cast_failure
from static.skill_semantics import test_taibai_current_area as pub_area
from static.skill_semantics import test_taibai_current_description as priv_desc


def _cd_rows(packets):
    return [
        (r.type, r.id, r.left, r.total)
        for p in packets
        if len(p) >= 12 and int.from_bytes(p[4:8], 'big') == 0x4269
        for r in decode_cooldown(p)[1]
    ]


class TestTianfengLiveFeel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        priv_desc.CurrentDescriptionTests.setUpClass()
        pub_area.CurrentAreaTests.setUpClass()

    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'

    def tearDown(self):
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def test_01_five_hit_combo_no_cd_flash_mid_range_and_prebuffer(self):
        tc = priv_desc.CurrentDescriptionTests()
        f, e = tc.ready()
        self.addCleanup(tc.doCleanups)
        x, y, z, l = f.f.terrain.point
        f.r.boss.update(physical=(x + 220, y, z, l), wire=(x + 220, y, 10, l))

        expected_gcds = (667, 433, 533, 767, 1450)
        expected_binds = (500, 360, 440, 600, 800)
        for i in range(5):
            if i >= 1:
                # Forward lunge overshoot beyond 300cm (up to 550cm within 600cm continuation buffer)
                f.r.boss.update(physical=(x + 500, y, z, l), wire=(x + 500, y, 10, l))
            pkts = f.route(tb.TIANFENG, 9101 + i)
            poll_pkts = f.r.accepted(f.skills.poll_replies())
            self.assertTrue(e.last_result['accepted'], f'Hit {i+1} rejected: {e.last_result}')
            cds = _cd_rows([*pkts, *poll_pkts])
            self.assertIn((0, 0, expected_gcds[i], expected_gcds[i]), cds)
            bind_ms = e.state['buffs'][str(e.actor)]['1002']['original_lifetime_literal']
            self.assertEqual(bind_ms, expected_binds[i])
            if i < 4:
                self.assertFalse(
                    any(t == 1 and cid == tb.TIANFENG and left > 0 for t, cid, left, _ in cds),
                    f'Hit {i+1} unexpectedly flashed 20s cooldown: {cds}',
                )
                # Pre-buffer 100ms before GCD completes
                f.clock.advance(expected_gcds[i] / 1000.0 - 0.10)
                poll_u = f.r.accepted(f.skills.poll_replies())
                self.assertFalse(
                    any(t == 1 and cid == tb.TIANFENG and left > 0 for t, cid, left, _ in _cd_rows(poll_u))
                )
            else:
                tf_cds = [(left, tot) for t, cid, left, tot in cds if t == 1 and cid == tb.TIANFENG]
                self.assertEqual(len(tf_cds), 1, cds)
                self.assertEqual(tf_cds[0][1], 20000)
                self.assertGreater(tf_cds[0][0], 15000)
                self.assertLess(tf_cds[0][0], 20000)
                self.assertIn((0, 9, 800, 800), cds)

        self.assertEqual(
            [h['resolved'] for h in tc.hits(f, tb.TIANFENG)],
            [16101101, 16101201, 16101301, 16101401, 16101501],
        )
        self.assertEqual(f.effect.powers[9], (1, 5))

    def test_02_hit1_still_requires_300cm_and_early_press_respects_gcd(self):
        tc = priv_desc.CurrentDescriptionTests()
        f, e = tc.ready()
        self.addCleanup(tc.doCleanups)
        x, y, z, l = f.f.terrain.point
        # Hit 1 at 350cm still rejected
        f.r.boss.update(physical=(x + 350, y, z, l), wire=(x + 350, y, 10, l))
        self.assertEqual(f.route(tb.TIANFENG, 9201), [build_cast_failure(tb.TIANFENG, 9201)])
        self.assertEqual(e.last_result['reason'], 'target_out_of_range')

        # Hit 1 at 250cm succeeds
        f.r.boss.update(physical=(x + 250, y, z, l), wire=(x + 250, y, 10, l))
        f.route(tb.TIANFENG, 9202)
        f.r.accepted(f.skills.poll_replies())
        self.assertTrue(e.last_result['accepted'])

        # Pressing Hit 2 way too early (200ms into 667ms GCD, outside 150ms tolerance) is rejected
        f.clock.advance(0.20)
        rej = f.route(tb.TIANFENG, 9203)
        self.assertIn(build_cast_failure(tb.TIANFENG, 9203), rej)

    def test_03_window_expiry_and_interrupt_restore_remaining_cd_once(self):
        tc = priv_desc.CurrentDescriptionTests()
        self.addCleanup(tc.doCleanups)

        # Expiry after Hit 1
        f, e = tc.ready()
        pkts = f.route(tb.TIANFENG, 9301)
        poll = f.r.accepted(f.skills.poll_replies())
        self.assertFalse(any(t == 1 and cid == tb.TIANFENG and left > 0 for t, cid, left, _ in _cd_rows([*pkts, *poll])))
        f.clock.advance(3.05)
        exp = f.r.accepted(f.skills.poll_replies())
        tf_exp = [(left, tot) for t, cid, left, tot in _cd_rows(exp) if t == 1 and cid == tb.TIANFENG]
        self.assertEqual(len(tf_exp), 1)
        self.assertEqual(tf_exp[0][1], 20000)
        self.assertTrue(16000 <= tf_exp[0][0] <= 17500, tf_exp)

        # Interrupt after Hit 2 with Huifeng
        f2, e2 = tc.ready()
        f2.route(tb.TIANFENG, 9311)
        f2.r.accepted(f2.skills.poll_replies())
        f2.clock.advance(0.67)
        f2.r.accepted(f2.skills.poll_replies())
        f2.route(tb.TIANFENG, 9312)
        f2.r.accepted(f2.skills.poll_replies())
        f2.clock.advance(0.45)
        pkts_int = f2.route(tb.HUIFENG, 9313)
        poll_int = f2.r.accepted(f2.skills.poll_replies())
        tf_int = [(left, tot) for t, cid, left, tot in _cd_rows([*pkts_int, *poll_int]) if t == 1 and cid == tb.TIANFENG]
        self.assertEqual(len(tf_int), 1, tf_int)
        self.assertEqual(tf_int[0][1], 20000)
        self.assertTrue(18000 <= tf_int[0][0] <= 19500, tf_int)

    def test_04_wuhen_empowered_tianfeng_smooth_combo_reduces_feiyan_cd(self):
        tc = priv_desc.CurrentDescriptionTests()
        f, e = tc.ready((16122200,))
        self.addCleanup(tc.doCleanups)
        tc.cast(f, e, tb.WUHEN, 9400)
        tc.pump(f, 0.4)
        f.r.cooldowns[tb.FEIYAN] = f.clock() + 30
        before = f.r.cooldowns[tb.FEIYAN]
        x, y, z, l = f.f.terrain.point
        for i in range(5):
            if i >= 1:
                f.r.boss.update(physical=(x + 480, y, z, l), wire=(x + 480, y, 10, l))
            pkts = f.route(tb.TIANFENG, 9401 + i)
            poll = f.r.accepted(f.skills.poll_replies())
            self.assertTrue(e.last_result['accepted'], e.last_result)
            if i < 4:
                self.assertFalse(any(t == 1 and cid == tb.TIANFENG and left > 0 for t, cid, left, _ in _cd_rows([*pkts, *poll])))
                f.clock.advance((0.667, 0.433, 0.533, 0.767)[i] - 0.08)
                f.r.accepted(f.skills.poll_replies())
        self.assertAlmostEqual(f.r.cooldowns[tb.FEIYAN], before - 6.5, places=3)
        self.assertEqual(len(tc.hits(f, tb.TIANFENG)), 5)

    def test_05_world_mob_five_hit_combo_no_cd_flash_and_500cm_followup(self):
        h = pub_area.CurrentAreaTests()
        self.addCleanup(h.doCleanups)
        f, w, e, place = h.ready()
        target = f.f.target()
        for i in range(5):
            place(w, target, f.f.terrain.pos, 200 if i == 0 else 480, 0)
            raw = pub_area.spatial.public.fixture.request(tb.TIANFENG, 9501 + i, target, direction=0.0)
            self.assertIsNone(w.preflight(0x172, raw))
            acc = w.accepted(f.skills.handle_request(0x172, raw))
            poll = w.accepted(f.skills.poll_replies())
            self.assertTrue(e.last_result['accepted'], f'World hit {i+1}: {e.last_result}')
            cds = _cd_rows([*(acc or []), *(poll or [])])
            if i < 4:
                self.assertFalse(any(t == 1 and cid == tb.TIANFENG and left > 0 for t, cid, left, _ in cds), cds)
                f.f.clock.now += (0.667, 0.433, 0.533, 0.767)[i] - 0.08
                w.accepted(f.skills.poll_replies())
            else:
                tf_cds = [(left, tot) for t, cid, left, tot in cds if t == 1 and cid == tb.TIANFENG]
                self.assertEqual(len(tf_cds), 1, tf_cds)
                self.assertEqual(tf_cds[0][1], 20000)
        self.assertEqual(len(h.hits(f, tb.TIANFENG)), 5)


class TestTianXinZhuProtocolAndFlow(unittest.TestCase):
    ACTOR = 281475032260660

    def _run_client_decoder(self, mid, body):
        wire = struct.pack('>I', mid) + body
        cpu = CPU(wire)
        self.assertEqual(cpu.run(0x3c1ea60), (0, len(wire)))
        return cpu

    def _req(self, mid, body, actor=ACTOR):
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body

    def _learned_progress(self):
        p = nl.normalize({}, 1)
        p['fumo_learned'] = [[0, 1, 3], [0, 2, 3]]
        return p

    def _role(self):
        return dict(actor_id=self.ACTOR, career=1, level=170, inventory=[], equipped=[])

    def test_01_live_captured_0x4383_decode_and_client_x86_codec(self):
        raw_ten = bytes.fromhex('0000002200004383000000000000729c00010000034fa03400004383000000000100')
        raw_one = bytes.fromhex('0000002200004383000000000000743800010000034fa03400004383000000010000')
        cmd_ten = fp.decode_request(0x4383, raw_ten, self.ACTOR)
        cmd_one = fp.decode_request(0x4383, raw_one, self.ACTOR)
        self.assertEqual(
            cmd_ten,
            dict(action='fumo_txz_pull', slot=0, subposition=0, equip_type=1, is_ten_pull=True, plan=0),
        )
        self.assertEqual(
            cmd_one,
            dict(action='fumo_txz_pull', slot=0, subposition=0, equip_type=2, is_ten_pull=False, plan=0),
        )
        cpu = self._run_client_decoder(0x4383, raw_ten[28:])
        self.assertEqual(
            (cpu.read(OUTPUT + 4, 2), cpu.read(OUTPUT + 6, 1), cpu.read(OUTPUT + 7, 1),
             cpu.read(OUTPUT + 8, 1), cpu.read(OUTPUT + 9, 1)),
            (0, 0, 0, 1, 0),
        )

    def test_02_single_pull_replace_and_keep_with_client_x86_decoder(self):
        p = self._learned_progress()
        role = self._role()
        cmd = dict(action='fumo_txz_pull', slot=0, subposition=0, equip_type=2, is_ten_pull=False, plan=0)
        res = nf.quote_txz_pull(role, p, cmd, 100, randbelow=lambda upper: 0)
        self.assertGreater(res['costs']['silver_total'], 0)
        self.assertEqual(res['fumo_result']['count'], 1)
        pkt_4384 = res['response'][0]
        self.assertEqual(int.from_bytes(pkt_4384[4:8], 'big'), 0x4384)
        c4 = self._run_client_decoder(0x4384, pkt_4384[12:])
        self.assertEqual((c4.read(OUTPUT + 4, 2), c4.read(OUTPUT + 6, 1), c4.read(OUTPUT + 7, 1),
                          c4.read(OUTPUT + 8, 1), c4.read(OUTPUT + 9, 4)), (0, 0, 1, 0, 0))
        # FumoSub at OUTPUT+0xd: spare_count == 1 triggers waitConfirm in 0x35e6794
        self.assertEqual(c4.read(OUTPUT + 0xd + 0xd0, 1), 1)
        self.assertEqual((c4.read(OUTPUT + 0xd + 0xd1, 4), c4.read(OUTPUT + 0xd + 0xd5, 4)),
                         (res['fumo_result']['score'], res['fumo_result']['attr_id']))

        # Replace (0x4385 op=1, spare_index=0)
        body_rep = struct.pack('>HBBBBBB', 0, 0, 1, 0, 0, 0, 1)
        cmd_rep = fp.decode_request(0x4385, self._req(0x4385, body_rep), self.ACTOR)
        out_rep = nf.quote(role, res['progress'], cmd_rep, 101)
        pkt_4387, pkt_4386 = out_rep['response']
        self.assertEqual(int.from_bytes(pkt_4387[4:8], 'big'), 0x4387)
        self.assertEqual(int.from_bytes(pkt_4386[4:8], 'big'), 0x4386)
        c7 = self._run_client_decoder(0x4387, pkt_4387[12:])
        self.assertEqual(c7.read(OUTPUT + 8 + 0xd0, 1), 0)
        self.assertEqual((c7.read(OUTPUT + 8 + 8, 4), c7.read(OUTPUT + 8 + 12, 4)),
                         (res['fumo_result']['score'], res['fumo_result']['attr_id']))
        c6 = self._run_client_decoder(0x4386, pkt_4386[12:])
        self.assertEqual(c6.read(OUTPUT + 12, 4), 0)

        # Keep (0x4385 op=2) preserves old sets and increments luck
        body_keep = struct.pack('>HBBBBBB', 0, 0, 1, 0, 0, 0, 2)
        cmd_keep = fp.decode_request(0x4385, self._req(0x4385, body_keep), self.ACTOR)
        out_keep = nf.quote(role, res['progress'], cmd_keep, 102)
        sub_after = nf._sub(out_keep['progress'], 0, 2, 0)
        self.assertEqual(sub_after['spares'], [])
        self.assertEqual(sub_after['sets'][0][0:2], [0, 0])
        self.assertEqual(sub_after['sets'][0][4], 1)

    def test_03_ten_pull_select_and_clear_via_longzhu_adapter(self):
        p = self._learned_progress()
        role = self._role()
        adapter = nl.adapter(role)
        self.assertIn(0x4383, adapter.REQUESTS)
        self.assertIn(0x4385, adapter.REQUESTS)

        req_10 = self._req(0x4383, struct.pack('>HBBBB', 0, 0, 0, 1, 0))
        cmd_10 = adapter.decode_request(req_10, self.ACTOR)
        res_10 = adapter.quote(role, p, cmd_10, 200)
        self.assertEqual(len(res_10['fumo_result']['results']), 10)
        c4 = self._run_client_decoder(0x4384, res_10['response'][0][12:])
        self.assertEqual(c4.read(OUTPUT + 0xd + 0xd0, 1), 10)

        # Select spare index 6 (FUMO_TEN_CHANGE -> op=1, spare_index=6)
        req_sel = self._req(0x4385, struct.pack('>HBBBBBB', 0, 0, 0, 0, 0, 6, 1))
        cmd_sel = adapter.decode_request(req_sel, self.ACTOR)
        out_sel = adapter.quote(role, res_10['progress'], cmd_sel, 201)
        chosen = res_10['fumo_result']['results'][6]
        sub_sel = nf._sub(out_sel['progress'], 0, 1, 0)
        self.assertEqual(sub_sel['spares'], [])
        self.assertEqual(sub_sel['sets'][0][0:2], chosen)

        # Clear ten-pull (TenPullClearBtnClick -> op=2, spare_index=0)
        req_clr = self._req(0x4385, struct.pack('>HBBBBBB', 0, 0, 0, 0, 0, 0, 2))
        cmd_clr = adapter.decode_request(req_clr, self.ACTOR)
        out_clr = adapter.quote(role, res_10['progress'], cmd_clr, 202)
        sub_clr = nf._sub(out_clr['progress'], 0, 1, 0)
        self.assertEqual(sub_clr['spares'], [])
        self.assertGreater(sub_clr['sets'][0][4], 0)

    def test_04_subposition_two_unlock_and_error_responses(self):
        p = self._learned_progress()
        role = self._role()
        adapter = nl.adapter(role)
        cmd_sub2 = dict(action='fumo_txz_pull', slot=0, subposition=1, equip_type=1, is_ten_pull=False, plan=0)
        with self.assertRaisesRegex(ValueError, '20'):
            adapter.quote(role, p, cmd_sub2, 300)
        fail_4384 = adapter.failure(cmd_sub2, 'locked')
        c4 = self._run_client_decoder(0x4384, fail_4384[12:])
        self.assertEqual(c4.read(OUTPUT + 9, 4), 2**32 - 120008)

        # Unlock subposition 2 at score >= 20
        p2 = copy.deepcopy(p)
        nf._set(nf._sub(p2, 0, 1, 0), 0)[0] = 20
        ok = adapter.quote(role, p2, cmd_sub2, 301)
        self.assertEqual(len(ok['fumo_result']['results']), 1)

        # Failure packet for 0x4385
        cmd_cf = dict(action='fumo_txz_confirm', slot=0, subposition=0, equip_type=1, plan=0, b5=0, spare_index=0, operation=1)
        fail_4386 = adapter.failure(cmd_cf, 'empty')
        c6 = self._run_client_decoder(0x4386, fail_4386[12:])
        self.assertEqual(c6.read(OUTPUT + 12, 4), 2**32 - 120008)


if __name__ == '__main__':
    unittest.main()
