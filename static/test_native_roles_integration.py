from pathlib import Path
import json,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build_create_role_probe import Reader,cs,records_from_file
from build_scene_probe import decode_scene
from build_full_attr_cache_probe import read_scene_attributes
from native_role_protocol import decode_login_response,decode_create_request
from native_role_store import encode_roles,load_roles,prepare_role_edit,save_roles
from native_roles import Roles
from role_scene import build_role_scene

HERE=Path(__file__).resolve().parents[1];CANDIDATE=HERE/'player_speed_candidate.dat'
RECORDS=records_from_file(CANDIDATE)
def packet(mid,d):return next(p for m,dr,p in RECORDS if m==mid and dr==d)
def request(mid,body):return struct.pack('>II',28+len(body),mid)+bytes(16)+struct.pack('>I',mid)+body

def deletion(uid,actor,*,header=0,mid=0x30c):
    raw=request(mid,struct.pack('>IQ',uid,actor)+bytes(40 if mid==0x30c else 8))
    return raw[:16]+struct.pack('>Q',header)+raw[24:]

class RolesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'roles.json';self.active=[]
        self.role=Roles(CANDIDATE,self.path,lambda *a,**kw:None,lambda r,u:self.active.append((r,u)),lambda c:c in (2,3),lambda m,p:p)
        self.role.handle_request(0x2e4,packet(0x2e4,1))
        self.create=decode_create_request(packet(0x2f8,1))
    def tearDown(self):self.tmp.cleanup()
    def new_request(self,name=b'other',career=3):
        model=self.create['model'][:136]+bytes(4)+self.create['model'][-124:]
        return request(0x2f8,struct.pack('>I',self.create['uid'])+cs(name)+model+struct.pack('>ii',0,career)+bytes(8)),model
    def fresh(self):
        other=Roles(CANDIDATE,self.path,lambda *a,**kw:None,self.role.activate,self.role.supports,self.role.decorate)
        other.handle_request(0x2e4,packet(0x2e4,1))
        return other
    def test_delete_targets_body_survives_relogin_and_stale_create(self):
        create,_=self.new_request();self.role.handle_request(0x2f8,create)
        original,new=self.role.roles;stale=self.fresh()
        actor=new['actor_id'];before=dict(original)
        raw=deletion(self.role.uid,actor,header=original['actor_id'])
        self.assertEqual(self.role.handle_request(0x30c,raw),[struct.pack('>IIIiQ8s',32,0x317,0x317,0,actor,bytes(8))])
        self.assertEqual(self.fresh().roles,[before])
        self.assertNotEqual(struct.unpack_from('>i',stale.handle_request(0x30c,raw)[0],12)[0],0)
        self.assertEqual(load_roles(self.path),[before])
        stale.handle_request(0x2f8,create)
        self.assertGreater(stale.roles[-1]['actor_id'],actor)
        self.assertEqual(stale.roles[-1]['name'],new['name'])
        self.assertEqual(self.fresh().roles,stale.roles)
    def test_last_role_stays_deleted_and_retired_rid_is_not_reused(self):
        create,_=self.new_request();self.role.handle_request(0x2f8,create)
        original,new=self.role.roles
        for row in (new,original):
            self.role.handle_request(0x30c,deletion(self.role.uid,row['actor_id']))
        fresh=self.fresh()
        self.assertEqual(load_roles(self.path),[])
        self.assertEqual(decode_login_response(fresh.role_list())['roles'],[])
        fresh.handle_request(0x2f8,create)
        self.assertGreater(fresh.roles[0]['actor_id'],new['actor_id'])
    def test_role_edit_preserves_retired_rid_and_rejects_stale_list(self):
        create,_=self.new_request();self.role.handle_request(0x2f8,create)
        original,new=self.role.roles
        self.role.handle_request(0x30c,deletion(self.role.uid,new['actor_id']))
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):prepare_role_edit(before,encode_roles([original,new]))
        edited=dict(original,face_request='a'*64)
        self.path.write_bytes(prepare_role_edit(before,encode_roles([edited])))
        fresh=self.fresh();fresh.handle_request(0x2f8,create)
        self.assertEqual(fresh.roles[0],edited)
        self.assertGreater(fresh.roles[-1]['actor_id'],new['actor_id'])
    def test_family_leader_and_pending_limit(self):
        base=self.role.roles[0]
        rows=[dict(base,name='role'+str(i),actor_id=base['actor_id']+i,level=30) for i in range(6)]
        save_roles(self.path,rows);fresh=self.fresh()
        def delete(row):
            reply,=fresh.handle_request(0x30c,deletion(fresh.uid,row['actor_id']))
            return struct.unpack_from('>i',reply,12)[0]
        fresh.social=lambda row:dict(family_duty=1)
        self.assertNotEqual(delete(rows[0]),0)
        self.assertEqual(load_roles(self.path),rows)
        fresh.social=lambda row:dict(family_duty=0)
        for row in rows[:5]:self.assertEqual(delete(row),0)
        self.assertNotEqual(delete(rows[5]),0)
        self.assertEqual(load_roles(self.path)[5],rows[5])
    def test_delete_rejection_and_failed_commit_leave_save_intact(self):
        before=self.path.read_bytes();actor=self.role.roles[0]['actor_id'];uid=self.role.uid
        raw=deletion(uid,actor)
        for mid,bad in [(0x30c,deletion(uid+1,actor)),(0x30c,deletion(uid,actor+1)),(0x311,deletion(uid,actor,mid=0x311))]:
            reply,=self.role.handle_request(mid,bad)
            self.assertNotEqual(struct.unpack_from('>i',reply,12)[0],0)
        with patch('native_role_store.os.replace',side_effect=OSError('disk full')):
            reply,=self.role.handle_request(0x30c,raw)
            self.assertNotEqual(struct.unpack_from('>i',reply,12)[0],0)
        self.assertFalse(list(self.path.parent.glob('*.tmp')))
        self.assertEqual(self.path.read_bytes(),before);self.assertEqual(self.role.roles,load_roles(self.path))
    def test_delay_restore_protect_and_expire(self):
        row=dict(self.role.roles[0],level=30);save_roles(self.path,[row]);actor=row['actor_id'];uid=self.role.uid
        raw=deletion(uid,actor);restore=deletion(uid,actor,mid=0x311)
        start=1800000000
        with patch('native_roles.time.time',return_value=start) as clock:
            pending,=self.role.handle_request(0x30c,raw)
            self.assertEqual(struct.unpack('>IIIiQi8s',pending),(36,0x318,0x318,0,actor,start+604800,bytes(8)))
            clock.return_value+=60
            fresh=self.fresh()
            self.assertEqual(decode_login_response(fresh.role_list())['roles'][0]['delete_at'],start+604800)
            self.assertEqual(fresh.handle_request(0x30c,raw),[pending])
            entry=request(0x320,struct.pack('>IQ',uid,actor)+cs(b'')+bytes(8))
            self.assertNotEqual(struct.unpack_from('>i',fresh.handle_request(0x320,entry)[0],24)[0],0)
            self.assertEqual(self.active,[])
            protected,=fresh.handle_request(0x311,restore)
            until=clock.return_value+43200
            self.assertEqual(struct.unpack('>IIIiQi8s',protected),(36,0x31b,0x31b,0,actor,until,bytes(8)))
            listed=decode_login_response(self.role.role_list())['roles'][0]
            self.assertNotIn('delete_at',listed);self.assertEqual(listed['delete_protect_until'],until)
            self.assertNotEqual(struct.unpack_from('>i',self.role.handle_request(0x30c,raw)[0],12)[0],0)
            clock.return_value=until
            self.role.handle_request(0x30c,raw)
            clock.return_value+=604799
            self.assertEqual(len(self.fresh().roles),1)
            clock.return_value+=1
            self.assertEqual(self.fresh().roles,[])
            self.assertEqual(load_roles(self.path),[])
    def test_delete_only_after_return_to_selection(self):
        actor=self.role.roles[0]['actor_id'];uid=self.role.uid;raw=deletion(uid,actor)
        self.role.handle_request(0x320,request(0x320,struct.pack('>IQ',uid,actor)+cs(b'')+bytes(8)))
        self.assertNotEqual(struct.unpack_from('>i',self.role.handle_request(0x30c,raw)[0],12)[0],0)
        self.role.role_list(returning=True)
        self.role.handle_request(0x30c,raw)
        self.assertEqual(load_roles(self.path),[])
    def test_create_list_select_keeps_distinct_models(self):
        original=dict(self.role.roles[0]);req,model=self.new_request()
        self.role.handle_request(0x2f8,req)
        self.assertEqual(len(self.role.roles),2)
        self.assertEqual(self.role.roles[0],original)
        new=self.role.roles[1];self.assertEqual(bytes.fromhex(new['model']),model)
        self.assertNotEqual(new['model'],original['model'])
        fresh=Roles(CANDIDATE,self.path,lambda *a,**kw:None,lambda r,u:self.active.append((r,u)),lambda c:True,lambda m,p:p)
        login=decode_login_response(fresh.handle_request(0x2e4,packet(0x2e4,1))[0])
        self.assertEqual([r['career'] for r in login['roles']],[2,3])
        self.assertEqual([r['model'] for r in login['roles']],[bytes.fromhex(original['model']),model])
        for selected in [new,original]:
            entry=request(0x320,struct.pack('>IQ',self.create['uid'],selected['actor_id'])+cs(b'')+bytes(8))
            packets=fresh.handle_request(0x320,entry)
            self.assertEqual(self.active[-1][0],selected)
            self.assertEqual(struct.unpack_from('>Q',packets[0],16)[0],selected['actor_id'])
    def test_failed_store_commit_keeps_list_and_file(self):
        before=self.path.read_bytes();req,_=self.new_request()
        with patch('native_role_store.os.replace',side_effect=OSError('test disk failure')):
            with self.assertRaises(OSError):self.role.handle_request(0x2f8,req)
        self.assertEqual(len(self.role.roles),1);self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(list(self.path.parent.glob('*.tmp')))
    def test_invalid_store_and_identity_rejected(self):
        original=self.role.roles[0]
        for bad in [dict(original,level=True),dict(original,map_x='0'),dict(original,actor_id=True),dict(original,model='00'),dict(original,newbie_flag=None)]:
            with self.assertRaises(ValueError):save_roles(self.path,[bad])
        self.path.write_text('{"schema":"tianya-offline-roles","version":1,"version":1,"roles":[]}')
        with self.assertRaises(ValueError):load_roles(self.path)
        for uid,rid in [(self.create['uid']+1,original['actor_id']),(self.create['uid'],original['actor_id']+999)]:
            with self.assertRaises(ValueError):self.role.handle_request(0x320,request(0x320,struct.pack('>IQ',uid,rid)+cs(b'')+bytes(8)))
    def test_return_refreshes_native_role_list_and_allows_another_selection(self):
        from career_session import create_career_handlers
        req,_=self.new_request()
        self.role.handle_request(0x2f8,req)
        with patch('native_gameplay.HERE',self.path.parent):
            role_path=self.path.with_name('offline_roles.json')
            role_path.write_bytes(self.path.read_bytes())
            coordinator=create_career_handlers(CANDIDATE,lambda *a,**kw:None)[0]
        coordinator.handle_request(0x2e4,packet(0x2e4,1))
        roles=coordinator.roles
        original,other=roles.roles
        coordinator.role=original;coordinator.uid=roles.uid;coordinator.scene_ready=True
        def logout(actor,uid):
            raw=request(0x2dd,struct.pack('>II',uid,2)+bytes(8))
            return raw[:16]+struct.pack('>Q',actor)+raw[24:]
        self.assertEqual(coordinator.handle_request(0x2dd,logout(other['actor_id'],roles.uid)),[])
        self.assertTrue(coordinator.scene_ready)
        before=role_path.read_bytes()
        packets=coordinator.handle_request(0x2dd,logout(original['actor_id'],roles.uid))
        self.assertEqual([r['actor_id'] for r in decode_login_response(packets[0])['roles']],
                         [original['actor_id'],other['actor_id']])
        self.assertIsNone(coordinator.role)
        self.assertFalse(coordinator.scene_ready)
        self.assertEqual(role_path.read_bytes(),before)
        roles.activate=lambda role,uid:self.active.append((role,uid))
        roles.decorate=lambda mid,packets:packets
        pick=request(0x320,struct.pack('>IQ',roles.uid,other['actor_id'])+cs(b'')+bytes(8))
        self.assertTrue(coordinator.handle_request(0x320,pick))
        self.assertEqual(self.active[-1][0],other)
    def test_last_logged_in_role_is_prioritized_in_role_list(self):
        req,_=self.new_request()
        self.role.handle_request(0x2f8,req)
        original,new=self.role.roles
        entry=request(0x320,struct.pack('>IQ',self.create['uid'],new['actor_id'])+cs(b'')+bytes(8))
        self.role.handle_request(0x320,entry)
        fresh=Roles(CANDIDATE,self.path,lambda *a,**kw:None,lambda role,uid:self.active.append((role,uid)),lambda c:True,lambda m,p:p)
        listed=decode_login_response(fresh.handle_request(0x2e4,packet(0x2e4,1))[0])['roles']
        self.assertEqual([r['actor_id'] for r in listed],[new['actor_id'],original['actor_id']])
        self.assertGreater(listed[0].get('last_login',0),0)
        entry2=request(0x320,struct.pack('>IQ',self.create['uid'],original['actor_id'])+cs(b'')+bytes(8))
        fresh.handle_request(0x320,entry2)
        listed2=decode_login_response(fresh.role_list(returning=True))['roles']
        self.assertEqual([r['actor_id'] for r in listed2],[original['actor_id'],new['actor_id']])
        self.assertGreater(listed2[0]['last_login'],listed2[1]['last_login'])
    def test_scene_baseline_exact_and_variable_fields(self):
        scene=packet(0x3fd,0);old=decode_scene(scene);primary,fight=read_scene_attributes(scene)
        args=dict(uid=old['uid'],actor=old['actor'],name=old['name'],model=self.create['model'],career=old['career'],primary=primary,fight=fight,powers=old['power_points'])
        self.assertEqual(build_role_scene(scene,**args),scene)
        _,model=self.new_request();changed=dict(args,uid=42,actor=99,name='另一个角色',model=model,career=3,primary=[1,2,3,4,5,6],fight=[20]*169,powers=[10]*15)
        out=build_role_scene(scene,**changed);decoded=decode_scene(out)
        self.assertEqual((decoded['uid'],decoded['actor'],decoded['name'],decoded['initial_name'],decoded['career']),(42,99,'另一个角色','另一个角色',3))
        self.assertEqual(decoded['model_bytes'],264);self.assertEqual(decoded['power_points'],[10]*15)
        p,f=read_scene_attributes(out);self.assertEqual(p,[1,2,3,4,5,6]);self.assertEqual(f,[20]*169)

if __name__=='__main__':unittest.main()
