"""Pure identity/budget/native-image guards; never opens any game process."""
from pathlib import Path
import copy,io,json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE))
import read_gaibang_phase_resources as m
from travel_state import default_progress

TOKEN='a'*32;EXE=m.ROOT/'XVersion/WuXia_Client_dx12.exe';HASH='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'

def record():
    return dict(token=TOKEN,state='running',root=str(m.ROOT),game_sha256=HASH,
        owner=dict(pid=123,created=134380000000000000,exe=str(m.ROOT/'python-owner.exe')),
        game=dict(pid=456,created=134380000000000001,exe=str(EXE)))
def scope(mid=10011):
    info=dict(pid=123,actor=str(m.ACTOR),nonce='b'*32,owner_lease='c'*32,url='fixed-owned-url')
    state=dict(actor=str(m.ACTOR),nonce='b'*32,owner_lease='c'*32,scene='d'*32,active=True,loading=False,
        in_instance=False,instance=None,encounter=None,map_id=mid,revision=3)
    progress=default_progress();progress['location']=dict(map_id=mid,x=1,y=2,z=3,layer=0,direction=0.)
    return info,state,dict(schema='tianya-offline-purchases',actor_id=m.ACTOR,travel=progress)

class Memory:
    def __init__(self):self.mem={};self.calls=[]
    def put(self,p,data):self.mem.update({p+i:v for i,v in enumerate(data)})
    def q(self,p,v):self.put(p,struct.pack('<Q',v))
    def i(self,p,v):self.put(p,struct.pack('<I',v))
    def read(self,p,n):
        self.calls.append((p,n))
        try:return bytes(self.mem[p+i] for i in range(n))
        except KeyError:raise ValueError('Unexpected native read '+hex(p)) from None
def native(mid=10011):
    a=Memory();world=0x10000000;player=0x20000000;cache=0x30000000
    a.q(0x6EE5058,world);a.q(world+0x130,player);a.q(0x67EFA30,cache);a.i(0x67EF9E4,mid)
    a.q(player,0x54AEE18);a.q(player+0x508,m.ACTOR);a.put(player+0xE91,b'\0');a.i(cache+0x898,mid^0xA59CF5B6)
    return a,player,cache

class OwnedGaibangPhaseReaderTests(unittest.TestCase):
    def test_canonical_session_and_exact_owned_record_images_times(self):
        self.assertEqual(m.validate_session(TOKEN),TOKEN)
        for bad in ('../'+TOKEN,'A'*32,TOKEN+'.json','',True):
            with self.assertRaises(ValueError):m.validate_session(bad)
        r=record();self.assertEqual(m.validate_record(r,TOKEN,EXE,HASH),r['game'])
        for kind in ('token','state','root','hash','pid','ctime','exe','owner','pid_collision'):
            r=record()
            if kind=='token':r['token']='b'*32
            elif kind=='state':r['state']='complete'
            elif kind=='root':r['root']=str(m.ROOT.parent)
            elif kind=='hash':r['game_sha256']='0'*64
            elif kind=='pid':r['game']['pid']=True
            elif kind=='ctime':r['game']['created']=False
            elif kind=='exe':r['game']['exe']=str(m.ROOT/'wrong.exe')
            elif kind=='owner':r['owner']['created']=0
            else:r['owner']['pid']=r['game']['pid']
            with self.subTest(kind=kind),self.assertRaises(ValueError):m.validate_record(r,TOKEN,EXE,HASH)

    def test_portal_store_public_scope_exact_before_after_for_both_maps(self):
        for mid in (10001,10011):
            info,state,doc=scope(mid);before=m.validate_scope(info,state,doc,record())
            self.assertEqual(before['map_id'],mid);m.verify_unchanged(before,copy.deepcopy(before),info,copy.deepcopy(info),record(),record())
        for kind in ('actor','owner','nonce','lease','map','private','loading','inactive','scene','revision','pending','saved_map','saved_actor'):
            info,state,doc=scope()
            if kind=='actor':state['actor']='1'
            elif kind=='owner':info['pid']=999
            elif kind=='nonce':info['nonce']='e'*32
            elif kind=='lease':info['owner_lease']='e'*32
            elif kind=='map':state['map_id']=10298
            elif kind=='private':state['in_instance']=True;state['instance']='123'
            elif kind=='loading':state['loading']=True
            elif kind=='inactive':state['active']=False
            elif kind=='scene':state['scene']='stale'
            elif kind=='revision':state['revision']=True
            elif kind=='pending':doc['travel']['pending']={}
            elif kind=='saved_map':doc['travel']['location']['map_id']=10001
            else:doc['actor_id']=m.ACTOR+1
            with self.subTest(kind=kind),self.assertRaises(ValueError):m.validate_scope(info,state,doc,record())

    def test_byte_budget_is_actual_rpm_including_chunks_and_rejects_before_extra_read(self):
        calls=[];rd=m.BoundedRead(lambda p,n:(calls.append((p,n)) or bytes(n)),clock=lambda:0.)
        self.assertEqual(len(rd(0x100000,8193)),8193)
        self.assertEqual([n for p,n in calls],[4096,4096,1]);self.assertEqual(rd.bytes_read,8193)
        rd(0x200000,m.MAX_BYTES-8193);self.assertEqual(rd.bytes_read,m.MAX_BYTES)
        before=list(calls)
        with self.assertRaises(ValueError):rd(0x300000,1)
        self.assertEqual(calls,before)
        for p,n in ((0,1),(True,1),(0x10000,True),(0x7fffffffffff,2),(0x10000,-1)):
            with self.assertRaises(ValueError):m.BoundedRead(lambda *a:b'',clock=lambda:0.)(p,n)

    def test_deadline_before_and_after_native_read_and_partial_read_fail_closed(self):
        now=[0.];calls=[]
        rd=m.BoundedRead(lambda p,n:(calls.append((p,n)) or bytes(n)),clock=lambda:now[0]);now[0]=10.001
        with self.assertRaises(ValueError):rd(0x10000,1)
        self.assertEqual(calls,[])
        now[0]=0.
        def slow(p,n):now[0]=10.001;return bytes(n)
        with self.assertRaises(ValueError):m.BoundedRead(slow,clock=lambda:now[0])(0x10000,1)
        with self.assertRaisesRegex(ValueError,'Partial'):m.BoundedRead(lambda p,n:b'')(0x10000,2)

    def test_native_actor_cache_global_and_available_player_guards(self):
        for mid in (10001,10011):
            a,p,cache=native(mid);copy_before=dict(a.mem)
            data=m.native_context(m.BoundedRead(a.read),0x400000,mid)
            self.assertEqual(data['actor'],m.ACTOR);self.assertEqual(data['physical_map'],data['logical_map'])
            self.assertEqual(a.mem,copy_before)
        for kind in ('actor','vtable','unavailable','physical','logical','private_alias'):
            a,p,cache=native()
            if kind=='actor':a.q(p+0x508,m.ACTOR+1)
            elif kind=='vtable':a.q(p,0x548CB68)
            elif kind=='unavailable':a.put(p+0xE91,b'\1')
            elif kind=='physical':a.i(0x67EF9E4,10001)
            elif kind=='logical':a.i(cache+0x898,10001^0xA59CF5B6)
            else:a.i(0x67EF9E4,10001);a.i(cache+0x898,10298^0xA59CF5B6)
            with self.subTest(kind=kind),self.assertRaises(ValueError):m.native_context(m.BoundedRead(a.read),0x400000,10011)

    def test_original17_code_guards108bytes_mismatch_reject_without_execution(self):
        proof=json.loads((HERE/'gaibang_skill_lookup_native.json').read_text(encoding='utf8'));a=Memory()
        for row in proof['guards']:a.put(int(row['va'],16),bytes.fromhex(row['expected_hex']))
        checked=m.validate_code_guards(a.read,0x400000,proof,HASH)
        self.assertEqual(len(checked),17);self.assertEqual(sum(n for _,n in a.calls),108)
        first=proof['guards'][0];a.put(int(first['va'],16),b'\0'*first['size'])
        with self.assertRaisesRegex(ValueError,'mismatch'):m.validate_code_guards(a.read,0x400000,proof,HASH)
        proof['original_exe_sha256']='0'*64
        with self.assertRaises(ValueError):m.validate_code_guards(a.read,0x400000,proof,HASH)

    def test_exact_behavior_lookup_guards_share_original_hash_proof_and_fail_closed(self):
        proof=json.loads((HERE/'gaibang_behavior_lookup_native.json').read_text(encoding='utf8'));a=Memory()
        for row in proof['guards']:a.put(int(row['va'],16),bytes.fromhex(row['expected_hex']))
        checked=m.validate_behavior_guards(a.read,0x400000,proof,proof['shared_proof_sha256'],HASH)
        self.assertEqual(len(checked),3);self.assertEqual(sum(n for _,n in a.calls),20)
        with self.assertRaises(ValueError):m.validate_behavior_guards(a.read,0x400000,proof,'0'*64,HASH)
        bad=copy.deepcopy(proof);bad['guards'][0]['va']='0x123456'
        with self.assertRaises(ValueError):m.validate_behavior_guards(a.read,0x400000,bad,proof['shared_proof_sha256'],HASH)
        a.put(int(proof['guards'][0]['va'],16),b'\0'*6)
        with self.assertRaises(ValueError):m.validate_behavior_guards(a.read,0x400000,proof,proof['shared_proof_sha256'],HASH)

    def test_exact_client_lua_tail_four_reflected_guards25bytes_never_execute_source(self):
        proof=json.loads((HERE/'gaibang_phase_layout_native.json').read_text(encoding='utf8'));a=Memory()
        for row in proof['guards']:a.put(int(row['va'],16),bytes.fromhex(row['expected_hex']))
        checked=m.validate_layout_guards(a.read,0x400000,proof,HASH)
        self.assertEqual(len(checked),4);self.assertEqual(sum(n for _,n in a.calls),25)
        bad=copy.deepcopy(proof);bad['guards'][2]['size']=16
        with self.assertRaises(ValueError):m.validate_layout_guards(a.read,0x400000,bad,HASH)
        a.put(int(proof['guards'][0]['va'],16),b'\0'*6)
        with self.assertRaises(ValueError):m.validate_layout_guards(a.read,0x400000,proof,HASH)

    def test_observed_public10001_unavailable_cache_sentinel_keeps_raw_and_physical_authority(self):
        a,p,cache=native(10001);a.i(cache+0x898,0xFFFFFFFF^0xA59CF5B6);before=dict(a.mem)
        data=m.native_context(m.BoundedRead(a.read),0x400000,10001)
        self.assertEqual(data['physical_map'],10001);self.assertIsNone(data['logical_map'])
        self.assertEqual(data['cache_map_status'],'unavailable_sentinel')
        self.assertEqual(data['cache_decoded'],4294967295);self.assertEqual(data['cache_raw'],0x5A630A49)
        self.assertEqual(a.mem,before)
        # The sentinel does not relax the native map or permit a private map.
        with self.assertRaises(ValueError):m.native_context(m.BoundedRead(a.read),0x400000,10011)
        with self.assertRaises(ValueError):m.native_context(m.BoundedRead(a.read),0x400000,10298)
        for wrong in (10011,10298,0):
            a.i(cache+0x898,wrong^0xA59CF5B6)
            with self.assertRaises(ValueError):m.native_context(m.BoundedRead(a.read),0x400000,10001)
        # A change between sentinel and an available cache is a scope change,
        # not silently normalized to an identical logical ID.
        a.i(cache+0x898,10001^0xA59CF5B6)
        matched=m.native_context(m.BoundedRead(a.read),0x400000,10001)
        self.assertNotEqual(data,matched);self.assertEqual(matched['cache_map_status'],'matched_public_map')

    def test_any_owner_process_or_public_scope_change_rejects_finalization(self):
        info,state,doc=scope();before=m.validate_scope(info,state,doc,record())
        for field,value in (('scene','f'*32),('map_id',10001),('nonce','f'*32),('revision',4)):
            after=dict(before);after[field]=value
            with self.assertRaises(ValueError):m.verify_unchanged(before,after,info,info,record(),record())
        for field,value in (('pid',999),('created',999),('exe','C:/wrong.exe')):
            end=record();end['owner'][field]=value
            with self.assertRaises(ValueError):m.verify_unchanged(before,before,info,info,record(),end)
        end=record();end['state']='complete'
        with self.assertRaises(ValueError):m.verify_unchanged(before,before,info,info,record(),end)

    def test_cli_has_only_session_no_pid_address_output_or_live_operation_switch(self):
        for argument in ('--pid','--address','--boss','--output','--execute'):
            with patch('sys.stderr',new_callable=io.StringIO),patch.object(m,'run') as run:
                with self.assertRaises(SystemExit):m.main(['--session',TOKEN,argument,'1'])
                run.assert_not_called()

if __name__=='__main__':unittest.main()
