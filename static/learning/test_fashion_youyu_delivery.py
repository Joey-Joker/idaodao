"""两条真实临时socket验证已提交START/DEFAULT的所属连接与发送回执。"""
from pathlib import Path
import socket,sys,threading,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
from test_fashion_youyu_cast import YouyuCastTests
from fashion_youyu_delivery import Packet
from native_raid_team import TeamRejected
from types import SimpleNamespace
from career_session import create_career_handlers
from native_local_server import ReplaySession,LocalServer


class YouyuDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):YouyuCastTests.setUpClass()

    def setUp(self):
        self.f=YouyuCastTests();self.f.setUp();self.addCleanup(self.f.doCleanups)

    def committed(self):
        f=self.f;f.ready()
        return f.poll(f.a),f.poll(f.b)

    def send(self,owner,packets):
        for packet in packets:
            self.assertIs(type(packet),Packet)
            self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packet)))
            self.assertEqual(owner.receive(),bytes(packet))

    def no_packet(self,owner):
        owner.client.settimeout(.02)
        try:
            with self.assertRaises(socket.timeout):owner.client.recv(1)
        finally:owner.client.settimeout(1)

    def send_retired_state(self,owner,packets):
        for packet in packets:
            if bytes(packet)==packet.ticket.publication.ack:
                self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packet)))
                self.no_packet(owner)
            else:self.send(owner,[packet])

    def coordinator(self,owner):
        from achievement_entities import ExplorationEntities
        from native_achievements import Achievements
        from native_ranking_snapshots import snapshots_for
        from native_social import NativeSocial

        with patch('career_session.Roles',return_value=SimpleNamespace()):
            c=create_career_handlers(CORE/'player_speed_candidate.dat',lambda *a,**k:None)[0]
        c.__dict__.update(vars(owner.speed_owner.c));c.fashion_youyu=owner.tx
        c.active.extend((object(),owner.speed_owner))
        c.social=NativeSocial(c.active[2],c.role,lambda *a,**k:None,team_registry=self.f.registry)
        c.ranking=snapshots_for(c.roles.store.parent)
        c.npcs.clock=owner.speed_owner.store.mono_clock
        c.achievements=Achievements(c,lambda *a,**k:None)
        c.achievements.entities=ExplorationEntities(c,lambda *a,**k:None)
        owner.speed_owner.c=c
        return c

    def default(self):
        f=self.f;packet=f.a.call(f.a.e._next_entry_phase)[0]
        self.assertTrue(f.a.call(lambda:f.a.tx.accept(packet)))
        self.assertFalse(f.a.call(lambda:f.a.tx.accept(packet)))
        return packet

    def test_root_and_unique_default_reach_each_actual_socket_without_second_writer(self):
        f=self.f;before=f.bytes();a,b=self.committed()
        self.send(f.a,a.packets);self.send(f.b,b.packets)
        default=self.default()
        for owner in(f.a,f.b):
            packets=owner.call(owner.tx.delivery_replies);self.assertEqual([bytes(p)for p in packets],[default])
            self.send(owner,packets)
            self.assertEqual(owner.call(owner.tx.delivery_replies),[])
            self.assertTrue(owner.call(lambda:owner.tx.send_owned_response(owner.server,packets[0])))
            self.no_packet(owner)
        self.assertEqual(f.bytes(),before)

    def test_target_default_waits_for_its_whole_committed_effect_and_start_batch(self):
        f=self.f;a,b=self.committed();self.send(f.a,a.packets);default=self.default()
        self.assertEqual(f.b.call(f.b.tx.delivery_replies),list(b.packets))
        self.send(f.b,b.packets[:-1]);self.assertEqual(f.b.call(f.b.tx.delivery_replies),list(b.packets[-1:]))
        self.send(f.b,b.packets[-1:]);queued=f.b.call(f.b.tx.delivery_replies)
        self.assertEqual([bytes(p)for p in queued],[default]);self.send(f.b,queued)

    def test_failed_socket_write_keeps_receipt_and_same_frame_can_retry_once(self):
        f=self.f;a,b=self.committed();self.send(f.a,a.packets);self.send(f.b,b.packets);self.default()
        packet=f.b.call(f.b.tx.delivery_replies)[0];sent=f.b.tx.manager.delivery.publications[packet.ticket.publication.token].phase
        with patch.object(socket.socket,'sendall',side_effect=OSError('actual write failed')):
            with self.assertRaises(OSError):f.b.call(lambda:f.b.tx.send_owned_response(f.b.server,packet))
        self.assertIs(sent[f.b.lease.token],packet)
        self.send(f.b,[packet]);self.assertFalse(sent[f.b.lease.token])

    def test_other_owner_socket_and_foreign_thread_cannot_write(self):
        f=self.f;a,b=self.committed();packet=b.packets[0]
        with self.assertRaises(TeamRejected):f.b.tx.send_owned_response(f.b.server,packet)
        with self.assertRaises(TeamRejected):f.b.call(lambda:f.b.tx.send_owned_response(f.a.server,packet))
        self.no_packet(f.a);self.no_packet(f.b)

    def test_source_new_action_retires_queued_default_and_stale_owned_packet_is_consumed(self):
        f=self.f;a,b=self.committed();self.send(f.a,a.packets);self.send(f.b,b.packets);self.default()
        packet=f.b.call(f.b.tx.delivery_replies)[0]
        f.a.call(lambda:f.a.tx.run_gameplay(f.a.e.cancel,'other_accepted_cast'))
        self.assertEqual(f.b.call(f.b.tx.delivery_replies),[])
        self.assertTrue(f.b.call(lambda:f.b.tx.send_owned_response(f.b.server,packet)))
        self.no_packet(f.b)

    def test_close_before_target_delivery_preserves_committed_state_and_discards_only_old_start(self):
        f=self.f;a,b=self.committed();f.a.call(f.a.tx.close)
        self.send_retired_state(f.b,b.packets)
        self.assertEqual(set(f.b.e.state['buffs'][str(f.b.actor)]),{'401276','401277','401279','401280'})
        self.assertEqual(f.casts.delivery.publications,{})

    def test_committed_private_feedback_does_not_recheck_pre_writer_freshness(self):
        f=self.f;f.private();f.ready();commit=f.a.speed_owner._commit
        def slow(draft):commit(draft);f.now+=2
        with patch.object(f.a.speed_owner,'_commit',side_effect=slow):a=f.poll(f.a)
        b=f.poll(f.b)
        self.assertGreater(f.now-100,1)
        for owner,result in((f.a,a),(f.b,b)):
            with patch.object(owner.tx.tx,'context',side_effect=ValueError('old native sample expired during I/O')):
                self.send(owner,result.packets)

    def test_lazy_iterator_steps_are_gated_and_same_iterator_survives_a_reservation(self):
        f=self.f;calls=[]
        def replies():
            calls.append('first');yield b'first'
            calls.append('second');yield b'second'
        iterator=replies();steps=f.a.tx.run_steps(iterator)
        self.assertEqual(f.a.call(lambda:next(steps)),b'first');self.assertEqual(calls,['first'])
        f.cast();self.assertEqual(f.a.call(lambda:list(steps)),[]);self.assertEqual(calls,['first'])
        f.a.call(f.a.tx.close);f.poll(f.b)
        self.assertEqual(f.a.call(lambda:list(f.a.tx.run_steps(iterator))),[b'second'])
        self.assertEqual(calls,['first','second'])

    def test_actual_replay_session_and_coordinator_use_owned_socket_path_and_never_fallback_stale_packet(self):
        f=self.f;c=self.coordinator(f.a);session=ReplaySession(CORE/'player_speed_candidate.dat',[c])
        a,b=self.committed()
        for packet in a.packets:
            f.a.call(lambda:LocalServer._send_response(None,f.a.server,packet,session))
            self.assertEqual(f.a.receive(),bytes(packet))
        packet=a.packets[-1]
        f.a.call(lambda:c._close_youyu('role_changed'))
        self.assertIsNone(c.fashion_youyu)
        f.a.call(lambda:LocalServer._send_response(None,f.a.server,packet,session))
        self.no_packet(f.a)

    def test_actual_coordinator_clears_pending_transaction_before_role_fields(self):
        f=self.f;c=self.coordinator(f.a);f.cast();old=f.a.e.state
        f.a.call(c.clear_role)
        self.assertIsNone(c.fashion_youyu);self.assertEqual(c.active,[])
        self.assertEqual(f.poll(f.b).status,'aborted')
        self.assertIs(f.a.e.state,old);self.assertEqual(f.casts.frames,{})

    def test_source_new_action_does_not_erase_target_committed_buff_and_speed_feedback(self):
        f=self.f;a,b=self.committed();self.send(f.a,a.packets)
        f.a.call(lambda:f.a.tx.run_gameplay(f.a.e.cancel,'other_accepted_cast'))
        self.send_retired_state(f.b,b.packets)
        self.assertEqual(f.casts.delivery.publications,{})

    def test_native_freshness_loss_during_source_poll_keeps_both_committed_state_outboxes(self):
        f=self.f;a,b=self.committed()
        with patch.object(f.a.tx.tx,'context',side_effect=ValueError('native sample unavailable after successful commit')):
            queued=f.a.call(f.a.tx.delivery_replies)
        self.assertEqual(queued,list(a.packets))
        self.send_retired_state(f.a,queued);self.send_retired_state(f.b,b.packets)
        self.assertEqual(f.casts.delivery.publications,{})

    def test_ordinary_mutation_waits_for_own_committed_feedback_to_reach_socket(self):
        f=self.f;a,b=self.committed();calls=[]
        with self.assertRaisesRegex(ValueError,'feedback pending'):
            f.a.call(lambda:f.a.tx.run_gameplay(calls.append,'mutation'))
        self.assertEqual(calls,[]);self.send(f.a,a.packets)
        f.a.call(lambda:f.a.tx.run_gameplay(calls.append,'mutation'))
        self.assertEqual(calls,['mutation'])

    def test_unregistered_source_keeps_target_committed_state_and_reclaims_publication(self):
        f=self.f;a,b=self.committed();f.a.call(lambda:f.registry.unregister(f.a.lease))
        self.assertEqual(f.b.call(f.b.tx.delivery_replies),list(b.packets))
        self.send_retired_state(f.b,b.packets)
        self.assertEqual(f.casts.delivery.publications,{})


if __name__=='__main__':unittest.main()
