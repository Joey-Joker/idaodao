"""真实照性事务在旧延迟队列中提交失败后，旧尾部先于后来请求恢复。

只在调度边界预置实际请求队列，spy实际dispatch记录次序；资格、商城与照性均走生产代码。
有鱼分支使用真实socketpair、RaidTeam、Casts和Owner，不替换0x6dc6或资格返回值。
"""
from pathlib import Path
import shutil
import socket
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from career_session import create_career_handlers
from fashion_youyu_cast import Casts
from fashion_youyu_peers import Peers
import native_inventory_store
from native_raid_team import Registry, RaidTeam
from native_local_server import LocalServer, ReplaySession, wire as socket_wire
from native_role_face import CHANGE_GENDER, CHANGE_GENDER_RESULT, REJECTED
from npc_terrain import TerrainBridge
from static import test_career_session_integration as role_fixtures
from static import test_native_mall as mall_fixtures
from static.mall.test_mall_gender_change_supported_session_20261127 import (
    PILL, SupportedGenderSessionFixture)


class SocketGenderSessionFixture(SupportedGenderSessionFixture):
    def open_session(self, role):
        shutil.copyfile(ROOT / 'offline_world_mob_rules.json', self.root / 'offline_world_mob_rules.json')
        terrain = TerrainBridge(clock=lambda: self.bridge_time[0])
        terrain.bind(self.bridge_messages.append)
        registry = Registry(clock=lambda: self.bridge_time[0])
        casts = Casts(Peers(registry))
        server, client = socket.socketpair()
        self.check.addCleanup(client.close)
        self.check.addCleanup(server.close)
        session = create_career_handlers(
            role_fixtures.CANDIDATE, lambda *a, **kw: self.events.append((a, kw)),
            terrain=terrain, team_registry=registry, youyu_casts=casts,
            partner_record_projection=role_fixtures.partner_record_projection)[0]
        self.check.addCleanup(session.close)
        session.bind_connection(server)
        client.settimeout(2)
        self.transport = server, client, ReplaySession(role_fixtures.CANDIDATE, [session])
        self.deliver(session.handle_request(0x2e4, role_fixtures.captured(0x2e4, 1)))
        self.selection_packets = self.case.select(session, role)
        self.deliver(self.selection_packets)
        mid = session.travel.location['map_id']
        self.ready_packets = session.handle_request(
            0xd47, self.wire(0xd47, struct.pack('>III', mid, 0, 0), actor=role['actor_id']))
        self.deliver(self.ready_packets)
        self.check.assertTrue(session.scene_ready)
        self.check.assertIs(type(session.team), RaidTeam)
        self.check.assertEqual(session.team.own_membership()[0], 0)
        casts.bind_session(session)
        self.check.assertIsNotNone(session.fashion_youyu)
        return session, terrain

    def deliver(self, packets):
        server, client, replay = self.transport
        for packet in packets:
            # 保留原始bytes子类交付，真实socket写成功后由ReplaySession转发response_sent。
            expected = socket_wire(packet)
            LocalServer._send_response(None, server, packet, replay)
            received = bytearray()
            while len(received) < len(expected):
                received.extend(client.recv(len(expected) - len(received)))
            self.check.assertEqual(bytes(received), expected)

    def buy(self, *args, **kwargs):
        handle = self.session.handle_request

        def delivered(mid, inner):
            replies = handle(mid, inner)
            self.deliver(replies)
            return replies

        with patch.object(self.session, 'handle_request', side_effect=delivered):
            return super().buy(*args, **kwargs)

    def drain(self):
        packets = []
        for packet in self.session.iter_replies():
            self.deliver([packet])
            packets.append(packet)
        return packets


class GenderChangeDeferredSchedulerTests(unittest.TestCase):
    def test_old_shared_player_youyu_tails_precede_new_gender_queue_after_real_journal_recovery(self):
        for name in ('_shared_npc_requests', '_player_requests', '_youyu_requests'):
            with self.subTest(old_queue=name):
                self.queue_chain(name)

    def queue_chain(self, name):
        f = SocketGenderSessionFixture(self)
        f.buy(2796)
        self.assertIsNone(f.session.gender_change_issue())
        old_gender, = struct.unpack_from('>i', f.initial)
        new_gender, = struct.unpack_from('>i', f.target)
        raw = f.gender_request(tick=201)
        old_buy = mall_fixtures.request([(256, 1, 6800, 0)], tick=202, actor=f.actor)
        new_buy = mall_fixtures.request([(256, 1, 6800, 0)], tick=203, actor=f.actor)
        queue = getattr(f.session, name)
        self.assertFalse(queue)
        # 明确的调度边界：已有队列内容，不宣称复现导致旧队列阻塞的玩法。
        queue.extend(((CHANGE_GENDER, raw), (0x3a6b, old_buy)))
        trace = []
        dispatch = f.session._dispatch_request

        def observed(mid, inner):
            trace.append((inner, f.session.profile['_role_gender']))
            return dispatch(mid, inner)

        replace = native_inventory_store.atomic_replace

        def fail_inventory(source, target):
            if Path(target) == f.store.path:
                raise OSError('explicit old-queue gender inventory failure fixture')
            return replace(source, target)

        wallets = dict(f.store.state.wallets)
        with patch.object(f.session, '_dispatch_request', side_effect=observed):
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_inventory):
                replies = f.drain()
                self.assertFalse(any(role_fixtures.op(p) in (CHANGE_GENDER_RESULT, 0x3a6c) for p in replies))
                self.assertEqual(trace, [(raw, old_gender)])
                self.assertIsNotNone(f.session.roles.face.gender_delivery)
                self.assertEqual(list(queue), [(0x3a6b, old_buy)])
                saved = f.saved()
                self.assertEqual(f.session.handle_request(0x3a6b, new_buy), [])
                self.assertEqual(list(f.session._gender_requests), [(0x3a6b, new_buy)])
                for _ in range(2):
                    self.assertEqual(f.drain(), [])
                self.assertEqual(trace, [(raw, old_gender)])
                self.assertEqual(f.saved(), saved)
                self.assertEqual(f.store.state.wallets, wallets)
            expiry = f.deadline_epoch()
            replies = f.drain()
            self.assertEqual(trace, [(raw, old_gender), (old_buy, new_gender), (new_buy, new_gender)])
            self.assertFalse(queue)
            self.assertFalse(f.session._gender_requests)
            self.assertIsNone(f.session.roles.face.gender_delivery)
        f.assert_projected(replies)
        opcodes = [role_fixtures.op(p) for p in replies]
        purchases = [index for index, opcode in enumerate(opcodes) if opcode == 0x3a6c]
        self.assertEqual(len(purchases), 2)
        self.assertLess(opcodes.index(CHANGE_GENDER_RESULT), opcodes.index(0x515))
        self.assertLess(opcodes.index(0x515), purchases[0])
        self.assertLess(purchases[0], purchases[1])
        for index in purchases:
            self.assertEqual(struct.unpack_from('>i', replies[index], 12)[0], 0)
        wallets['points'] -= 13600
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertEqual(f.count(), 0)
        self.assertEqual(sum(item.count for item in f.store.state.items if item.template_id == 30106010), 2)
        saved = f.saved()
        for mid, packet in ((0x3a6b, old_buy), (0x3a6b, new_buy), (CHANGE_GENDER, raw)):
            f.deliver(f.session.handle_request(mid, packet))
            self.assertEqual(f.saved(), saved)
        f.drain()
        self.assertEqual(f.saved(), saved)
        f.cold_login()
        f.assert_projected()
        self.assertEqual(f.count(), 0)
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)
        f.eligible()
        saved = f.saved()
        replies = f.session.handle_request(CHANGE_GENDER, raw)
        f.deliver(replies)
        self.assertEqual(f.gender_result(replies)[1], REJECTED)
        self.assertEqual(f.saved(), saved)
        self.assertEqual(f.store.state.ready_at[PILL], saved[2].ready_at[PILL])

    def test_selecting_another_real_role_clears_old_gender_queue_tail(self):
        from build_create_role_probe import cs

        f = SocketGenderSessionFixture(self)
        f.buy(2796)
        session = f.session
        body = struct.pack('>I', f.case.uid) + cs('队列选角乙'.encode()) + f.initial
        body += struct.pack('>ii', 0, 2) + bytes(8)
        before = len(session.roles.roles)
        f.deliver(session.handle_request(0x2f8, role_fixtures.request(0x2f8, body)))
        self.assertEqual(len(session.roles.roles), before + 1)
        other = session.roles.roles[-1]
        self.assertNotEqual(other['actor_id'], f.actor)
        select = role_fixtures.request(0x320, struct.pack('>IQ', f.case.uid, other['actor_id']) + cs(b'') + bytes(8))
        old_buy = mall_fixtures.request([(256, 1, 6800, 0)], tick=220, actor=f.actor)
        old_store = f.store
        old_bytes = old_store.path.read_bytes()
        session._gender_requests.extend(((0x320, select), (0x3a6b, old_buy)))
        with patch.object(session, '_dispatch_request', wraps=session._dispatch_request) as dispatch:
            replies = f.drain()
        self.assertEqual(session.role['actor_id'], other['actor_id'])
        self.assertFalse(session._gender_requests)
        self.assertEqual([call.args[1] for call in dispatch.call_args_list], [select])
        self.assertFalse(any(role_fixtures.op(p) == 0x3a6c for p in replies))
        self.assertTrue(any(role_fixtures.op(p) == 0x3fd for p in replies))
        self.assertEqual(old_store.path.read_bytes(), old_bytes)
        self.assertEqual({key: session.active[2].store.state.wallets[key]
                          for key in ('points', 'bound_points', 'score')},
                         dict(points=1000000, bound_points=1000000, score=1000000))
        self.assertFalse(session.active[2].store.state.receipts)


if __name__ == '__main__':
    unittest.main(verbosity=2)
