"""轻量真实Registry/RaidTeam/socketpair/临时Store；不创建Coordinator或客户端。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import socket
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import dungeon_journal
import native_purchase_store as saves
import native_yulingong as game
from native_dungeon_runtime import actor_id
from native_raid_team import RaidTeam, TeamRejected
from native_yulingong_team import TeamHost
from native_yulingong_team_run import TeamRuns
from role_appearance_store import store_path
from test_yulingong_team import A, Registry, member
from yulingong_affixes import node_info
from yulingong_catalog import resources
from yulingong_state import ensure, progress
import yulingong_protocol as wire


class TeamRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = 100.
        self.wall = 1795920000
        self.registry = Registry(clock=lambda: self.now, wall_clock=lambda: self.wall)
        self.host = TeamHost(self.registry)
        self.runs = TeamRuns(self.host)
        # 奖励物品使用显式轻量normal策略；不据此声称生产物品类型全覆盖。
        self.policies = {tid: saves.ItemPolicy('normal', 65535, allowed_flags=(0, 1))
                         for row in resources()['common_rewards'].values()
                         for tid in row['m_nItemIdArray']}
        self.cs = [self.connection(A), self.connection(A + 1)]
        self.leader, self.other = self.cs
        self.team_id = self.registry.create(self.leader.team.lease)
        invite = self.registry.invite(self.leader.team.lease, self.other.role['actor_id'])
        self.registry.answer(self.other.team.lease, invite, True)
        self.counter = 0

    def open(self, actor):
        return saves.PurchaseStore(store_path(self.root, actor), actor, self.policies,
            wall_clock=lambda: self.wall, mono_clock=lambda: self.now,
            initial_powers={0: (1000, 1000), 1: (1000, 1000)})

    def connection(self, actor):
        server, client = socket.socketpair()
        self.addCleanup(server.close)
        self.addCleanup(client.close)
        store = self.open(actor)
        origin = dict(map_id=10004, x=100, y=200, z=0, layer=0, direction=0.)
        draft = deepcopy(store.state)
        draft.travel['location'] = deepcopy(origin)
        ensure(draft.travel).update(stamina=100, stamina_at=self.wall)
        store._commit(draft)
        c = SimpleNamespace(role=dict(actor_id=actor, level=130), connection=server,
            session_nonce='owner:' + str(actor), scene_ready=True, npcs=SimpleNamespace(scene='main'),
            active=(None, None, SimpleNamespace(store=store)), dungeon=True,
            travel=SimpleNamespace(location=origin))
        c.travel.current_location = lambda: deepcopy(c.travel.location)

        def snapshot():
            value = member(actor)
            context = store.state.travel['instance']
            value.update(map_id=c.travel.location['map_id'], instance=context['id'] if context else 0)
            return value

        c.team_member = snapshot
        c.team = RaidTeam(self.registry, c, lambda *a, **k: None)
        self.registry.bind_social_store(c.team.lease, store)
        c.prepare_yulingong_profile = lambda draft: (None, draft.powers)
        c.yulingong = game.Yulingong(c, lambda *a, **k: None, wall_clock=lambda: self.wall)
        return c

    def raw(self, camp=3, *, training=False, double=0):
        body = struct.pack('>4iB', 1, camp - 1, 0, double, training)
        return struct.pack('>IIIIQI', 28 + len(body), wire.CHALLENGE, 0, 7,
                           self.leader.role['actor_id'], wire.CHALLENGE) + body

    def confirm(self, camp=3, **kwargs):
        self.token = self.host.start(self.leader, 'a' * 32, self.raw(camp, **kwargs))['token']
        for c in self.cs:
            self.host.answer(c, self.token, True)
        return self.token

    def prepare(self, camp=3, **kwargs):
        self.confirm(camp, **kwargs)
        self.before = [store.path.read_bytes() for store in self.stores()]
        for c in self.cs:
            self.runs.prepare(c, self.token)
        return self.token

    def admit(self, camp=3, **kwargs):
        self.prepare(camp, **kwargs)
        return self.runs.admit(self.leader, self.token)

    def stores(self):
        return [c.active[2].store for c in self.cs]

    def contexts(self):
        return [store.state.travel['instance'] for store in self.stores()]

    def load(self, c):
        context = c.active[2].store.state.travel['instance']
        c.travel.location = deepcopy(context['location'])
        c.scene_ready = True
        c.team._publish()
        return self.runs.loaded(c, self.token, context['map_id'])

    def start(self, camp=3, **kwargs):
        self.admit(camp, **kwargs)
        for c in self.cs:
            result = self.load(c)
        self.assertEqual(result['phase'], 'active')

    def act(self, c, operation, **kwargs):
        self.counter += 1
        return self.runs.act(c, self.token, dict(operation=operation, **kwargs), f'{self.counter:032x}')

    def clear(self):
        for _ in range(len(game.battle_rows(self.contexts()[0])) + 1):
            context = self.contexts()[0]
            if context['phase'] == 'complete':
                return
            target = next(row for row in game.battle_rows(context)
                if row['wave'] == context['yulingong']['wave']
                and actor_id(context['id'], row['boss_id']) not in context['dead'])
            self.act(self.cs[self.counter % 2], 'hit', boss_id=target['boss_id'], amount=2**31 - 1)
        self.fail('资源目标全部处理后场景仍未结束')

    def assert_unwritten(self):
        self.assertEqual([store.path.read_bytes() for store in self.stores()], self.before)
        self.assertTrue(all(context is None for context in self.contexts()))

    def test_detached_prepare_and_one_common_admission_no_single_enter(self):
        self.prepare()
        self.assert_unwritten()
        writes = []
        original = saves._replace_purchase_bytes

        def observe(path, raw):
            if path.name == saves._FAMILY_JOURNAL:
                self.assert_unwritten()
            writes.append(path)
            return original(path, raw)

        with patch.object(saves.PurchaseStore, '_commit', side_effect=AssertionError('individual commit')), \
                patch.object(game.Yulingong, '_enter', side_effect=AssertionError('single enter')), \
                patch.object(saves, '_replace_purchase_bytes', side_effect=observe):
            result = self.runs.admit(self.leader, self.token)
        self.assertEqual(len(writes), 3)
        self.assertEqual(writes[0].name, saves._FAMILY_JOURNAL)
        first, second = self.contexts()
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(self.stores()[0].state.gm_history[self.token],
                         self.stores()[1].state.gm_history[self.token])
        self.assertEqual(first['yulingong'], second['yulingong'])
        self.assertNotEqual(first['session'], second['session'])
        self.assertEqual(result['phase'], 'loading')
        after = [store.path.read_bytes() for store in self.stores()]
        self.assertEqual(self.runs.admit(self.leader, self.token), result)
        self.assertEqual([store.path.read_bytes() for store in self.stores()], after)
        self.assertEqual(self.host.status(self.leader, self.token)['phase'], 'admitted')

    def test_all_owners_must_prepare_and_real_leader_must_submit(self):
        self.confirm()
        self.before = [store.path.read_bytes() for store in self.stores()]
        self.runs.prepare(self.leader, self.token)
        with self.assertRaises(TeamRejected):
            self.runs.admit(self.leader, self.token)
        with self.assertRaises(TeamRejected):
            self.runs.admit(self.other, self.token)
        self.assert_unwritten()

    def test_insufficient_member_resources_never_charge_first_member(self):
        store = self.other.active[2].store
        draft = deepcopy(store.state)
        ensure(draft.travel)['stamina'] = 0
        store._commit(draft)
        self.confirm()
        self.before = [store.path.read_bytes() for store in self.stores()]
        self.runs.prepare(self.leader, self.token)
        with self.assertRaisesRegex(ValueError, '体力不足'):
            self.runs.prepare(self.other, self.token)
        self.assert_unwritten()

    def test_deadline_rechecked_after_serialization_before_journal(self):
        self.prepare()
        serialize = saves.PurchaseStore._serialize

        def late(store, draft):
            result = serialize(store, draft)
            self.now = 121.
            return result

        with patch.object(saves.PurchaseStore, '_serialize', late):
            with self.assertRaises(TeamRejected):
                self.runs.admit(self.leader, self.token)
        self.assert_unwritten()

    def test_roster_revision_session_binding_and_source_cas_fences(self):
        self.prepare()
        room = self.registry.rooms[self.team_id]
        self.registry.rooms[self.team_id] = replace(room, revision=room.revision + 1)
        with self.assertRaises(TeamRejected):
            self.runs.admit(self.leader, self.token)
        self.registry.rooms[self.team_id] = room
        peer = self.registry.peers[self.other.team.lease.token]
        peer.nonce += ':new'
        with self.assertRaises(TeamRejected):
            self.runs.admit(self.leader, self.token)
        peer.nonce = self.other.session_nonce
        store = peer.social_store
        peer.social_store = self.open(store.actor)
        with self.assertRaises(TeamRejected):
            self.runs.admit(self.leader, self.token)
        peer.social_store = store
        store.state = deepcopy(store.state)
        with self.assertRaisesRegex(ValueError, 'source'):
            self.runs.admit(self.leader, self.token)
        self.assert_unwritten()

    def test_owner_thread_and_forged_lease_are_rejected(self):
        self.prepare()
        errors = []

        def worker():
            try:
                self.runs.admit(self.leader, self.token)
            except TeamRejected as error:
                errors.append(str(error))

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join()
        self.assertEqual(len(errors), 1)
        lease = self.other.team.lease
        self.other.team.lease = replace(lease)
        try:
            with self.assertRaises(TeamRejected):
                self.runs.prepare(self.other, self.token)
        finally:
            self.other.team.lease = lease
        self.assert_unwritten()

    def test_prejournal_failure_retry_and_postjournal_pending_not_refunded(self):
        self.prepare()
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('before journal')):
            with self.assertRaisesRegex(OSError, 'before journal'):
                self.runs.admit(self.leader, self.token)
        self.assert_unwritten()
        original = saves._replace_purchase_bytes

        def interrupt(path, raw):
            if path == self.stores()[1].path:
                raise OSError('after journal')
            return original(path, raw)

        with patch.object(saves, '_replace_purchase_bytes', side_effect=interrupt):
            result = self.runs.admit(self.leader, self.token)
        self.assertEqual(result['phase'], 'loading')
        self.assertTrue(result['save_pending'])
        stamina = [progress(store.state.travel)['stamina'] for store in self.stores()]
        self.assertTrue(all(value < 100 for value in stamina))
        for store in self.stores():
            self.assertEqual(self.open(store.actor).state.travel, store.state.travel)
        self.runs.admit(self.leader, self.token)
        self.assertEqual([progress(store.state.travel)['stamina'] for store in self.stores()], stamina)

    def test_all_loads_activate_once_and_fixed_rewards_are_per_member(self):
        self.admit()
        self.assertEqual(self.load(self.leader)['phase'], 'loading')
        self.assertTrue(all(context['phase'] == 'loading' for context in self.contexts()))
        self.assertTrue(all(store.state.wallets.get('native_money_27', 0) == 0 for store in self.stores()))
        self.assertEqual(self.load(self.other)['phase'], 'active')
        balances = [store.state.wallets['native_money_27'] for store in self.stores()]
        self.assertTrue(all(value > 0 for value in balances))
        for store, context in zip(self.stores(), self.contexts()):
            self.assertEqual(node_info(store.state.travel, context['yulingong']['node_id'])['attempts'], 1)
        self.load(self.other)
        self.assertEqual([store.state.wallets['native_money_27'] for store in self.stores()], balances)

    def test_loading_timeout_refunds_all_once_without_fixed_rewards(self):
        self.admit()
        self.load(self.leader)
        self.now += 60
        self.assertEqual(self.runs.poll(self.other, self.token)['phase'], 'aborted')
        self.assertEqual([progress(store.state.travel)['stamina'] for store in self.stores()], [100, 100])
        self.assertTrue(all(context is None for context in self.contexts()))
        self.runs.abort(self.leader, self.token)
        self.assertEqual([progress(store.state.travel)['stamina'] for store in self.stores()], [100, 100])

    def test_shared_hp_replay_and_scope_fence(self):
        self.start()
        context = self.contexts()[0]
        row = next(row for row in game.battle_rows(context) if row['wave'] == 0)
        self.act(self.other, 'hit', boss_id=row['boss_id'], amount=1)
        self.assertEqual(self.contexts()[0]['hp'], self.contexts()[1]['hp'])
        before = [store.path.read_bytes() for store in self.stores()]
        self.runs.act(self.other, self.token, dict(operation='hit', boss_id=row['boss_id'], amount=1),
                      f'{self.counter:032x}')
        self.assertEqual([store.path.read_bytes() for store in self.stores()], before)
        with self.assertRaises(TeamRejected):
            self.runs.act(self.other, self.token, dict(operation='hit', boss_id=row['boss_id'], amount=2),
                          f'{self.counter:032x}')
        peer = self.registry.peers[self.other.team.lease.token]
        peer.member['instance'] += 1
        with self.assertRaises(TeamRejected):
            self.act(self.leader, 'hit', boss_id=row['boss_id'], amount=1)

    def test_real_resource_waves_all_members_victory_rewards_and_individual_exit(self):
        self.start()
        self.clear()
        self.assertEqual(self.contexts()[0]['dead'], self.contexts()[1]['dead'])
        for store, context in zip(self.stores(), self.contexts()):
            self.assertEqual(context['yulingong']['cycle_result'], 'win')
            self.assertIn(context['yulingong']['node_id'], progress(store.state.travel)['cleared_nodes'])
            self.assertTrue(store.state.travel['dungeons']['pending'])
            self.assertEqual(self.open(store.actor).state.travel, store.state.travel)
        # 一人退出不阻止其他成员从自己的持久奖励journal领取。
        self.runs.exit(self.leader, self.token)
        self.assertIsNone(self.contexts()[0])
        self.assertEqual(self.contexts()[1]['phase'], 'complete')
        self.assertEqual(self.runs.claim(self.other, self.token)['delivered'], 1)
        items = deepcopy(self.other.active[2].store.state.items)
        self.assertEqual(self.runs.claim(self.other, self.token)['delivered'], 0)
        self.assertEqual(self.other.active[2].store.state.items, items)
        self.runs.exit(self.other, self.token)
        self.assertTrue(all(context is None for context in self.contexts()))
        self.assertTrue(all(store.state.travel['location']['map_id'] == 10004 for store in self.stores()))
        self.runs.expire()
        self.assertEqual(len(self.runs._runs), 0)

    def test_training_shared_clear_no_spend_no_reward(self):
        self.start(training=True)
        self.clear()
        for store, context in zip(self.stores(), self.contexts()):
            self.assertEqual(progress(store.state.travel)['stamina'], 100)
            self.assertEqual(context['yulingong']['cycle_result'], 'training')
            self.assertEqual(store.state.wallets.get('native_money_27', 0), 0)
            self.assertFalse(store.state.travel.get('dungeons', {}).get('pending'))

    def test_member_hurt_and_party_wipe_share_failure_without_refund(self):
        self.start()
        context = self.contexts()[0]
        row = next(row for row in game.battle_rows(context) if row['wave'] == 0)
        self.act(self.leader, 'hurt', boss_id=row['boss_id'], amount=1000)
        self.assertEqual(self.contexts()[0]['phase'], 'active')
        with self.assertRaises(ValueError):
            self.act(self.leader, 'hit', boss_id=row['boss_id'], amount=1)
        self.act(self.other, 'hurt', boss_id=row['boss_id'], amount=1000)
        self.assertTrue(all(context['yulingong']['cycle_result'] == 'loss' for context in self.contexts()))
        self.assertTrue(all(progress(store.state.travel)['stamina'] < 100 for store in self.stores()))

    def test_wood_capture_rings_shared_boss_and_each_claim(self):
        self.start(camp=5)
        context = self.contexts()[0]
        rows = game.battle_rows(context)
        capture = next(row for row in rows if row['template_id'] in game.WOOD_CAPTURE_TEMPLATES)
        self.act(self.other, 'capture', boss_id=capture['boss_id'])
        self.assertEqual(self.contexts()[0]['yulingong']['wood'], self.contexts()[1]['yulingong']['wood'])
        self.assertEqual(self.contexts()[0]['yulingong']['wood']['rings'], 4)
        self.act(self.leader, 'wood_battle')
        boss = next(row for row in rows if row['template_id'] == 2692003)
        self.act(self.other, 'hit', boss_id=boss['boss_id'], amount=2**31 - 1)
        for c in self.cs:
            self.assertEqual(self.runs.claim(c, self.token)['delivered'], 1)
            self.assertEqual(self.runs.claim(c, self.token)['delivered'], 0)

    def test_shared_fire_real_forge_victory_not_kill_all(self):
        self.start(camp=1)
        self.act(self.leader, 'fire', action='start')
        context = self.contexts()[0]
        for row in game.battle_rows(context):
            if row['wave'] == context['yulingong']['wave']:
                self.act(self.other, 'hit', boss_id=row['boss_id'], amount=2**31 - 1)
                if self.contexts()[0]['yulingong']['fire']['iron'] >= 5:
                    break
        self.assertEqual(self.contexts()[0]['phase'], 'active')
        for _ in range(5):
            while self.contexts()[0]['yulingong']['fire']['temp'] < 830:
                self.act(self.leader, 'fire', action='heat')
            self.act(self.other, 'fire', action='forge')
        self.assertTrue(all(context['yulingong']['cycle_result'] == 'win' for context in self.contexts()))
        self.assertEqual(self.contexts()[0]['yulingong']['fire']['quality'], 100)

    def test_departing_peer_blocks_battle_but_owner_can_abort_loading(self):
        self.admit()
        self.registry.peers[self.other.team.lease.token].departing = True
        with self.assertRaises(TeamRejected):
            self.load(self.leader)
        self.assertEqual(self.runs.abort(self.leader, self.token)['phase'], 'aborted')
        self.assertEqual([progress(store.state.travel)['stamina'] for store in self.stores()], [100, 100])

    def test_owner_prepare_in_different_second_still_has_one_created_time(self):
        self.confirm()
        self.runs.prepare(self.leader, self.token)
        self.wall += 1
        self.runs.prepare(self.other, self.token)
        self.runs.admit(self.leader, self.token)
        self.assertEqual(self.contexts()[0]['created'], self.contexts()[1]['created'])
        self.load(self.leader)
        self.load(self.other)


if __name__ == '__main__':
    unittest.main()
