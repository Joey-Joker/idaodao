"""Actual loopback endpoint ownership; no game process or formal save writes."""
from pathlib import Path
import socket,sys,threading,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_terrain_routes import TerrainRoutes
from npc_terrain import TerrainBridge


class TerrainRoutesTests(unittest.TestCase):
    def setUp(self):
        self.listener=socket.socket();self.listener.bind(('127.0.0.1',0));self.listener.listen()
        self.addCleanup(self.listener.close)
        self.routes=TerrainRoutes(self.listener.getsockname()[1]);self.addCleanup(self.routes.close)
        self.a=[];self.b=[]
        self.routes.register_source('a',101,self.a.append);self.routes.register_source('b',202,self.b.append)

    def pair(self):
        client=socket.create_connection(self.listener.getsockname(),timeout=2)
        server,_=self.listener.accept();self.addCleanup(server.close);self.addCleanup(client.close)
        return client,server

    def proof(self,client,*,token='a',sequence=1,handle='0x123',kind='native_connection_endpoint',**changes):
        payload=dict(kind=kind,pid={'a':101,'b':202}[token],sequence=sequence,socket=handle,
                     host='127.0.0.1',port=client.getsockname()[1],server_port=self.routes.port)
        payload.update(changes)
        return dict(type='send',payload=payload)

    def send_sample(self,token,*,scene='s1',actor=123,x=12):
        return self.routes.receive(token,dict(type='send',payload=dict(kind='npc_player_sample',
            scene=scene,actor=str(actor),map_id=10001,position=[x,20,30,0],
            physical_position=[x,20,60],z_factor=2)))

    def confirm(self,token='a',*,kind='native_connection_confirmed'):
        sent={'a':self.a,'b':self.b}[token]
        probe=next(p for p in reversed(sent)if p['type']=='native_connection_probe')
        return self.routes.receive(token,dict(type='send',payload=dict(probe['payload'],kind=kind)))

    def connected(self,token='a',scene='s1',actor=123):
        client,server=self.pair();bridge=self.routes.new_bridge()
        bridge.activate(scene,actor,10001);bridge.bind_connection(server)
        self.assertTrue(self.routes.receive(token,self.proof(client,token=token)))
        self.assertTrue(self.confirm(token))
        self.addCleanup(bridge.close_connection,server)
        return client,server,bridge

    def test_proof_before_accept_and_desired_context_delivered_after_match(self):
        client,server=self.pair()
        self.assertTrue(self.routes.receive('a',self.proof(client)))
        bridge=self.routes.new_bridge();self.assertIsInstance(bridge,TerrainBridge)
        self.assertFalse(bridge.activate('s1',123,10001));self.assertEqual(self.a,[])
        bridge.bind_connection(server);self.addCleanup(bridge.close_connection,server)
        self.assertIsNone(bridge.sender);self.assertTrue(self.confirm())
        self.assertEqual(self.a[-1],dict(type='npc_scene_context',payload=dict(scene='s1',actor='123',map_id=10001)))
        self.assertTrue(self.send_sample('a'))
        self.assertEqual(bridge.player_sample('s1',123,10001)['position'],[12,20,30,0])

    def test_two_sources_have_separate_context_and_samples(self):
        _,_,a=self.connected();_,_,b=self.connected('b','s2',456)
        self.assertTrue(self.send_sample('a',x=10));self.assertTrue(self.send_sample('b',scene='s2',actor=456,x=77))
        self.assertEqual(a.player_sample('s1',123,10001)['position'][0],10)
        self.assertEqual(b.player_sample('s2',456,10001)['position'][0],77)
        self.assertFalse(self.send_sample('a',scene='s2',actor=456,x=99))
        self.assertEqual(b.player_sample('s2',456,10001)['position'][0],77)
        self.assertIsNone(a.player_sample('s2',456,10001))

    def test_unmatched_bridge_never_borrows_another_source(self):
        self.connected();_,server=self.pair();b=self.routes.new_bridge()
        b.activate('s1',123,10001);b.bind_connection(server);self.addCleanup(b.close_connection,server)
        self.send_sample('a');self.assertIsNone(b.player_sample('s1',123,10001));self.assertIsNone(b.sender)

    def test_payload_source_cannot_override_owned_callback_token(self):
        client,server=self.pair();bridge=self.routes.new_bridge();bridge.bind_connection(server)
        self.addCleanup(bridge.close_connection,server)
        proof=self.proof(client);proof['payload']['source']='a'
        self.assertFalse(self.routes.receive('b',proof));self.assertFalse(self.routes.receive('unknown',proof))
        self.assertIsNone(bridge.sender)

    def test_malformed_proofs_and_foreign_server_endpoint_rejected(self):
        client,_=self.pair()
        for changes in(dict(pid=True),dict(pid=202),dict(port=True),dict(port=0),dict(port=65536),
                       dict(sequence=True),dict(sequence=0),dict(sequence=2**53),dict(socket='123'),
                       dict(host='0.0.0.0'),dict(server_port=self.routes.port+1)):
            self.assertFalse(self.routes.receive('a',self.proof(client,**changes)),changes)
        self.assertTrue(self.routes.receive('a',self.proof(client)))
        self.assertFalse(self.routes.receive('a',self.proof(client)))

    def test_pending_native_close_removes_proof_and_replay_is_rejected(self):
        client,server=self.pair();proof=self.proof(client)
        self.routes.receive('a',proof)
        self.assertTrue(self.routes.receive('a',self.proof(client,kind='native_connection_closed')))
        bridge=self.routes.new_bridge();bridge.bind_connection(server);self.addCleanup(bridge.close_connection,server)
        self.assertIsNone(bridge.sender);self.assertFalse(self.routes.receive('a',proof))
        self.assertTrue(self.routes.receive('a',self.proof(client,sequence=2)))
        self.assertTrue(self.confirm())
        self.assertIsNotNone(bridge.sender)

    def test_consumed_proof_cannot_rebind_same_endpoint_to_fresh_bridge(self):
        client,server,a=self.connected();a.close_connection(server)
        b=self.routes.new_bridge();b.activate('s2',456,10001);b.bind_connection(server)
        self.addCleanup(b.close_connection,server)
        self.assertIsNone(b.sender);self.assertFalse(self.routes.receive('a',self.proof(client)))
        self.assertTrue(self.routes.receive('a',self.proof(client,sequence=2)))
        self.assertTrue(self.confirm())
        self.assertEqual(self.a[-1]['payload']['actor'],'456')

    def test_one_source_waits_for_old_connection_and_revokes_saved_sender(self):
        _,server,a=self.connected();saved=a.sender
        client2,server2=self.pair();b=self.routes.new_bridge();b.activate('s2',456,10001)
        b.bind_connection(server2);self.addCleanup(b.close_connection,server2)
        self.routes.receive('a',self.proof(client2,sequence=2,handle='0x124'))
        self.assertIsNone(b.sender);a.close_connection(server)
        self.assertIsNone(b.sender);self.assertTrue(self.confirm())
        self.assertIsNotNone(b.sender);self.assertEqual(self.a[-1]['payload']['actor'],'456')
        with self.assertRaisesRegex(RuntimeError,'no longer owns'):saved(dict(type='npc_scene_context',payload=None))
        self.assertFalse(self.send_sample('a'));self.assertTrue(self.send_sample('a',scene='s2',actor=456))

    def test_active_native_close_invalidates_samples_and_does_not_consume_newer_proof(self):
        client,_,a=self.connected();self.send_sample('a')
        self.assertTrue(self.routes.receive('a',self.proof(client,kind='native_connection_closed')))
        self.assertIsNone(a.player_sample('s1',123,10001));self.assertFalse(self.send_sample('a'))
        other,server2=self.pair();b=self.routes.new_bridge();b.bind_connection(server2)
        self.addCleanup(b.close_connection,server2)
        self.routes.receive('a',self.proof(other,sequence=2,handle='0x123'))
        self.assertTrue(self.confirm())
        self.assertFalse(self.routes.receive('a',self.proof(client,kind='native_connection_closed')))
        self.assertIsNotNone(b.sender)

    def test_same_socket_rebind_for_role_selection_preserves_native_source(self):
        _,server,a=self.connected();self.send_sample('a');before=len(self.a)
        a.bind_connection(server);self.assertEqual(len(self.a),before)
        a.deactivate();a.bind_connection(server);a.activate('new',456,10001)
        self.assertEqual(self.a[-1]['payload']['actor'],'456')
        self.assertFalse(self.send_sample('a'));self.assertTrue(self.send_sample('a',scene='new',actor=456))

    def test_source_detach_clears_only_its_sample_and_cannot_reuse_token(self):
        _,_,a=self.connected();_,_,b=self.connected('b','s2',456)
        self.send_sample('a');self.send_sample('b',scene='s2',actor=456)
        self.assertTrue(self.routes.unregister_source('a'));self.assertFalse(self.send_sample('a'))
        self.assertIsNone(a.player_sample('s1',123,10001))
        self.assertIsNotNone(b.player_sample('s2',456,10001))
        with self.assertRaises(ValueError):self.routes.register_source('a',101,self.a.append)

    def test_late_old_proof_cannot_bind_reused_endpoint_without_fresh_confirmation(self):
        client,server=self.pair();old=self.routes.new_bridge();old.bind_connection(server)
        old.close_connection(server)
        # Reusing the exact accepted endpoint is stronger than waiting for OS
        # ephemeral reuse. The old callback must still prove its socket now.
        new=self.routes.new_bridge();new.activate('new',456,10001);new.bind_connection(server)
        self.addCleanup(new.close_connection,server)
        self.routes.receive('a',self.proof(client));self.assertIsNone(new.sender)
        self.assertTrue(self.confirm(kind='native_connection_rejected'))
        self.routes.receive('b',self.proof(client,token='b'))
        self.assertIsNone(new.sender);self.assertTrue(self.confirm('b'))
        self.assertEqual(new.source.pid,202);self.assertIsNone(self.routes.sources['a'].active)

    def test_confirmation_requires_original_nonce_source_and_endpoint(self):
        client,server=self.pair();bridge=self.routes.new_bridge();bridge.bind_connection(server)
        self.addCleanup(bridge.close_connection,server);self.routes.receive('a',self.proof(client))
        payload=dict(self.a[-1]['payload'],kind='native_connection_confirmed')
        for changes in(dict(nonce='0'*32),dict(pid=202),dict(port=1),dict(sequence=2),dict(socket='0x999')):
            self.assertFalse(self.routes.receive('a',dict(type='send',payload=dict(payload,**changes))))
        self.assertFalse(self.routes.receive('b',dict(type='send',payload=payload)))
        self.assertIsNone(bridge.sender);self.assertTrue(self.confirm())
        self.assertFalse(self.confirm())

    def test_late_confirmation_for_closed_connection_cannot_claim_new_connection(self):
        client,server=self.pair();old=self.routes.new_bridge();old.bind_connection(server)
        self.routes.receive('a',self.proof(client));old_confirmation=dict(self.a[-1]['payload'],kind='native_connection_confirmed')
        old.close_connection(server)
        new=self.routes.new_bridge();new.bind_connection(server);self.addCleanup(new.close_connection,server)
        self.assertFalse(self.routes.receive('a',dict(type='send',payload=old_confirmation)))
        self.assertIsNone(new.sender);self.assertTrue(self.confirm());self.assertIsNotNone(new.sender)

    def test_closed_fd_and_detached_sender_do_not_prevent_cleanup(self):
        _,server,a=self.connected()
        def detached(packet):raise RuntimeError('fixture script detached')
        a.source.sender=detached;server.close()
        self.assertTrue(a.close_connection(server));self.assertIsNone(a.connection);self.assertIsNone(a.context)
        self.assertEqual(len(self.routes.errors),1)
        self.assertIn('script detached',self.routes.errors[0]['error'])
        self.routes.close();self.assertTrue(self.routes.closed)

    def test_close_and_inflight_context_send_have_no_lock_inversion(self):
        _,server,a=self.connected();entered=threading.Event();release=threading.Event()
        original=a.source.sender
        def sender(packet):entered.set();self.assertTrue(release.wait(2));original(packet)
        a.source.sender=sender;errors=[]
        def activate():
            try:a.activate('new',123,10001)
            except Exception as error:errors.append(error)
        activate_thread=threading.Thread(target=activate);activate_thread.start()
        self.assertTrue(entered.wait(2))
        close_thread=threading.Thread(target=lambda:a.close_connection(server));close_thread.start()
        release.set();activate_thread.join(2);close_thread.join(2)
        self.assertFalse(activate_thread.is_alive());self.assertFalse(close_thread.is_alive());self.assertEqual(errors,[])
        self.assertIsNone(a.sender);self.assertIsNone(a.context)


if __name__=='__main__':unittest.main()
