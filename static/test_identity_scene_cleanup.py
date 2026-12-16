"""Committed transfers send identity cleanup before3FD, including portal polls."""
import copy,json,struct,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_career_session_integration as f
from native_buff_protocol import build_buff_remove

class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.f=f.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.f.root.joinpath('offline_identity_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy='offline-original-cost-identity-v1')))
        self.role=self.f.session.roles.roles[0];self.role['level']=130
        self.f.select(self.f.session,self.role);self.c=self.f.session;self.mall=self.c.active[2]
        p=copy.deepcopy(self.mall.store.state);p.wallets['bound_silver']=1000
        self.mall.store._commit(p);self.mall._restore();self.c.scene_ready=True
        self.cleanup=build_buff_remove(self.role['actor_id'],1140,0x48554e54)
    def test_failed_reservation_does_not_close_then_committed_request_sends_cleanup_first(self):
        raw=struct.pack('>IIIIQIii',36,0x4e25,0,1001,self.role['actor_id'],0x4e25,39,0)
        before=copy.deepcopy(self.mall.store.state)
        with patch.object(self.c.identity,'close',return_value=[self.cleanup])as close:
            with patch('native_purchase_store.os.replace',side_effect=OSError('temp disk unavailable')):
                with self.assertRaises(OSError):self.c.handle_request(0x4e25,raw)
            close.assert_not_called();self.assertEqual(self.mall.store.state,before)
            self.assertTrue(self.c.scene_ready);self.assertEqual(self.c.scene_cleanup,[])
            packets=self.c.handle_request(0x4e25,raw)
            self.assertEqual(packets[0],self.cleanup);self.assertIn(0x3fd,[f.op(p)for p in packets[1:]])
            close.assert_called_once();self.assertEqual(self.mall.store.state.wallets['bound_silver'],925)
            self.assertEqual(self.c.scene_cleanup,[])
            self.assertNotIn(self.cleanup,self.c.poll_replies())
    def test_async_portal_transfer_poll_keeps_cleanup_before_scene_and_drains_once(self):
        origin=dict(self.c.travel.location);target=dict(origin,map_id=202618,x=172100,y=85800,z=0)
        context=dict(id=123,plane_id=202618,map_id=202618,origin=origin,location=target,created=1000,
                     phase='loading',session=self.c.session_nonce,hp={},dead=[],casts=[])
        active=[True]
        def portal_poll():
            if not active[0]:return []
            active[0]=False
            return self.c.travel.change_instance(target,context,'a'*64)
        self.c.portal=SimpleNamespace(poll_replies=portal_poll)
        with patch.object(self.c.identity,'close',return_value=[self.cleanup])as close:
            packets=self.c.poll_replies()
            self.assertEqual(packets[0],self.cleanup);self.assertIn(0x3fd,[f.op(p)for p in packets[1:]])
            close.assert_called_once();self.assertEqual(self.c.scene_cleanup,[])
            self.assertNotIn(self.cleanup,self.c.poll_replies())

if __name__=='__main__':unittest.main()
