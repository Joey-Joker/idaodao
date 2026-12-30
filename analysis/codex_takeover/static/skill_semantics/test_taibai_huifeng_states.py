"""回风落雁 161080 的两次施放者状态和按命中目标分配的怪物定身。"""
import copy
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add
from native_taibai_mechanics import HUIFENG
from native_zhenwu_visual_resources import npc_shangshan_move_until, npc_shangshan_skill_out
from static.skill_semantics import test_taibai_huifeng_contract as public
from static.skill_semantics import test_taibai_contact_shared as shared
from static.skill_semantics import test_player_combat_taibai_ordinary_area as duel
from static.skill_semantics.test_taibai_fenglei_bind import binding, walk
from static.world_mobs.test_world_mob_runtime import request


def marker(state, actor):
    return state['buffs'].get(str(actor), {}).get('1011')


class HuifengActorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.HuifengContractTests.setUpClass()

    def ready(self, group=None):
        game = public.HuifengContractTests()
        self.addCleanup(game.doCleanups)
        return game.ready(group)

    def test_open_and_default_once_even_with_two_targets_or_whiff(self):
        for whiff in (True, False):
            with self.subTest(whiff=whiff):
                helper, f, w, e = self.ready(16108200)
                if whiff:
                    for actor in w.state['mobs']:
                        helper.place(w, actor, f.f.terrain.pos, -200, 0)
                t = f.f.clock()
                f.route(HUIFENG, 8601)
                opening = binding(e.state, e.actor)
                self.assertAlmostEqual(opening['until'], t+1)
                self.assertEqual(opening['career_effect_source'], HUIFENG)
                f.f.clock.now = t+.019
                w.accepted(f.skills.poll_replies())
                self.assertEqual(binding(e.state, e.actor), opening)
                self.assertFalse(any(marker(e.state, actor) for actor in w.state['mobs']))
                f.f.clock.now = t+.02
                replies = w.accepted(f.skills.poll_replies())
                actual = binding(e.state, e.actor)
                self.assertAlmostEqual(actual['until'], t+1.02)
                self.assertEqual(actual['serial']-opening['serial'], 1 if whiff else 3)
                actor_packet = build_buff_add(e.actor, 1002, e.actor, actual['serial'], 1000, statuses=((12, 1),))
                self.assertEqual(replies.count(actor_packet), 1)
                self.assertEqual(f.effect.powers[9], (1, 5))
                for actor, mob in w.state['mobs'].items():
                    row = marker(e.state, actor)
                    if whiff:
                        self.assertIsNone(row)
                        continue
                    self.assertEqual((row['source'], row['career_effect_source']), (e.actor, HUIFENG))
                    self.assertAlmostEqual(row['until'], f.f.clock()+.3)
                    self.assertEqual(row['literal_native_statuses'], ((12, 1),))
                    received = build_buff_add(actor, 1011, e.actor, row['serial'], 300, statuses=((12, 1),))
                    self.assertEqual(replies.count(received), 1)
                    self.assertEqual(npc_shangshan_move_until(mob), row['until'])
                    ordinary = dict(id=2, fixed_categories=[0]*4)
                    self.assertEqual(npc_shangshan_skill_out(mob, ordinary, row['until']-.001)[0], 'All')
                    self.assertEqual(npc_shangshan_skill_out(mob, ordinary, row['until']), (None, 0))
                self.assertEqual(f.route(HUIFENG, 8601), [])
                self.assertEqual(binding(e.state, e.actor), actual)
                self.doCleanups()

    def test_resistance_elite_rank_and_miss_are_per_recipient(self):
        for special in ('control_immune', 'superarmor', 'elite', 'miss'):
            with self.subTest(special=special):
                helper, f, w, e = self.ready(16108300)
                a, b = helper.mobs(w)
                mob = w.state['mobs'][b]
                if special in ('control_immune', 'superarmor'):
                    mob[special] = True
                else:
                    original = copy.deepcopy(mob['original_definition'])
                    if special == 'elite':
                        original['attributes']['enumNpcType'] = 'ET_ELITE'
                    else:
                        original['attributes']['nLevel'] = '1000'
                    mob['original_definition'] = original
                w.rng.seed(1)
                start = mob['hp']
                f.route(HUIFENG, 8602)
                f.f.clock.now += .02
                w.accepted(f.skills.poll_replies())
                self.assertEqual(w.state['mobs'][b]['hp'] == start, special == 'miss')
                self.assertTrue(marker(e.state, a))
                self.assertGreater(npc_shangshan_move_until(w.state['mobs'][a]), f.f.clock())
                self.assertLessEqual(npc_shangshan_move_until(w.state['mobs'][b]), f.f.clock())
                if special == 'elite':
                    self.assertNotIn('literal_native_statuses', marker(e.state, b))
                else:
                    self.assertIsNone(marker(e.state, b))
                self.doCleanups()

    def test_failed_default_and_slow_retry_keep_payment_then_refresh_once(self):
        _, f, w, e = self.ready(16108100)
        f.route(HUIFENG, 8603)
        opening = binding(e.state, e.actor)
        serial = e.serial
        f.f.clock.now += .02
        raw = f.skills.poll_replies()
        self.assertEqual(binding(e.state, e.actor), opening)
        paid = copy.deepcopy(e.state)
        with patch.object(w.store, '_commit', side_effect=OSError('暂缓回风打击')):
            self.assertEqual(w.accepted(raw), [])
        self.assertEqual((e.state, e.serial), (paid, serial))
        f.f.clock.now += .31
        retry = f.skills.poll_replies()
        self.assertEqual(retry, raw)
        save = w.store._commit

        def slow(draft):
            save(draft)
            f.f.clock.now += 1.3

        with patch.object(w.store, '_commit', side_effect=slow):
            w.accepted(retry)
        self.assertEqual(e.serial, serial+3)
        self.assertAlmostEqual(binding(e.state, e.actor)['until'], f.f.clock()+1)
        for actor in w.state['mobs']:
            self.assertAlmostEqual(marker(e.state, actor)['until'], f.f.clock()+.3)
        w.accepted(retry)
        self.assertEqual(e.serial, serial+3)
        self.assertEqual(f.effect.powers[9], (1, 5))


class HuifengDuelTests(unittest.TestCase):
    def test_receiver_marker_never_stops_player_and_caster_refreshes_on_hit(self):
        game = duel.TaibaiOrdinaryAreaTests()
        self.addCleanup(game.doCleanups)
        x = game.prepare()
        actor, target = x.a.e.actor, x.b.e.actor
        start = x.now
        raw = request(HUIFENG, 8604, target, actor=actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(4)
        first = binding(x.a.state()['entry'], actor)
        self.assertEqual(first['until'], start+1)
        self.assertEqual(walk(x.a), 0)
        self.assertIsNone(marker(x.b.state()['entry'], target))
        x.advance(.021)
        x.flush(7)
        job, = game.jobs(HUIFENG, 8604)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        second = binding(x.a.state()['entry'], actor)
        self.assertEqual(second['serial'], first['serial']+1)
        self.assertAlmostEqual(second['until'], x.now+1)
        received = marker(x.b.state()['entry'], target)
        self.assertAlmostEqual(received['until'], job.ack.target_committed_at+.3)
        self.assertEqual(received['source'], actor)
        self.assertNotIn('literal_native_statuses', received)
        packet = build_buff_add(target, 1011, actor, received['serial'], 300)
        self.assertEqual(x.sent[target].count(packet), 1)
        self.assertFalse(x.b.call(lambda: x.b.e.controlled(target)))
        self.assertEqual(walk(x.b), 25)
        self.assertEqual(walk(x.a), 0)
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.sent[target].count(packet), 1)
        self.assertEqual(binding(x.a.state()['entry'], actor), second)
        x.now = second['until']-.001
        self.assertEqual(walk(x.a), 0)
        x.now = second['until']
        self.assertEqual(walk(x.a), 25)

    def test_failed_receiver_has_no_marker_and_retry_uses_new_commit(self):
        game = duel.TaibaiOrdinaryAreaTests()
        self.addCleanup(game.doCleanups)
        x = game.prepare()
        actor, target = x.a.e.actor, x.b.e.actor
        x.a.dispatch(request(HUIFENG, 8605, target, actor=actor, direction=0.))
        with patch.object(x.b.store, '_commit', side_effect=OSError('回风受方延迟写入')):
            x.advance(.021)
            x.flush(3)
            job, = game.jobs(HUIFENG, 8605)
            self.assertFalse(job.target_committed)
            self.assertIsNone(marker(x.b.state()['entry'], target))
        x.now += .31
        x.flush(7)
        self.assertTrue(job.target_committed and job.ack.accepted)
        received = marker(x.b.state()['entry'], target)
        self.assertAlmostEqual(received['until'], job.ack.target_committed_at+.3)
        self.assertEqual(walk(x.b), 25)


class HuifengSharedTests(unittest.TestCase):
    def test_paid_open_then_shared_hit_uses_receiver_clock_even_at_hp_floor(self):
        game = shared.SharedTaibaiContactTests()
        self.addCleanup(game.doCleanups)
        game.setUp()
        boss = game.ready_floor()
        game.b.call(lambda: game.b.c.dungeon.cooldowns.pop(HUIFENG))
        actor = game.b.e.actor
        hp = game.a.dungeon_state()['boss']['hp']
        raw = game.prepare_skill_hit(HUIFENG, 8606)
        job = game.a.call(lambda: game.a.c.shared_npc.encounter.combat_active)
        paid = binding(game.b.dungeon_state()['entry'], actor)
        self.assertEqual(paid['original_lifetime_literal'], 1000)
        self.assertIsNone(marker(game.b.dungeon_state()['entry'], boss))
        save = game.a.store._commit

        def commit(draft):
            save(draft)
            if job['status'] == 'target_committing':
                game.now += .45

        with patch.object(game.a.store, '_commit', side_effect=commit):
            game.record(game.a, game.a.pump())
        self.assertEqual(job['status'], 'committed')
        at = job['target_committed_at']
        game.now += .1
        game.flush(4)
        self.assertEqual(job['status'], 'settled')
        node = game.a.dungeon_state()['boss']
        state = game.b.dungeon_state()['entry']
        self.assertEqual(node['hp'], hp)
        self.assertLessEqual(npc_shangshan_move_until(node), at)
        self.assertAlmostEqual(marker(state, boss)['until'], at+.3)
        self.assertNotIn('literal_native_statuses', marker(state, boss))
        actual = binding(state, actor)
        self.assertGreater(actual['serial'], paid['serial'])
        self.assertAlmostEqual(actual['until'], game.now+1)
        game.record(game.b, game.b.dispatch(raw))
        game.flush(3)
        self.assertEqual(binding(game.b.dungeon_state()['entry'], actor), actual)


if __name__ == '__main__':
    unittest.main()
