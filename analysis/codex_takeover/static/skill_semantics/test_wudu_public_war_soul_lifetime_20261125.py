"""三真实连接的公共帮战噬魂归属；仅由主线程串行运行。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request
from native_dungeon_damage import player_from_profile
from native_player_combat_relation import battlefield_side_facts
from native_player_combat_skills import HEGUANG, WUDU_KUANGFENG
from native_player_combat_wudu import MARKS, KEY as VULNERABILITY
from native_purchase_store import PurchaseStore
from native_social import free_war_combat_sides
import family_free_war as war
import native_player_combat_damage as damage


class WuduPublicWarSoulLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.x = x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, target_role_level=200, careers=(0, 0))
        # 原双连接是 C/B 两帮帮主，第三条连接 A 是 C 帮的五毒成员。
        self.c, self.b = x.a, x.b
        self.wall, self.guilds = x.declare_public_war()
        role = dict(self.b.role, actor_id=self.b.e.actor + 1, career=5, name='噬魂来源A')
        fixture.save_roles(x.f.root / 'offline_roles.json', [self.c.role, self.b.role, role])
        with patch('native_mall.PurchaseStore', side_effect=lambda *args, **kw:
                   PurchaseStore(*args, **dict(kw, wall_clock=lambda: self.wall[0]))):
            self.a = fixture.ConnectionOwner(x, role, 10050)
        self.addCleanup(self.a.close)
        self.a.call(lambda: setattr(self.a.store, 'wall_clock', lambda: self.wall[0]))
        self.a.call(lambda: self.a.c.social.join_alliance(self.a.e.actor, 5))
        self.join_source_family('b', 'c')
        select_knack(x, 50803, 19004200, owner=self.a)

        for owner in (self.a, self.c):
            def prepare_source(owner=owner):
                profile = copy.deepcopy(owner.c.profile)
                profile['_description_semantics_enabled'] = True
                profile['fight'][37] = 100000
                packets = owner.c.sync_shenbing_profile(profile)
                owner.c.world_mobs.rng.seed(15)
                return packets
            for packet in owner.call(prepare_source):
                owner.send(packet)

        def prepare_target():
            profile = copy.deepcopy(self.b.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1000000
            packets = self.b.c.sync_shenbing_profile(profile)
            draft = copy.deepcopy(self.b.store.state)
            draft.powers[0] = (800000, 1000000)
            self.b.store._commit(draft)
            self.b.effect.powers[0] = draft.powers[0]
            return packets
        for packet in self.b.call(prepare_target):
            self.b.send(packet)
        for owner in (self.a, self.b, self.c):
            owner.call(owner.sample)
            self.assertTrue(owner.call(owner.c.fashion_youyu.publish_current))
        x.flush(3, extra=(self.a,))
        self.assertEqual(len({owner.thread.ident for owner in (self.a, self.b, self.c)}), 3)
        self.assertFalse(x.service.relations.duels)

        self.a.dispatch(request(WUDU_KUANGFENG, 25301, self.b.e.actor,
                                actor=self.a.e.actor, direction=0.))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']), self.a.events[-12:])
        x.advance(.8, extra=(self.a,))
        x.flush(4, extra=(self.a,))
        planted, = [job for job in x.service.transfers.jobs.values()
                    if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:25301:')]
        self.assertTrue(planted.target_committed and planted.ack.accepted, planted.ack)
        self.assertEqual(planted.status, 'settled')
        self.mark = self.b.call(lambda: copy.deepcopy(
            self.b.e.state['status'][MARKS][str(self.a.e.actor)]))
        self.assertEqual(planted.ack.value['wudu_soul_planted'], self.mark)
        self.assertIsNone(self.mark['duel'])
        vulnerability = self.b.call(lambda: copy.deepcopy(
            self.b.e.state['status'][VULNERABILITY][str(self.a.e.actor)]))
        self.assertEqual(vulnerability['factor'], 1.05)
        self.assertEqual(vulnerability['target_entry_id'], self.mark['target_entry_id'])
        self.source_binding = planted.request.source
        self.target_binding = planted.request.target
        self.original_sides = self.current_source_sides()
        self.assertIsNotNone(self.original_sides)
        self.assertEqual(tuple(battlefield_side_facts(side) for side in self.original_sides),
                         self.mark['battlefield'])
        self.assertAlmostEqual(self.projected_factor(), 1.05)

    def join_source_family(self, invitation_key, answer_key):
        self.c.call(lambda: self.c.c.social.invite_to_family(self.a.e.actor, invitation_key * 64))
        family = self.a.call(lambda: self.a.c.social.answer_family_invitation(
            self.c.e.actor, self.guilds[0], True, answer_key * 64))
        self.assertEqual(family['id'], self.guilds[0])

    def current_source_sides(self):
        return self.b.call(lambda: free_war_combat_sides(
            self.x.f.root, self.a.e.actor, self.b.e.actor,
            self.b.c.player_combat.tx.binding.scope[1], self.b.store.wall_clock))

    def projected_factor(self):
        def read():
            powers = dict(self.b.effect.powers)
            powers.update(self.b.store.state.powers)
            base = player_from_profile(self.b.c.profile, self.b.e.actor, hp=powers[0],
                                       dingli=powers[3], position=(0, 0, 0, 0))
            projected = self.b.e.modify_combatant(base)
            return projected.hp_damage_multiplier / base.hp_damage_multiplier
        return self.b.call(read)

    def assert_original_bindings_live(self):
        def verify():
            with self.x.registry.lock:
                transfers = self.x.service.transfers
                self.assertIs(transfers.bindings[self.source_binding.lease_token], self.source_binding)
                self.assertIs(transfers.bindings[self.target_binding.lease_token], self.target_binding)
                transfers._live(self.source_binding)
                transfers._live(self.target_binding)
                self.assertEqual(id(self.a.c.active[0].entry_skills), self.mark['source_entry_id'])
        self.a.call(verify)
        self.assertLess(self.x.now, self.mark['until'])

    def revoke_source_pose(self):
        def revoke():
            with self.x.registry.lock:
                token = self.a.c.player_combat.lease.token
                self.x.casts.snapshots.pop(token)
                self.x.peers.views.pop(token)
        self.a.call(revoke)
        self.assert_original_bindings_live()

    def assert_source_pose_absent(self):
        with self.x.registry.lock:
            self.assertNotIn(self.source_binding.lease_token, self.x.peers.views)
            self.assertNotIn(self.source_binding.lease_token, self.x.casts.snapshots)

    def assert_third_player_hit_factor(self, expected_factor, *, flow, policy='family free war'):
        b, c, x = self.b, self.c, self.x
        before_hp = b.call(lambda: tuple(b.store.state.powers[0]))
        base_factor = b.call(lambda: player_from_profile(
            b.c.profile, b.e.actor, hp=before_hp, position=(0, 0, 0, 0)).hp_damage_multiplier)
        with patch.object(damage, 'quote', wraps=damage.quote) as quoted:
            c.dispatch(request(HEGUANG, flow, b.e.actor, actor=c.e.actor, direction=0.))
            # A保持空闲，撤下的姿态不由其Coordinator轮询重新发布。
            x.flush(4)
        job, = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{HEGUANG}:{flow}:')]
        self.assertEqual(job.request.source.actor, c.e.actor)
        self.assertEqual(job.request.target.actor, b.e.actor)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.status, 'settled')
        plan = job.ack.value['plan']
        self.assertEqual(plan['receiver_policy'], policy)
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertGreater(plan['damage'], 0)
        self.assertEqual(before_hp[0] - b.call(lambda: b.store.state.powers[0][0]), plan['damage'])
        calls = [call for call in quoted.call_args_list
                 if call.args[0].source.actor == c.e.actor and call.args[0].target.actor == b.e.actor]
        self.assertEqual(len(calls), 1)
        defender = calls[0].args[4]
        self.assertEqual(defender.kind, 'player')
        self.assertAlmostEqual(defender.hp_damage_multiplier / base_factor, expected_factor)
        self.assert_original_bindings_live()
        self.assert_source_pose_absent()

    def test_live_public_war_keeps_five_percent_on_third_player_hit_without_source_pose(self):
        self.revoke_source_pose()
        self.assertEqual(self.current_source_sides(), self.original_sides)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        self.assert_third_player_hit_factor(1.05, flow=25302)
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][MARKS][str(self.a.e.actor)]), self.mark)

    def test_ended_public_war_drops_old_mark_bonus_on_third_player_duel_hit(self):
        self.revoke_source_pose()
        self.wall[0] += war.DURATION
        self.assertIsNone(self.current_source_sides())
        self.assert_original_bindings_live()
        self.assertAlmostEqual(self.projected_factor(), 1.)
        # 宣战结束后，C/B以真实切磋取得新攻击授权，A的旧战场蛊不应随之复活。
        self.x.duel()
        self.assertLess(self.x.now, self.mark['until'])
        self.assertAlmostEqual(self.projected_factor(), 1.)
        from native_player_combat_receiver import POLICY
        self.assert_third_player_hit_factor(1., flow=25303, policy=POLICY)

    def test_source_leave_and_same_second_rejoin_cannot_revive_old_war_mark(self):
        self.revoke_source_pose()
        self.a.call(lambda: self.a.c.social.leave_family(self.a.e.actor, request_key='d' * 64))
        self.assertEqual(self.a.call(lambda: self.a.store.state.social['family_id']), 0)
        self.assertIsNone(self.current_source_sides())
        self.assert_original_bindings_live()
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.join_source_family('e', 'f')
        sides = self.current_source_sides()
        self.assertIsNotNone(sides)
        old, new = self.original_sides[0], sides[0]
        self.assertEqual((new.war, new.guild, new.joined_at), (old.war, old.guild, old.joined_at))
        self.assertEqual(new.exits, old.exits + 1)
        self.assertNotEqual(tuple(battlefield_side_facts(side) for side in sides), self.mark['battlefield'])
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_third_player_hit_factor(1., flow=25304)


if __name__ == '__main__':
    unittest.main()
