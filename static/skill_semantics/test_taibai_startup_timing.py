"""太白首段从真实0x172付款入口交给原阶段事务。"""
import struct
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from skill_cast_routines import CHANT_ALTERNATE, DEFAULT, START
from static.skill_semantics import test_player_combat_taibai_ordinary_area as players
from static.skill_semantics import test_taibai_contact_shared as shared
from static.skill_semantics import test_taibai_current_description as private
from static.world_mobs.test_world_mob_runtime import request
from static.world_mobs.world_mob_packets import accepted_identity


class TaibaiPaidStartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()

    def ready(self, sword=0, *, groups=()):
        route = private.CurrentDescriptionTests()
        self.addCleanup(route.doCleanups)
        return route, *route.ready(groups, sword=sword)

    def feedback(self, packets, actor, flow):
        result = []
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') != 0x15f:
                continue
            event = accepted_identity(packet)
            if (event['caster'], event['request_flow']) == (actor, flow):
                result.append((event['skill_id'], event['routine']))
        return result

    def phases(self, entry, flow):
        return [phase['skill'] for phase in entry.issued.values()
                if phase['flow'] == flow and phase['kind'] == 'default' and phase.get('done')]

    def test_zero_reading_first_default_is_committed_in_payment_reply(self):
        cases = ((tb.WUHEN, tb.WUHEN), (tb.YUNTAI, 16105101), (tb.POXUE, tb.POXUE),
                 (tb.YANXIA, tb.YANXIA), (tb.YULUO, 16113101))
        for index, (root, leaf) in enumerate(cases):
            with self.subTest(root=root):
                route, game, entry = self.ready()
                flow = 7110 + index
                reply = route.cast(game, entry, root, flow)
                self.assertEqual(self.feedback(reply, entry.actor, flow),
                                 [(root, START), (leaf, START | DEFAULT)])
                self.assertEqual(self.phases(entry, flow), [leaf])
                before = tuple(game.r.context['casts'])
                self.assertEqual(len(before), 2)
                self.assertTrue(before[0].endswith(':cost'))
                self.assertTrue(before[1].endswith(':'+str(leaf)))
                self.assertFalse(self.feedback(game.r.accepted(game.skills.poll_replies()), entry.actor, flow))
                self.assertEqual(tuple(game.r.context['casts']), before)
                route.doCleanups()

    def test_motion_skills_send_ground_query_in_payment_reply_and_wait_for_proof(self):
        for index, root in enumerate((tb.CANGLONG, tb.FENGLEI, tb.YANHUI)):
            with self.subTest(root=root):
                route, game, entry = self.ready()
                flow = 7120 + index
                before = game.r.boss['hp']
                reply = route.cast(game, entry, root, flow)
                self.assertEqual(self.feedback(reply, entry.actor, flow), [(root, START)])
                self.assertEqual(self.phases(entry, flow), [])
                self.assertEqual(game.r.boss['hp'], before)
                query, = game.f.terrain.calls
                self.assertTrue(query['points'])
                game.r.accepted(game.skills.poll_replies())
                self.assertEqual(game.f.terrain.calls, [query])
                self.assertEqual(self.phases(entry, flow), [])
                route.pump(game, .1)
                self.assertEqual(self.phases(entry, flow), [root])
                prefix = game.r.casts[root, flow]['entry_prefix']
                self.assertEqual(game.r.context['casts'].count(f'entry:{prefix}:1:{root}'), 1)
                route.doCleanups()

    def test_huifeng_starts_reading_with_payment_and_hits_at_original_20ms(self):
        from native_skill_cooldowns import binding
        for groups, seconds in (((), 6), ((16108100,), 5), ((16108200,), 6), ((16108300,), 6)):
            with self.subTest(groups=groups):
                route, game, entry = self.ready(groups=groups)
                cast_at = game.clock()
                flow = 7130
                reply = route.cast(game, entry, tb.HUIFENG, flow)
                self.assertEqual(self.feedback(reply, entry.actor, flow),
                                 [(tb.HUIFENG, START), (tb.HUIFENG, START | CHANT_ALTERNATE)])
                row = entry.row(tb.HUIFENG)
                self.assertEqual(row['words'][21], 2)
                self.assertEqual(struct.unpack('<f', struct.pack('<I', row['words'][23]))[0], 20.)
                self.assertAlmostEqual(entry.pending['next_at'] - cast_at, .02)
                self.assertAlmostEqual(game.r.cooldowns[binding(tb.HUIFENG)['cd_id']], cast_at + seconds)
                before = game.r.boss['hp']
                game.clock.now = cast_at + .019
                self.assertFalse(self.feedback(game.r.accepted(game.skills.poll_replies()), entry.actor, flow))
                self.assertEqual(game.r.boss['hp'], before)
                game.clock.now = cast_at + .02
                reply = game.r.accepted(game.skills.poll_replies())
                self.assertEqual(self.feedback(reply, entry.actor, flow), [(tb.HUIFENG, DEFAULT)])
                self.assertLess(game.r.boss['hp'][0], before[0])
                self.assertEqual(self.phases(entry, flow), [tb.HUIFENG])
                self.doCleanups()

    def test_failed_inline_poxue_hit_retries_the_paid_phase_once(self):
        route, game, entry = self.ready()
        original = game.store._commit
        before = game.r.boss['hp']
        flow = 7131

        def fail_hit(draft):
            if save.call_count == 2:
                raise OSError('破穴首击暂缓保存')
            return original(draft)

        with patch.object(game.store, '_commit', side_effect=fail_hit) as save:
            reply = route.cast(game, entry, tb.POXUE, flow)
        self.assertEqual(save.call_count, 2)
        self.assertEqual(self.feedback(reply, entry.actor, flow), [(tb.POXUE, START)])
        cost, = game.r.context['casts']
        self.assertTrue(cost.endswith(':cost'))
        self.assertEqual(game.r.boss['hp'], before)
        self.assertEqual(self.phases(entry, flow), [])
        start = game.clock()
        game.clock.now = start + .249
        game.r.accepted(game.skills.poll_replies())
        self.assertEqual(game.r.boss['hp'], before)
        game.clock.now = start + .251
        reply = game.r.accepted(game.skills.poll_replies())
        self.assertEqual(self.feedback(reply, entry.actor, flow), [(tb.POXUE, START | DEFAULT)])
        self.assertEqual(self.phases(entry, flow), [tb.POXUE])
        after = tuple(game.r.context['casts'])
        self.assertEqual(len(after), 2)
        self.assertEqual(after[0], cost)
        self.assertLess(game.r.boss['hp'][0], before[0])
        fixture_hp = game.r.boss['hp']
        game.route(tb.POXUE, flow)
        route.pump(game, .1)
        self.assertEqual(tuple(game.r.context['casts']), after)
        self.assertEqual(game.r.boss['hp'], fixture_hp)

    def test_shared_yuntai_submits_first_phase_during_caster_input(self):
        pair = shared.SharedTaibaiContactTests()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        target = pair.ready_floor()
        source = pair.b
        flow = 7132
        raw = request(tb.YUNTAI, flow, target, actor=source.e.actor, direction=3.141592653589793)
        before = pair.a.dungeon_state()
        pair.record(source, source.dispatch(raw))
        pending = source.call(lambda: source.c.shared_npc.combat.pending)
        self.assertEqual((pending['phase']['root'], pending['phase']['flow'], pending['phase']['skill']),
                         (tb.YUNTAI, flow, 16105101))
        self.assertEqual(pair.a.dungeon_state()['file'], before['file'])
        pair.flush(5)
        receipts = pair.a.dungeon_state()['context']['casts']
        applied = [r for r in receipts if r.startswith(f'shared:phase:{tb.YUNTAI}:{flow}:')]
        self.assertEqual(len(applied), 1)
        self.assertIsNone(source.call(lambda: source.c.shared_npc.combat.pending))

    def test_duel_yuluo_enters_first_player_wave_during_caster_input(self):
        pair = players.TaibaiOrdinaryAreaTests()
        self.addCleanup(pair.doCleanups)
        duel = pair.prepare()
        source, target = duel.a, duel.b
        flow = 7133
        raw = request(tb.YULUO, flow, target.e.actor, actor=source.e.actor, direction=0.)
        before = target.state()
        source.dispatch(raw)
        phase = source.call(lambda: source.c.player_combat.zhenwu_area.batch.selection.phase)
        self.assertEqual((phase['root'], phase['flow'], phase['skill']), (tb.YULUO, flow, 16113101))
        self.assertEqual(target.state()['file'], before['file'])
        duel.flush(6)
        job, = pair.jobs(tb.YULUO, flow)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertLess(target.state()['hp'][0], before['hp'][0])
