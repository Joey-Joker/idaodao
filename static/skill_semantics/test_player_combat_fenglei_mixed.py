import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FENGLEI
from static.skill_semantics.test_player_combat_taibai_fenglei import FengleiPojunPlayerTests
from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
from static.world_mobs.test_world_mob_runtime import request


class FengleiMixedTests(unittest.TestCase):
    ready = FengleiPojunPlayerTests.ready
    dispatch = FengleiPojunPlayerTests.dispatch
    jobs = FengleiPojunPlayerTests.jobs
    rewards = FengleiPojunPlayerTests.rewards
    assert_area_passive = FengleiPojunPlayerTests.assert_area_passive
    public = FengleiPojunPlayerTests.public
    spawn = WujiAreaTests.spawn

    def npc_hits(self, actor):
        return [data for name, data in self.x.a.events
                if name == 'world_mob_hit' and data['spell'] == FENGLEI and data['actor'] == actor]

    def lower_npc(self, actor, hp):
        def lower():
            world = self.x.a.c.world_mobs
            mob = world.state['mobs'][actor]
            mob['hp'] = (hp, mob['hp'][1])
            world.entries[mob['point_id']]['hp'] = mob['hp']
        self.x.a.call(lower)

    def test_player_primary_drinking_damages_nearby_npc_once(self):
        from native_career_action_owner import quote_player

        x = self.ready()
        npc = self.spawn(((x.a.x + 1000, 3000),), hp=1000000)['1']
        before = x.a.state()['mobs']['mobs'][npc]['hp'][0]
        with patch('native_career_action_owner.quote_player', wraps=quote_player) as quote:
            raw = self.dispatch(x, 4310)
            x.advance(.9)
            x.flush(10)
        main, = self.jobs()
        self.assertTrue(main.target_committed and main.ack.value['hit'])
        self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0], before)
        self.assertEqual(len(self.npc_hits(npc)), 1)
        modifiers, = [call.kwargs['career_modifiers'] for call in quote.call_args_list
                      if call.args[3].actor_id == npc and call.kwargs['context']['derived_event']]
        self.assertEqual((modifiers.external_attack_factor, modifiers.internal_attack_factor,
                          modifiers.crit_rate_add, modifiers.damage_factor, modifiers.force_crit),
                         (1.1, 1., .05, 1., False))
        self.rewards()
        after = x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']
        x.a.dispatch(raw)
        x.advance(.3)
        x.flush(4)
        self.assertEqual((x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']), after)

    def test_npc_primary_drinking_damages_nearby_player_once(self):
        x = self.ready()
        npc = self.spawn(((x.a.x + 500, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 200000)
        before = x.b.state()['hp'][0]
        raw = request(FENGLEI, 4311, npc, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.advance(.9)
        x.flush(10)
        self.assertTrue(self.npc_hits(npc), x.a.events[-12:])
        area, = self.jobs(area=True)
        self.assertEqual(area.status, 'settled')
        self.assertTrue(area.target_committed and area.ack.value['hit'])
        self.assertEqual(x.b.state()['hp'][0], before-area.ack.value['plan']['damage'])
        self.assert_area_passive(area)
        self.rewards()
        after = x.b.state()['hp'], x.a.state()['mobs']['mobs'][npc]['hp']
        x.a.dispatch(raw)
        x.advance(.3)
        x.flush(4)
        self.assertEqual((x.b.state()['hp'], x.a.state()['mobs']['mobs'][npc]['hp']), after)

    def test_player_primary_excludes_outside_height_service_friendly_and_new_generation_npcs(self):
        x = self.ready()
        positions = ((x.a.x+1000, 3000), (x.a.x+1001, 3000), (x.a.x+500, 3501),
                     (x.a.x+600, 3000), (x.a.x+650, 3000), (x.a.x+700, 3000))
        targets = self.spawn(positions, hp=1000000)

        def exclude():
            mobs = x.a.c.world_mobs.state['mobs']
            mobs[targets['4']]['enemy'] = False
            mobs[targets['5']]['service'] = True
        x.a.call(exclude)
        self.dispatch(x, 4312)

        def respawn():
            world = x.a.c.world_mobs
            mob = world.state['mobs'][targets['6']]
            mob['generation'] += 1
            world.entries[mob['point_id']]['generation'] = mob['generation']
        x.a.call(respawn)
        x.advance(.9)
        x.flush(10)
        self.assertEqual(len(self.npc_hits(targets['1'])), 1)
        for key in ('2', '3', '4', '5', '6'):
            self.assertFalse(self.npc_hits(targets[key]), key)
            self.assertEqual(x.a.state()['mobs']['mobs'][targets[key]]['hp'][0], 1000000)
        self.rewards()

    def test_npc_primary_death_still_hits_public_enemies_and_excludes_ally_outside(self):
        x, extra = self.public(exclusions=True)
        rival, outside, ally = extra
        npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 1)
        for owner in (x.a, x.b, *extra):
            owner.call(lambda: setattr(owner.c.calendar.weekly, 'clock', lambda: self.wall[0]))
        before = {owner.e.actor: owner.state()['hp'][0] for owner in (x.b, *extra)}
        x.a.dispatch(request(FENGLEI, 4313, npc, actor=x.a.e.actor, direction=0.))
        x.advance(.9, extra=extra)
        x.flush(12, extra=extra)
        self.assertFalse(x.a.state()['mobs']['mobs'][npc]['alive'])
        self.assertEqual(len(self.npc_hits(npc)), 1)
        jobs = self.jobs(area=True)
        self.assertEqual({job.request.target.actor for job in jobs}, {x.b.e.actor, rival.e.actor})
        for job in jobs:
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        for owner in (outside, ally):
            self.assertEqual(owner.state()['hp'][0], before[owner.e.actor])
        self.rewards()

    def test_npc_primary_store_failure_does_not_publish_player_damage_before_retry(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 200000)
        raw = request(FENGLEI, 4314, npc, actor=x.a.e.actor, direction=0.)
        before = x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']
        commit = x.a.store._commit

        def fail_hit(draft):
            # 地形同步返回时，扣费和主击都在这次按键请求内保存。
            if save.call_count == 1:
                return commit(draft)
            raise OSError('NPC饮血主击暂缓')

        with patch.object(x.a.store, '_commit', side_effect=fail_hit) as save:
            x.a.dispatch(raw)
            self.assertEqual(save.call_count, 2)
            x.advance(.1)
            x.flush(3)
            self.assertFalse(self.npc_hits(npc))
            self.assertEqual((x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']), before)
            self.assertFalse(self.jobs(area=True))
            self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
            self.assertEqual(x.a.state()['powers'][9], (1, 5))
        x.advance(.3)
        x.flush(10)
        self.assertEqual(len(self.npc_hits(npc)), 2)
        self.assertEqual(len(self.jobs(area=True)), 1, x.a.events[-20:])
        area, = self.jobs(area=True)
        self.assertTrue(area.target_committed and area.ack.accepted and area.ack.value['hit'])
        self.assertEqual(x.b.state()['hp'][0], before[1][0] - area.ack.value['plan']['damage'])
        self.rewards()
        after = x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual((x.a.state()['mobs']['mobs'][npc]['hp'], x.b.state()['hp']), after)

    def test_player_primary_npc_store_retry_preserves_rewards_rng_and_single_npc_death(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+1000, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 1)
        with patch('native_taibai_fenglei_mixed.prepare_tick', side_effect=lambda e, s, f, r: (s, [])):
            self.dispatch(x, 4315)
            x.advance(.9)
            x.flush(10)
            self.rewards()
            self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
        primary_hp = x.b.state()['hp']
        rng = x.a.call(x.a.c.world_mobs.rng.getstate)
        with patch.object(x.a.store, '_commit', side_effect=OSError('混合范围NPC写盘暂缓')):
            x.flush(3)
            self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'][0], 1)
            self.assertEqual(x.a.call(x.a.c.world_mobs.rng.getstate), rng)
            self.assertEqual(x.b.state()['hp'], primary_hp)
            self.rewards()
        x.advance(.3)
        x.flush(6)
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'][0], 0)
        self.assertEqual(len(self.npc_hits(npc)), 1)
        self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
        self.assertEqual(x.b.state()['hp'], primary_hp)
        self.rewards()

    def test_npc_primary_player_store_retry_keeps_committed_npc_and_rewards(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 200000)
        before = x.b.state()['hp']
        with patch.object(x.b.store, '_commit', side_effect=OSError('NPC饮血后的真人受方暂缓')):
            x.a.dispatch(request(FENGLEI, 4316, npc, actor=x.a.e.actor, direction=0.))
            x.advance(.9)
            x.flush(6)
            self.assertTrue(self.npc_hits(npc))
            self.assertEqual(x.b.state()['hp'], before)
            self.rewards()
            area, = self.jobs(area=True)
            self.assertFalse(area.target_committed)
        npc_hp = x.a.state()['mobs']['mobs'][npc]['hp']
        x.advance(.3)
        x.flush(6)
        self.assertEqual(area.status, 'settled')
        self.assertEqual(x.b.state()['hp'][0], before[0]-area.ack.value['plan']['damage'])
        self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'], npc_hp)
        self.rewards()

    def test_pending_npc_requires_original_radius_generation_and_phase_lifetime(self):
        for change in ('move', 'respawn', 'expiry'):
            with self.subTest(change=change):
                x = self.ready()
                npc = self.spawn(((x.a.x+1000, 3000),), hp=1000000)['1']
                with patch('native_taibai_fenglei_mixed.prepare_tick', side_effect=lambda e, s, f, r: (s, [])):
                    self.dispatch(x, 4317)
                    x.advance(.9)
                    x.flush(8)
                    self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
                    if change == 'expiry':
                        until = x.a.call(lambda: next(iter(x.a.c.player_combat.fenglei_npcs.values())).body.phase['expires'])
                        x.advance(until-x.now+.01)
                    else:
                        def invalidate():
                            world = x.a.c.world_mobs
                            mob = world.state['mobs'][npc]
                            if change == 'move':
                                mob['physical_position'] = (x.a.x+1001, x.a.y, 3000, 0)
                                mob['wire_position'] = (x.a.x+1001, x.a.y, 1500, 0)
                                world.points[mob['point_id']]['x'] = x.a.x+1001
                            else:
                                mob['generation'] += 1
                                world.entries[mob['point_id']]['generation'] = mob['generation']
                        x.a.call(invalidate)
                x.flush(6)
                self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'][0], 1000000)
                self.assertFalse(self.npc_hits(npc))
                self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
                self.rewards()
                self.doCleanups()

    def test_npc_primary_above_drinking_threshold_has_no_player_area(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
        self.lower_npc(npc, 200001)
        before = x.b.state()['hp']
        x.a.dispatch(request(FENGLEI, 4318, npc, actor=x.a.e.actor, direction=0.))
        x.advance(.9)
        x.flush(6)
        self.assertTrue(self.npc_hits(npc))
        self.assertFalse(self.jobs(area=True))
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_player_neighbor_store_failure_does_not_hold_ready_npc_damage(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+1000, 3000),), hp=1000000)['1']
        original = x.b.store._commit

        def commit(draft):
            if any(job.status == 'target_committing' and job.request.key.startswith('fenglei-area:')
                   for job in x.service.transfers.jobs.values()):
                raise OSError('玩家邻敌追加暂缓')
            return original(draft)

        with patch.object(x.b.store, '_commit', side_effect=commit):
            self.dispatch(x, 4319)
            x.advance(.9)
            x.flush(10)
            self.assertEqual(self.jobs()[0].status, 'settled')
            self.assertFalse(self.jobs(area=True)[0].target_committed)
            self.assertLess(x.a.state()['mobs']['mobs'][npc]['hp'][0], 1000000)
            self.rewards()


    def test_npc_store_failure_does_not_hold_player_area_and_retry_is_once(self):
        x = self.ready()
        npc = self.spawn(((x.a.x+1000, 3000),), hp=1000000)['1']
        with patch('native_taibai_fenglei_mixed.prepare_tick', side_effect=lambda e, s, f, r: (s, [])), \
                patch('native_player_combat_fenglei_area.poll'):
            self.dispatch(x, 4320)
            x.advance(.9)
            x.flush(8)
            self.assertEqual(self.jobs()[0].status, 'settled')
            self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
            self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
        before = x.b.state()['hp'][0]
        with patch.object(x.a.store, '_commit', side_effect=OSError('NPC追加写盘暂缓')):
            x.flush(8)
            area, = self.jobs(area=True)
            self.assertEqual(area.status, 'settled')
            self.assertTrue(area.target_committed and area.ack.value['hit'])
            self.assertEqual(x.b.state()['hp'][0], before-area.ack.value['plan']['damage'])
            self.assertEqual(x.a.state()['mobs']['mobs'][npc]['hp'][0], 1000000)
            self.rewards()
        player_hp = x.b.state()['hp']
        x.advance(.3)
        x.flush(5)
        self.assertEqual(len(self.npc_hits(npc)), 1)
        self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_npcs))
        self.assertEqual(x.b.state()['hp'], player_hp)
        self.rewards()

    def test_npc_primary_pending_player_requires_radius_relation_and_phase(self):
        for cancel in ('move', 'duel', 'expiry'):
            with self.subTest(cancel=cancel):
                x = self.ready()
                npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
                self.lower_npc(npc, 200000)
                before = x.b.state()['hp']
                with patch('native_player_combat_fenglei_area.poll'):
                    x.a.dispatch(request(FENGLEI, 4321, npc, actor=x.a.e.actor, direction=0.))
                    x.advance(.9)
                    x.flush(6)
                    self.assertTrue(self.npc_hits(npc))
                    self.assertTrue(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
                    self.rewards()
                    if cancel == 'move':
                        x.b.x = x.a.x+1001
                        x.b.call(x.b.sample)
                        x.flush(3)
                    elif cancel == 'duel':
                        x.a.call(lambda: x.service.relations.finish(x.a.c.player_combat.lease, 'fixture_end'))
                    else:
                        until = x.a.call(lambda: next(iter(x.a.c.player_combat.fenglei_areas.values())).body.phase['expires'])
                        x.advance(until-x.now+.01)
                x.flush(5)
                self.assertFalse(self.jobs(area=True))
                self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
                self.assertEqual(x.b.state()['hp'], before)
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
