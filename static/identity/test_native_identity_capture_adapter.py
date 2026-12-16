"""Temporary actual-store trap lifecycle; current-table row is explicit fixture."""
import copy,json,struct,sys,unittest,hashlib
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request
from native_identity_capture import NativeCapture,create_native_capture,approved_ordinary_provider
from native_items import NormalItem
from native_purchase_store import PurchaseStore
import identity_hunting_capture as rules

class CaptureAdapter(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f;d=rules.catalog.capture_animal(30101001);a=d['original_definition']['attributes']
        doc=json.loads(Path(__file__).with_name('hunting_source_join.json').read_text('utf8'))
        p=next(x for x in doc['placements']if x['map_id']==10011 and int(x['original']['TypeId'])==30101001)['original']
        point=dict(key='10011:'+p['InstanceID'],point_id=int(p['InstanceID']),map_id=10011,template_id=30101001,animal_id=30101001,
            x=int(p['PosX']),y=int(p['PosY']),layer=0,heading_radians=0,
            definition=dict(original_definition=d['original_definition'],hp=int(a['nMAX_HP']),level=int(a['nLevel']),name=a['szName'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))
        f.rt.resources=NS(map_points=lambda mid:[copy.deepcopy(point)]if mid==10011 else[])
        f.terrain.pos=(point['x'],point['y'],1000,0);self.rid=f.spawn()
        proposed=copy.deepcopy(f.store.state);proposed.items=[NormalItem(30102001,123456,3,0,flags=1)];f.store._commit(proposed)
        # Explicit fixture only: live requires current read_hunting_trap_table.
        definition=dict(native_verified=True,dwAnimalTrapID=30102001,nEffectTimeSec=300,nEffectRange=50,nCaptureRate1=100,nCaptureRate2=0,
            nCaptureRatePreyer=0,nCaptureRateReptile=0,nCaptureRateRare=0,nCaptureLvLowerLimit=0,nCaptureLvUpperLimit=31)
        self.rt=NativeCapture(f.host,f.rt,definitions={30102001:definition},rarity_provider=lambda _:False,policy=rules.POLICY)
        self.raw=request(0x3e80,struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,77),67)
    def place(self,target_rid=None,min_evade=2):
        # Freeze server UUID fixture to a non-evaded original2% animal roll.
        key=str(target_rid or self.rid)+':1'
        token=next('fixture'+str(i)for i in range(100)if int.from_bytes(hashlib.sha256(('fixture'+str(i)+':'+key+':evade').encode()).digest(),'big')%100>=min_evade)
        with patch('native_identity_capture.uuid.uuid4',return_value=NS(hex=token)):return self.rt.handle_request(0x3e80,self.raw)
    def rare_target(self,animal_id=30101009):
        d=rules.catalog.capture_animal(animal_id);attrs=d['original_definition']['attributes'];ctx=self.rt._context()
        target=dict(resource_verified=True,owner=ctx['actor'],scene=ctx['scene'],map_id=ctx['map_id'],alive=True,
            animal_id=animal_id,template_id=int(attrs['dwNpcID']),original_definition=d['original_definition'],rare=True,
            rid=self.rid+1,generation=1,position=list(ctx['physical_position']))
        self.f.rt.targets=lambda:[copy.deepcopy(target)]
        self.rt.rarity_provider=lambda _:True
        return target,int(d['original']['nDodgeTrapRate'])
    def test_actual_item_consumption_cage_award_capture_removal_and_disk_reload(self):
        self.place();f=self.f
        self.assertEqual(next(i.count for i in f.store.state.items if i.template_id==30102001),2)
        self.assertEqual(len(self.rt.state['traps']),1);self.assertFalse(any(i.template_id==30101001 for i in f.store.state.items))
        self.assertNotIn('281',f.store.state.achievements.get('counters',{}))
        f.clock.now+=1;out=self.rt.poll_replies()
        self.assertEqual([(i.count,i.flags)for i in f.store.state.items if i.template_id==30101001],[(1,1)])
        self.assertNotIn('281',f.store.state.achievements.get('counters',{}))
        self.assertFalse(f.rt.visible);self.assertIn(self.rid,f.rt.suppressed)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x597 for p in out))
        f.clock.now+=2;f.rt.poll_replies();self.assertFalse(f.rt.visible)
        loaded=PurchaseStore(f.path,f.host.mall.actor,f.policies,wall_clock=f.clock);self.assertEqual(loaded.state,f.store.state)
        old=f.path.read_bytes();self.rt.handle_request(0x3e80,self.raw);self.assertEqual(old,f.path.read_bytes())
        self.assertNotIn('281',loaded.state.achievements.get('counters',{}))

    def test_referenced_rare_capture_records_type61_in_the_capture_commit(self):
        target,dodge=self.rare_target()
        self.rt.definitions[30102001].update(nCaptureRate1=0,nCaptureRateRare=100,nCaptureLvUpperLimit=255)
        self.place(target['rid'],dodge);self.f.clock.now+=1;self.rt.poll_replies()
        counters=self.f.store.state.achievements['counters']
        self.assertEqual(counters['397'],1)
        loaded=PurchaseStore(self.f.path,self.f.host.mall.actor,self.f.policies,wall_clock=self.f.clock)
        self.assertEqual(loaded.state.achievements['counters']['397'],1)
        saved=self.f.path.read_bytes();self.place(target['rid'],dodge)
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.f.store.state.achievements['counters']['397'],1)

    def test_failed_rare_capture_does_not_record_type61(self):
        target,dodge=self.rare_target()
        self.rt.definitions[30102001]['nCaptureRate1']=0
        self.rt.definitions[30102001].update(nCaptureRateRare=0,nCaptureLvUpperLimit=255)
        self.place(target['rid'],dodge);f=self.f;f.clock.now+=1;self.rt.poll_replies()
        self.assertFalse(any(i.template_id==30101001 for i in f.store.state.items))
        self.assertNotIn('397',f.store.state.achievements.get('counters',{}))
    def test_capture_disk_error_keeps_trap_and_animal_then_same_roll_retry(self):
        self.place();f=self.f;f.clock.now+=1;before=copy.deepcopy(f.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture unavailable')):
            with self.assertRaises(OSError):self.rt.poll_replies()
        self.assertEqual(before,f.store.state);self.assertIn(self.rid,f.rt.visible)
        f.clock.now+=1;self.rt.poll_replies();self.assertEqual(sum(i.count for i in f.store.state.items if i.template_id==30101001),1)
    def test_without_verified_current_mapping_no_debit_no_false_success(self):
        self.rt.definitions={};f=self.f;old=f.path.read_bytes();self.rt.handle_request(0x3e80,self.raw)
        self.assertEqual(old,f.path.read_bytes());self.assertFalse(self.rt.state['traps'])
    def test_disconnect_cancels_without_refund_or_reward(self):
        self.place();out=self.rt.close();f=self.f
        self.assertFalse(self.rt.state['traps']);self.assertFalse(any(i.template_id==30101001 for i in f.store.state.items))
        self.assertEqual(next(i.count for i in f.store.state.items if i.template_id==30102001),2)
        self.assertTrue(out)
    def test_current_factory_actual70percent_row_atomic_award_and_reload(self):
        f=self.f;self.rt=create_native_capture(f.host,f.rt,include_original_capture_points=False)
        row=self.rt.definitions[30102001];self.assertEqual(row['dwAnimalTrapID'],3005)
        target=f.rt.targets()[0];self.assertIs(approved_ordinary_provider(target),False)
        altered=copy.deepcopy(target);altered['animal_id']=2400015;self.assertIsNone(approved_ordinary_provider(altered))
        key=str(self.rid)+':1'
        def roll(token,label):return int.from_bytes(hashlib.sha256((token+':'+key+':'+label).encode()).digest(),'big')%100
        token=next('current'+str(i)for i in range(1000)if roll('current'+str(i),'capture')<70 and roll('current'+str(i),'evade')>=2)
        with patch('native_identity_capture.uuid.uuid4',return_value=NS(hex=token)):self.rt.handle_request(0x3e80,self.raw)
        self.assertEqual(self.rt.state['traps'][token]['definition']['dwAnimalTrapID'],3005)
        f.clock.now+=1;self.rt.poll_replies()
        self.assertEqual(sum(i.count for i in f.store.state.items if i.template_id==30101001),1)
        loaded=PurchaseStore(f.path,f.host.mall.actor,f.policies,wall_clock=f.clock);self.assertEqual(loaded.state,f.store.state)

if __name__=='__main__':unittest.main()
