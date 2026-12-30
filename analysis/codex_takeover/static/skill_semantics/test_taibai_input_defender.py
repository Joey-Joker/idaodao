"""云台、雨落的受方状态随真实命中生效，施放方开招和二式试算均不能提前授予。"""
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add
from native_family_npc_combat import blocks_public_windup
from native_taibai_current_source import input_defender_statuses
from native_taibai_mechanics import YULUO, YUNTAI
from native_zhenwu_visual_resources import npc_shangshan_move_until, npc_shangshan_skill_out
from static.skill_semantics import test_taibai_current_area as area
from static.skill_semantics import test_taibai_contact_floor as floor
from static.skill_semantics import test_taibai_contact_shared as shared
from static.skill_semantics import test_player_combat_taibai_ordinary_area as duel
from static.skill_semantics.test_taibai_fenglei_bind import walk
from static.world_mobs.test_world_mob_runtime import request


def received(state, actor):
    return {int(k): row for k, row in state['buffs'].get(str(actor), {}).items()
            if k in ('1002', '1011', '1054', '1129')}


class DefenderNpcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        area.CurrentAreaTests.setUpClass()
        floor.TaibaiContactFloorTests.setUpClass()

    def test_strikes_and_penetration_require_matching_contact(self):
        hit = dict(hit=True, blocked=True)
        plan = dict(hits=[hit], new_dingli=(1, 100), killed=False)
        second = (YULUO, 16113201, 161132)
        self.assertEqual(input_defender_statuses(*second, 0, plan), ((1002, 800), (1011, 1000)))
        self.assertEqual(input_defender_statuses(*second, 6, plan), ())
        plan['new_dingli'] = (0, 100)
        self.assertEqual(input_defender_statuses(*second, 0, plan), ((1002, 800), (1011, 1000), (1129, 300)))
        self.assertEqual(input_defender_statuses(*second, 6, plan), ((1054, 320),))
        self.assertEqual(input_defender_statuses(YUNTAI, 16105301, 161053, 6, plan), ())
        self.assertEqual(input_defender_statuses(*second, 0, dict(plan, killed=True)), ())
        self.assertEqual(input_defender_statuses(*second, 0, dict(plan, duel_defeat=True)), ())
        with self.assertRaises(ValueError):
            input_defender_statuses(YULUO, 16113101, 161132, 0, plan)

    def test_rain_normal_mob_and_elite_use_separate_bind_deadlines_and_skill_exceptions(self):
        game = area.CurrentAreaTests()
        self.addCleanup(game.doCleanups)
        f, w, e, _ = game.ready()
        a, b = sorted(w.state['mobs'])
        elite = w.state['mobs'][b]
        row = elite.get('row', elite)
        original = row['original_definition']
        row['original_definition'] = dict(original, attributes=dict(original['attributes'], enumNpcType='ET_ELITE'))
        at = f.f.clock.now
        game.cast(f, w, e, YULUO, 8400)
        mob, elite = w.state['mobs'][a], w.state['mobs'][b]
        rows = received(e.state, a)
        self.assertEqual(rows[1011]['literal_native_statuses'], ((12, 1),))
        self.assertNotIn('literal_native_statuses', received(e.state, b)[1011])
        self.assertAlmostEqual(npc_shangshan_move_until(elite), at+1)
        self.assertAlmostEqual(npc_shangshan_move_until(mob), at+1.395)
        ordinary = dict(id=1, fixed_categories=[0, 0, 0, 0])
        self.assertEqual(npc_shangshan_skill_out(elite, ordinary, at), (None, 0))
        self.assertEqual(npc_shangshan_skill_out(mob, ordinary, at+1.394), ('All', at+1.395))
        self.assertEqual(npc_shangshan_skill_out(mob, ordinary, at+1.395), (None, 0))
        for slots in ([9, 0, 0, 0], [0, 0, 10, 0]):
            self.assertEqual(npc_shangshan_skill_out(mob, dict(id=2, fixed_categories=slots), at), (None, 0))
        self.assertTrue(blocks_public_windup(e, mob, at))
        e.state['buffs'][str(a)]['2109'] = dict(until=at+.25, layers=1)
        self.assertEqual(npc_shangshan_skill_out(mob, ordinary, at, entry=e), (None, 0))
        self.assertFalse(blocks_public_windup(e, mob, at))
        self.assertTrue(blocks_public_windup(e, mob, at+.25))
        self.assertAlmostEqual(npc_shangshan_move_until(mob), at+1.395)

    def test_public_each_target_resists_independently_and_slow_commit_keeps_whole_duration(self):
        fxt = area.CurrentAreaTests()
        self.addCleanup(fxt.doCleanups)
        f, w, e, _ = fxt.ready()
        a, b = sorted(w.state['mobs'])
        w.state['mobs'][b]['control_immune'] = True
        save = w.store._commit

        def slow(draft):
            save(draft)
            f.f.clock.now += 1.5

        with patch.object(w.store, '_commit', side_effect=slow):
            fxt.cast(f, w, e, YULUO, 8401, target=0)
        self.assertEqual(len(fxt.hits(f, YULUO)), 2)
        self.assertEqual(received(e.state, b), {})
        self.assertLessEqual(npc_shangshan_move_until(w.state['mobs'][b]), f.f.clock.now)
        for buff, ms in ((1002, 1000), (1011, 1395)):
            self.assertAlmostEqual(received(e.state, a)[buff]['until'], f.f.clock.now+ms/1000)
        self.assertAlmostEqual(npc_shangshan_move_until(w.state['mobs'][a]), f.f.clock.now+1.395)

    def test_floor_contact_and_miss_and_superarmor(self):
        for miss, armor in ((False, False), (True, False), (False, True)):
            with self.subTest(miss=miss, armor=armor):
                game = floor.TaibaiContactFloorTests()
                self.addCleanup(game.doCleanups)
                f, e = game.ready(miss=miss)
                f.r.boss['superarmor'] = armor
                game.cast(f, e, YUNTAI, 8402)
                game.contact(f, landed=not miss)
                states = received(e.state, f.r.boss['actor'])
                if miss or armor:
                    self.assertFalse(states)
                else:
                    self.assertAlmostEqual(states[1002]['until'], f.clock()+.4)
                    self.assertAlmostEqual(npc_shangshan_move_until(f.r.boss), f.clock()+.4)
                self.assertFalse(e.controlled(f.r.boss['actor']))
                self.doCleanups()


class SharedDefenderTests(unittest.TestCase):
    def exercise(self, root, armor):
        game = shared.SharedTaibaiContactTests()
        self.addCleanup(game.doCleanups)
        game.setUp()
        actor = game.ready_floor()
        raw = game.prepare_skill_hit(root, 8403)
        job = game.a.call(lambda: game.a.c.shared_npc.encounter.combat_active)
        offsets = {o: len(game.sent[o.e.actor]) for o in (game.a, game.b)}
        save = game.a.store._commit

        def commit(draft):
            save(draft)
            if job['status'] == 'target_committing':
                game.now += 1.5
                if armor:
                    game.a.c.dungeon.boss['superarmor'] = True

        with patch.object(game.a.store, '_commit', side_effect=commit):
            game.record(game.a, game.a.pump())
        self.assertEqual(job['status'], 'committed')
        impact = job['target_committed_at']
        game.now += .15
        game.flush(4)
        self.assertEqual(job['status'], 'settled')
        node = game.a.dungeon_state()['boss']
        states = received(game.b.dungeon_state()['entry'], actor)
        expected = {1002: 400} if root == YUNTAI else {1002: 1000, 1011: 1395}
        if armor:
            self.assertFalse(states)
            self.assertLessEqual(npc_shangshan_move_until(node), impact)
        else:
            self.assertEqual(set(states), set(expected))
            for buff, ms in expected.items():
                self.assertAlmostEqual(states[buff]['until'], impact+ms/1000)
            self.assertAlmostEqual(npc_shangshan_move_until(node), states[1002]['until'])
        game.record(game.b, game.b.dispatch(raw))
        game.flush(3)
        self.assertEqual(received(game.b.dungeon_state()['entry'], actor), states)
        for owner, offset in offsets.items():
            sent = [int.from_bytes(p[24:28], 'big') for p in game.sent[owner.e.actor][offset:]
                    if int.from_bytes(p[4:8], 'big') == 0x161 and int.from_bytes(p[12:20], 'big') == actor]
            for buff in expected:
                self.assertEqual(sent.count(buff), int(not armor))

    def test_yuntai_shared_defender_uses_impact_not_ack(self):
        self.exercise(YUNTAI, False)

    def test_rain_shared_defender_uses_impact_not_ack(self):
        self.exercise(YULUO, False)

    def test_rain_shared_armor_during_store_vetoes_both(self):
        self.exercise(YULUO, True)


class PlayerDefenderTests(unittest.TestCase):
    def prepare(self):
        game = duel.TaibaiOrdinaryAreaTests()
        self.addCleanup(game.doCleanups)
        return game.prepare()

    def test_yuntai_all_stages_hold_movement_only_until_exact_expiry(self):
        x = self.prepare()
        actor = x.b.e.actor
        for i, ms in enumerate((400, 400, 600)):
            start = x.now
            x.a.dispatch(request(YUNTAI, 8404+i, actor, actor=x.a.e.actor, direction=0.))
            x.flush(6)
            if i == 2:
                self.assertNotIn(1002, received(x.b.state()['entry'], actor))
                x.advance(.31)
                x.flush(6)
            row = received(x.b.state()['entry'], actor)[1002]
            self.assertAlmostEqual(row['until'], x.now+ms/1000)
            self.assertFalse(x.b.call(lambda: x.b.e.controlled(actor)))
            packet = build_buff_add(actor, 1002, x.a.e.actor, row['serial'], ms, statuses=((12, 1),))
            self.assertEqual(x.sent[actor].count(packet), 1)
            x.now = row['until']-.001
            self.assertEqual(walk(x.b), 0)
            x.now = row['until']
            self.assertEqual(walk(x.b), 25)
            if i < 2:
                x.advance(start+.9-x.now)
                x.flush(4)

    def test_rain_open_and_second_contact_separate_markers_from_movement(self):
        from native_player_combat_control import airborne, prepare_revoke
        x = self.prepare()
        actor = x.b.e.actor
        x.a.dispatch(request(YULUO, 8407, actor, actor=x.a.e.actor, direction=0.))
        x.flush(6)
        first = received(x.b.state()['entry'], actor)
        self.assertAlmostEqual(first[1002]['until'], x.now+1)
        self.assertAlmostEqual(first[1011]['until'], x.now+1.395)
        self.assertNotIn('literal_native_statuses', first[1011])
        x.advance(.9)
        x.a.dispatch(request(YULUO, 8408, actor, actor=x.a.e.actor, direction=0.))
        x.flush(6)
        self.assertEqual(received(x.b.state()['entry'], actor), first)
        x.advance(.47)
        x.flush(6)
        second = received(x.b.state()['entry'], actor)
        self.assertEqual(set(second), {1002, 1011, 1129})
        self.assertFalse(x.b.call(lambda: airborne(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertFalse(x.b.call(lambda: x.b.e.controlled(actor)))
        for buff, ms in ((1002, 800), (1011, 1000), (1129, 300)):
            row = second[buff]
            self.assertAlmostEqual(row['until'], x.now+ms/1000)
            statuses = ((12, 1),) if buff == 1002 else ()
            packet = build_buff_add(actor, buff, x.a.e.actor, row['serial'], ms, statuses=statuses)
            self.assertEqual(x.sent[actor].count(packet), 1)
        cleared = x.b.call(lambda: prepare_revoke(x.b.e, x.b.e.state, x.b.e.scope)[0])
        self.assertFalse(received(cleared, actor))
        x.now = second[1002]['until']-.001
        self.assertEqual(walk(x.b), 0)
        x.now = second[1002]['until']
        self.assertEqual(walk(x.b), 25)
        self.assertGreater(second[1011]['until'], x.now)

    def test_rain_failed_receiver_commit_then_replay_grants_only_once(self):
        x = self.prepare()
        actor = x.b.e.actor
        raw = request(YULUO, 8409, actor, actor=x.a.e.actor, direction=0.)
        with patch.object(x.b.store, '_commit', side_effect=OSError('雨落首式受方保存失败')):
            x.a.dispatch(raw)
            x.flush(3)
            self.assertFalse(received(x.b.state()['entry'], actor))
        x.now += .25
        x.flush(6)
        first = received(x.b.state()['entry'], actor)
        self.assertAlmostEqual(first[1002]['until'], x.now+1)
        self.assertAlmostEqual(first[1011]['until'], x.now+1.395)
        x.now += .05
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(received(x.b.state()['entry'], actor), first)
        x.now = first[1002]['until']
        self.assertEqual(walk(x.b), 25)


if __name__ == '__main__':
    unittest.main()
