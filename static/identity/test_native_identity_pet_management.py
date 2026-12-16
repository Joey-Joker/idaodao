"""Real current Store/Identity/NativePets dispatcher; all files are temporary."""
import copy,json,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request,ACTOR
from native_identity_pet_management import Management,POLICY_METADATA
from native_identity_pets import adoption_record
from native_purchase_store import PurchaseStore,VERSION
from native_items import NormalItem
import identity_pet_management_protocol as wire
import identity_hunting_pet_catalog as pets


def replies(out):return [p for p in out if int.from_bytes(p[4:8],'big')==0x48dc]
def error(out):return struct.unpack_from('>i',replies(out)[0],12)[0]
def notifications(out,tag):return [p for p in out if int.from_bytes(p[4:8],'big')==0x48dd and p[12]==tag]


class Production(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.rt=self.f.host.pets;self.management=Management(self.rt);self.flow=7000
        p=copy.deepcopy(self.f.store.state);state=self.rt.state
        self.pet=adoption_record(pets.row(30101001),3,'management-fixture',1000);self.rid=self.pet['rid'];self.key=str(self.rid)
        state['owned'][self.key]=copy.deepcopy(self.pet);state['origins'][self.key]={'fixture':True}
        state['receipts']['fixture-old-adopt']={'at':1000,'pet':self.key}
        p.identity['activities']['pets']=state;self.f.store._commit(p)
    def raw(self,body,flow=None,owner=ACTOR):
        if flow is None:self.flow+=1;flow=self.flow
        raw=request(0x48db,body,flow)
        return raw[:16]+owner.to_bytes(8,'big')+raw[24:]
    def rename(self,name,*,rid=None,flow=None):return self.raw(wire.rename_body(self.rid if rid is None else rid,name),flow)
    def delete(self,*,rid=None,flow=None):return self.raw(wire.delete_body(self.rid if rid is None else rid),flow)
    def send(self,raw):return self.management.handle_request(0x48db,raw)
    def follow(self,rid=None):
        return self.rt.handle_request(0x48db,self.raw(b'\4'+struct.pack('>iQiiiQ',1,self.rid if rid is None else rid,0,90011,0,ACTOR)))
    def test_01_current_store_rename_persists_authoritative_record(self):
        self.assertEqual(json.loads(self.f.path.read_bytes())['version'],VERSION);before=copy.deepcopy(self.f.store.state)
        out=self.send(self.rename('小虎'));self.assertEqual(error(out),0)
        self.assertEqual(self.rt.state['owned'][self.key]['name'],'小虎')
        self.assertEqual(len(notifications(out,13)),1);self.assertEqual(len(notifications(out,1)),1)
        self.assertEqual(self.f.store.state.wallets,before.wallets)
        self.assertEqual(self.f.store.state.identity['vitality'],before.identity['vitality'])
        self.assertEqual(self.f.store.state.items,before.items);self.assertEqual(self.f.store.state.equipped,before.equipped)
    def test_02_same_name_returns_current_sync_without_receipt_or_write(self):
        before=self.f.path.read_bytes();out=self.send(self.rename(self.pet['name']))
        self.assertEqual(error(out),0);self.assertTrue(notifications(out,13));self.assertEqual(self.f.path.read_bytes(),before)
    def test_03_same_rename_receipt_is_zero_write_fresh_snapshot(self):
        raw=self.rename('名字甲');self.send(raw);before=self.f.path.read_bytes();out=self.send(raw)
        self.assertEqual(error(out),0);self.assertEqual(before,self.f.path.read_bytes());self.assertTrue(notifications(out,13))
    def test_04_old_rename_after_second_name_never_restores_old_info(self):
        a=self.rename('名字甲');self.send(a);self.send(self.rename('名字乙'));saved=self.f.path.read_bytes()
        out=self.send(a);self.assertEqual(self.f.path.read_bytes(),saved);self.assertEqual(self.rt.state['owned'][self.key]['name'],'名字乙')
        self.assertIn('名字乙'.encode(),notifications(out,13)[0]);self.assertNotIn('名字甲'.encode(),notifications(out,13)[0])
    def test_05_old_rename_after_deletion_returns_not_exist_no_resurrection(self):
        raw=self.rename('旧名字');self.send(raw);self.send(self.delete());saved=self.f.path.read_bytes();out=self.send(raw)
        self.assertEqual(error(out),wire.ERROR_NOT_EXIST);self.assertFalse(notifications(out,13));self.assertFalse(self.rt.state['owned'])
        self.assertEqual(self.f.path.read_bytes(),saved)
    def test_06_following_release_cancels_before_delete_and_drops_cost_anchor(self):
        self.follow();self.assertTrue(self.rt.state['following']);receipt=copy.deepcopy(self.rt.state['receipts'])
        out=self.send(self.delete());ack=replies(out)
        self.assertEqual(struct.unpack_from('>i',ack[0],25)[0],90041)
        self.assertEqual(ack[1][16],2);self.assertTrue(notifications(out,5));self.assertTrue(notifications(out,1))
        self.assertFalse(self.rt.state['following']);self.assertNotIn(self.key,self.rt.state['owned']);self.assertNotIn(self.key,self.rt.state['origins'])
        self.assertEqual(self.rt.state['receipts'],receipt)
        before=self.f.path.read_bytes();self.f.clock.now+=600;self.assertEqual(self.rt.poll_replies(),[]);self.assertEqual(self.f.path.read_bytes(),before)
    def test_07_repeated_delete_returns_original_not_exist_current_list(self):
        raw=self.delete();self.send(raw);before=self.f.path.read_bytes();out=self.send(raw)
        self.assertEqual(error(out),wire.ERROR_NOT_EXIST);self.assertFalse(notifications(out,5));self.assertTrue(notifications(out,1));self.assertEqual(before,self.f.path.read_bytes())
    def test_08_other_following_pet_is_preserved(self):
        p=copy.deepcopy(self.f.store.state);s=self.rt.state;r=adoption_record(pets.row(30101002),3,'second-pet',1000);key=str(r['rid'])
        s['owned'][key]=r;s['origins'][key]={'fixture':True};p.identity['activities']['pets']=s;self.f.store._commit(p)
        self.follow(r['rid']);follow=copy.deepcopy(self.rt.state['following']);out=self.send(self.delete())
        self.assertEqual(self.rt.state['following'],follow);self.assertEqual(len(replies(out)),1);self.assertNotIn(self.key,self.rt.state['owned'])
    def test_09_dead_frozen_pet_uses_same_burial_not_invented_gate(self):
        p=copy.deepcopy(self.f.store.state);r=p.identity['activities']['pets']['owned'][self.key]
        r['life_state']=2;r['frozen_time']=1000;r['status_mask']=32;r['birth_time']=0;self.f.store._commit(p)
        self.f.clock.now=100000000;out=self.send(self.delete());self.assertEqual(error(out),0);self.assertFalse(self.rt.state['owned'])
    def test_10_foreign_owner_cannot_rename_or_delete(self):
        before=self.f.path.read_bytes()
        for body in(wire.rename_body(self.rid,'外来'),wire.delete_body(self.rid)):
            self.assertEqual(self.send(self.raw(body,owner=ACTOR+1)),[])
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_11_unknown_pet_returns_not_exist_and_keeps_all_state(self):
        before=self.f.path.read_bytes()
        for raw in(self.rename('未知',rid=self.rid+1),self.delete(rid=self.rid+1)):
            self.assertEqual(error(self.send(raw)),wire.ERROR_NOT_EXIST)
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_12_bad_packets_do_not_escape_or_modify_store(self):
        before=self.f.path.read_bytes()
        for body in(b'\2',b'\2'+b'\0'*8,b'\5',b'\5'+struct.pack('>QI',self.rid,40)+b'x'*40,wire.delete_body(self.rid)+b'x'):
            self.assertEqual(self.send(self.raw(body)),[])
        for raw in(self.rename('安全')+b'x',self.delete()[:-1]):self.assertEqual(self.send(raw),[])
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_13_nonempty_utf8_31byte_boundary(self):
        good='猫'*10+'x';out=self.send(self.rename(good));self.assertEqual(error(out),0);self.assertEqual(self.rt.state['owned'][self.key]['name'],good)
        before=self.f.path.read_bytes()
        for text in('','x'*32,'猫'*11,'x\0y'):
            raw=text.encode()+b'\0';body=b'\5'+struct.pack('>QI',self.rid,len(raw))+raw
            self.assertEqual(self.send(self.raw(body)),[])
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_14_rename_disk_failure_zero_mutation_then_retry_once(self):
        raw=self.rename('保存后');before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('temp disk')):out=self.send(raw)
        self.assertEqual(error(out),wire.ERROR_CANNOT_SET_NAME);self.assertFalse(notifications(out,13));self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(error(self.send(raw)),0);saved=self.f.path.read_bytes();self.send(raw);self.assertEqual(self.f.path.read_bytes(),saved)
    def test_15_release_disk_failure_does_not_cancel_follow_or_erase_pet(self):
        self.follow();raw=self.delete();before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('temp disk')):out=self.send(raw)
        self.assertEqual(error(out),wire.ERROR_INVALID_REQUEST);self.assertEqual(len(replies(out)),1);self.assertFalse(notifications(out,5))
        self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved);self.assertTrue(self.rt.state['following'])
        self.assertEqual(error(self.send(raw)),0);self.assertFalse(self.rt.state['following'])
    def test_16_loaded_alive_player_scope_is_required(self):
        before=self.f.path.read_bytes();self.f.c.scene_ready=False
        self.assertNotEqual(error(self.send(self.rename('未加载'))),0);self.f.c.scene_ready=True
        p=copy.deepcopy(self.f.store.state);p.powers[0]=(0,p.powers[0][1]);self.f.store._commit(p);before=self.f.path.read_bytes()
        self.assertNotEqual(error(self.send(self.delete())),0);self.assertEqual(self.f.path.read_bytes(),before)
    def test_17_adopt_receipt_survives_release_old_cage_request_no_rebirth(self):
        p=copy.deepcopy(self.f.store.state);p.items=[NormalItem(30101002,3333333,1,0,flags=1)];self.f.store._commit(p)
        raw=request(0x3e80,struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,77),500)
        self.rt.handle_request(0x3e80,raw);new=next(r for k,r in self.rt.state['owned'].items()if k!=self.key)
        self.send(self.delete(rid=new['rid']));before=self.f.path.read_bytes();self.rt.handle_request(0x3e80,raw)
        self.assertEqual(self.f.path.read_bytes(),before);self.assertNotIn(str(new['rid']),self.rt.state['owned'])
    def test_18_reload_preserves_name_and_current_receipt_state(self):
        raw=self.rename('持久名字');self.send(raw)
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)
        self.f.store.state=loaded.state;before=self.f.path.read_bytes();out=self.send(raw)
        self.assertEqual(self.rt.state['owned'][self.key]['name'],'持久名字');self.assertIn('持久名字'.encode(),notifications(out,13)[0]);self.assertEqual(before,self.f.path.read_bytes())
    def test_19_real_identity_and_pets_dispatcher_uses_management_component(self):
        self.assertIsInstance(self.rt.management,Management)
        raw=self.rename('真实派发');out=self.f.host.handle_request(0x48db,raw)
        self.assertEqual(error(out),0);self.assertEqual(self.rt.state['owned'][self.key]['name'],'真实派发')
        out=self.rt.handle_request(0x48db,self.delete());self.assertEqual(error(out),0);self.assertFalse(self.rt.state['owned'])
    def test_20_other_tags_unhandled_and_explicit_policy_no_implicit_cost(self):
        self.assertIsNone(self.management.handle_request(0x172,self.rename('未路由')))
        for body in(b'',b'\1'+bytes(4),b'\4',b'\6',b'\xff'):
            self.assertIsNone(self.management.handle_request(0x48db,self.raw(body)))
        self.assertEqual(POLICY_METADATA['rename_price'],0);self.assertEqual(POLICY_METADATA['original_rename_fee'],'unresolved')


if __name__=='__main__':unittest.main()
