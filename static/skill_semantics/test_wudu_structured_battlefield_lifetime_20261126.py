"""结构化战场当前身份及噬魂事务；真实临时Store，由主线程串行运行。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request
from native_dungeon_damage import player_from_profile
from native_player_combat_relation import Rejected, battlefield_side_facts
from native_player_combat_skills import HEGUANG, WUDU_KUANGFENG
from native_player_combat_wudu import MARKS, KEY as VULNERABILITY
from native_player_combat_wudu_soul import BURST, KEY as SOUL_KEY, READY
from native_purchase_store import PurchaseStore
from native_raid_team import TeamRejected
import family_league as league
import native_player_combat_damage as damage


class _SoulFixture:
    def open_connections(self, careers):
        self.x = x = fixture.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        # 排行首次初始化与后续第三连接必须共用活动时钟。
        with self.store_clock():
            x.setUp(role_level=200, target_role_level=200, careers=careers)
        self.extra = ()
        self.c = None

    def store_clock(self):
        return patch('native_mall.PurchaseStore', side_effect=lambda *args, **kw:
                     PurchaseStore(*args, **dict(kw, wall_clock=lambda: self.wall[0])))

    def configure_soul(self, knack=(50803,19004200)):
        select_knack(self.x,*knack,owner=self.a)
        for owner in (self.a,) + ((self.c,) if self.c is not None else ()):
            def prepare_source(owner=owner):
                profile = copy.deepcopy(owner.c.profile)
                profile['_description_semantics_enabled'] = True
                profile['fight'][37] = 100000
                packets = owner.c.sync_shenbing_profile(profile)
                for index in (3, 9):
                    maximum = profile['powers'][index]
                    owner.effect.powers[index] = (min(20, maximum), maximum)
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
        self.at(self.x.now)
        self.x.flush(3, extra=self.extra)

    def at(self, when):
        self.x.now = when
        for owner in (self.x.a, self.x.b, *self.extra):
            owner.call(owner.sample)
            self.assertTrue(owner.call(owner.c.fashion_youyu.publish_current))

    def poll(self, owner):
        for packet in owner.call(lambda: owner.c.player_combat.poll()):
            owner.send(packet)

    def powers(self, owner):
        def read():
            powers = copy.deepcopy(owner.effect.powers)
            powers.update(owner.store.state.powers)
            return powers
        return owner.call(read)

    def plant(self, flow, *, settle=True):
        pending = self.a.call(lambda: None if self.a.e.pending is None else
                              (self.a.e.pending['plan']['spell'], self.a.e.pending['next_at']))
        if pending is not None and pending[0] == WUDU_KUANGFENG:
            self.at(max(self.x.now, pending[1]) + .001)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        self.a.dispatch(request(WUDU_KUANGFENG, flow, self.b.e.actor, actor=self.a.e.actor, direction=0.))
        self.assertTrue(self.a.call(lambda: self.a.e.last_result['accepted']), self.a.events[-12:])
        if settle:
            self.x.advance(.8, extra=self.extra)
            self.x.flush(4, extra=self.extra)
        else:
            for _ in range(2):
                self.at(self.x.now + .4)
                self.a.pump()
            self.poll(self.b)
        job, = [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:{flow}:')]
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.status, 'settled' if settle else 'acknowledged')
        self.mark = self.b.call(lambda: copy.deepcopy(
            self.b.e.state['status'][MARKS][str(self.a.e.actor)]))
        self.assertEqual(job.ack.value['wudu_soul_planted'], self.mark)
        self.assertIsNone(self.mark['duel'])
        self.source_binding, self.target_binding = job.request.source, job.request.target
        self.assertEqual(self.mark['source_scope'], self.a.call(lambda: tuple(self.a.e.scope)))
        self.assertEqual(self.mark['source_binding_scope'], self.source_binding.scope)
        self.assertEqual(self.mark['source_binding_token'], self.source_binding.token)
        self.assertEqual(self.mark['target_binding_token'], self.target_binding.token)
        current = self.current_identity()
        self.assertIsNotNone(current)
        sides, members = current
        self.assertEqual(tuple(battlefield_side_facts(side, member) for side, member in zip(sides, members)),
                         self.mark['battlefield'])
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        return job

    def current_identity(self):
        return self.b.call(lambda: self.x.service.relations.structured_battlefield(
            self.source_binding, self.target_binding, self.b.store.wall_clock()))

    def projected_factor(self):
        def read():
            powers = dict(self.b.effect.powers)
            powers.update(self.b.store.state.powers)
            base = player_from_profile(self.b.c.profile, self.b.e.actor, hp=powers[0],
                                       dingli=powers[3], position=(0, 0, 0, 0))
            return self.b.e.modify_combatant(base).hp_damage_multiplier / base.hp_damage_multiplier
        return self.b.call(read)

    def revoke_source_pose(self):
        def revoke():
            with self.x.registry.lock:
                token = self.source_binding.lease_token
                snapshot = self.x.casts.snapshots.pop(token)
                self.x.peers.views.pop(token)
                self.x.service.transfers._live(self.source_binding)
                self.x.service.transfers._live(self.target_binding)
                return snapshot
        return self.a.call(revoke)

    def assert_live_bindings(self):
        def check():
            with self.x.registry.lock:
                for binding in (self.source_binding, self.target_binding):
                    self.assertIs(self.x.service.transfers.bindings[binding.lease_token], binding)
                    self.x.service.transfers._live(binding)
        self.b.call(check)

    def rebind_player(self, owner):
        def rebind():
            previous = owner.c.player_combat
            old = previous.tx.binding
            previous.close('wudu_binding_lifetime_test')
            current = self.x.service.bind_session(owner.c)
            self.assertIsNotNone(current)
            self.assertIs(current.entry, previous.entry)
            self.assertIs(current.lease, previous.lease)
            self.assertEqual((current.tx.binding.entry_id, current.tx.binding.scope),
                             (old.entry_id, old.scope))
            self.assertNotEqual(current.tx.binding.token, old.token)
            self.assertNotEqual(current.tx.binding, old)
            return current.tx.binding
        return owner.call(rebind)


class _LeagueFixture(_SoulFixture):
    knack=(50803,19004200)
    def setUp(self):
        self.week = league.SEASONS['8'].starts
        self.wall = [self.week - 8 * league.DAY]
        self.open_connections((0, 0))
        x = self.x
        self.c, self.b = x.a, x.b
        role = dict(self.b.role, actor_id=self.b.e.actor + 1, career=5, name='联赛噬魂来源')
        fixture.save_roles(x.f.root / 'offline_roles.json', [self.c.role, self.b.role, role])
        with self.store_clock():
            self.a = fixture.ConnectionOwner(x, role, 10050)
        self.addCleanup(self.a.close)
        self.extra = (self.a,)
        self.guild = self.c.call(lambda: x.create_league_guild(self.c))
        self.enemy_guild = self.b.call(lambda: x.create_league_guild(self.b))
        self.a.call(lambda: self.a.c.social.join_alliance(self.a.e.actor, 5))
        self.join_source('b', 'c')
        self.wall[0] = self.week + league.DAY
        for owner in (self.c, self.b):
            replies = owner.request(league.APPLY_REQ, b'\0')
            self.assertIn(struct.pack('>I', league.APPLY_RSP), [p[4:8] for p in replies if p[12:] == bytes(4)])
        self.wall[0] = self.week + league.NORMAL_ENTRY
        for index, owner in enumerate((self.c, self.b, self.a)):
            packets = owner.request(league.ENTER_REQ, b'\0')
            self.assertIn(struct.pack('>I', 0x3fd), [p[4:8] for p in packets])
            owner.request(0xd47, struct.pack('>III', league.MAP, 0, 0))
            owner.x, owner.y = 100000 + index * 100, 100000
            owner.call(owner.sample)
        x.flush(3, extra=self.extra)
        self.assertEqual(len({owner.call(lambda: owner.c.instance_id)
                              for owner in (self.a, self.b, self.c)}), 1)
        self.assertEqual(len({owner.thread.ident for owner in (self.a, self.b, self.c)}), 3)
        self.wall[0] = self.week + league.FIRST_START
        self.configure_soul(self.knack)
        self.assertFalse(x.service.relations.duels)

    def join_source(self, invite, answer):
        self.c.call(lambda: self.c.c.social.invite_to_family(self.a.e.actor, invite * 64))
        family = self.a.call(lambda: self.a.c.social.answer_family_invitation(
            self.c.e.actor, self.guild, True, answer * 64))
        self.assertEqual(family['id'], self.guild)

    def leave_source(self, key):
        self.a.call(lambda: self.a.c.social.leave_family(self.a.e.actor, request_key=key * 64))
        self.assertEqual(self.a.call(lambda: self.a.store.state.social['family_id']), 0)

class WuduPojunLeagueTests(_LeagueFixture,unittest.TestCase):
    knack=(50604,19003300)

    def test_pojun_drinking_in_league_with_one_enemy_keeps_ally_hp_and_boosts_source(self):
        def lower_hp():
            state=copy.deepcopy(self.b.store.state)
            maximum=state.powers[0][1];state.powers[0]=(maximum//5,maximum)
            self.b.store._commit(state);self.b.effect.powers[0]=state.powers[0]
            return state.powers[0]
        before=self.b.call(lower_hp);ally=self.powers(self.c)[0]
        self.at(self.x.now);self.x.flush(2,extra=self.extra)
        self.a.dispatch(request(WUDU_KUANGFENG,8882,self.b.e.actor,actor=self.a.e.actor,direction=0.))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
        self.x.advance(.8,extra=self.extra);self.x.flush(4,extra=self.extra)
        job,=[j for j in self.x.service.transfers.jobs.values() if j.request.key.startswith('player:17121901:8882:')]
        self.assertTrue(job.status=='settled' and job.target_committed and job.ack.accepted)
        plan=job.ack.value['plan'];self.assertGreater(plan['damage'],0)
        self.assertEqual(before[0]-self.powers(self.b)[0][0],plan['damage'])
        self.assertEqual(self.powers(self.c)[0],ally)
        row,=[v for v in self.a.state()['entry']['status']['career_effect_leases'].values() if v['source']==WUDU_KUANGFENG]
        self.assertEqual(row['modifiers'],dict(external_attack_multiplier=1.1))
        self.assertAlmostEqual(row['until'],plan['quoted_at']+20)

class WuduStructuredBattlefieldLifetimeTests(_LeagueFixture,unittest.TestCase):
    def test_live_league_third_player_hit_keeps_bonus_without_source_pose_but_rejects_new_source_hit(self):
        self.plant(25401)
        # 公共Entry使用0；真人事务Binding保留实际联赛实例号。
        self.assertEqual(self.mark['source_scope'][:3], self.source_binding.scope[:3])
        self.assertEqual(self.mark['source_scope'][3], 0)
        self.assertGreater(self.source_binding.scope[3], 0)
        previous = self.current_identity()
        old_snapshot = self.revoke_source_pose()
        self.assertEqual(self.current_identity(), previous)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        grants = set(self.x.service.relations.grants)
        with self.assertRaises((Rejected, TeamRejected)):
            self.a.call(lambda: self.x.service.relations.authorize(
                self.a.c.player_combat.lease, self.b.e.actor, root=WUDU_KUANGFENG, flow=25402,
                published_source_snapshot=old_snapshot))
        self.assertEqual(set(self.x.service.relations.grants), grants)
        before_hp = self.b.call(lambda: tuple(self.b.store.state.powers[0]))
        base = self.b.call(lambda: player_from_profile(
            self.b.c.profile, self.b.e.actor, hp=before_hp, position=(0, 0, 0, 0)).hp_damage_multiplier)
        with patch.object(damage, 'quote', wraps=damage.quote) as quoted:
            self.c.dispatch(request(HEGUANG, 25403, self.b.e.actor, actor=self.c.e.actor, direction=0.))
            # 只pump C/B，A的临时姿态保持撤下。
            self.x.flush(4)
        job, = [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{HEGUANG}:25403:')]
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.status, 'settled')
        plan = job.ack.value['plan']
        self.assertEqual(plan['receiver_policy'], league.PVP_POLICY)
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertGreater(plan['damage'], 0)
        self.assertEqual(before_hp[0] - self.b.call(lambda: self.b.store.state.powers[0][0]), plan['damage'])
        calls = [call for call in quoted.call_args_list
                 if call.args[0].source.actor == self.c.e.actor and call.args[0].target.actor == self.b.e.actor]
        self.assertEqual(len(calls), 1)
        self.assertAlmostEqual(calls[0].args[4].hp_damage_multiplier / base, 1.05)
        self.assert_live_bindings()
        self.assertNotIn(self.source_binding.lease_token, self.x.peers.views)
        self.assertNotIn(self.source_binding.lease_token, self.x.casts.snapshots)

    def test_league_end_drops_unexpired_mark_without_polling_source_or_writing_world(self):
        self.plant(25404)
        self.revoke_source_pose()
        paths = tuple(owner.store.path for owner in (self.a, self.b, self.c))
        files = tuple(path.read_bytes() for path in paths)
        worlds = tuple(self.x.f.root.glob('offline_league_siege*'))
        self.wall[0] = self.week + league.FIRST_END
        self.assertLess(self.x.now, self.mark['until'])
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_live_bindings()
        self.assertEqual(tuple(path.read_bytes() for path in paths), files)
        self.assertEqual(tuple(self.x.f.root.glob('offline_league_siege*')), worlds)

    def test_retired_source_binding_unpublishes_identity_and_cannot_keep_old_bonus(self):
        self.plant(25413)
        self.assertIn(self.source_binding.lease_token, self.x.service.relations.battlefield_identities)
        self.a.close()
        self.assertNotIn(self.source_binding.lease_token, self.x.service.relations.battlefield_identities)
        self.assertNotIn(self.source_binding.lease_token, self.x.service.transfers.bindings)
        self.assertLess(self.x.now, self.mark['until'])
        self.assertAlmostEqual(self.projected_factor(), 1.)

    def test_source_same_entry_rebind_drops_old_bonus_and_replant_has_no_old_pending(self):
        self.plant(25416)
        old_mark = copy.deepcopy(self.mark)
        old_identity = self.current_identity()
        paths = self.a.store.path, self.b.store.path
        saved = tuple(path.read_bytes() for path in paths)
        self.source_binding = self.rebind_player(self.a)
        self.assertEqual(self.current_identity(), old_identity)
        self.assertLess(self.x.now, old_mark['until'])
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][MARKS][str(self.a.e.actor)]), old_mark)
        self.assert_live_bindings()
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assertEqual(tuple(path.read_bytes() for path in paths), saved)
        self.assertEqual(self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)), {})
        fresh = self.plant(25417)
        self.assertIsNone(fresh.ack.value['wudu_soul_ready'])
        self.assertNotEqual(self.mark['source_binding_token'], old_mark['source_binding_token'])
        self.assertNotIn(old_mark['id'], self.b.call(lambda: dict(self.b.e.state['status'].get(READY, {}))))
        self.assertEqual(self.a.call(lambda: set(self.a.c.player_combat.wudu_souls)), {self.mark['id']})
        self.assertFalse([job for job in self.x.service.transfers.jobs.values()
                          if job.request.key.startswith(SOUL_KEY)])

    def test_target_same_entry_rebind_drops_old_bonus_and_expiry_cannot_cross_binding(self):
        self.plant(25418)
        old_mark = copy.deepcopy(self.mark)
        old_identity = self.current_identity()
        paths = self.a.store.path, self.b.store.path
        saved = tuple(path.read_bytes() for path in paths)
        self.target_binding = self.rebind_player(self.b)
        self.assertEqual(self.current_identity(), old_identity)
        self.assertLess(self.x.now, old_mark['until'])
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][MARKS][str(self.a.e.actor)]), old_mark)
        self.assert_live_bindings()
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assertEqual(tuple(path.read_bytes() for path in paths), saved)
        fresh = self.plant(25419)
        self.assertIsNone(fresh.ack.value['wudu_soul_ready'])
        self.assertNotEqual(self.mark['target_binding_token'], old_mark['target_binding_token'])
        self.assertNotIn(old_mark['id'], self.b.call(lambda: dict(self.b.e.state['status'].get(READY, {}))))
        self.assertLess(old_mark['until'], self.mark['until'])
        before_hp, before_powers = self.b.state()['hp'], self.powers(self.a)
        self.at(old_mark['until'])
        self.poll(self.a)
        self.assertNotIn(old_mark['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertIn(self.mark['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertEqual(self.b.state()['hp'], before_hp)
        self.assertEqual(self.powers(self.a), before_powers)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        self.assertFalse([job for job in self.x.service.transfers.jobs.values()
                          if job.request.key.startswith(SOUL_KEY)])

    def test_league_base_defeat_drops_unexpired_mark_from_committed_tower_data(self):
        import family_league_towers as towers
        self.plant(25405)
        self.revoke_source_pose()
        side = self.current_identity()[0][0]
        point = towers.BASES[2 - side.side]
        def defeat_base():
            proposed = copy.deepcopy(self.c.store.state)
            league.participant(proposed.social, side)
            proposed.social['league_towers'][str(side.instance)] = {
                point: [towers.TARGETS[point].hp, 0, self.wall[0]]}
            self.c.store._commit(proposed)
        self.c.call(defeat_base)
        self.assertEqual(league.round_phase(self.week, self.wall[0], 1), 2)
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_live_bindings()

    def test_same_second_rejoin_invalidates_mark_ready_and_pending_before_new_plant(self):
        # 已经真实入场；先把成员代次建立在当前秒，再同秒退帮回同帮。
        self.leave_source('d')
        self.join_source('e', 'f')
        self.plant(25406)
        old_mark = copy.deepcopy(self.mark)
        old_identity = self.current_identity()
        second = self.plant(25407, settle=False)
        second_mark = copy.deepcopy(self.mark)
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][READY][old_mark['id']]['mark']), old_mark)
        self.assertTrue(self.a.call(lambda: self.a.c.player_combat.blocked))
        # 先结算真实主击ACK；只轮询transfer，保留READY/Pending且不调度旧爆裂。
        for packet in self.a.call(lambda: self.a.c.player_combat.tx.poll()):
            self.a.send(packet)
        self.assertEqual(second.status, 'settled')
        self.assertFalse(self.a.call(lambda: self.a.c.player_combat.blocked))
        pending = self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls))
        self.assertEqual(pending[old_mark['id']].mark, old_mark)
        self.assertEqual(pending[old_mark['id']].cause, 'reimplant')
        self.assertEqual(pending[second_mark['id']].mark, second_mark)
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][READY][old_mark['id']]['mark']), old_mark)
        before_hp, before_powers = self.b.state()['hp'], self.powers(self.a)
        self.leave_source('1')
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.join_source('2', '3')
        current = self.current_identity()
        self.assertEqual(current[0], old_identity[0])
        self.assertEqual(current[1][0][:2], old_identity[1][0][:2])
        self.assertEqual(current[1][0][2], old_identity[1][0][2] + 1)
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_live_bindings()
        # 成员写盘发生在主击结算之后；旧代次READY/Pending不能取得爆裂授权。
        self.poll(self.a)
        self.assertNotIn(old_mark['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertEqual(self.b.state()['hp'], before_hp)
        self.assertEqual(self.powers(self.a), before_powers)
        third = self.plant(25408)
        self.assertIsNone(third.ack.value['wudu_soul_ready'])
        self.assertNotIn(old_mark['id'], self.b.call(lambda: dict(self.b.e.state['status'][READY])))
        powers = self.powers(self.a)
        self.at(second_mark['until'])
        for _ in range(3):
            self.poll(self.a)
        self.assertNotIn(old_mark['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertNotIn(second_mark['id'], self.a.call(lambda: dict(self.a.c.player_combat.wudu_souls)))
        self.assertFalse([job for job in self.x.service.transfers.jobs.values()
                          if job.request.key.startswith(SOUL_KEY)])
        self.assertEqual(self.powers(self.a), powers)

    def test_membership_change_at_commit_boundary_rejects_uncommitted_soul_damage(self):
        self.plant(25409)
        self.at(self.mark['until'])
        self.poll(self.a)
        job, = [job for job in self.x.service.transfers.jobs.values() if job.request.key.startswith(SOUL_KEY)]
        self.assertEqual(job.status, 'pending')
        before_hp, before_powers = self.b.state()['hp'], self.powers(self.a)
        original = self.b.c.player_combat._prepare_target
        def prepare_then_leave(incoming):
            draft = original(incoming)
            self.leave_source('4')
            return draft
        with patch.object(self.b.c.player_combat.tx, 'prepare_target', side_effect=prepare_then_leave), \
             patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count, 0)
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertIn('成员代次', job.ack.error)
        self.assertEqual(self.b.state()['hp'], before_hp)
        self.poll(self.a)
        self.assertEqual(self.powers(self.a), before_powers)

    def test_committed_soul_ack_survives_pose_loss_and_activity_end_once(self):
        self.plant(25410)
        self.at(self.mark['until'])
        self.poll(self.a)
        job, = [job for job in self.x.service.transfers.jobs.values() if job.request.key.startswith(SOUL_KEY)]
        self.assertEqual(job.request.payload['source']['facts'][BURST]['cause'], 'expiry')
        before_hp, before = self.b.state()['hp'], self.powers(self.a)
        original = self.b.store._commit
        def commit_then_revoke(proposed):
            result = original(proposed)
            self.assertEqual(job.status, 'target_committing')
            self.revoke_source_pose()
            self.wall[0] = self.week + league.FIRST_END
            return result
        with patch.object(self.b.store, '_commit', side_effect=commit_then_revoke) as writer:
            self.poll(self.b)
            self.poll(self.b)
            self.assertEqual(writer.call_count, 1)
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.status, 'acknowledged')
        self.assertTrue(job.ack.value['wudu_soul_consumed']['consumed'])
        self.assertEqual(before_hp[0] - self.b.state()['hp'][0], job.ack.value['plan']['damage'])
        self.assertIsNone(self.current_identity())
        self.poll(self.a)
        self.assertEqual(job.status, 'settled')
        current, maximum = before[9]
        self.assertLess(current, maximum)
        self.assertEqual(self.powers(self.a)[9], (min(maximum, current + int(maximum * .30)), maximum))
        self.assertNotIn(str(self.a.e.actor), self.b.call(lambda: dict(self.b.e.state['status'][MARKS])))
        self.assertNotIn(str(self.a.e.actor), self.b.call(lambda: dict(self.b.e.state['status'][VULNERABILITY])))
        saved = (self.a.state(), self.b.state(), self.powers(self.a))
        ack, jobs = job.ack, set(self.x.service.transfers.jobs)
        with patch.object(self.a.store, '_commit', wraps=self.a.store._commit) as source_writer, \
             patch.object(self.b.store, '_commit', wraps=self.b.store._commit) as target_writer:
            token = self.a.call(lambda: self.a.c.player_combat.tx.submit(
                job.request.key, self.b.c.player_combat.lease, copy.deepcopy(job.request.payload),
                deadline=self.x.now + 2.))
            self.assertEqual(token, job.request.token)
            for _ in range(2):
                self.poll(self.b)
                self.poll(self.a)
            self.assertEqual(source_writer.call_count, 0)
            self.assertEqual(target_writer.call_count, 0)
        self.assertEqual(set(self.x.service.transfers.jobs), jobs)
        self.assertIs(job.ack, ack)
        for owner, state in zip((self.a, self.b), saved[:2]):
            after = owner.state()
            for key in ('file', 'hp', 'entry', 'powers'):
                self.assertEqual(after[key], state[key])
        self.assertEqual(self.powers(self.a), saved[2])

    def test_target_same_second_rejoin_invalidates_old_mark_before_fresh_plant(self):
        # 受方原为帮主；真实移交后退帮，保留原帮派及联赛报名。
        role = dict(self.b.role, actor_id=self.a.e.actor + 1, name='联赛受方继任帮主')
        fixture.save_roles(self.x.f.root / 'offline_roles.json',
                           [self.c.role, self.b.role, self.a.role, role])
        with self.store_clock():
            captain = fixture.ConnectionOwner(self.x, role, 10200)
        self.addCleanup(captain.close)
        alliance = self.b.call(lambda: self.b.store.state.social['alliance_id'])
        captain.call(lambda: captain.c.social.join_alliance(captain.e.actor, alliance))
        self.b.call(lambda: self.b.c.social.invite_to_family(captain.e.actor, '1' * 64))
        family = captain.call(lambda: captain.c.social.answer_family_invitation(
            self.b.e.actor, self.enemy_guild, True, '2' * 64))
        self.assertEqual(family['id'], self.enemy_guild)
        family = self.b.call(lambda: self.b.c.social.transfer_family_leadership(
            captain.e.actor, '3' * 64))
        self.assertEqual(family['leader'], captain.e.actor)

        # 先在当前秒建立受方成员代次，再于同秒再次退帮回原帮。
        self.b.call(lambda: self.b.c.social.leave_family(self.b.e.actor, request_key='4' * 64))
        captain.call(lambda: captain.c.social.invite_to_family(self.b.e.actor, '5' * 64))
        family = self.b.call(lambda: self.b.c.social.answer_family_invitation(
            captain.e.actor, self.enemy_guild, True, '6' * 64))
        self.assertEqual(family['id'], self.enemy_guild)
        self.at(self.x.now)
        self.x.flush(3, extra=self.extra)
        self.plant(25414)
        old_mark = copy.deepcopy(self.mark)
        old_identity = self.current_identity()
        target_entry = self.b.e
        self.assertEqual(old_identity[1][1][1], int(self.wall[0]))

        self.b.call(lambda: self.b.c.social.leave_family(self.b.e.actor, request_key='7' * 64))
        self.assertEqual(self.b.call(lambda: self.b.store.state.social['family_id']), 0)
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        captain.call(lambda: captain.c.social.invite_to_family(self.b.e.actor, '8' * 64))
        family = self.b.call(lambda: self.b.c.social.answer_family_invitation(
            captain.e.actor, self.enemy_guild, True, '9' * 64))
        self.assertEqual(family['id'], self.enemy_guild)
        current = self.current_identity()
        self.assertIsNotNone(current)
        self.assertEqual(current[0], old_identity[0])
        self.assertEqual(current[1][0], old_identity[1][0])
        self.assertEqual(current[1][1][:2], old_identity[1][1][:2])
        self.assertEqual(current[1][1][2], old_identity[1][1][2] + 1)
        self.assertIs(self.b.call(lambda: self.b.c.player_combat.tx.binding), self.target_binding)
        self.assertIs(self.b.call(lambda: self.b.c.active[0].entry_skills), target_entry)
        self.assert_live_bindings()
        self.assertLess(self.x.now, old_mark['until'])
        self.assertEqual(self.b.call(lambda: self.b.e.state['status'][MARKS][str(self.a.e.actor)]), old_mark)
        self.assertAlmostEqual(self.projected_factor(), 1.)

        self.at(self.x.now)
        self.x.flush(3, extra=self.extra)
        fresh = self.plant(25415)
        self.assertNotEqual(self.mark['id'], old_mark['id'])
        self.assertIsNone(fresh.ack.value['wudu_soul_ready'])
        self.assertNotIn(old_mark['id'], self.b.call(lambda: dict(self.b.e.state['status'].get(READY, {}))))


class WuduXiaoyeBattlefieldLifetimeTests(_SoulFixture, unittest.TestCase):
    def setUp(self):
        import family_xiaoye as xiaoye
        from weekly_calendar_state import week_start
        self.week = week_start(1800000000)
        self.wall = [self.week + 2 * league.DAY + xiaoye.WINDOWS[xiaoye.FINAL][0] - 8 * league.DAY]
        self.open_connections((5, 0))
        self.a, self.b = self.x.a, self.x.b
        self.week, self.wall = fixture.prepare_xiaoye(self.x, ((self.a, 5, 0), (self.b, 6, 0)))
        fixture.load_xiaoye(self.x, self.a, self.week, 0)
        fixture.load_xiaoye(self.x, self.b, self.week, 100)
        self.wall[0] = self.week + 2 * league.DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        self.configure_soul()

    def test_xiaoye_pose_loss_keeps_bonus_but_current_elite_revocation_removes_it(self):
        self.plant(25411)
        original = self.current_identity()
        self.revoke_source_pose()
        self.assertEqual(self.current_identity(), original)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        self.a.call(lambda: self.a.c.social.edit_family_elites(
            [self.a.e.actor], grant=False, request_key='d' * 64))
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_live_bindings()

    def test_xiaoye_combat_end_removes_bonus_without_refreshing_source_view(self):
        import family_xiaoye as xiaoye
        self.plant(25412)
        self.revoke_source_pose()
        self.wall[0] = self.week + 2 * league.DAY + xiaoye.WINDOWS[xiaoye.FINAL][2] - 60
        self.assertLess(self.x.now, self.mark['until'])
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_live_bindings()


class WuduManorAuthorityTests(_SoulFixture, unittest.TestCase):
    def setUp(self):
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_bids as bids
        from weekly_calendar_state import week_start
        self.day = week_start(1800000000) + league.DAY
        self.wall = [self.day - 8 * league.DAY]
        self.open_connections((5, 0))
        self.a, self.b = self.x.a, self.x.b
        guilds = tuple(owner.call(lambda owner=owner, camp=camp: self.x.create_league_guild(owner, camp))
                       for owner, camp in ((self.a, 5), (self.b, 6)))
        site = 15
        kind = bids.SITE_TYPES[manor.sites()[site]['kind']]
        opened, closed = bids.window(self.day, kind)
        self.sides = tuple(battle.CombatSide(self.day, site, guilds, side) for side in (1, 2))
        self.wall[0] = self.day + league.DAY + bids.FIGHT_START
        for owner, side in zip((self.a, self.b), self.sides):
            results, _ = owner.call(lambda owner=owner: owner.c.social.edit_family_elites(
                [owner.e.actor], grant=True, request_key='b' * 64))
            self.assertEqual(results, [[owner.e.actor, 0]])
            def prepare(owner=owner, side=side):
                draft = copy.deepcopy(owner.store.state)
                battle.record_entry(draft.social, side)
                if side.side == 1:
                    draft.social['owned_family'].setdefault('manor_bids', {})[str(self.day)] = dict(
                        site=site, source=0, kind=kind, target=guilds[1], price=bids.minimum(kind, None),
                        at=opened, end=closed, name='真实领地守方', status='winner')
                owner.store._commit(draft)
            owner.call(prepare)
        # 登录会生成临时世界的初始领地表。两个资格用例都从缺失领地表开始。
        (self.x.f.root / manor.DISTRIBUTION_FILE).unlink(missing_ok=True)

    def memberships(self, sides=None):
        from native_social import structured_battlefield_memberships
        return self.b.call(lambda: structured_battlefield_memberships(self.x.f.root,
            (self.a.e.actor, self.b.e.actor), self.sides if sides is None else sides, self.wall[0]))

    def test_manor_committed_bid_checks_current_elites_and_early_understrength_result_read_only(self):
        import family_manor as manor
        self.assertIsNotNone(self.memberships())
        paths = self.a.store.path, self.b.store.path
        files = tuple(path.read_bytes() for path in paths)
        self.assertFalse((self.x.f.root / manor.DISTRIBUTION_FILE).exists())
        self.wall[0] += 600
        self.assertTrue(self.sides[0].open_at(self.wall[0]))
        self.assertIsNone(self.memberships())
        self.assertEqual(tuple(path.read_bytes() for path in paths), files)
        self.assertFalse((self.x.f.root / manor.DISTRIBUTION_FILE).exists())
        # 回到战斗开始只做资格查询，不轮询或写回活动时钟。
        self.wall[0] -= 600
        self.assertIsNotNone(self.memberships())
        self.a.call(lambda: self.a.c.social.edit_family_elites(
            [self.a.e.actor], grant=False, request_key='c' * 64))
        self.assertIsNone(self.memberships())

    def test_raid_missing_distribution_is_rejected_without_initializing_world(self):
        import family_manor as manor
        import family_manor_battle as battle
        import family_manor_raid as raid
        world_path = self.x.f.root / manor.DISTRIBUTION_FILE
        self.assertFalse(world_path.exists())
        self.wall[0] = self.day + raid.FIGHT_START
        sides = tuple(battle.CombatSide(side.day, side.site, side.pair, side.side, True) for side in self.sides)
        self.assertIsNone(self.memberships(sides))
        self.assertFalse(world_path.exists())


if __name__ == '__main__':
    unittest.main()
