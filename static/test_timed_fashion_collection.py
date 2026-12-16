"""原限时模板转原衣柜ID、到期视图及原子保存；只用临时角色档。"""
from dataclasses import replace
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_native_gifts as fixtures
from native_fashion import Fashion
from native_purchase_store import Offer
from fashion_protocol import build_set_wire,decode_set_wire,build_collect_result
from fashion_expiry import effective_set_wire
from timed_fashion_catalog import aliases
from role_fashion_projection import project_role_fashion

def op(p):return int.from_bytes(p[4:8],'big')

class TimedFashionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.GiftTests.setUpClass()
    def setUp(self):
        self.fixture=fixtures.GiftTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.mall=self.fixture.mall;self.now=1000;self.mall.store.wall_clock=lambda:self.now
        self.role=dict(fixtures.ROLE);self.fashion=Fashion(self.mall,self.role,lambda *a,**kw:None)
        self.baseline=copy.deepcopy(self.mall.store.state)
    def acquire(self,tid,token='acquire'):
        self.mall.store.purchase(Offer(str(tid),tid,1,'points',1),1,token);self.mall._restore()
        return next(i for i in self.mall.store.state.items if i.template_id==tid)
    def packet(self,mid,body,tick=1):
        return struct.pack('>IIIIQI',28+len(body),mid,0,tick,self.mall.actor,mid)+body
    def raw(self,item,tick=1):return self.packet(0x48a,struct.pack('>BBHi',1,2,item.position,17),tick)
    def collect(self,item,tick=1):return self.fashion.handle_request(0x48a,self.raw(item,tick))
    def ack(self,packets):return next(p for p in packets if op(p)==0x48b)
    def reset(self):
        self.mall.store.state=copy.deepcopy(self.baseline);self.mall._restore();self.fashion.completed.clear();self.fashion.expiry_seen.clear()
    def test_all_174_collect_original_fid_expiry_source_consumption_projection_and_reload(self):
        rows=[r for r in aliases().values()if r['kind']=='appearance'];self.assertEqual(len(rows),174)
        for row in rows:
            with self.subTest(tid=row['template_id']):
                self.reset();item=self.acquire(row['template_id']);packets=self.collect(item)
                fid=row['fashion_id'];deadline=1000+row['duration']
                self.assertEqual(self.ack(packets),build_collect_result(fid,17,expire=deadline))
                self.assertNotIn(item.guid,{i.guid for i in self.mall.store.state.items})
                self.assertFalse(any(i.guid==item.guid for i in self.mall.store.state.equipped))
                self.assertEqual(self.mall.store.state.fashion_owned,{fid:deadline})
                ids=[0]*35;slot=row['positions'][0]-16;ids[slot]=fid
                self.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
                self.assertEqual(project_role_fashion(self.mall.store.state,now=1000)['equipment'][slot+16],row['canonical_template'])
                loaded=self.fixture.attach().store.state
                self.assertEqual(loaded.fashion_owned,{fid:deadline})
                self.assertEqual(project_role_fashion(loaded,now=deadline)['equipment'][slot+16],0)
    def test_original_container_transfer_and_use_convert_to_collection(self):
        for row in aliases().values():
            for action in(1,3):
                with self.subTest(tid=row['template_id'],action=action):
                    self.reset();item=self.acquire(row['template_id'])
                    body=(struct.pack('>BBHBHHi',1,2,item.position,1,row['positions'][0],0,77)if action==1 else
                          struct.pack('>BBHBIHHHi',3,2,item.position,0,0,0,0,0,77))
                    raw=self.packet(0x3e80,body);packets=self.fashion.handle_legacy_material(0x3e80,raw)
                    self.assertEqual(int.from_bytes(packets[-1][13:17],'big',signed=True),0)
                    self.assertEqual(self.ack(packets),build_collect_result(row['fashion_id'],0,expire=1000+row['duration'],notify=1))
                    self.assertFalse(any(op(p)==0x3e83 for p in packets))
                    before=self.mall.store.path.read_bytes();replayed=self.fashion.handle_legacy_material(0x3e80,raw)
                    self.assertEqual(int.from_bytes(replayed[-1][17:21],'big'),item.template_id)
                    self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_active_clock_is_not_reset_by_collection(self):
        item=self.acquire(6100967);item=replace(item,expire_time=1200,expire_duration=0)
        bag=[item if i.guid==item.guid else i for i in self.mall.store.state.items]
        self.fashion.commit(bag=bag);self.now=1100;self.collect(item)
        self.assertEqual(self.mall.store.state.fashion_owned,{4057:1200})
    def test_expiry_drops_model_and_both_dye_indices_without_changing_saved_preset(self):
        item=self.acquire(6100967);self.collect(item);fid=4057;deadline=self.mall.store.state.fashion_owned[fid]
        ids=[0]*35;ids[2]=fid;dye=[0]*35;dye[2]=3;tie=[0]*35;tie[2]=7
        wire=build_set_wire(ids,name='临时玄冥',dye=dye,tie_dye=tie,face_model_slot=8)
        self.fashion.commit(sets={1:wire.hex()},active=1);before=self.mall.store.path.read_bytes()
        self.assertEqual(effective_set_wire(wire,{fid:deadline},deadline-1),wire)
        self.now=deadline;effective=decode_set_wire(effective_set_wire(wire,{fid:deadline},deadline))
        self.assertEqual((effective['fashion_ids'][2],effective['dye'][2],effective['tie_dye'][2]),(0,0,0))
        self.assertEqual((effective['name'],effective['face_model_slot']),('临时玄冥'.encode(),8))
        packets=self.fashion.expire();self.assertEqual([op(p)for p in packets],[0x48c,0x48b])
        self.assertIn(effective_set_wire(wire,{fid:deadline},deadline),packets[0]);self.assertNotIn(wire,packets[0])
        self.assertEqual(self.fashion.expire(),[]);self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(project_role_fashion(self.mall.store.state,now=deadline)['equipment'][18],0)
        self.assertEqual(self.fashion.validate_outfit_ids(ids),'fashion_expired')
    def test_expiry_refreshes_existing_profile_owner_once(self):
        item=self.acquire(6100967);self.collect(item);calls=[]
        self.fashion.post_commit=lambda:calls.append('profile')or[]
        self.now=self.mall.store.state.fashion_owned[4057]
        self.fashion.expire();self.fashion.expire();self.assertEqual(calls,['profile'])
    def test_learned_skill_profile_uses_the_same_expired_fashion_view(self):
        from literal_skill_books import project
        from career_profiles import load_profiles
        from native_growth_profile import compose_profile
        item=self.acquire(6100967);self.collect(item);deadline=self.mall.store.state.fashion_owned[4057]
        ids=[0]*35;ids[2]=4057;self.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
        progress={'literal':{'items':[2020146],'receipts':{}}};base=compose_profile(load_profiles()[5],self.mall.store.state)
        before=project(base,progress,state=self.mall.store.state,now=deadline-1)
        expired=project(base,progress,state=self.mall.store.state,now=deadline)
        self.assertEqual(before['_literal_fashion_equipped'][2],4057)
        self.assertEqual(expired['_literal_fashion_equipped'][2],0)
        self.assertEqual(before['_literal_book_skills'],expired['_literal_book_skills'])
    def test_expired_saved_set_can_equip_its_remaining_live_parts(self):
        item=self.acquire(6100967);self.collect(item);ids=[0]*35;ids[2]=4057;wire=build_set_wire(ids)
        self.fashion.commit(sets={1:wire.hex()},active=0);self.now=self.mall.store.state.fashion_owned[4057]
        packets=self.fashion.handle_request(0x48a,self.packet(0x48a,b'\3\1'+bytes(4),5))
        self.assertEqual(op(packets[0]),0x48c);self.assertEqual(int.from_bytes(packets[1][12:16],'big',signed=True),0)
        self.assertEqual(self.mall.store.state.fashion_sets[1],wire.hex())
    def test_active_temporary_duplicate_rejects_then_expired_can_renew(self):
        first=self.acquire(6100967);self.collect(first);deadline=self.mall.store.state.fashion_owned[4057]
        second=self.acquire(6100967,'second');before=self.mall.store.path.read_bytes()
        self.assertLess(int.from_bytes(self.ack(self.collect(second,2))[12:16],'big',signed=True),0)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.now=deadline;self.collect(second,3)
        self.assertEqual(self.mall.store.state.fashion_owned[4057],deadline+2592000)
    def test_permanent_upgrades_temporary_and_cannot_be_downgraded(self):
        first=self.acquire(6100967);self.collect(first)
        permanent=self.acquire(6100963,'permanent');self.collect(permanent,2)
        self.assertEqual(self.mall.store.state.fashion_owned,{4057:0})
        temporary=self.acquire(6100967,'temporary');before=self.mall.store.path.read_bytes()
        self.assertLess(int.from_bytes(self.ack(self.collect(temporary,3))[12:16],'big',signed=True),0)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_disk_failure_keeps_source_ownership_clock_and_request_history(self):
        item=self.acquire(6100967);before=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            self.assertEqual(self.collect(item),[build_collect_result(0,17,error=-120008)])
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertEqual(self.mall.store.state.fashion_owned,{})
        self.assertEqual(self.fashion.completed,{})
        self.assertEqual(self.items_clock(item),(0,2592000))
    def items_clock(self,item):
        saved=next(i for i in self.mall.store.state.items if i.guid==item.guid)
        return saved.expire_time,saved.expire_duration
    def test_expired_source_invalid_actor_slot_and_batch_do_not_consume(self):
        item=self.acquire(6100967);expired=replace(item,expire_time=999,expire_duration=0)
        self.fashion.commit(bag=[expired if i.guid==item.guid else i for i in self.mall.store.state.items]);before=self.mall.store.path.read_bytes()
        self.assertLess(int.from_bytes(self.ack(self.collect(expired))[12:16],'big',signed=True),0)
        for slot,count in((17,0),(18,2)):
            body=struct.pack('>BBHBHHi',1,2,item.position,1,slot,count,77)
            reply=self.fashion.handle_legacy_material(0x3e80,self.packet(0x3e80,body,2))
            self.assertLess(int.from_bytes(reply[-1][13:17],'big',signed=True),0)
        raw=bytearray(self.packet(0x3e80,struct.pack('>BBHBHHi',1,2,item.position,1,18,0,77),3));raw[23]^=1
        self.assertEqual(self.fashion.handle_legacy_material(0x3e80,bytes(raw)),[])
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_all_mounts_and_tack_collect_original_wardrobe_with_original_duration(self):
        rows=[r for r in aliases().values()if r['kind']in('mount','tack')];self.assertEqual(len(rows),25)
        for row in rows:
            with self.subTest(tid=row['template_id']):
                self.reset();item=self.acquire(row['template_id'])
                result=self.ack(self.collect(item))
                self.assertEqual(result,build_collect_result(row['fashion_id'],17,expire=1000+row['duration']))
                ids=[0]*35;ids[row['positions'][0]-16]=row['fashion_id']
                self.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
                projected=project_role_fashion(self.mall.store.state,now=1000)['equipment']
                self.assertEqual(projected[row['positions'][0]],row['canonical_template'])

    def test_two_gender_restricted_original_styles_can_collect_but_only_matching_model_can_wear(self):
        definitions=self.fashion.definitions;restricted=[]
        for row in aliases().values():
            if row['kind']!='appearance':continue
            demand=definitions[row['fashion_id']]['sex_demand']
            if set(demand)!={1,2,3}:restricted.append((row,demand))
        self.assertEqual(len(restricted),2)
        for row,demand in restricted:
            self.reset();item=self.acquire(row['template_id']);self.collect(item)
            ids=[0]*35;ids[row['positions'][0]-16]=row['fashion_id']
            for sex in(1,2,3):
                self.role['model']=(sex-1).to_bytes(4,'big').hex()
                self.assertEqual(self.fashion.validate_outfit(ids),None if sex in demand else'fashion_gender_mismatch')

if __name__=='__main__':unittest.main()
