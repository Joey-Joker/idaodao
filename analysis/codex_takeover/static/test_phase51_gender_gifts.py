"""20个原体型分支礼包及三个原永久称号，全部使用临时角色。"""
from collections import Counter
from copy import copy,deepcopy
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog,reward_grants
from gift_gender_rules import compile_gender
from native_fashion import Fashion
from native_gifts import Gifts
from native_items import EquipmentItem,NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_timed_appearance import TimedAppearance
from role_fashion_projection import project_role_fashion
from fashion_protocol import build_set_wire
import wardrobe_title
from static.test_phase49_original_fixed_bindings import ACTOR,request,result
from static.test_phase50_restricted_career_gift import fashion_request,fashion_result

ROOT=Path(__file__).resolve().parents[1]


class GenderGiftCompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase51_gender_gifts_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase51_gender_gifts_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.mono=[100.];self.wall=[1000];self.events=[]

    def connect(self,box,gender=0,flags=0,*,label='role',count=1,level=150,free=None):
        rule=self.rules['items'][str(box)]
        catalog=copy(self.mall_catalog)
        required={box,2002018,*(g['template_id'] for g in reward_grants(rule))}
        catalog.policies={tid:self.mall_catalog.policies[tid] for tid in required}
        items=[NormalItem(box,5,count,7,flags=flags)]
        if free is not None:items += [NormalItem(2002018,100+slot,9999,slot) for slot in range(32) if slot not in {7,*free}]
        bag=NS(items={(i.container,i.position):i for i in items},effect_handler=NS(
            powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.mono[0]))
        owner=NS(actor=ACTOR,save_path=self.root/(label+'.json'),bag=bag,transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:self.wall[0],**kw)):
            mall=Mall(owner,'phase51',lambda *a,**kw:None,catalog=catalog)
        role=dict(actor_id=ACTOR,career=5,level=level,model=struct.pack('>I',gender).hex())
        timed=TimedAppearance(NS(scene_ready=True,active=(NS(entry_skills=NS(state=None,serial=0)),None,mall)))
        handler=Gifts(mall,role,'phase51-session',lambda event,**kw:self.events.append((event,kw)),catalog=self.rules,timed_appearance=timed)
        return mall,handler,role

    def test_all_twenty_rules_match_independent_original_branches_and_three_title_items(self):
        self.assertEqual(len(self.baseline['original_rows']),60)
        for tid in self.baseline['candidate_ids']:
            key=str(tid);rule=self.rules['items'][key];original=self.rows[key]
            self.assertEqual(rule['mode'],'native_gender')
            self.assertEqual(rule['script'],original['other_effect'])
            self.assertEqual((rule['min_level'],rule['max_level']),(original['min_level'],original['max_level']))
            self.assertEqual(rule['binding'],self.policies[key]['binding'])
            self.assertEqual(rule['gender_grants'],{int(g):grants for g,grants in self.baseline['expected_gender_grants'][key].items()})
            self.assertNotIn(key,self.rules['unsupported'])
        for item,title in [(2490391,594),(2490392,595),(2490393,596)]:
            rule=self.rules['items'][str(item)]
            self.assertEqual(rule['script'],f'LuaActorGetTitle({title})')
            self.assertEqual(rule['charm_unlock'],dict(title=title));self.assertEqual(rule['grants'],[])

    def test_all_120_open_collect_equip_and_cold_replay_paths(self):
        seen=set();cases=0
        for box in self.baseline['candidate_ids']:
            for gender in range(3):
                for flags in (0,1):
                    with self.subTest(box=box,gender=gender,flags=flags):
                        label=f'{box}-{gender}-{flags}';mall,gifts,role=self.connect(box,gender,flags,label=label)
                        opening=request();wallets=dict(mall.store.state.wallets)
                        self.assertEqual(result(gifts.handle_request(0x3E80,opening)),0)
                        grants=self.baseline['expected_gender_grants'][str(box)][str(gender)]
                        self.assertEqual(Counter({i.template_id:i.count if type(i)is NormalItem else 1 for i in mall.store.state.items}),
                                         Counter({g['template_id']:g['count'] for g in grants}))
                        for grant in grants:
                            item=next(i for i in mall.store.state.items if i.template_id==grant['template_id'])
                            bound=grant['bound']
                            if bound is None:bound=bool(flags) or self.policies[str(box)]['binding'] in (1,2)
                            self.assertEqual(item.flags,int(bool(bound) or grant['binding']==2))
                            self.assertEqual((item.expire_time,item.expire_duration),(0,0))
                        fashion=Fashion(mall,role,lambda *a,**kw:None);ids=[0]*35;projection_expected={}
                        for item in [i for i in mall.store.state.items if type(i)is EquipmentItem]:
                            fid,=fashion.catalog['by_item'][str(item.template_id)];definition=fashion.definitions[fid]
                            collect=fashion_request(struct.pack('>BBHi',1,2,item.position,17),10)
                            self.assertEqual(fashion_result(fashion.handle_request(0x48A,collect)),0)
                            slot=definition['allowed_set_slots'][0];ids[slot]=fid;projection_expected[slot+16]=item.template_id;seen.add(item.template_id)
                        saving=fashion_request(bytes([2,1])+build_set_wire(ids)+struct.pack('>i',18),20)
                        wearing=fashion_request(struct.pack('>BBi',3,1,19),21)
                        self.assertEqual(fashion_result(fashion.handle_request(0x48A,saving)),0)
                        self.assertEqual(fashion_result(fashion.handle_request(0x48A,wearing)),0)
                        projection=project_role_fashion(mall.store.state,now=self.wall[0])['equipment']
                        self.assertEqual({slot:projection[slot] for slot in projection_expected},projection_expected)
                        self.assertEqual(mall.store.state.wallets,wallets)
                        saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,opening)),0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,cold_gifts,_=self.connect(box,gender,flags,label=label)
                        self.assertEqual(cold.store.state,mall.store.state)
                        self.assertEqual(result(cold_gifts.handle_request(0x3E80,opening)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved)
                        self.assertEqual(project_role_fashion(cold.store.state,now=self.wall[0])['equipment'],projection)
                        cases+=1
        self.assertEqual(cases,120);self.assertEqual(len(seen),32)

    def test_three_bundles_really_use_money_xiuwei_footprints_titles_select_and_cold_login(self):
        for box,title_item,title,footprint,buff in [(2490388,2490391,594,20171012,400117),
                (2490389,2490392,595,20162027,300048),(2490390,2490393,596,20162012,300024)]:
            for gender in range(3):
                with self.subTest(box=box,gender=gender):
                    self.wall[0]=1000;label=f'{box}-{gender}';mall,gifts,_=self.connect(box,gender,1,label=label)
                    self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
                    wallet=dict(mall.store.state.wallets)
                    for tid,batch in [(1000929,2),(150021,4),(footprint,1),(title_item,1)]:
                        item=next(i for i in mall.store.state.items if i.template_id==tid)
                        packets=gifts.handle_request(0x3E80,request(tick=tid,slot=item.position,batch=batch))
                        self.assertEqual(result(packets),0)
                        if tid==title_item:
                            self.assertIn(wardrobe_title.acquired(title),packets)
                            initial=next(p for p in packets if int.from_bytes(p[4:8],'big')==wardrobe_title.INITIAL)
                            self.assertTrue(initial[33+title//8] & (1 << (title%8)))
                    self.assertEqual(mall.store.state.wallets.get('bound_silver',0)-wallet.get('bound_silver',0),2000000)
                    self.assertEqual(mall.store.state.wallets.get('xiuwei',0)-wallet.get('xiuwei',0),2000000)
                    self.assertEqual(mall.store.state.footprints,{buff:605800})
                    self.assertEqual(mall.store.state.achievements['titles'][str(title)],1000)
                    slots=[0]*8;slots[3]=title;body=struct.pack('>8H',*slots)
                    select=struct.pack('>IIIIQI',28+len(body),wardrobe_title.SELECT,0,50,ACTOR,wardrobe_title.SELECT)+body
                    packets=wardrobe_title.handle_select(mall,select,lambda *a,**kw:None)
                    self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[wardrobe_title.SELECTED])
                    saved=mall.store.path.read_bytes();cold,cold_gifts,_=self.connect(box,gender,1,label=label)
                    self.assertEqual(cold.store.state,mall.store.state)
                    self.assertEqual(wardrobe_title.selected(cold.store.state),slots)
                    self.assertTrue(cold_gifts.timed_appearance.sync())
                    self.wall[0]=605800;self.assertTrue(cold_gifts.timed_appearance.sync())
                    self.assertFalse(cold_gifts.timed_appearance.sync())
                    self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_all_boxes_save_failure_rollback_exact_retry_and_three_duplicate_titles(self):
        for box in self.baseline['candidate_ids']:
            mall,gifts,_=self.connect(box,2,1,label=str(box));mall.persist()
            state=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase51 isolated disk failure')):
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
        for item,title in [(2490391,594),(2490392,595),(2490393,596)]:
            mall,gifts,_=self.connect(item,label=str(item),count=2);mall.persist()
            state=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase51 title disk failure')):
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            cold,gifts,_=self.connect(item,label=str(item),count=2)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.mono[0]+=1
            self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.assertEqual(cold.store.state.achievements['titles'],{str(title):1000})

    def test_level_batch_gender_bag_capacity_and_exact_original_cooldown(self):
        for box in self.baseline['candidate_ids']:
            for number,change in enumerate([dict(level=0),dict(gender=3),dict(batch=2)]):
                args=dict(change);batch=args.pop('batch',1)
                mall,gifts,_=self.connect(box,label=f'{box}-{number}',count=2,**args);mall.persist()
                state=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
                self.assertEqual(mall.store.state,state);self.assertEqual(mall.store.path.read_bytes(),saved)
        for box,free,ok in [(2490087,[],True),(2490388,[0,1,3],False),(2490388,[0,1,3,4],True)]:
            mall,gifts,_=self.connect(box,label=f'bag-{box}-{len(free)}',free=free);mall.persist()
            saved=mall.store.path.read_bytes();error=result(gifts.handle_request(0x3E80,request()))
            if ok:self.assertEqual(error,0)
            else:self.assertLess(error,0);self.assertEqual(mall.store.path.read_bytes(),saved)
        mall,gifts,_=self.connect(2490087,count=2)
        self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
        self.mono[0]=100.199;self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2))),0)
        self.mono[0]=100.2;self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2))),0)

    def test_strict_compiler_still_rejects_unproved_effects_lifetime_and_partial_branches(self):
        original=self.rows['2490087']
        for change in [dict(condition='return HasVIP()'),dict(cost_item=1),dict(other_batch_effect='evil()'),
                       dict(other_effect=original['other_effect']+';LuaAddActorMoney(1,1)')]:
            with self.assertRaises(ValueError):compile_gender(dict(original,**change),self.mall_catalog.items,self.policies)
        policy=deepcopy(self.policies);policy['6007078']['expire_type']=1
        with self.assertRaisesRegex(ValueError,'lifetime_or_limit'):compile_gender(original,self.mall_catalog.items,policy)
        with self.assertRaises(ValueError):compile_gender(dict(original,other_effect='if ActorGenderIsMatching(0) then AddGoods(6007078,1) end'),self.mall_catalog.items,self.policies)


if __name__=='__main__':unittest.main()
