"""飞燕受击状态随实际 DEFAULT 命中和受方提交安装。"""
import struct
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add, build_buff_remove
from native_taibai_current_source import feiyan_defender_statuses
from native_taibai_mechanics import FEIYAN
from native_zhenwu_visual_resources import npc_shangshan_move_until, npc_shangshan_skill_out
from static.skill_semantics import test_player_combat_taibai_feiyan as player
from static.skill_semantics import test_taibai_contact_shared as shared
from static.skill_semantics import test_taibai_feiyan_timing as npc


class FeiyanDefenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        npc.FeiyanTimingTests.setUpClass()

    def assert_buffs(self, rows, source, deadline):
        for buff in ('1005', '1050'):
            self.assertTrue(rows[buff]['native'])
            self.assertEqual(rows[buff]['source'], source)
            self.assertEqual(rows[buff]['career_effect_source'], FEIYAN)
            self.assertAlmostEqual(rows[buff]['until'], deadline)
        self.assertEqual(rows['1050']['effective_categories'], [0, 4, 13, 35])
        self.assertNotIn('161061', rows)

    def assert_adds(self, packets, actor, source, serials):
        for buff, statuses in ((1005, ((12, 1),)), (1050, ())):
            self.assertEqual(packets.count(build_buff_add(actor, buff, source, serials[buff], 500,
                                                          statuses=statuses)), 1)

    def test_original_default_and_type_one_defender_literals(self):
        self.assertEqual(feiyan_defender_statuses(161060, 0), ((1005, 500), (1050, 500)))
        self.assertEqual(feiyan_defender_statuses(161060, 1), ((1005, 1200), (1050, 1200)))
        self.assertEqual(feiyan_defender_statuses(161151, 0), ())

    def test_private_real_default_refreshes_stick_marker_and_pressure(self):
        timing = npc.FeiyanTimingTests()
        self.addCleanup(timing.doCleanups)
        trial, game, entry = timing.ready(1, group=False, empowered=False)
        boss = game.r.boss
        target = boss['actor']
        hp = boss['hp'][0]
        packets = trial.cast(game, entry, FEIYAN)
        rows = entry.state['buffs'][str(target)]
        first = {buff: rows[str(buff)]['serial'] for buff in (1005, 1050)}
        self.assertLess(boss['hp'][0], hp)
        self.assert_buffs(rows, entry.actor, game.clock() + .5)
        self.assert_adds(packets, target, entry.actor, first)
        self.assertFalse(entry.controlled(target, include_npc_suppression=False))
        self.assertAlmostEqual(npc_shangshan_move_until(boss), game.clock() + .5)
        ordinary = dict(id=78959, fixed_categories=(0, 0, 0, 0))
        self.assertEqual(npc_shangshan_skill_out(boss, ordinary, game.clock())[0], 'All')
        for categories, expected in (((9, 0, 0, 0), None), ((0, 0, 10, 0), None),
                                     ((0, 15, 0, 0), 'OnlyEffect')):
            self.assertEqual(npc_shangshan_skill_out(boss, dict(ordinary, fixed_categories=categories),
                                                      game.clock())[0], expected)

        packets = game.r.accepted(timing.next(game, entry, accept=False))
        rows = entry.state['buffs'][str(target)]
        last = {buff: rows[str(buff)]['serial'] for buff in (1005, 1050)}
        self.assert_buffs(rows, entry.actor, game.clock() + .5)
        self.assert_adds(packets, target, entry.actor, last)
        for buff, serial in first.items():
            self.assertNotEqual(serial, last[buff])
            self.assertEqual(packets.count(build_buff_remove(target, buff, serial)), 1)
        game.clock.now = rows['1005']['until']
        self.assertEqual(npc_shangshan_skill_out(boss, ordinary, game.clock())[0], None)
        expired = game.skills.poll_replies()
        for buff, serial in last.items():
            self.assertIn(build_buff_remove(target, buff, serial), expired)

    def ready_shared(self, flow):
        pair = shared.SharedTaibaiContactTests()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        target = pair.ready_floor()
        pair.b.call(lambda: pair.b.effect.powers.update({9: (1, 5)}))
        raw = pair.prepare_skill_hit(FEIYAN, flow)
        job = pair.a.call(lambda: pair.a.c.shared_npc.encounter.combat_active)
        quote, = job['payload']['quotes']
        self.assertEqual(quote['damage_plan']['damage'], 0)
        self.assertTrue(any(h['hit'] for h in quote['damage_plan']['hits']))
        return pair, job, raw, target

    def test_shared_floor_receiver_failed_then_slow_commit_publishes_both_once(self):
        pair, job, raw, target = self.ready_shared(6900)
        owner, source = pair.a, pair.b
        before = owner.dungeon_state()
        with patch.object(owner.store, '_commit', side_effect=OSError('飞燕受方保存暂缓')) as write:
            rejected = pair.record(owner, owner.pump())
            write.assert_called_once()
        self.assertEqual(job['status'], 'prepared')
        self.assertEqual(owner.dungeon_state()['file'], before['file'])
        self.assertNotIn('feiyan_received_statuses', owner.dungeon_state()['boss'])
        self.assertFalse({'1005', '1050'} & source.state()['entry']['buffs'].get(str(target), {}).keys())
        self.assertFalse(any(p[4:8] == b'\0\0\x01\x61' and int.from_bytes(p[12:20], 'big') == target
                             for p in rejected))
        commit = owner.store._commit

        def slow(draft):
            commit(draft)
            pair.now += .7

        with patch.object(owner.store, '_commit', side_effect=slow):
            delivered = pair.record(owner, owner.pump())
        node = owner.dungeon_state()['boss']
        self.assertEqual(node['hp'], before['boss']['hp'])
        deadline = pair.now + .5
        self.assertAlmostEqual(node['shangshan_suppression'][str(source.e.actor)], deadline)
        self.assertEqual(node.get('career_control_until', 0), before['boss'].get('career_control_until', 0))
        receipts = node['feiyan_received_statuses']
        self.assertEqual(set(receipts), {1005, 1050})
        for source_actor, _, until in receipts.values():
            self.assertEqual(source_actor, source.e.actor)
            self.assertAlmostEqual(until, deadline)
        serials = {buff: receipt[1] for buff, receipt in receipts.items()}
        self.assert_adds(delivered, target, source.e.actor, serials)
        pair.record(source, source.pump())
        self.assert_buffs(source.state()['entry']['buffs'][str(target)], source.e.actor, deadline)
        replay = pair.record(source, source.dispatch(raw))
        self.assertFalse(any(p in replay for p in delivered if p[4:8] == b'\0\0\x01\x61'))

    def test_shared_armor_at_receiver_commit_discards_both_proposed_buffs(self):
        pair, job, _, target = self.ready_shared(6901)
        owner, source = pair.a, pair.b
        commit = owner.store._commit

        def armor(draft):
            commit(draft)
            self.assertEqual(job['status'], 'target_committing')
            owner.c.dungeon.boss['superarmor'] = True

        with patch.object(owner.store, '_commit', side_effect=armor):
            delivered = pair.record(owner, owner.pump())
        pair.record(source, source.pump())
        self.assertNotIn('feiyan_received_statuses', owner.dungeon_state()['boss'])
        self.assertFalse({'1005', '1050'} & source.state()['entry']['buffs'].get(str(target), {}).keys())
        self.assertFalse(any(p[4:8] == b'\0\0\x01\x61' and int.from_bytes(p[12:20], 'big') == target
                             for p in delivered))

    def test_player_receiver_failed_then_slow_commit_controls_and_expires(self):
        pair = player.FeiyanPlayerTests()
        self.addCleanup(pair.doCleanups)
        duel = pair.prepare()
        target, source = duel.b, duel.a
        before = target.state()
        with patch.object(target.store, '_commit', side_effect=OSError('切磋受方保存暂缓')) as write:
            raw = pair.input()
            duel.flush(2)
            self.assertTrue(write.called)
            self.assertFalse(pair.jobs()[0].target_committed)
        self.assertEqual(target.state()['file'], before['file'])
        self.assertFalse({'1005', '1050'} & target.state()['entry']['buffs'].get(str(target.e.actor), {}).keys())
        commit = target.store._commit
        offset = len(duel.sent[target.e.actor])
        first = pair.jobs()[0]

        def slow(draft):
            commit(draft)
            if first.status == 'target_committing':
                duel.now += .6

        with patch.object(target.store, '_commit', side_effect=slow):
            duel.advance(.26)
        packets = duel.sent[target.e.actor][offset:]
        self.assertTrue(first.target_committed and first.ack.value['hit'])
        facts = first.request.payload['source']['facts']
        self.assertEqual((facts['phase_behavior'], facts['phase_strike_type']), (161060, 0))
        rows = target.state()['entry']['buffs'][str(target.e.actor)]
        self.assert_buffs(rows, source.e.actor, duel.now + .5)
        self.assert_adds(packets, target.e.actor, source.e.actor,
                         {buff: rows[str(buff)]['serial'] for buff in (1005, 1050)})
        standing = target.call(lambda: tuple(target.c.movement.position))
        movement = (standing[0] + 25, *standing[1:])
        target.request(0xc, struct.pack('>iiiB', *movement))
        self.assertEqual(target.call(lambda: tuple(target.c.movement.position)), standing)
        for owner in (source, target):
            owner.call(owner.sample)
        duel.flush(6)
        self.assertEqual(len(pair.jobs()), 2)
        last = pair.jobs()[-1]
        self.assertTrue(last.target_committed and last.ack.value['hit'])
        rows = target.state()['entry']['buffs'][str(target.e.actor)]
        self.assert_buffs(rows, source.e.actor, duel.now + .5)
        source.dispatch(raw)
        duel.advance(.5)
        duel.flush(2)
        self.assertFalse({'1005', '1050'} & target.state()['entry']['buffs'].get(str(target.e.actor), {}).keys())
        target.request(0xc, struct.pack('>iiiB', *movement))
        self.assertEqual(target.call(lambda: tuple(target.c.movement.position)), movement)
        self.assertEqual(len(pair.jobs()), 2)
