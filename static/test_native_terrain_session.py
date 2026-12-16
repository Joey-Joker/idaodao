"""Real Coordinator and accepted socket lifecycle, using temporary stores."""
from pathlib import Path
from unittest.mock import patch
import socket,struct,sys,unittest
CORE=Path(__file__).resolve().parents[1];sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_career_session_integration as fixture
from career_session import create_career_handlers
from native_local_server import ReplaySession
from native_terrain_routes import TerrainRoutes


class TerrainSessionTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        listener=socket.socket();self.addCleanup(listener.close)
        listener.bind(('127.0.0.1',0));listener.listen()
        self.routes=TerrainRoutes(listener.getsockname()[1]);self.addCleanup(self.routes.close)
        self.client=socket.create_connection(listener.getsockname(),timeout=2);self.addCleanup(self.client.close)
        self.server,_=listener.accept();self.addCleanup(self.server.close)
        self.sent=[];self.routes.register_source('owned',101,self.sent.append)
        self.bridge=self.routes.new_bridge()
        self.c=create_career_handlers(fixture.CANDIDATE,lambda *args,**kw:None,terrain=self.bridge)[0]
        self.replay=ReplaySession(fixture.CANDIDATE,[self.c],connection=self.server)
        self.addCleanup(self.replay.close)
        self.c.handle_request(0x2e4,fixture.captured(0x2e4,1))
        self.role=self.c.roles.roles[0]
        self.proof=dict(kind='native_connection_endpoint',pid=101,sequence=1,socket='0x123',
                        host='127.0.0.1',port=self.client.getsockname()[1],server_port=self.routes.port)

    def confirm(self):
        self.assertTrue(self.routes.receive('owned',dict(type='send',payload=self.proof)))
        probe=next(p for p in reversed(self.sent)if p['type']=='native_connection_probe')
        self.assertTrue(self.routes.receive('owned',dict(type='send',payload=dict(probe['payload'],kind='native_connection_confirmed'))))

    def select(self):
        packets=self.c.handle_request(0x320,fixture.request(0x320,
            struct.pack('>IQ',self.c.roles.uid,self.role['actor_id'])+fixture.cs(b'')+bytes(8)))
        body=struct.pack('>III',self.c.travel.location['map_id'],0,0)
        loaded=struct.pack('>IIQQI',40,0xd47,1,self.role['actor_id'],0xd47)+body
        self.c.handle_request(0xd47,loaded)
        return packets

    def sample(self):
        payload=dict(self.bridge.context,kind='npc_player_sample',position=[12,20,30,0],
                     physical_position=[12,20,60],z_factor=2)
        self.assertTrue(self.routes.receive('owned',dict(type='send',payload=payload)))

    def test_real_role_entry_logout_reselection_keeps_socket_and_source(self):
        self.select();self.assertIsNone(self.bridge.sender)
        self.confirm();self.sample();old_scene=self.bridge.context['scene']
        self.assertEqual(self.bridge.context['actor'],str(self.role['actor_id']))
        raw=fixture.request(0x2dd,struct.pack('>II',self.c.roles.uid,2)+bytes(8))
        raw=raw[:16]+struct.pack('>Q',self.role['actor_id'])+raw[24:]
        self.assertTrue(self.replay.respond(raw));self.assertIsNone(self.c.role)
        self.assertIs(self.bridge.connection,self.server);self.assertIsNotNone(self.bridge.source)
        self.assertIsNone(self.bridge.context);self.assertIsNone(self.bridge.latest_player)
        self.assertTrue(self.select());self.sample()
        self.assertNotEqual(self.bridge.context['scene'],old_scene)
        self.assertEqual(len([p for p in self.sent if p['type']=='native_connection_probe']),1)
        self.replay.close();self.assertIsNone(self.bridge.connection);self.assertIsNone(self.bridge.sender)
        self.assertIsNone(self.routes.sources['owned'].active)

    def test_native_detach_notification_failure_does_not_skip_runtime_close(self):
        self.confirm();self.select();self.sample()
        calls=[]
        self.c.identity=type('Identity',(),{'close':lambda own:calls.append('identity')})()
        self.c.dungeon=type('Dungeon',(),{'cancel_intro':lambda own,reason:calls.append(reason)})()
        self.c.portal=type('Portal',(),{'close':lambda own:calls.append('portal')})()
        def detached(packet):raise RuntimeError('fixture native detached')
        self.bridge.source.sender=detached
        self.assertEqual(self.replay.close(),[])
        self.assertEqual(calls,['identity','disconnect','portal'])
        self.assertIsNone(self.bridge.connection);self.assertIsNone(self.c.connection)
        self.assertIn('native detached',self.routes.errors[0]['error'])

    def test_existing_cleanup_error_still_releases_native_connection(self):
        self.confirm()
        with patch.object(self.c.fashion_summons,'clear',side_effect=RuntimeError('fixture cleanup error')):
            errors=self.replay.close()
        self.assertEqual(len(errors),1);self.assertIn('fixture cleanup error',errors[0]['error'])
        self.assertIsNone(self.bridge.connection);self.assertIsNone(self.bridge.source)
        self.assertIsNone(self.c.connection)


if __name__=='__main__':unittest.main()
