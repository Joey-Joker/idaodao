"""原174外装的实际穿戴事务、原模型ID投影和到期；全部临时档。"""
from dataclasses import replace
from pathlib import Path
import copy,hashlib,json,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_native_gifts as fixtures
import native_equipment
from native_equipment_catalog import catalog,legacy_appearance_ids,physical_slots,EquipmentError,LEGACY_PATH
from native_cultivation import Cultivation
from native_purchase_store import Offer,PurchaseStore,PurchaseError,VERSION
from native_items import EquipmentItem,item_wire
from native_growth_profile import compose_profile
from career_profiles import load_profiles
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar

class LegacyAppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass();cls.catalog=catalog();cls.base=load_profiles(130)[5]
        cls.original_ids=frozenset(map(int,json.loads(LEGACY_PATH.read_bytes())['items']))

    def setUp(self):
        self.fixture=fixtures.GiftTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.mall=self.fixture.mall;self.now=1000;self.mall.store.wall_clock=lambda:self.now
        self.baseline=copy.deepcopy(self.mall.store.state)
        def prepare(progress,*,equipped):
            from progression_state import scaled_powers
            profile=compose_profile(self.base,self.mall.store.state,cultivation=progress,equipped=equipped)
            return profile,scaled_powers(self.mall.store.state.powers,profile)
        self.engine=Cultivation(self.mall,dict(fixtures.ROLE,level=130,model=bytes(4).hex()),'legacy',lambda *a,**k:None,
            adapters={'equipment':native_equipment},prepare_profile=prepare,post_commit=lambda profile:[])

    def request(self,src,slot,dst,target,flow):
        body=struct.pack('>BBHBHHi',1,src,slot,dst,target,0,77)
        return struct.pack('>IIQQI',28+len(body),0x3e80,flow,self.mall.actor,0x3e80)+body

    def send(self,raw):return self.engine.handle_request(0x3e80,raw)

    def error(self,replies):return int.from_bytes(replies[-1][13:17],'big',signed=True)

    def acquire(self,tid):
        self.mall.store.purchase(Offer('legacy.'+str(tid),tid,1,'points',1),1,'acquire')
        self.mall._restore()
        return next(i for i in self.mall.store.state.items if i.template_id==tid)

    def test_original_rows_and_models_are_preserved_without_wardrobe_ids(self):
        doc=json.loads(LEGACY_PATH.read_bytes());source=LEGACY_PATH.parents[2]/doc['source'];raw=source.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),doc['source_sha256'])
        original=json.loads(raw);self.assertEqual(len(self.original_ids),174)
        self.assertEqual(len(legacy_appearance_ids()),230)
        self.assertEqual(len(self.catalog._items),9421)
        for key,row in doc['items'].items():
            prior=original['items'][key]
            self.assertEqual(original['use_texts'][key]['szTypeTips'],'外装')
            self.assertEqual(row['raw_hex'],prior['raw_hex']);self.assertEqual(row['allowed_slots'],prior['vectors']['positions'])
            self.assertEqual(row['avatars'],{k:v for k,v in prior['strings'].items()if k.startswith('avatar_')})
        for key,row in original['items'].items():
            if original['use_texts'][key]['szTypeTips']in('坐骑','马具'):
                with self.assertRaises(EquipmentError):self.catalog.row(int(key))

    def test_all_174_every_original_position_and_both_pages_wear_bind_clock_reload_and_preserve_stats(self):
        count=0
        for tid in sorted(self.original_ids):
            row=self.catalog.row(tid)
            for target in row['allowed_slots']:
                for container in(1,8):
                    with self.subTest(template=tid,slot=target,container=container):
                        self.mall.store.state=copy.deepcopy(self.baseline);self.mall._restore();self.now=1000
                        sex=next((x for x in row['sex_demand']if x in(1,2,3)),1)
                        self.engine.role['model']=(sex-1).to_bytes(4,'big').hex()
                        source=self.acquire(tid);before=compose_profile(self.base,self.mall.store.state)
                        self.assertEqual((source.expire_time,source.expire_duration),(0,row['expire_duration']))
                        raw=self.request(2,source.position,container,target,1)
                        result=self.send(raw);self.assertEqual(self.error(result),0)
                        worn=next(i for i in self.mall.store.state.equipped if i.guid==source.guid)
                        self.assertEqual((worn.position,worn.container,worn.flags,worn.expire_time,worn.expire_duration),(target,container,1,1000+row['expire_duration'],0))
                        after=compose_profile(self.base,self.mall.store.state)
                        for key in('primary','primary_cache','fight','powers','_ratings','deco_ids'):self.assertEqual(after.get(key),before.get(key))
                        projection=project_role_fashion(self.mall.store.state,now=1001)
                        self.assertEqual(projection['equipment'][target],tid)
                        self.assertEqual(self.mall.store.state.fashion_owned,{})
                        loaded=PurchaseStore(self.mall.store.path,self.mall.actor,self.mall.store.policies,wall_clock=lambda:1001)
                        self.assertIn(worn,loaded.state.equipped)
                        saved=self.mall.store.path.read_bytes();self.assertEqual(self.error(self.send(raw)),0)
                        self.assertEqual(self.mall.store.path.read_bytes(),saved)
                        count+=1
        self.assertEqual(count,356)

    def test_7_and_30_day_wear_unwear_rewear_expiry_and_late_retry(self):
        for duration in(604800,2592000):
            self.mall.store.state=copy.deepcopy(self.baseline);self.mall._restore();self.now=1000
            tid=next(tid for tid in self.original_ids if self.catalog.row(tid)['expire_duration']==duration)
            row=self.catalog.row(tid);source=self.acquire(tid);slot=row['allowed_slots'][0]
            wear=self.request(2,source.position,1,slot,1);self.assertEqual(self.error(self.send(wear)),0)
            self.now=2000
            self.assertEqual(self.error(self.send(self.request(1,slot,2,source.position,2))),0)
            self.now=3000
            self.assertEqual(self.error(self.send(self.request(2,source.position,8,slot,3))),0)
            worn=next(i for i in self.mall.store.state.equipped if i.guid==source.guid)
            self.assertEqual(worn.expire_time,1000+duration)
            self.now=worn.expire_time-1;self.assertEqual(self.engine.expire_items(),[])
            self.now+=1;self.assertTrue(self.engine.expire_items())
            self.assertFalse(self.mall.store.state.equipped)
            self.assertEqual(project_role_fashion(self.mall.store.state,now=self.now)['equipment'][slot],0)
            saved=self.mall.store.path.read_bytes();result=self.send(wear)
            self.assertEqual(self.error(result),0);self.assertEqual(self.mall.store.path.read_bytes(),saved)
            updates=b''.join(p for p in result if int.from_bytes(p[4:8],'big')==0x3e82)
            self.assertNotIn(item_wire(worn),updates)

    def test_wardrobe_overrides_physical_and_clear_reveals_actual_underlayer(self):
        tid=6100967;source=self.acquire(tid);self.assertEqual(self.error(self.send(self.request(2,source.position,1,18,1))),0)
        from fashion_protocol import build_set_wire
        fashion=json.loads((LEGACY_PATH.parents[1]/'mall/fashion_resources/fashion_catalog.json').read_bytes())
        fid=next(int(k)for k,r in fashion['fashions'].items()if 2 in r['allowed_set_slots']and 0<int(k)<10000)
        state=copy.deepcopy(self.mall.store.state);ids=[0]*35;ids[2]=fid
        state.fashion_owned[fid]=0;state.fashion_sets[1]=build_set_wire(fashion_ids=ids).hex();state.fashion_active=1
        self.assertEqual(project_role_fashion(state,now=1001)['equipment'][18],fashion['fashions'][str(fid)]['item_id'])
        state.fashion_active=0
        result=project_role_fashion(state,now=1001)
        self.assertEqual(result['equipment'][18],tid)
        self.assertIn(tid.to_bytes(4,'big',signed=True),encode_avatar(result['equipment']))
        self.assertEqual(project_role_fashion(state,now=2593000)['equipment'][18],0)

    def test_invalid_slot_and_disk_failure_do_not_start_or_bind_item(self):
        source=self.acquire(6100967);saved=self.mall.store.path.read_bytes();before=self.mall.store.state
        self.assertNotEqual(self.error(self.send(self.request(2,source.position,1,16,1))),0)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):self.send(self.request(2,source.position,1,18,2))
        self.assertIs(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(next(i for i in before.items if i.guid==source.guid),source)

    def test_schema39_cannot_smuggle_physical_appearance_or_unstarted_clock(self):
        source=self.acquire(6100967);self.assertEqual(self.error(self.send(self.request(2,source.position,1,18,1))),0)
        doc=json.loads(self.mall.store.path.read_bytes());self.assertEqual(doc['version'],VERSION)
        doc['version']=39
        for field in ('gift_cooldowns','world_experience','force_calendar','actor_activity','force_completion',
                      'renown','force_ordinary','social','partners','children','story_opening'):
            del doc[field]
        with self.assertRaisesRegex(PurchaseError,'schema40'):self.mall.store._decode(doc)
        state=copy.deepcopy(self.mall.store.state);state.equipped=[replace(state.equipped[0],expire_time=0)]
        with self.assertRaisesRegex(PurchaseError,'clock'):self.mall.store._validate(state)

    def test_native_update_decoder_accepts_real_slot_guid_binding_and_started_deadline(self):
        from static.mall.emulate_empty_actor import CPU,OUTPUT
        source=self.acquire(6100967);result=self.send(self.request(2,source.position,1,18,1))
        packet=next(p for p in reversed(result)if int.from_bytes(p[4:8],'big')==0x3e82)
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3b0c570),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+5,2),18);self.assertEqual(cpu.read(OUTPUT+7,1),1)
        self.assertEqual(cpu.read(OUTPUT+8+6,8),source.guid)
        self.assertEqual(cpu.read(OUTPUT+8+1,1),1)
        self.assertEqual(cpu.read(OUTPUT+8+0xe,4),2593000)

if __name__=='__main__':unittest.main()
