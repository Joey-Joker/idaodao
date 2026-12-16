"""GM safety and native delivery against temporary files and a real local socket."""
from pathlib import Path
import copy,json,socket,struct,sys,tempfile,threading,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import urllib.request,urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_purchase_store import PurchaseStore,ItemPolicy,Offer,PurchaseError,VERSION
from native_items import Inventory,NormalItem,EquipmentItem
from native_item_effects import ItemEffects
from native_mall import Mall
from gm_core import CommandBus,execute,LiveGM,snapshot
from gm_server import GMApp,handler_class,offline_lock
from native_local_server import LocalServer,FrameReader,wire

HERE=Path(__file__).resolve().parents[1]
ACTOR=281475032260659
POLICIES={2220250:ItemPolicy('normal',9999,allowed_flags=(0,1)),
          2002018:ItemPolicy('normal',9999,allowed_flags=(0,1)),
          100:ItemPolicy('normal',10,allowed_flags=(0,1)),
          200:ItemPolicy('equipment',1,1000,allowed_flags=(0,1))}
PROFILE={'name':'五毒','skills':[17105001],'skill_names':{'17105001':'黑雾刀法'},'primary':[0]*6,'fight':[0]*169}
ROLE={'actor_id':ACTOR,'name':'测试角色','career':5,'level':1}

class GMTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.catalog=SimpleNamespace(policies=POLICIES,products={},items={str(k):{'name':str(k)} for k in POLICIES})
        self.mall=self.make_mall();self.bus=CommandBus(self.root/'gm_commands.sqlite3')
    def tearDown(self):self.tmp.cleanup()
    def make_mall(self,actor=ACTOR):
        effect=ItemEffects(actor,powers={0:(100,280),1:(100,500)})
        items=SimpleNamespace(actor=actor,bag=Inventory([NormalItem(2220250,8,4,17)],(2220250,2002018),effect),
            equipment=(),save_path=self.root/f'{actor}.json',transfers=SimpleNamespace(stack_limits={}))
        return Mall(items,'test',lambda *a,**kw:None,catalog=self.catalog)
    def grant(self,**changes):return dict(action='grant',template_id=100,count=13,bound=0,**changes)
    def test_grant_stacking_equipment_backups_and_atomic_full_bag(self):
        execute(self.mall,self.grant(),'a'*32)
        state=self.mall.store.state
        self.assertEqual(sorted(i.count for i in state.items if i.template_id==100),[3,10])
        execute(self.mall,dict(action='grant',template_id=200,count=2,bound=1),'b'*32)
        self.assertEqual(len([i for i in self.mall.store.state.items if type(i) is EquipmentItem]),2)
        self.assertEqual(len(list((self.root/'gm_backups').glob('*.json'))),1)
        old=self.mall.store.path.read_bytes()
        with self.assertRaises(PurchaseError):execute(self.mall,dict(action='grant',template_id=200,count=33,bound=0),'c'*32)
        self.assertEqual(self.mall.store.path.read_bytes(),old)
        self.assertNotIn('c'*32,self.mall.store.state.gm_history)
        self.assertEqual(len({i.guid for i in self.mall.store.state.items}),len(self.mall.store.state.items))
    def test_restart_deduplication_and_wallet_limits(self):
        command=dict(action='wallet',currency='points',amount=15)
        before=self.mall.store.state.wallets['points']
        execute(self.mall,command,'a'*32)
        self.mall=self.make_mall();execute(self.mall,command,'a'*32)
        self.assertEqual(self.mall.store.state.wallets['points'],before+15)
        with self.assertRaises(ValueError):execute(self.mall,dict(command,amount=16),'a'*32)
        old=self.mall.store.path.read_bytes()
        with self.assertRaises(PurchaseError):execute(self.mall,dict(command,amount=2**63-1),'b'*32)
        self.assertEqual(old,self.mall.store.path.read_bytes())
    def test_queue_recovery_after_commit_before_ack_and_actor_isolation(self):
        command=self.grant();rid=self.bus.submit(ACTOR,command)
        execute(self.mall,command,rid)  # crash before transport acknowledgement
        other=self.make_mall(ACTOR+1)
        self.assertEqual(self.bus.process(other,dict(ROLE,actor_id=ACTOR+1),PROFILE,False),[])
        self.assertEqual(len(self.bus.pending(ACTOR)),1)
        self.bus.process(self.make_mall(),ROLE,PROFILE,False)
        state=self.make_mall().store.state
        self.assertEqual(sum(i.count for i in state.items if i.template_id==100),13)
        self.assertEqual(self.bus.history()[0]['state'],'applied')
        with self.assertRaises(ValueError):self.bus.submit(ACTOR,dict(command,count=14),rid)
    def test_restore_cooldown_clear_and_normal_use_persist_receipts(self):
        self.mall.items.bag.effect_handler.ready_at={2220250:time.monotonic()+100}
        self.mall.persist()
        execute(self.mall,{'action':'restore'},'a'*32)
        self.assertEqual(self.mall.items.bag.effect_handler.powers,{0:(280,280),1:(500,500)})
        result,packets=execute(self.mall,{'action':'clear_item_cooldowns'},'b'*32)
        self.assertEqual(self.mall.items.bag.effect_handler.ready_at,{})
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x4269 for p in packets))
        # A real original use packet must persist alongside the GM audit.
        body=struct.pack('>BBHBIHHHi',3,2,17,0,0,1,0,0,77)
        request=struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body
        self.mall.items.bag.handle_request(0x3e80,request);self.mall.persist()
        loaded=self.make_mall()
        self.assertEqual(loaded.store.state.items[0].count,3)
        self.assertEqual(len(loaded.store.state.gm_history),2)
        self.assertIn(2220250,loaded.store.state.ready_at)
    def test_disk_failure_and_unknown_or_malformed_commands(self):
        before=copy.deepcopy(self.mall.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk test')):
            with self.assertRaises(OSError):execute(self.mall,self.grant(),'a'*32)
        self.assertEqual(before,self.mall.store.state)
        for command in (dict(action='grant',template_id=999,count=1,bound=0),
                dict(action='grant',template_id=100,count=True,bound=0),
                dict(action='grant',template_id=100,count=0,bound=0),dict(action='restore',path='x')):
            with self.subTest(command=command),self.assertRaises(ValueError):execute(self.mall,command,'b'*32)
    def test_v5_migration_preserves_fashion_purchases_and_gm_history(self):
        from fashion_protocol import build_set_wire
        self.mall.store.commit_inventory(self.mall.store.state.items,{0:(100,280),1:(100,500)},{},
            fashion_owned={42:0},fashion_sets={1:build_set_wire(name='test').hex()},fashion_active=1)
        doc=json.loads(self.mall.store.path.read_text());doc['version']=5
        fields5={'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
                 'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active'}
        doc={key:value for key,value in doc.items()if key in fields5}
        self.mall.store.path.write_text(json.dumps(doc))
        loaded=self.make_mall();old=copy.deepcopy(loaded.store.state)
        execute(loaded,self.grant(),'a'*32)
        self.assertEqual(loaded.store.state.fashion_sets,old.fashion_sets)
        self.assertEqual(loaded.store.state.fashion_owned,{42:0})
        self.assertEqual(loaded.store.state.fashion_active,1)
        self.assertEqual(json.loads(loaded.store.path.read_text())['version'],VERSION)
        loaded.persist();self.assertIn('a'*32,self.make_mall().store.state.gm_history)
    def test_live_socket_delivers_without_client_input(self):
        live=LiveGM(self.mall,ROLE,PROFILE,lambda *a,**k:None)
        handler=SimpleNamespace(handle_request=lambda *a:[],poll_replies=live.poll)
        server=LocalServer(HERE/'player_speed_candidate.dat',self.root/'server.jsonl',lambda emit:[handler]).start()
        try:
            with socket.create_connection(('127.0.0.1',server.port),timeout=3) as client:
                client.settimeout(4);self.assertTrue(server.connected.wait(2))
                rid=self.bus.submit(ACTOR,self.grant());reader=FrameReader();frames=[]
                while not any(int.from_bytes(frame[4:8],'big')==0x3e82 for frame in frames):
                    data=client.recv(65536)
                    self.assertTrue(data,'Server closed before delivering inventory sync')
                    frames.extend(reader.feed(data))
                self.assertEqual(int.from_bytes(frames[0][4:8],'big'),0x6f5)
                self.assertTrue(any(int.from_bytes(frame[4:8],'big')==0x3e82 for frame in frames))
                self.assertEqual(self.bus.history()[0]['id'],rid)
                self.assertEqual(self.bus.history()[0]['state'],'applied')
                self.assertEqual(sum(i.count for i in self.make_mall().store.state.items if i.template_id==100),13)
        finally:server.close()
    def test_lock_prevents_offline_mutation_while_game_owns_save(self):
        with offline_lock(self.root) as first:
            self.assertTrue(first)
            with offline_lock(self.root) as second:self.assertFalse(second)
        with offline_lock(self.root) as third:self.assertTrue(third)
    def test_game_startup_waits_for_brief_gm_lock(self):
        import offline_prototype as owned
        ready=threading.Event()
        def brief_write():
            with offline_lock(self.root) as held:
                self.assertTrue(held);ready.set();time.sleep(.25)
        worker=threading.Thread(target=brief_write);worker.start();self.assertTrue(ready.wait(1))
        with patch.object(owned,'RUNS',self.root/'offline_sessions'):
            handle=owned.lock_session();handle.close()
        worker.join(1)
    def test_background_worker_waits_for_game_exit_then_commits(self):
        app=GMApp.__new__(GMApp);app.bus=self.bus;app.catalog=self.catalog
        from career_profiles import load_profiles
        app.profiles={5:load_profiles()[5]};app.stopping=threading.Event();app.worker_error=None
        app.role=lambda actor:ROLE;app.mall_for=lambda role:self.make_mall()
        rid=self.bus.submit(ACTOR,self.grant())
        with patch('gm_server.HERE',self.root):
            worker=threading.Thread(target=app.offline_worker,daemon=True)
            with offline_lock(self.root) as held:
                self.assertTrue(held);worker.start();time.sleep(.85)
                self.assertEqual(self.bus.history()[0]['state'],'pending')
                self.assertFalse(self.mall.store.path.exists())
            deadline=time.monotonic()+3
            while self.bus.pending() and time.monotonic()<deadline:time.sleep(.05)
            app.stopping.set();worker.join(2)
        self.assertEqual(self.bus.history()[0]['state'],'applied')
        self.assertEqual(self.bus.history()[0]['result']['delivery'],'offline')
        self.assertEqual(sum(i.count for i in self.make_mall().store.state.items if i.template_id==100),13)
    def test_http_origin_token_and_real_submission(self):
        app=SimpleNamespace(token='test-secret',bus=self.bus,catalog=self.catalog,stopping=threading.Event(),
            role=lambda actor:ROLE if str(actor)==str(ACTOR) else None,
            state=lambda actor=None:{'roles':[]},find_items=lambda *a:{'items':[]})
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_class(app));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def post(token='test-secret',origin=None):
            headers={'Content-Type':'application/json','X-GM-Token':token}
            if origin:headers['Origin']=origin
            body=json.dumps(dict(actor_id=str(ACTOR),command=self.grant(),request_id='d'*32)).encode()
            request=urllib.request.Request(base+'/api/command',data=body,headers=headers)
            return urllib.request.urlopen(request,timeout=3)
        try:
            with self.assertRaises(urllib.error.HTTPError) as rejected:post(token='wrong')
            self.assertEqual(rejected.exception.code,403)
            rejected.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as rejected:post(origin='http://evil.invalid')
            self.assertEqual(rejected.exception.code,403)
            rejected.exception.close()
            self.assertEqual(self.bus.history(),[])
            with post() as response:self.assertEqual(json.load(response)['id'],'d'*32)
            with post() as response:self.assertEqual(response.status,200)
            self.assertEqual(len(self.bus.pending(ACTOR)),1)
        finally:server.shutdown();server.server_close();thread.join()
    def test_sqlite_error_does_not_break_game_loop(self):
        live=LiveGM(self.mall,ROLE,PROFILE,lambda *a,**k:None)
        with patch.object(live.bus,'pending',side_effect=OSError('unavailable')):self.assertEqual(live.poll(),[])

if __name__=='__main__':unittest.main()
