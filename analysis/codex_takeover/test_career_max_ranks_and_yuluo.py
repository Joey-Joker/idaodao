"""Verification for max-rank career 0x187 projection, 0x172 cast normalization, and Taibai Yuluo Yunfei EV31."""
import copy
import math
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from career_profiles import load_profiles
from common_motion_protocol import _one
from native_career_enhancements import enhance_profile
from native_career_max_ranks import (
    CAREER_MAX_RANK,
    MAX_TO_ROOT,
    normalize_cast_frame,
    remap_failure_packets,
    upgrade_entries,
)
from native_gameplay import Skills
from skill_protocol import SkillEntry, decode_learn_all
from skill_support import build_cast_failure
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import pump, route


def _cast_15f_info(packets):
    out = []
    for p in packets:
        if len(p) >= 37 and int.from_bytes(p[4:8], 'big') == 0x15F:
            sp = int.from_bytes(p[12:16], 'big')
            tgts = p[32]
            off = 33 + tgts * 8
            rt = int.from_bytes(p[off + 2:off + 4], 'big')
            out.append((sp, rt, p))
    return out


def _move_points(packet):
    tgts = packet[32]
    off = 33 + tgts * 8
    ev_cnt = packet[off + 4]
    block = packet[off + 5:-8]
    cur = 0
    for _ in range(ev_cnt):
        if cur >= len(block):
            break
        tag = block[cur]
        try:
            end = _one(block, cur)
        except ValueError:
            break
        if tag == 31:
            ev = block[cur:end]
            cnt = ev[4]
            pts = []
            p = 5
            for _i in range(cnt):
                pts.append((
                    int.from_bytes(ev[p:p + 3], 'big'),
                    int.from_bytes(ev[p + 3:p + 6], 'big'),
                    int.from_bytes(ev[p + 6:p + 9], 'big'),
                    ev[p + 9],
                ))
                p += 10
            return pts
        cur = end
    return None


def _make_cast_frame(actor, spell_id, flow, target=0, direction=math.pi):
    body = struct.pack('>IIHBffQB', 0, spell_id, flow, 3, direction, 0.0, target, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0, actor, 0x172) + body


class CareerMaxRanksAndYuluoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass()
        cls.profiles_100 = load_profiles(100)

    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'

    def tearDown(self):
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def _ready_career(self, career_id):
        p = copy.deepcopy(self.profiles_100[career_id])
        p['_description_semantics_enabled'] = True
        p = enhance_profile(p)
        f = fixture.RouteCase(p)
        self.addCleanup(f.close)
        return f, f.r, f.skills.entry_skills

    def test_01_all_88_max_ranks_disjoint_and_gated_by_live_mode(self):
        self.assertEqual(len(CAREER_MAX_RANK), 88)
        self.assertEqual(len(MAX_TO_ROOT), 88)
        self.assertFalse(set(CAREER_MAX_RANK) & set(MAX_TO_ROOT))

        sample = [
            SkillEntry(15306001, 1, 15306001, 0),
            SkillEntry(16113001, 1, 16113001, 0),
            SkillEntry(14114001, 1, 14114001, 0),
            SkillEntry(921101, 10, 921110, 0),
        ]
        upgraded = upgrade_entries(sample)
        self.assertEqual(upgraded[0], SkillEntry(15306001, 8, 15306008, 0))
        self.assertEqual(upgraded[1], SkillEntry(16113001, 4, 16113004, 0))
        self.assertEqual(upgraded[2], SkillEntry(14114001, 5, 14114401, 0))
        self.assertEqual(upgraded[3], SkillEntry(921101, 10, 921110, 0))

        os.environ['TD_FAST_MOVEMENT'] = '0'
        self.assertEqual(upgrade_entries(sample), sample)

    def test_02_skills_0x187_projects_max_rank_and_0x172_casts_work(self):
        for cid, expected in (
            (1, {16101001: (5, 16101005), 16105001: (8, 16105008), 16113001: (4, 16113004)}),
            (2, {15301001: (5, 15301005), 15303001: (6, 15303006), 15306001: (8, 15306008)}),
            (4, {14111001: (2, 14111101), 14114001: (5, 14114401)}),
        ):
            f_c, _, _ = self._ready_career(cid)
            _, entries = decode_learn_all(f_c.skills.learn_packet)
            by_grp = {e.group_id: (e.level, e.skill_id) for e in entries}
            for root, want in expected.items():
                self.assertEqual(by_grp[root], want)

        # Casting Shenwei max-rank Fulong (15306008) through Skills.handle_request executes rank-1 root cleanly!
        f, r, e = self._ready_career(2)
        raw = _make_cast_frame(f.skills.actor, 15306008, 7001, target=r.boss['actor'])
        norm, raw_sp, root_sp = normalize_cast_frame(raw, f.skills.spells)
        self.assertEqual((raw_sp, root_sp), (15306008, 15306001))
        self.assertIsNone(r.preflight(0x172, norm))
        out = f.skills.handle_request(0x172, raw)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.last_result['spell'], 15306001)
        self.assertTrue(out)

        # Failure packet 0x17d remaps root back to raw max-rank ID
        fail = [build_cast_failure(15306001, 7002)]
        remapped = remap_failure_packets(fail, 15306001, 15306008)
        self.assertEqual(int.from_bytes(remapped[0][12:16], 'big'), 15306008)

    def test_03_taibai_yuluo_yunfei_emits_forward_ev31_both_stages(self):
        # 雨落云飞 1段 (16113101 default 0x101 -> +224.09cm) & 2段 (16113201 open 0x21 -> +95.65cm)
        f, r, e = self._ready_career(1)

        def pump_all(steps=20, dt=0.05):
            out = []
            for _ in range(steps):
                f.clock.advance(dt)
                pkts = f.skills.poll_replies()
                if pkts:
                    out.extend(r.accepted(pkts))
                if f.f.terrain.calls:
                    f.f.terrain.complete()
                    pkts2 = f.skills.poll_replies()
                    if pkts2:
                        out.extend(r.accepted(pkts2))
            return out

        # Stage 1 (direction = pi -> -X forward; wait past 980ms stage 1 hold before stage 2)
        out1 = route(f, 16113001, 7101)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        out1.extend(pump_all(25, 0.05))
        pkts1 = [p for sp, rt, p in _cast_15f_info(out1) if sp == 16113101 and rt == 0x101]
        self.assertTrue(pkts1, 'Missing 16113101 default 0x15f')
        pts1 = _move_points(pkts1[0])
        self.assertIsNotNone(pts1, 'Yuluo stage 1 (16113101) missing forward EV31!')
        self.assertAlmostEqual(pts1[1][0] - pts1[0][0], -224, delta=3)

        # Stage 2 (open 0x21 carries forward EV31 +95.65cm!)
        out2 = route(f, 16113001, 7102)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        out2.extend(pump_all(20, 0.05))
        pkts2 = [p for sp, rt, p in _cast_15f_info(out2) if sp == 16113201 and rt == 0x21]
        self.assertTrue(pkts2, 'Missing 16113201 open 0x21 0x15f')
        pts2 = _move_points(pkts2[0])
        self.assertIsNotNone(pts2, 'Yuluo stage 2 (16113201) missing forward EV31!')
        self.assertAlmostEqual(pts2[1][0] - pts2[0][0], -96, delta=3)

    def test_04_max_rank_skill_cooldown_emits_ui_cd_id(self):
        from cooldown_protocol import decode_cooldown
        from native_skill_cooldowns import binding, build_skill_cooldown

        # Live mode: build_skill_cooldown emits BOTH root and max-rank cd_id so hotbar UI displays CD!
        b_yuluo = binding(16113001)
        _, rows = decode_cooldown(build_skill_cooldown(b_yuluo, total_ms=8000, remaining_ms=8000))
        ids = [(r.type, r.id, r.left, r.total) for r in rows]
        self.assertIn((1, 16113001, 8000, 8000), ids)
        self.assertIn((1, 16113004, 8000, 8000), ids)

        # Reset (0, 0) also clears BOTH root and max-rank cd_id
        _, reset_rows = decode_cooldown(build_skill_cooldown(b_yuluo, total_ms=0, remaining_ms=0))
        reset_ids = [(r.type, r.id, r.left, r.total) for r in reset_rows]
        self.assertIn((1, 16113001, 0, 0), reset_ids)
        self.assertIn((1, 16113004, 0, 0), reset_ids)

        # Non-live mode: emits ONLY root cd_id
        prev = os.environ.pop('TD_FAST_MOVEMENT', None)
        try:
            _, non_live = decode_cooldown(build_skill_cooldown(b_yuluo, total_ms=8000, remaining_ms=8000))
            self.assertEqual([(r.type, r.id) for r in non_live], [(1, 16113001)])
        finally:
            if prev is not None:
                os.environ['TD_FAST_MOVEMENT'] = prev

        # End-to-end cast of Taibai 雨落云飞 emits 0x4269 containing max-rank 16113004
        f, r, e = self._ready_career(1)
        out = route(f, 16113001, 7201)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        cd_rows = [
            (row.type, row.id, row.left, row.total)
            for p in out
            if len(p) >= 12 and int.from_bytes(p[4:8], 'big') == 0x4269
            for row in decode_cooldown(p)[1]
        ]
        self.assertTrue(any(t == 1 and sid == 16113004 and tot > 0 for t, sid, _, tot in cd_rows), cd_rows)


if __name__ == '__main__':
    unittest.main()
