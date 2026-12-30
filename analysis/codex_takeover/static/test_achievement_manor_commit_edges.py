"""领地 PVP 的提交契约：prepare 后资格变化不可落盘，成功后才安装战场事实。

复用原多 socket/原生入场与医师守卫夹具。无论主线采用 attendance 快照还是改锁，
指挥官击杀属性和医师减伤都须在提交边界复核；不得用原生成就 ID 代替这些事实。
"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import json
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static')]

from actor_activity_state import DAY
import family_manor as manor
import family_manor_battle as battle
import family_manor_bids as bids
import family_manor_guards as guards
import native_player_combat_damage as damage
import native_purchase_store as purchases
from native_purchase_store import PurchaseStore
from native_role_store import save_roles
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request
from weekly_calendar_state import week_start


class AchievementManorCommitEdgesTests(unittest.TestCase):
    def setUp(self):
        self.day = week_start(1800000000) + 2 * DAY
        self.wall = [self.day - 8 * DAY]
        self.x = x = session.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        # 与原领地夹具相同，排行初始化和所有连接共用活动时钟。
        with patch('native_mall.PurchaseStore', side_effect=lambda *a, **kw:
                   PurchaseStore(*a, **dict(kw, wall_clock=lambda: self.wall[0]))):
            x.setUp(role_level=200, target_role_level=200)
            self.source, self.leader = x.a, x.b
            role = dict(self.leader.role, actor_id=self.leader.store.actor + 1, name='领地提交边界受方')
            attacker_role = dict(self.source.role, actor_id=self.leader.store.actor + 2, name='领地医师守卫攻方')
            save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role, attacker_role])
            self.target = session.ConnectionOwner(x, role, 10300)
            self.addCleanup(self.target.close)
            self.guard_attacker = session.ConnectionOwner(x, attacker_role, 10400)
        self.addCleanup(self.guard_attacker.close)
        self.extra = self.target, self.guard_attacker
        self.owners = self.source, self.leader, *self.extra
        self.site = 7
        self.kind = bids.SITE_TYPES[manor.sites()[self.site]['kind']]
        self.instance = battle.instance_id(self.day, self.site)
        self.key = str(self.instance)
        self.physician = guards.scene(self.site, {'2': [0]})['points'][0]

        def prepare_guild(owner):
            guild = x.create_league_guild(owner)
            proposed = deepcopy(owner.store.state)
            proposed.social['owned_family']['money'] = 10_000_000
            owner.store._commit(proposed)
            return guild

        self.guilds = tuple(owner.call(lambda owner=owner: prepare_guild(owner))
                            for owner in (self.source, self.leader))
        self.target.call(lambda: self.target.c.social.join_alliance(self.target.store.actor, 5))
        self.leader.call(lambda: self.leader.c.social.invite_to_family(self.target.store.actor, 'c' * 64))
        self.target.call(lambda: self.target.c.social.answer_family_invitation(
            self.leader.store.actor, self.guilds[1], True, 'd' * 64))
        self.guard_attacker.call(lambda: self.guard_attacker.c.social.join_alliance(self.guard_attacker.store.actor, 5))
        self.source.call(lambda: self.source.c.social.invite_to_family(self.guard_attacker.store.actor, 'c' * 64))
        self.guard_attacker.call(lambda: self.guard_attacker.c.social.answer_family_invitation(
            self.source.store.actor, self.guilds[0], True, 'd' * 64))
        world = manor.blank_world(self.wall[0], {self.site: self.guilds[1]})
        world['guards'][self.site] = {'2': [0]}
        self.world_path = x.f.root / manor.DISTRIBUTION_FILE
        self.world_path.write_bytes(manor.encode_world(world))
        self.wall[0] = bids.window(self.day, self.kind)[0]
        for owner, actors in ((self.source, [self.source.store.actor, self.guard_attacker.store.actor]),
                              (self.leader, [self.leader.store.actor, self.target.store.actor])):
            results, _ = owner.call(lambda owner=owner, actors=actors:
                                    owner.c.social.edit_family_elites(actors, grant=True, request_key='b' * 64))
            self.assertEqual(results, [[actor, 0] for actor in actors])
        price = bids.minimum(self.kind, None) // bids.PRICE_UNIT
        self.assertEqual(self.source.request(bids.BID_REQ,
                         struct.pack('>BBqi', self.kind, self.site, price, 0), flow=27800)[0],
                         bids.bid_reply(site=self.site, kind=self.kind))
        self.wall[0] = self.day + DAY + bids.FIGHT_START
        route = battle.routes()[self.site]
        for owner in self.owners:
            self.assertEqual(owner.request(battle.ENTER_REQ,
                             struct.pack('>iB', self.site, self.kind), flow=27801)[0],
                             battle.enter_reply(self.site, self.kind))
            owner.request(0xd47, struct.pack('>III', route['map'], 0, 0))
            self.assertEqual(owner.call(lambda owner=owner: owner.c.instance_id), self.instance)
            owner.x, owner.y = self.physician['x'] - (90 if owner is self.source else 0), self.physician['y']
            self.sample(owner)
        x.flush(3, extra=self.extra)

        def configure_target():
            profile = deepcopy(self.target.c.profile)
            profile['fight'][0] = profile['powers'][0] = 1_000_000
            packets = self.target.c.sync_shenbing_profile(profile)
            proposed = deepcopy(self.target.store.state)
            proposed.powers[0] = (1_000_000, 1_000_000)
            self.target.store._commit(proposed)
            self.target.c.active[2]._restore()
            return packets

        for packet in self.target.call(configure_target):
            self.target.send(packet)
        self.source.call(lambda: self.source.c.world_mobs.rng.seed(15))
        self.sides = tuple(owner.call(lambda owner=owner: battle.pvp_identity(owner.c.world_mobs))
                           for owner in (self.source, self.target))
        self.assertEqual(self.sides, tuple(battle.CombatSide(self.day, self.site, self.guilds, side)
                                          for side in (1, 2)))
        self.assertTrue(self.target.call(self.defended))
        self.assertNotEqual(self.leader.thread.ident, self.target.thread.ident)
        self.assertFalse(x.service.relations.duels)

    def sample(self, owner):
        owner.call(lambda: owner.sample(height=round(self.physician['z']) - 3000))

    def defended(self):
        world = self.target.c.world_mobs
        position = (self.target.x, self.target.y, self.physician['z'], self.physician['layer'])
        return world.manor_guard_combat.defending(self.sides[1], position)

    def appoint(self, appointed, token):
        actors = [self.target.store.actor] if appointed else []
        return self.leader.call(lambda: self.leader.c.social.set_family_commanders(actors, token * 64))

    def poll_combat(self, owner):
        for packet in owner.call(owner.c.player_combat.poll):
            owner.send(packet)

    def defeat_physician(self):
        def save_defeat():
            proposed = deepcopy(self.guard_attacker.store.state)
            row = proposed.social['manor_combat'][self.key]
            row.setdefault('guard_hits', {})[str(self.physician['point_id'])] = [guards.definitions()['2']['hp'], 0]
            self.guard_attacker.store._commit(proposed)
        self.guard_attacker.call(save_defeat)

    def run_hit(self, *, lethal=False, mutation=None):
        target, source, x = self.target, self.source, self.x
        if lethal:
            def lower_hp():
                proposed = deepcopy(target.store.state)
                proposed.powers[0] = (1, proposed.powers[0][1])
                target.store._commit(proposed)
                target.c.active[2]._restore()
            target.call(lower_hp)
        for owner in self.owners:
            self.sample(owner)
            self.assertTrue(owner.call(owner.c.fashion_youyu.publish_current))
        tx = target.c.player_combat.tx
        prepare, replace_bytes = tx.prepare_target, purchases._replace_purchase_bytes
        observed, trace = {}, []

        def prepare_target(incoming):
            draft = prepare(incoming)
            self.assertIsNotNone(draft.commit)
            self.assertEqual(draft.value['plan']['receiver_policy'], 'manor challenge')
            self.assertGreater(draft.value['plan']['damage'], 0)
            self.assertEqual(draft.value['plan']['killed'], lethal)
            self.assertIsNot(draft.store, target.store.state)
            observed.update(draft=draft, request=incoming)
            trace.append('prepared')

            def commit(proposed):
                job = x.service.transfers.jobs[incoming.token]
                self.assertEqual(job.status, 'target_committing')
                self.assertFalse(job.target_committed)
                self.assertIsNone(job.ack)
                self.assertIs(proposed, draft.store)
                observed.update(before=deepcopy(target.store.state), state=target.store.state,
                                file=target.store.path.read_bytes(), entry=deepcopy(target.e.state),
                                powers=deepcopy(target.effect.powers), digest=target.store.persisted_sha256)
                trace.append('commit_boundary')
                if mutation is not None:
                    mutation()
                    trace.append('authority_changed')
                return draft.commit(proposed)

            def install():
                self.assertIs(target.store.state, draft.store)
                trace.append('installed')
                draft.install()
            return replace(draft, commit=commit, install=install)

        def write_bytes(path, data):
            if Path(path) == target.store.path:
                self.assertIsNone(x.service.transfers.jobs[observed['request'].token].ack)
                trace.append('target_saved')
            return replace_bytes(path, data)

        with patch.object(tx, 'prepare_target', side_effect=prepare_target), \
             patch.object(target.store, '_commit', wraps=target.store._commit) as writer, \
             patch.object(purchases, '_replace_purchase_bytes', side_effect=write_bytes), \
             patch.object(damage, 'quote', wraps=damage.quote) as quoted:
            source.dispatch(request(session.ROOT, 27802, target.store.actor, actor=source.store.actor, direction=0.))
            for _ in range(12):
                x.now += .2
                for owner in self.owners:
                    self.sample(owner)
                source.pump()
                self.poll_combat(target)
                if 'request' in observed:
                    break
            self.assertIn('request', observed, source.events[-15:])
            self.assertIn('before', observed, trace)
            self.assertTrue(any(args[4].hp_damage_multiplier == .9
                                for args, _ in quoted.call_args_list))
            job = x.service.transfers.jobs[observed['request'].token]
            observed.update(job=job, trace=trace, writes=writer.call_count)
            if mutation is not None:
                self.assertFalse(job.target_committed)
                self.assertFalse(job.ack.accepted)
                self.assertEqual(writer.call_count, 0)
                self.assertIs(target.store.state, observed['state'])
                self.assertEqual(target.store.state, observed['before'])
                self.assertEqual(target.store.persisted_sha256, observed['digest'])
                self.assertEqual(target.e.state, observed['entry'])
                self.assertEqual(target.effect.powers, observed['powers'])
                self.assertEqual(target.store.path.read_bytes(), observed['file'])
                self.assertEqual(trace, ['prepared', 'commit_boundary', 'authority_changed'])
            else:
                self.assertTrue(job.target_committed and job.ack.accepted)
                self.assertEqual(writer.call_count, 1)
                self.assertIs(writer.call_args.args[0], observed['draft'].store)
                self.assertIs(target.store.state, observed['draft'].store)
                self.assertEqual(trace, ['prepared', 'commit_boundary', 'target_saved', 'installed'])
                self.assertEqual(tuple(target.store.state.powers[0]), tuple(job.ack.value['plan']['new_hp']))
                self.assertEqual(target.effect.powers[0], target.store.state.powers[0])
                self.assertNotEqual(target.store.path.read_bytes(), observed['file'])
            ack = job.ack
            saved = target.store.path.read_bytes()
            for _ in range(2):
                self.poll_combat(source)
                self.poll_combat(target)
            self.assertIs(job.ack, ack)
            self.assertEqual(job.status, 'settled')
            self.assertEqual(target.store.path.read_bytes(), saved)
            self.assertEqual(writer.call_count, observed['writes'])
        self.assertEqual(json.loads(saved)['social']['manor_combat'][self.key],
                         target.store.state.social['manor_combat'][self.key])
        print('MANOR_COMMIT_EDGE ' + json.dumps(dict(
            test=self._testMethodName, accepted=ack.accepted, writes=observed['writes'],
            hp_before=observed['before'].powers[0], hp_after=target.store.state.powers[0],
            trace=trace), ensure_ascii=False), flush=True)
        return observed

    def test_commander_removed_after_prepare_rejects_lethal_proposal(self):
        self.appoint(True, 'e')
        observed = self.run_hit(lethal=True, mutation=lambda: self.appoint(False, 'f'))
        self.assertIn('指挥官任命已变更', observed['job'].ack.error)
        self.assertEqual(observed['draft'].store.social['manor_combat'][self.key]['commander_losses'], self.wall)

    def test_commander_appointed_after_prepare_rejects_lethal_proposal(self):
        observed = self.run_hit(lethal=True, mutation=lambda: self.appoint(True, 'e'))
        self.assertIn('指挥官任命已变更', observed['job'].ack.error)
        self.assertNotIn('commander_losses', observed['draft'].store.social['manor_combat'][self.key])

    def test_medic_defeated_after_prepare_rejects_nonlethal_proposal(self):
        observed = self.run_hit(mutation=self.defeat_physician)
        self.assertIn('医师支援状态已变更', observed['job'].ack.error)
        self.assertFalse(self.target.call(self.defended))
        self.assertEqual(observed['draft'].store.social['manor_combat'][self.key]['contacts'],
                         {str(self.source.store.actor): self.wall[0]})

    def test_unchanged_medic_commits_hp_and_contact_once(self):
        observed = self.run_hit()
        row = self.target.store.state.social['manor_combat'][self.key]
        self.assertEqual(row['deaths'], 0)
        self.assertEqual(row['contacts'], {str(self.source.store.actor): self.wall[0]})
        self.assertNotIn('losses', row)
        self.assertNotIn('commander_losses', row)
        self.assertEqual(observed['before'].social['manor_combat'][self.key]['deaths'], 0)

    def test_unchanged_commander_commits_defeat_and_revive_once(self):
        self.appoint(True, 'e')
        self.run_hit(lethal=True)
        row = self.target.store.state.social['manor_combat'][self.key]
        self.assertEqual(row['deaths'], 1)
        self.assertEqual(row['losses'], self.wall)
        self.assertEqual(row['commander_losses'], self.wall)
        self.assertEqual(row['killers'], {str(self.source.store.actor): 1})
        self.assertGreater(self.target.store.state.social['manor_revive_at'], self.wall[0])
        self.assertEqual(self.target.store.state.powers[0][0], 0)


if __name__ == '__main__':
    unittest.main()
