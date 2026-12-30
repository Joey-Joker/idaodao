"""剑履山河的七段原选区与玩家、怪物和单人副本的实际命中。"""
import math
import unittest
from unittest.mock import patch

from native_player_combat_skills import TAIBAI_XP_STAGES as STAGES
from native_taibai_mechanics import XP
from static.skill_semantics import test_player_combat_taibai_xp as duel
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics.player_wuji_20261117 import test_area as mobs
from static.world_mobs.test_world_mob_runtime import request


class JianlvInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()

    def hit_stages(self, dx, dy=0, dz=0):
        case = private.CurrentDescriptionTests()
        self.addCleanup(case.doCleanups)
        f, entry = case.ready()
        case.powers(f, {4: (1000, 1000)})
        x, y, z, layer = f.f.terrain.point
        f.f.terrain.wire_z = z//2
        f.r.boss['physical'] = (x+dx, y+dy, z+dz, layer)
        f.r.boss['wire'] = (x+dx, y+dy, (z+dz)//2, layer)
        case.cast(f, entry, XP)
        self.assertEqual(tuple(stage['skill'] for stage in entry.pending['plan']['stages']), STAGES)
        case.pump(f, 7)
        self.assertEqual(f.effect.powers[4], (500, 1000))
        self.assertIsNone(entry.pending)
        self.assertFalse([data for k, data in f.events if k == 'career_description_phase_exception'])
        return [STAGES.index(hit['resolved'])+1 for hit in case.hits(f, XP)]

    def test_far_arc_of_each_round_at_original_height_limit(self):
        for dx, expected in ((750, [3, 4, 6, 7]), (751, [4, 6, 7]), (906, [4, 6, 7]),
                             (907, [4, 6]), (1100, [4, 6]), (1101, [])):
            with self.subTest(dx=dx):
                self.assertEqual(self.hit_stages(dx, dz=300), expected)
                self.doCleanups()

    def test_offset_sides_sectors_and_rear_exclude_a_caster_centered_disk(self):
        for dx, dy, expected in ((0, 600, [1, 2, 7]), (500, 600, [4, 6, 7]),
                                 (500, 601, [7]), (-454, 0, [7]), (-455, 0, [])):
            with self.subTest(dx=dx, dy=dy):
                self.assertEqual(self.hit_stages(dx, dy), expected)
                self.doCleanups()

    def test_same_horizontal_edge_honors_both_vertical_limits(self):
        for dz in (-302, -300, 300, 302):
            with self.subTest(dz=dz):
                self.assertEqual(self.hit_stages(600, dz=dz), [1, 2, 3, 4, 6, 7] if abs(dz) == 300 else [])
                self.doCleanups()


class JianlvAreaTests(unittest.TestCase):
    def prepare(self, *, public=False):
        self.case = duel.TaibaiXpPlayerTests()
        self.addCleanup(self.case.doCleanups)
        return self.case.prepare(public=public, xp=500)

    def finish(self, x):
        for skill in STAGES:
            group = x.a.call(lambda: x.a.c.fashion_summons.shared_group_sources[x.a.e.actor, 0])
            self.assertEqual(group[0], skill)
            x.advance(group[1]-x.now+.001, extra=self.case.extra)
            x.flush(5, extra=self.case.extra)
        self.assertIsNone(x.a.call(lambda: x.a.e.pending))
        self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit']
                            for j in self.case.jobs()))

    def test_selected_npc_and_players_use_their_own_arc_and_height(self):
        x = self.prepare(public=True)
        extra, = self.case.extra
        x.b.x = x.a.x+601
        extra.x = x.a.x+907
        for owner in (x.b, extra):
            owner.call(owner.sample)
        slots = mobs.WujiAreaTests.spawn(self.case, ((x.a.x+1100, 3300), (x.a.x+1101, 3000),
                                                    (x.a.x+600, 3302), (x.a.x+906, 3000)), hp=1000000)
        x.flush(3, extra=self.case.extra)
        raw = self.case.cast(target=slots['1'])
        self.assertEqual(x.a.state()['powers'][4], (0, 1000))
        self.finish(x)
        for owner, expected in ((x.b, [3, 4, 6, 7]), (extra, [4, 6])):
            self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in self.case.jobs()
                              if j.request.target.actor == owner.e.actor], expected)
        saved = x.a.state()
        ledger, = [v for v in saved['entry']['status']['career_sequence_hits'].values()
                   if v['root'] == XP and v['flow'] == 4900]
        for slot, expected in (('1', [4, 6]), ('2', []), ('3', []), ('4', [4, 6, 7])):
            actor = slots[slot]
            hit = [int(n) for n, v in ledger['stages'].items()
                   if any(k.startswith(f'{actor}:') for k in v['targets'])]
            self.assertEqual(hit, expected)
            self.assertEqual(saved['mobs']['mobs'][actor]['hp'][0] < 1000000, bool(expected))
        players = [o.state()['hp'] for o in (x.b, extra)]
        x.a.dispatch(raw)
        x.flush(4, extra=self.case.extra)
        self.assertEqual(players, [o.state()['hp'] for o in (x.b, extra)])
        self.assertEqual(x.a.state()['powers'][4], saved['powers'][4])
        self.assertEqual(len(self.case.jobs()), 6)

    def test_rotated_far_arc_at_maximum_height_survives_receiver_retry(self):
        x = self.prepare()
        x.b.x, x.b.y = x.a.x, x.a.y+1100
        with patch.object(x.b, 'sample', side_effect=lambda: type(x.b).sample(x.b, height=300)):
            x.b.call(x.b.sample)
            x.flush(3)
            before = x.b.state()['hp'][0]
            raw = request(XP, 4900, x.b.e.actor, actor=x.a.e.actor, direction=math.pi/2)
            x.a.dispatch(raw)
            self.assertEqual(x.a.state()['powers'][4], (0, 1000))
            with patch.object(x.b.store, '_commit', side_effect=OSError('剑履第四段受方保存暂缓')):
                self.case.pump(2.)
                hit, = self.case.jobs()
                self.assertFalse(hit.target_committed)
                self.assertEqual(x.b.state()['hp'][0], before)
            self.case.pump(5.)
            jobs = self.case.jobs()
            self.assertEqual([j.request.payload['source']['facts']['ordinal'] for j in jobs], [4, 6])
            self.assertTrue(all(j.target_committed and j.ack.value['hit'] for j in jobs))
            self.assertEqual(x.b.state()['hp'][0], before-sum(j.ack.value['plan']['damage'] for j in jobs))
            saved = x.b.state()['hp']
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual(x.b.state()['hp'], saved)
