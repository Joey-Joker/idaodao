"""真实Registry/RaidTeam/Coordinator适配专项；仅临时角色根与socketpair。"""
from contextlib import ExitStack
import copy
from dataclasses import replace
import json
from pathlib import Path
import socket
import struct
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / 'static'))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'static' / 'dungeons'))
import test_career_session_integration as fixture
from career_session import create_career_handlers
from native_all_dungeon_content import supported_maps
from native_dungeon_damage import POLICY
from native_dungeon_portal import Portal
from native_raid_team import PeerLease, RaidTeam, Registry, TeamRejected
from native_role_store import save_roles
from native_yulingong_team import AdmissionReview, TeamHost
from native_yulingong_team_run import TeamRuns, saved_team_entry
import native_yulingong as game
from npc_terrain import TerrainBridge
from yulingong_catalog import campaign_nodes
from yulingong_state import ensure
import yulingong_protocol as wire
from test_dungeon_runtime import request as cast_request


class YulingongTeamHostTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.CareerSessionTests()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        first = dict(self.f.session.roles.roles[0], level=130, career=5)
        second = dict(self.f.create(1), level=130)
        save_roles(self.f.root / 'offline_roles.json', [first, second])
        (self.f.root / 'offline_dungeon_rules.json').write_text(json.dumps(dict(
            enabled=True, version=2, content='all65', policy=POLICY,
            maps=sorted(supported_maps()))), encoding='utf8')
        self.now = 100.0
        self.registry = Registry(clock=lambda: self.now)
        self.host = self.registry.yulingong_host
        self.runs = self.registry.yulingong_runs
        self.cs = []
        self.terrains = []
        self.events = []
        portal = lambda *args, **kwargs: Portal(*args, **dict(kwargs, start_http=False))
        with patch('native_dungeon_portal.Portal', side_effect=portal):
            for role in (first, second):
                server, client = socket.socketpair()
                self.addCleanup(server.close)
                self.addCleanup(client.close)
                terrain = TerrainBridge()
                c = create_career_handlers(fixture.CANDIDATE,
                    lambda event, **fields: self.events.append((event, fields)),
                    terrain=terrain, team_registry=self.registry)[0]
                c.connection = server
                self.addCleanup(c.close)
                self.f.login(c)
                self.f.select(c, role)
                mid = c.travel.location['map_id']
                loaded = struct.pack('>IIIIQI3I', 40, 0xd47, 0, 1,
                                     role['actor_id'], 0xd47, mid, 0, 0)
                packets = c.handle_request(0xd47, loaded)
                self.assertTrue(c.scene_ready, [hex(fixture.op(packet)) for packet in packets])
                self.assertIs(type(c.team), RaidTeam)
                c.team._publish()
                self.cs.append(c)
                self.terrains.append(terrain)
        self.leader, self.other = self.cs
        self.team_id = self.registry.create(self.leader.team.lease)
        invite = self.registry.invite(self.leader.team.lease, self.other.role['actor_id'])
        self.registry.answer(self.other.team.lease, invite, True)

    def raw(self, actor=None, *, route=1, double=0, training=0):
        actor = self.leader.role['actor_id'] if actor is None else actor
        body = struct.pack('>4iB', route, 0, 0, double, training)
        return struct.pack('>IIIIQI', 28 + len(body), wire.CHALLENGE, 0, 7,
                           actor, wire.CHALLENGE) + body

    def start(self, **kwargs):
        return self.host.command(self.leader, dict(operation='start',
            request_id='a' * 32, raw=self.raw(**kwargs)))

    def agree(self, token):
        for c in self.cs:
            result = self.host.command(c, dict(operation='answer', token=token, accepted=True))
        self.assertEqual(result['phase'], 'ready')
        return self.host.ready(self.leader, token)

    def snapshot(self):
        return [(copy.deepcopy(c.active[2].store.state), c.active[2].store.path.read_bytes())
                for c in self.cs]

    def assert_unchanged(self, before):
        for c, (state, raw) in zip(self.cs, before):
            self.assertEqual(c.active[2].store.state, state)
            self.assertEqual(c.active[2].store.path.read_bytes(), raw)

    def seed_master(self, c, route):
        store = c.active[2].store
        proposed = copy.deepcopy(store.state)
        ensure(proposed.travel)['cleared_nodes'] = [campaign_nodes(route)[1]]
        store._commit(proposed)

    def test_actual_connection_commands_and_review_never_enter_or_commit(self):
        before = self.snapshot()
        with ExitStack() as stack:
            for c in self.cs:
                stack.enter_context(patch.object(c.active[2].store, '_commit',
                                                 side_effect=AssertionError('no commit')))
                stack.enter_context(patch.object(c.yulingong, '_enter',
                                                 side_effect=AssertionError('no admission')))
                stack.enter_context(patch.object(c.travel, 'change_instance',
                                                 side_effect=AssertionError('no scene')))
            started = self.start()
            self.assertEqual(started['answers'], {})
            self.assertEqual(self.host.command(self.other, {'operation': 'poll'}), (started,))
            with self.assertRaises(TeamRejected):
                self.host.ready(self.leader, started['token'])
            review = self.agree(started['token'])
            self.assertIsInstance(review, AdmissionReview)
            self.assertEqual(self.host.revalidate(self.leader, review), review)
            self.assertIs(review.members[0].store, self.leader.active[2].store)
            self.assertIs(review.members[1].lease, self.other.team.lease)
            view = self.host.command(self.other, dict(operation='status', token=started['token']))
            self.assertEqual(view['phase'], 'ready')
        self.assert_unchanged(before)
        self.assertTrue(all(c.shared_npc is None for c in self.cs))

    def test_same_connection_command_and_answer_retry_are_idempotent(self):
        first = self.start()
        self.now += 3
        self.assertEqual(self.start(), first)
        command = dict(operation='answer', token=first['token'], accepted=True)
        result = self.host.command(self.other, command)
        self.assertEqual(self.host.command(self.other, command), result)
        self.assertEqual(result['phase'], 'waiting')

    def test_real_leader_and_native_request_actor_are_required(self):
        with self.assertRaises(TeamRejected):
            self.host.command(self.other, dict(operation='start', request_id='a' * 32,
                raw=self.raw(self.other.role['actor_id'])))
        with self.assertRaises(ValueError):
            self.start(actor=self.other.role['actor_id'])
        token = self.start()['token']
        self.agree(token)
        with self.assertRaises(TeamRejected):
            self.host.ready(self.other, token)

    def test_difficulty_comes_from_real_stores_not_character_level_or_command(self):
        self.seed_master(self.leader, 2)
        first = self.start()
        self.assertEqual(first['difficulties'], {self.leader.role['actor_id']: 3,
                                               self.other.role['actor_id']: 1})
        self.host.answer(self.other, first['token'], False)
        self.seed_master(self.leader, 3)
        with self.assertRaisesRegex(TeamRejected, '难度差'):
            self.host.start(self.leader, 'b' * 32, self.raw())
        with self.assertRaises(ValueError):
            self.host.command(self.leader, dict(operation='start', request_id='c' * 32,
                raw=self.raw(), difficulties={self.leader.team.lease.token: 1}))

    def test_review_rejects_later_store_commit_and_keeps_confirmation_nonconsuming(self):
        token = self.start()['token']
        old = self.agree(token)
        store = self.other.active[2].store
        draft = copy.deepcopy(store.state)
        draft.wallets['native_money_27'] = draft.wallets.get('native_money_27', 0) + 1
        store._commit(draft)
        with self.assertRaisesRegex(TeamRejected, '存档版本'):
            self.host.revalidate(self.leader, old)
        fresh = self.host.ready(self.leader, token)
        self.assertNotEqual(fresh.members[1].persisted_sha256, old.members[1].persisted_sha256)
        self.assertEqual(self.host.revalidate(self.leader, fresh), fresh)

    def test_changed_actual_qualification_requires_new_confirmation(self):
        token = self.start()['token']
        self.agree(token)
        self.seed_master(self.other, 1)
        with self.assertRaisesRegex(TeamRejected, '难度资格'):
            self.host.ready(self.leader, token)

    def test_revision_refusal_and_deadline_invalidate_existing_review(self):
        token = self.start()['token']
        review = self.agree(token)
        self.registry.change_type(self.leader.team.lease, 2)
        with self.assertRaises(TeamRejected):
            self.host.revalidate(self.leader, review)
        self.assertEqual(self.host.status(self.leader, token)['reason'], 'roster_changed')
        second = self.host.start(self.leader, 'b' * 32, self.raw())
        review = self.agree(second['token'])
        self.host.answer(self.other, second['token'], False)
        with self.assertRaises(TeamRejected):
            self.host.revalidate(self.leader, review)
        third = self.host.start(self.leader, 'c' * 32, self.raw())
        review = self.agree(third['token'])
        self.now = review.ticket.deadline
        with self.assertRaises(TeamRejected):
            self.host.revalidate(self.leader, review)
        self.assertEqual(self.host.status(self.leader, third['token'])['reason'], 'timeout')

    def test_review_cannot_substitute_equal_value_forged_lease_or_request(self):
        review = self.agree(self.start()['token'])
        lease = self.other.team.lease
        forged = PeerLease(lease.actor, lease.token, lease.owner_thread)
        for ticket in (replace(review.ticket, leases=(self.leader.team.lease, forged)),
                       replace(review.ticket, raw=b'replaced')):
            with self.subTest(ticket=ticket), self.assertRaises(TeamRejected):
                self.host.revalidate(self.leader, replace(review, ticket=ticket))
        with self.assertRaises(ValueError):
            self.host.revalidate(self.leader, {'token': review.ticket.token})

    def test_actual_session_connection_registry_and_store_bindings_are_checked(self):
        first = self.start()
        before = self.leader.session_nonce
        self.leader.session_nonce = 'stale-session'
        with self.assertRaises(TeamRejected):
            self.host.status(self.leader, first['token'])
        self.leader.session_nonce = before
        with self.assertRaises(TeamRejected):
            TeamHost(Registry()).status(self.leader, first['token'])
        connection = self.leader.connection
        self.leader.connection = self.other.connection
        with self.assertRaises(TeamRejected):
            self.host.status(self.leader, first['token'])
        self.leader.connection = connection
        peer = self.registry.peers[self.other.team.lease.token]
        bound = peer.social_store
        peer.social_store = None  # 仅夹具故障注入；生产适配不写Registry。
        with self.assertRaisesRegex(TeamRejected, 'Store绑定'):
            self.host.ready(self.leader, first['token'])
        peer.social_store = bound

    def test_foreign_socket_thread_cannot_answer_for_real_coordinator(self):
        token = self.start()['token']
        errors = []
        def answer():
            try:
                self.host.answer(self.other, token, True)
            except ValueError as error:
                errors.append(error)
        worker = threading.Thread(target=answer)
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], TeamRejected)
        self.assertEqual(self.host.status(self.leader, token)['answers'], {})

    def test_command_shape_and_known_native_mode_validation(self):
        for command in (None, {}, {'operation': 'ready', 'token': 'x'},
                        {'operation': 'answer', 'token': 'x', 'accepted': True, 'actor': 1}):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.host.command(self.leader, command)
        for fields in ({'double': 2}, {'double': 1, 'training': 1},
                       {'training': 2}, {'route': 999999}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.start(**fields)
        self.assertEqual(self.host.expire(), ())
        self.assertEqual(len(self.host.confirmations._records), 0)

    def test_native_skill_damage_uses_registry_team_runs_and_mirrors_both_real_stores(self):
        def gm(c, operation, request_id, **fields):
            result, _ = c.gm.yulingong_action(dict(action='yulingong_team',
                operation=operation, **fields), request_id)
            return result['team_result']

        for terrain in self.terrains:
            def send(message, terrain=terrain):
                if message['type'] != 'npc_height_query':
                    return
                query = message['payload']
                self.assertTrue(terrain.receive(dict(kind='npc_height_result',
                    request_id=query['request_id'], scene=query['scene'],
                    actor=query['actor'], map_id=query['map_id'],
                    points=[dict(point, ok=True, wire_z=500, physical_z=1000, z_factor=2)
                            for point in query['points']])))
            terrain.bind(send)

        started = gm(self.leader, 'start', '1' * 32, level=1, camp_pos=1,
                      node_pos=1, double_drop=0, training=False)
        token = started['token']
        for c in self.cs:
            gm(c, 'answer', '2' * 32 if c is self.leader else '3' * 32,
               token=token, accepted=True)
        self.assertEqual(self.host.status(self.leader, token)['phase'], 'ready')
        for c in self.cs:
            self.assertEqual(gm(c, 'prepare', '4' * 32 if c is self.leader else '5' * 32,
                                token=token)['phase'], 'preparing')
        self.assertEqual(gm(self.leader, 'admit', '6' * 32, token=token)['phase'], 'loading')

        for sequence, c in enumerate(self.cs, 10):
            c.sync_yulingong_team_scene(force=True)
            context = c.active[2].store.state.travel['instance']
            loaded = struct.pack('>IIIIQI3I', 40, 0xd47, 0, sequence,
                c.role['actor_id'], 0xd47, context['map_id'], 0, 0)
            c.handle_request(0xd47, loaded)
            c.team._publish()
        contexts = [c.active[2].store.state.travel['instance'] for c in self.cs]
        self.assertEqual([context['phase'] for context in contexts], ['active', 'active'])
        self.assertEqual(contexts[0]['id'], contexts[1]['id'])
        for c in self.cs:
            c.sync_yulingong_team_scene(force=True)

        for c, terrain in zip(self.cs, self.terrains):
            context = c.active[2].store.state.travel['instance']
            runtime = c.yulingong_dungeon
            row = next(row for row in game.battle_rows(context) if row['wave'] == 0)
            terrain.receive(dict(kind='npc_player_sample', scene=c.npcs.scene,
                actor=str(c.role['actor_id']), map_id=context['map_id'],
                position=[row['position']['x'] - 100, row['position']['y'], 500, 0],
                physical_position=[row['position']['x'] - 100, row['position']['y'], 1000], z_factor=2))
            runtime.poll_replies()
            runtime.poll_replies()
            self.assertTrue(runtime.dungeon_units)

        leader_runtime = self.leader.yulingong_dungeon
        target = next(iter(leader_runtime.dungeon_units.values()))
        actor = target['actor']
        before_hp = target['hp'][0]
        target_position = target['physical']
        self.terrains[0].receive(dict(kind='npc_player_sample',
            scene=self.leader.npcs.scene, actor=str(self.leader.role['actor_id']),
            map_id=leader_runtime.context['map_id'],
            position=[target_position[0] - 100, target_position[1], 500, target_position[3]],
            physical_position=[target_position[0] - 100, target_position[1], target_position[2]], z_factor=2))
        request = cast_request(17100001, 901, actor, actor=self.leader.role['actor_id'])
        self.leader.handle_request(0x172, request)
        self.assertIn((17100001, 901), leader_runtime.casts)
        entry = self.leader.active[0].entry_skills
        if delay := entry.next_paid_phase_delay(include_due=True):
            time.sleep(delay)
        self.leader.poll_replies()
        self.assertTrue(any(event == 'dungeon_player_hit' and fields['spell'] == 17100001
                            for event, fields in self.events), self.events[-12:])
        after = [c.active[2].store.state.travel['instance'] for c in self.cs]
        self.assertLess(after[0]['hp'][str(actor)][0], before_hp, self.events[-12:])
        self.assertEqual(after[0]['hp'], after[1]['hp'])
        self.assertEqual(after[0]['dead'], after[1]['dead'])
        self.assertTrue(all(c.active[2].store.path.read_bytes() for c in self.cs))

        peer_runtime = self.other.yulingong_dungeon
        peer_packets = peer_runtime.poll_replies()
        self.assertEqual(peer_runtime.dungeon_units[actor]['hp'],
                         tuple(after[1]['hp'][str(actor)]))
        self.assertTrue(any(fixture.op(packet) == 0xda3 for packet in peer_packets))
        self.assertEqual(self.registry.yulingong_runs.binding(self.leader), (token,))

        persisted = [c.active[2].store.path.read_bytes() for c in self.cs]
        saved_entries = [saved_team_entry(c.active[2].store) for c in self.cs]
        self.assertTrue(all(entry is not None and entry[0] == token for entry in saved_entries))
        self.assertEqual(saved_entries[0][1], saved_entries[1][1])
        self.registry.yulingong_host = TeamHost(self.registry)
        self.registry.yulingong_runs = TeamRuns(self.registry.yulingong_host)
        stale_scene = leader_runtime.scene_loaded(after[0]['map_id'])
        self.assertFalse(leader_runtime.active())
        self.assertEqual([c.active[2].store.path.read_bytes() for c in self.cs], persisted)
        self.assertTrue(any(fixture.op(packet) == 0x1343 for packet in stale_scene))


if __name__ == '__main__':
    unittest.main()
