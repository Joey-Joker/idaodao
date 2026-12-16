"""Dye material transactions, restart recovery and original decoder checks."""
import copy,json,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_purchase_store import PurchaseStore,ItemPolicy
from native_items import NormalItem,build_update
from native_fashion import Fashion
from fashion_protocol import build_set_wire,decode_set_wire
from fashion_dye_protocol import decode_dye,encode_record,decode_dye_request,build_dye_result
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar,decode_avatar

ACTOR=0x10000034fa033

def request(*,ids=(8272,),bits=1,values=(0.3,0.5,0.8,1.2),save=0,restore=0,callback=123,dye=None):
    if dye is None:dye=struct.pack('>BB4fQi',1,bits,*values,0,0)
    body=struct.pack('>Bi',5,len(ids))+struct.pack('>'+str(len(ids))+'i',*ids)+struct.pack('>iBB',0,restore,save)+dye+struct.pack('>i',callback)
    return struct.pack('>IIIIQI',28+len(body),0x48a,0,1,ACTOR,0x48a)+body

class DyeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json'
        self.policies={i:ItemPolicy('normal',9999,allowed_flags=(0,1))for i in(2490091,2490092,2490093,2490908)}
        self.store=PurchaseStore(self.path,ACTOR,self.policies)
        self.store.state.items=[NormalItem(2490091,1,20,0,flags=1),NormalItem(2490091,2,20,1),NormalItem(2490092,3,10,2)]
        self.store.state.fashion_owned={8271:0,8272:0,8273:0,8274:0}
        ids=[0]*35;ids[2]=8272
        self.store.state.fashion_sets={1:build_set_wire(ids).hex()};self.store.state.fashion_active=1
        self.store._commit(self.store.state);self.events=[]
        effect=SimpleNamespace(powers=copy.deepcopy(self.store.state.powers),ready_at={})
        bag=SimpleNamespace(items={},effect_handler=effect)
        items=SimpleNamespace(bag=bag,actor=ACTOR,equipment=[])
        def restore():bag.items={(i.container,i.position):i for i in self.store.state.items}
        restore()
        self.mall=SimpleNamespace(store=self.store,items=items,_restore=restore,
            snapshot_packets=lambda:[build_update(self.store.state.items)])
        self.fashion=Fashion(self.mall,{'actor_id':ACTOR,'model':bytes(4).hex()},lambda k,**v:self.events.append((k,v)))
    def tearDown(self):self.tmp.cleanup()
    def apply(self,**kwargs):return self.fashion.handle_request(0x48a,request(**kwargs))
    def test_original_cost_split_stacks_and_restart(self):
        self.apply()
        self.assertEqual([(i.guid,i.count)for i in self.store.state.items],[(2,10),(3,10)])
        state=PurchaseStore(self.path,ACTOR,self.policies).state
        self.assertAlmostEqual(decode_dye(bytes.fromhex(state.fashion_dyes[8272]['current']))['values'][0],0.3)
        projection=project_role_fashion(state)
        self.assertEqual(projection['equip_dyes'][0][:2],(18,1))
        avatar=encode_avatar(projection['equipment'],dyes=projection['equip_dyes'])
        self.assertEqual(decode_avatar(avatar)['dyes'],projection['equip_dyes'])
    def test_replayed_success_after_restart_never_charges_twice(self):
        self.apply();raw=self.path.read_bytes()
        self.store.state=PurchaseStore(self.path,ACTOR,self.policies).state
        self.apply()
        self.assertEqual(self.path.read_bytes(),raw)
    def test_material_shortage_rejects_whole_multi_piece_operation(self):
        raw=self.path.read_bytes();before=copy.deepcopy(self.store.state)
        result=self.apply(ids=(8271,8272,8273,8274))
        self.assertEqual(struct.unpack_from('>i',result[0],12)[0],-120008)
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.store.state,before)
    def test_save_failure_leaves_materials_and_live_cache_unchanged(self):
        raw=self.path.read_bytes();before=copy.deepcopy(self.store.state);bag=dict(self.fashion.items.bag.items)
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('disk full')):
            result=self.apply()
            self.assertEqual([int.from_bytes(p[4:8],'big') for p in result],[0x48b])
            self.assertEqual(struct.unpack_from('>iBii',result[0],12),(-120008,5,0,123))
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.store.state,before)
        self.assertEqual(self.fashion.items.bag.items,bag)
    def test_advanced_uses_original_six_units_and_keeps_hue(self):
        self.apply();self.apply(bits=2,callback=124)
        self.assertEqual(next(i.count for i in self.store.state.items if i.template_id==2490092),4)
        dye=decode_dye(bytes.fromhex(self.store.state.fashion_dyes[8272]['current']))
        self.assertEqual(dye['bits'],3);self.assertAlmostEqual(dye['values'][0],0.3)
    def test_saved_color_slot_and_outfit_reference_persist(self):
        self.apply(save=1)
        state=PurchaseStore(self.path,ACTOR,self.policies).state
        self.assertEqual(decode_set_wire(bytes.fromhex(state.fashion_sets[1]))['dye'][2],1)
        self.assertEqual(state.fashion_dyes[8272]['saved'][0],state.fashion_dyes[8272]['current'])
    def test_switching_to_permanently_saved_color_is_free(self):
        self.apply(save=1);before=list(self.store.state.items)
        self.apply(save=1,callback=124)
        self.assertEqual(self.store.state.items,before)
        self.assertEqual(sum(v is not None for v in self.store.state.fashion_dyes[8272]['saved']),1)
    def test_restore_is_free_and_clears_current_appearance(self):
        self.apply();items=list(self.store.state.items);self.apply(restore=1,callback=124)
        self.assertEqual(self.store.state.items,items)
        self.assertEqual(project_role_fashion(self.store.state)['equip_dyes'],[])
    def test_unowned_expired_invalid_color_and_duplicate_ids_rejected(self):
        raw=self.path.read_bytes()
        for args in ({'ids':(1059,)},{'values':(2,0.5,0.8,1.2)},{'bits':2,'values':(0.3,9,1,1)},
                     {'ids':(8272,8272)},{'values':(float('nan'),0.5,0.8,1.2)}):self.apply(**args)
        self.assertEqual(self.path.read_bytes(),raw)
        self.store.state.fashion_owned[8272]=1
        self.apply();self.assertEqual(self.path.read_bytes(),raw)
    def test_outfit_cannot_reference_unpurchased_dye_slot(self):
        ids=[0]*35;ids[2]=8272;dyes=[0]*35;dyes[2]=1
        self.assertEqual(self.fashion.validate_dye_outfit(build_set_wire(ids,dye=dyes)),'fashion_dye_not_owned')
    def test_original_client_decoder_accepts_request_record_and_avatar(self):
        from emulate_empty_actor import CPU,OUTPUT
        payload=request()[28:];cpu=CPU(payload)
        self.assertEqual(cpu.run(0x3af99c0),(0,len(payload)))
        self.assertEqual(cpu.read(OUTPUT+0x25e,4),123)
        self.apply(save=1);record=encode_record(8272,self.store.state.fashion_dyes[8272]);cpu=CPU(record)
        self.assertEqual(cpu.run(0x392dd20),(0,len(record)))
        self.assertEqual(cpu.read(OUTPUT,4),8272)
        self.assertEqual(cpu.bytes(OUTPUT+4,3),bytes((1,1,1)))
        self.assertEqual(cpu.bytes(OUTPUT+0x39,3),bytes((1,1,1)))
        projection=project_role_fashion(self.store.state)
        avatar=encode_avatar(projection['equipment'],dyes=projection['equip_dyes']);cpu=CPU(avatar)
        self.assertEqual(cpu.run(0x392fad0),(0,len(avatar)))
        for error in(0,-120008):
            reply=build_dye_result(92274688,error)[12:];cpu=CPU(reply)
            self.assertEqual(cpu.run(0x3afa730),(0,len(reply)))
            self.assertEqual(cpu.read(OUTPUT,4),error&0xffffffff)
            self.assertEqual(cpu.read(OUTPUT+4,1),5)
            self.assertEqual(cpu.read(OUTPUT+0x262,4),92274688)
    def test_real_four_piece_request_preserves_666_sentinel_contract(self):
        source=Path(__file__).with_name('dye_resources')/'real_basic_request.json'
        inner=bytes.fromhex(json.loads(source.read_bytes())['hex'])
        parsed=decode_dye_request(inner,ACTOR)
        self.assertEqual(parsed['fashion_set_id'],709)
        self.assertEqual(parsed['dye']['values'][1:],(666,666,666))
        from emulate_empty_actor import CPU,OUTPUT
        original=CPU(inner[28:]);self.assertEqual(original.run(0x3af99c0),(0,len(inner)-28))
        self.assertEqual(original.read(OUTPUT+0x25e,4),parsed['client_data'])
        self.assertEqual(original.read(OUTPUT+0x19,4),709)
        self.store.state.fashion_owned.update({fid:0 for fid in(5141,5142,5143,5144)})
        self.store.state.items=[NormalItem(2490091,1,60,0)]
        self.store._commit(self.store.state);self.mall._restore()
        self.fashion.handle_request(0x48a,inner)
        self.assertEqual(self.store.state.items[0].count,10)
        for fid in(5141,5142,5143,5144):
            self.assertEqual(decode_dye(bytes.fromhex(self.store.state.fashion_dyes[fid]['current']))['bits'],1)
        raw=self.path.read_bytes();self.fashion.handle_request(0x48a,inner)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_preset_color_uses_original_part_cost_and_saves_native_wire(self):
        self.store.state.fashion_owned[5142]=0
        self.store.state.items=[NormalItem(2490093,4,10,3)]
        self.store._commit(self.store.state);self.mall._restore()
        wire=struct.pack('>Bi',2,16965)+bytes(33)
        self.apply(ids=(5142,),dye=wire,save=1)
        self.assertEqual(self.store.state.items[0].count,4)
        self.assertEqual(bytes.fromhex(self.store.state.fashion_dyes[5142]['current']),wire)

    def test_freely_dye_groups_regular_areas_and_adds_detail_cost_once(self):
        self.store.state.items=[NormalItem(2490908,4,10,3)]
        self.store._commit(self.store.state);self.mall._restore()
        values=bytes((10,20,30,100,20,30,40,100,30,40,50,100))
        wire=struct.pack('>BHHihhhi',3,9353,7989,3,5325,5326,5328,12)+values+bytes(12)
        inner=request(dye=wire,save=1)
        self.fashion.handle_request(0x48a,inner)
        self.assertEqual(self.store.state.items[0].count,3)
        state=PurchaseStore(self.path,ACTOR,self.policies).state
        self.assertEqual(state.fashion_dyes[8272]['saved'][0],wire.hex())
        from emulate_empty_actor import CPU
        self.assertEqual(CPU(inner[28:]).run(0x3af99c0),(0,len(inner)-28))
        record=encode_record(8272,state.fashion_dyes[8272])
        self.assertEqual(CPU(record).run(0x392dd20),(0,len(record)))
        self.apply(dye=wire,save=1,callback=124)
        self.assertEqual(self.store.state.items[0].count,3)

    def test_freely_dye_rejects_cross_fashion_and_inconsistent_overrides(self):
        from fashion_dye_catalog import basic_cost
        wire=struct.pack('>BHHihi',3,9353,7989,1,5325,12)+bytes((10,20,30,100))+bytes(20)
        dye=decode_dye(wire)
        self.assertEqual(dict(basic_cost(8272,0,dye)),{2490908:600})
        for changed in ({'areas':(5326,)},{'values':bytes((101,))+dye['values'][1:]},{'prefab':1}):
            with self.assertRaises(ValueError):basic_cost(8272,0,{**dye,**changed})
        with self.assertRaises(ValueError):basic_cost(8271,0,dye)

    def test_hair_without_basic_material_policy_cannot_dye_for_free(self):
        from fashion_dye_catalog import basic_cost
        with self.assertRaisesRegex(ValueError,'basic_dye_not_supported_for_fashion'):
            basic_cost(5150,0,decode_dye(struct.pack('>BB4fQi',1,1,0.3,666,666,666,0,0)))

if __name__=='__main__':unittest.main()
