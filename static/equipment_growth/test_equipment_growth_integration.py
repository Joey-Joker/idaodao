"""原请求经过共享事务到存档、材料和真实人物属性；仅用临时档。"""
import copy,json,struct,tempfile,unittest
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import patch
from native_items import NormalItem,EquipmentItem,build_update
from native_purchase_store import PurchaseStore,PurchaseError,VERSION
from native_mall_catalog import MallCatalog
from native_cultivation import Cultivation
from native_longzhu import adapter,normalize
from native_growth_profile import compose_profile
from progression_state import scaled_powers
from career_profiles import load_profiles
from xinfa_fragment_item import initial
from native_equipment_growth import jinggong_sources

ACTOR=281475032260659
def request(mid,body,flow=1):return struct.pack('>IIQQI',28+len(body),mid,flow,ACTOR,mid)+body

class EquipmentGrowthIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies;cls.base=load_profiles(130)[5]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        quality_patch=patch('native_langwen_quality.qualities',return_value={432110101:2,432110102:2,432110201:2})
        quality_patch.start();self.addCleanup(quality_patch.stop)
        self.path=Path(self.tmp.name)/'role.json';self.store=PurchaseStore(self.path,ACTOR,self.policies)
        seed=copy.deepcopy(self.store.state);seed.wallets.update(bound_silver=100000,silver=5000)
        seed.items=[NormalItem(10701001,1,10,0),NormalItem(432110101,2,3,1)]
        seed.equipped=[EquipmentItem(4020501,3,0,self.policies[4020501].durability,container=8)]
        seed.xinfa_fragments=[NormalItem(450021001,99,1,0,container=9,subtype=13,xinfa_fragment=initial(450021001))]
        self.store._commit(seed)
        self.mall=SimpleNamespace(actor=ACTOR,store=self.store,_restore=lambda:None,money=lambda:b'')
        self.mall.snapshot_packets=lambda:[build_update(self.store.state.items)]
        from money_protocol import build_money_sync
        self.mall.money=lambda:build_money_sync(ACTOR,[self.store.state.wallets['silver'],self.store.state.wallets['bound_silver']]+[0]*36)
        self.profiles=[]
        def prepare(progress,*,equipped,xinfa_fragments=None):
            profile=compose_profile(self.base,self.store.state,cultivation=progress,equipped=equipped,xinfa_fragments=xinfa_fragments)
            return profile,scaled_powers(self.store.state.powers,profile)
        def published(profile):self.profiles.append(profile);return []
        role=dict(actor_id=ACTOR,level=130,career=5)
        from cultivation_adapters import adapters
        self.engine=Cultivation(self.mall,role,'equipment-growth-integration',lambda *a,**k:None,
            adapters=adapters(role),prepare_profile=prepare,post_commit=published,clock=lambda:1000)
    def jinggong(self):return request(0x4330,struct.pack('>HBHH',0,2,0,3))
    def test_real_route_debit_shared_state_profile_and_repeat(self):
        before=copy.deepcopy(self.store.state);plain=compose_profile(self.base,before)
        replies=self.engine.handle_request(0x4330,self.jinggong())
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x4331 and p[12:16]==bytes(4)for p in replies))
        self.assertEqual(next(i for i in self.store.state.items if i.guid==1).count,7)
        self.assertEqual(self.store.state.wallets['bound_silver'],97000)
        self.assertEqual(self.store.state.achievements['counters']['21085'],1)
        self.assertEqual(self.store.state.xinfa_fragments,before.xinfa_fragments)
        progress=self.store.state.cultivation['longzhu']
        self.assertEqual((progress['slots'][0]['jinggong_level'],progress['slots'][0]['jinggong_exp']),(1,10))
        from native_achievements import Achievements
        c=SimpleNamespace(active=[None,None,self.mall],scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),role=dict(career=5,level=130),
            profile={'_ratings':dict(gongli=0,zhanli=0),'fight':[0]*169},
            social=SimpleNamespace(family_for=lambda actor:None))
        synced=Achievements(c,lambda *a,**k:None).sync(force=True)
        from achievement_protocol import build_requirement_value
        self.assertIn(build_requirement_value(21085,1),synced)
        ready=next(p for p in synced if int.from_bytes(p[4:8],'big')==0x1d79)
        count,=struct.unpack_from('>i',ready,12)
        self.assertIn(21085,struct.unpack_from(f'>{count}I',ready,16))
        delta=[a-b for a,b in zip(self.profiles[-1]['fight'],plain['fight'])]
        for index,value in enumerate(jinggong_sources(progress)[0]['fight']):
            if value:self.assertEqual(delta[index],value)
        self.assertEqual(self.profiles[-1]['primary'],plain['primary'])
        saved=self.path.read_bytes();self.engine.handle_request(0x4330,self.jinggong())
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(len(self.profiles),1)
        self.assertEqual(self.store.state.achievements['counters']['21085'],1)
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        expected=copy.deepcopy(self.store.state);expected.items.sort(key=lambda item:item.position)
        self.assertEqual(reloaded.state,expected)
    def test_failed_write_has_no_material_stat_or_receipt_change(self):
        before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('unavailable')):
            rejected=self.engine.handle_request(0x4330,self.jinggong())
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x4331 and p[12:16]!=bytes(4) for p in rejected))
        self.assertEqual(self.store.state,before);self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.profiles,[])
        self.assertNotIn('21085',self.store.state.achievements.get('counters',{}))
        self.engine.handle_request(0x4330,self.jinggong());self.assertEqual(next(i for i in self.store.state.items if i.guid==1).count,7)
        self.assertEqual(self.store.state.achievements['counters']['21085'],1)

    def test_zhuomo_does_not_count_as_jinggong_achievement(self):
        raw=request(0x4336,struct.pack('>HBHH',0,2,0,3))
        replies=self.engine.handle_request(0x4336,raw)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x4337 and p[12:16]==bytes(4) for p in replies))
        self.assertNotIn('21085',self.store.state.achievements.get('counters',{}))
    def test_langwen_open_mount_attribute_unmount_reload(self):
        self.engine.handle_request(0x4356,request(0x4356,struct.pack('>ii',0,0),10))
        plain=self.profiles[-1]
        body=struct.pack('>i5ii iiB',1,0,0,0,432110101,0,1,1,1,1)
        raw=request(0x4358,body,11);self.engine.handle_request(0x4358,raw)
        self.assertEqual(next(i for i in self.store.state.items if i.guid==2).count,2)
        self.assertEqual(self.store.state.cultivation['longzhu']['slots'][0]['langwen'],[[0,432110101]])
        self.assertEqual(self.profiles[-1]['primary'][0]-plain['primary'][0],4)
        saved=self.path.read_bytes();self.engine.handle_request(0x4358,raw);self.assertEqual(self.path.read_bytes(),saved)
        body=struct.pack('>i5ii',1,1,0,0,432110101,0,0)
        self.engine.handle_request(0x4358,request(0x4358,body,12))
        state=self.store.state.cultivation['longzhu'];self.assertEqual(state['langwen']['bag'],[[432110101,1]])
        self.assertEqual(self.profiles[-1]['primary'],plain['primary'])
        reloaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(reloaded.state,self.store.state)
        self.assertEqual(normalize(state,5),state)
    def test_container9_schema23_preserves_identity_and_rejects_wrong_kind(self):
        doc=json.loads(self.path.read_bytes());self.assertEqual(doc['version'],VERSION);self.assertEqual(doc['xinfa_fragments'][0]['container'],9)
        bad=copy.deepcopy(self.store.state);bad.xinfa_fragments=[NormalItem(10701001,8,1,0,container=9)]
        with self.assertRaises(PurchaseError):self.store._commit(bad)
        old=copy.deepcopy(doc);old['version']=22;old.pop('xinfa_fragments')
        old['items'][0]['xinfa_fragment']=initial(450021001)
        legacy_fields={'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns',
            'wallets','receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active',
            'gm_history','shenbing','shenbing_history','cultivation','cultivation_history','travel',
            'identity','installed_bags','bag_expansion_history','skill_books','shenbing_runtime'}
        old={key:value for key,value in old.items() if key in legacy_fields}
        self.path.write_text(json.dumps(old),encoding='utf8')
        with self.assertRaisesRegex(PurchaseError,'schema23'):PurchaseStore(self.path,ACTOR,self.policies)
    def test_shared_jinggong_does_not_grant_stats_to_empty_or_pve_equipment(self):
        self.engine.handle_request(0x4330,self.jinggong())
        cultivated=self.store.state.cultivation
        plain=copy.deepcopy(cultivated);plain['longzhu']={}
        for equipped in ([],[EquipmentItem(6701001,66,0,self.policies[6701001].durability,container=1)]):
            with self.subTest(equipped=equipped):
                a=compose_profile(self.base,self.store.state,cultivation=cultivated,equipped=equipped)
                b=compose_profile(self.base,self.store.state,cultivation=plain,equipped=equipped)
                self.assertEqual(a['fight'],b['fight'])
    def test_canpian_collect_mount_partial_upgrade_unmount_recycle_same_store(self):
        seed=copy.deepcopy(self.store.state)
        seed.items.append(NormalItem(450021001,100,1,2,subtype=13,xinfa_fragment=initial(450021001)))
        seed.cultivation['xinfa']=dict(page_names=['心法一'],page=0,bag={'0':dict(id=401,level=10,cycle=1)},pages={'0':{'0':0}})
        seed.wallets.update(xiuwei=1000,bound_silver=10000000)
        self.store._commit(seed);before=copy.deepcopy(seed)
        raw=request(0x4360,struct.pack('>i',2),30)
        self.engine.handle_request(0x4360,raw)
        self.assertFalse(any(i.guid==100 for i in self.store.state.items))
        moved=next(i for i in self.store.state.xinfa_fragments if i.guid==100)
        self.assertEqual((moved.container,moved.position),(9,1))
        saved=self.path.read_bytes();self.engine.handle_request(0x4360,raw);self.assertEqual(self.path.read_bytes(),saved)
        plain=compose_profile(self.base,self.store.state)
        self.engine.handle_request(0x4362,request(0x4362,struct.pack('>ii',0,1),31))
        self.assertEqual(self.store.state.cultivation['xinfa']['canpian']['pages'][0][0],1)
        self.assertTrue(any(a!=b for a,b in zip(self.profiles[-1]['fight'],plain['fight'])))
        self.engine.handle_request(0x4366,request(0x4366,struct.pack('>iQ',1,100),32))
        self.assertEqual(self.store.state.wallets['xiuwei'],900)
        self.assertEqual(next(i for i in self.store.state.xinfa_fragments if i.guid==100).xinfa_fragment['exp'],100)
        self.engine.handle_request(0x4364,request(0x4364,struct.pack('>i',0),33))
        self.engine.handle_request(0x436c,request(0x436c,struct.pack('>iBH',1,9,1),34))
        self.assertFalse(any(i.guid==100 for i in self.store.state.xinfa_fragments))
        self.assertTrue(any(i.template_id==18020010 for i in self.store.state.items))
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.xinfa_fragments,self.store.state.xinfa_fragments)
        self.assertEqual(reloaded.state.cultivation,self.store.state.cultivation)
        self.assertEqual(self.store.state.shenbing,before.shenbing)
    def test_fumo_native_learning_pending_confirm_and_profile_persist(self):
        import native_fumo
        seed=copy.deepcopy(self.store.state)
        book=next(r for r in native_fumo.resources()['EquipFumoLearnTable']if r['eEquipType']==1 and r['nLearnLevel']==1 and r['nEquipPosArray']==[3])
        seed.items.append(NormalItem(book['nItemID'],101,2,2))
        seed.equipped=[EquipmentItem(6003084,102,3,self.policies[6003084].durability,container=1)]
        self.store._commit(seed)
        self.engine.handle_request(0x4352,request(0x4352,struct.pack('>ii',2,2),50))
        self.assertEqual(self.store.state.cultivation['longzhu']['fumo_learned'],[[3,1,1]])
        self.assertEqual(next(i for i in self.store.state.items if i.guid==101).count,1)
        before=compose_profile(self.base,self.store.state);money=self.store.state.wallets['bound_silver']
        self.engine.handle_request(0x434e,request(0x434e,struct.pack('>BHB',1,3,0),51))
        self.assertEqual(self.store.state.wallets['bound_silver'],money-1550)
        pending=compose_profile(self.base,self.store.state)
        self.assertEqual((pending['primary'],pending['fight']),(before['primary'],before['fight']))
        self.engine.handle_request(0x4350,request(0x4350,struct.pack('>BHBBB',1,3,0,1,0),52))
        current=compose_profile(self.base,self.store.state)
        self.assertNotEqual(current['fight'],before['fight'])
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.cultivation,self.store.state.cultivation)
        self.assertEqual(compose_profile(self.base,reloaded.state)['fight'],current['fight'])

    def test_langwen_native_upgrade_decompose_and_scheme_conserve(self):
        self.engine.handle_request(0x4356,request(0x4356,struct.pack('>ii',0,0),60))
        def operation(kind,tid,source,materials,flow):
            body=struct.pack('>iiiiiii',1,kind,0,0,tid,source,len(materials))
            body+=b''.join(struct.pack('>iiB',*m)for m in materials)
            return self.engine.handle_request(0x4358,request(0x4358,body,flow))
        operation(0,432110101,0,[(1,1,1)],61)
        original=compose_profile(self.base,self.store.state);money=self.store.state.wallets['bound_silver']
        operation(3,432110102,0,[(1,2,1)],62)
        self.assertEqual(self.store.state.cultivation['longzhu']['slots'][0]['langwen'],[[0,432110102]])
        self.assertEqual(self.store.state.wallets['bound_silver'],money-50000)
        self.assertFalse(any(i.template_id==432110101 for i in self.store.state.items))
        operation(4,432110101,432110102,[],63)
        self.assertEqual(self.store.state.wallets['bound_silver'],money)
        self.assertEqual(self.store.state.cultivation['longzhu']['langwen']['bag'],[[432110101,2]])
        self.assertEqual(compose_profile(self.base,self.store.state)['fight'],original['fight'])
        name='回归方案'.encode('utf8')+b'\0'
        self.engine.handle_request(0x8ac5,request(0x8ac5,struct.pack('>I',len(name))+name+struct.pack('>i',0),64))
        self.assertEqual(len(self.store.state.cultivation['longzhu']['langwen']['schemes']),2)
        self.engine.handle_request(0x8ac3,request(0x8ac3,struct.pack('>i',1),65))
        value=self.store.state.cultivation['longzhu']['langwen']
        self.assertEqual((value['selected'],value['bag']),(1,[[432110101,2]]))
        reloaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(reloaded.state.cultivation,self.store.state.cultivation)

    def test_canpian_failed_transfer_write_and_untrusted_foreign_actor(self):
        seed=copy.deepcopy(self.store.state);seed.items.append(NormalItem(450021001,100,1,2,subtype=13,xinfa_fragment=initial(450021001)))
        self.store._commit(seed);saved=self.path.read_bytes();before=copy.deepcopy(seed)
        raw=request(0x4360,struct.pack('>i',2),35)
        with patch('native_purchase_store.os.replace',side_effect=OSError('unavailable')):
            rejected=self.engine.handle_request(0x4360,raw)
        failure,=rejected
        self.assertEqual(int.from_bytes(failure[4:8],'big'),0x4361)
        self.assertNotEqual(int.from_bytes(failure[20:24],'big',signed=True),0)
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.store.state,before)
        foreign=raw[:16]+struct.pack('>Q',ACTOR+1)+raw[24:]
        self.engine.handle_request(0x4360,foreign)
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.store.state,before)

if __name__=='__main__':unittest.main()
