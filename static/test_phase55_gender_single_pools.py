"""三原体型盒的确定单奖励池；不随机、不改绑定或缺失分支。"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

from gift_catalog import load_catalog
from gift_gender_rules import compile_gender,single_reward_pools,SINGLE_REWARD_SOURCE
from native_fashion import Fashion
from native_mall_catalog import MallCatalog
from native_items import NormalItem
from role_fashion_projection import project_role_fashion
from fashion_protocol import build_set_wire
from static.test_phase49_original_fixed_bindings import request,result
from static.test_phase50_restricted_career_gift import fashion_request,fashion_result
from static import test_phase51_gender_gifts as gender_fixture

ROOT=Path(__file__).resolve().parents[1]


class SingleRewardGenderTests(unittest.TestCase):
    connect=gender_fixture.GenderGiftCompletionTests.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase55_gender_single_pools_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase55_single_gender_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.wall=[1796011200.];self.mono=[100.];self.events=[]

    def test_three_original_rules_four_single_pools_and_all_3413_old_rules(self):
        self.assertEqual(len(self.baseline['original_rows']),7)
        self.assertEqual(single_reward_pools(),{p['m_nId']:p for p in self.baseline['pool_resource']['pools']})
        for key,branches in self.baseline['expected_gender_grants'].items():
            rule=self.rules['items'][key];row=self.rows[key]
            self.assertEqual(rule['script'],row['other_effect']);self.assertEqual(rule['mode'],'native_gender')
            self.assertEqual(rule['gender_grants'],{int(k):v for k,v in branches.items()})
            self.assertEqual((rule['min_level'],rule['max_level'],rule['binding'],rule['cooldown_ms']),
                             (row['min_level'],row['max_level'],self.policies[key]['binding'],200))
            self.assertEqual(rule.get('batch_max',1),1)
            self.assertFalse(rule.get('wallet_grants'));self.assertNotIn('cached_pools',rule)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)

    def test_all_36_body_binding_default_batch_open_collect_wear_projection_and_cold_replay_without_rng(self):
        cases=0;seen=set()
        for key,branches in self.baseline['expected_gender_grants'].items():
            for gender in range(3):
                for flags in (0,1):
                    for batch in (0,1):
                        with self.subTest(box=key,gender=gender,flags=flags,batch=batch):
                            label=f'{key}-{gender}-{flags}-{batch}'
                            mall,gifts,role=self.connect(int(key),gender,flags,label=label)
                            gifts.randbelow=Mock(side_effect=AssertionError('single reward must not draw'))
                            before=deepcopy(mall.store.state);wire=mall.money();raw=request(batch=batch)
                            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                            grant,=branches[str(gender)];item,=mall.store.state.items
                            self.assertEqual(item.template_id,grant['template_id']);seen.add(item.template_id)
                            self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,0))
                            self.assertEqual(mall.store.state.wallets,before.wallets);self.assertEqual(mall.money(),wire)
                            for name,value in vars(before).items():
                                if name not in {'items','receipts','gift_ready_at','next_guid'}:
                                    self.assertEqual(getattr(mall.store.state,name),value,name)
                            fashion=Fashion(mall,role,lambda *a,**kw:None)
                            fid,=fashion.catalog['by_item'][str(item.template_id)]
                            self.assertEqual(fashion_result(fashion.handle_request(0x48A,fashion_request(struct.pack('>BBHi',1,2,item.position,17),10))),0)
                            ids=[0]*35;slot=fashion.definitions[fid]['allowed_set_slots'][0];ids[slot]=fid
                            self.assertEqual(fashion_result(fashion.handle_request(0x48A,fashion_request(bytes([2,1])+build_set_wire(ids)+struct.pack('>i',18),20))),0)
                            self.assertEqual(fashion_result(fashion.handle_request(0x48A,fashion_request(struct.pack('>BBi',3,1,19),21))),0)
                            projection=project_role_fashion(mall.store.state,now=self.wall[0])['equipment']
                            self.assertEqual(projection[slot+16],item.template_id)
                            saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                            self.assertEqual(mall.store.path.read_bytes(),saved);gifts.randbelow.assert_not_called()
                            cold,handler,_=self.connect(int(key),gender,flags,label=label)
                            self.assertEqual(cold.store.state,mall.store.state)
                            self.assertEqual(result(handler.handle_request(0x3E80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved)
                            self.assertEqual(project_role_fashion(cold.store.state,now=self.wall[0])['equipment'],projection);cases+=1
        self.assertEqual(cases,36);self.assertEqual(seen,{6007054,6007055,6007082,6007083})

    def test_nine_source_body_write_failures_roll_back_and_original_request_retries_once(self):
        for box in self.baseline['candidate_ids']:
            for gender in range(3):
                with self.subTest(box=box,gender=gender):
                    mall,gifts,_=self.connect(box,gender,label=f'{box}-{gender}');mall.persist()
                    before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase55 isolated failure')):
                        self.assertLess(result(packets:=gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3E81])
                    self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                    self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                    saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                    self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_original_levels_all_body_batch_full_bag_and_199_200ms_cooldown(self):
        for box in self.baseline['candidate_ids']:
            minimum=self.rows[str(box)]['min_level']
            for label,gender,level,batch in [('level',0,minimum-1,1),('body',3,150,1),('batch',0,150,2)]:
                mall,gifts,_=self.connect(box,gender,label=f'{box}-{label}',level=level);mall.persist()
                saved=mall.store.path.read_bytes();before=deepcopy(mall.store.state)
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            counts=[(1,True)]
            if self.mall_catalog.policies[box].stack_limit>1:counts.append((2,False))
            for count,accepted in counts:
                mall,gifts,_=self.connect(box,label=f'full-{box}-{count}',count=count,free=[]);mall.persist()
                before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();err=result(gifts.handle_request(0x3E80,request()))
                if accepted:self.assertEqual(err,0);self.assertEqual(len(mall.store.state.items),32)
                else:
                    self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.;mall,gifts,_=self.connect(box,label=f'cd-{box}',level=minimum)
            proposed=deepcopy(mall.store.state)
            guid=mall.store.allocate_guid(proposed,{i.guid for i in proposed.items})
            proposed.items.append(NormalItem(box,guid,1,8,flags=1));mall.store._commit(proposed);mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
            self.mono[0]=100.199;saved=mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2,slot=8))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.2;self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2,slot=8))),0)

    def test_nondeterministic_multi_rewards_controls_and_unbound_conditional_pools_reject(self):
        for pid in (9704,9705,9785,9786):
            box=1001029 if pid<9785 else 2490100
            for change in ('probability','rounds','choices','groups','binding','control'):
                with self.subTest(pool=pid,change=change):
                    pools=deepcopy(single_reward_pools());pool=pools[pid]
                    parcel,=pool['m_vecNpcDropParcels'];group,=parcel['m_vecNpcDropItemGroups'];node,=group['m_vecNpcDropItems']
                    if change=='probability':group['m_fPosibility']=.5
                    elif change=='rounds':group['m_nRound']=2
                    elif change=='choices':group['m_vecNpcDropItems'].append(deepcopy(node))
                    elif change=='groups':parcel['m_vecNpcDropItemGroups'].append(deepcopy(group))
                    elif change=='binding':
                        pool['m_bBound']=parcel['m_bBound']=group['m_bBound']=node['m_bBound']=False
                    else:node['m_nIndepDropCtrlId']=1
                    with patch('gift_gender_rules.single_reward_pools',return_value=pools),self.assertRaises(ValueError):
                        compile_gender(self.rows[str(box)],self.mall_catalog.items,self.policies)

    def test_pinned_pool_hash_unknown_calls_costs_lifetimes_and_other_pending_sources_stay_guarded(self):
        row=self.rows['1001029'];read=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:read(p)+b' ' if p==SINGLE_REWARD_SOURCE else read(p)),self.assertRaisesRegex(ValueError,'resources changed'):
            compile_gender(row,self.mall_catalog.items,self.policies)
        for changes in [dict(condition='return IsVIP()'),dict(cost_item=1),dict(other_batch_effect='evil()'),
                        dict(other_effect=row['other_effect']+'evil()'),dict(other_effect=row['other_effect'].replace('9704','24020'))]:
            with self.assertRaises(ValueError):compile_gender(dict(row,**changes),self.mall_catalog.items,self.policies)
        for tid in (1001029,6007054,6007055):
            policies=deepcopy(self.policies);policies[str(tid)]['expire_type']=1
            with self.assertRaises(ValueError):compile_gender(row,self.mall_catalog.items,policies)
        for key in ('2400150','2490114','2490548','182447'):
            self.assertIn(key,self.rules['unsupported'])


class SingleRewardSessionTests(unittest.TestCase):
    def test_three_sources_actual_login_collect_wear_project_and_complete_cold_state(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        from static.test_native_fashion_advance import collect,wardrobe_request
        fixture=MixedGenderConsumers();fixture.setUp();self.addCleanup(fixture.doCleanups)
        base_actor=fixture.actor
        for gender,box in enumerate((1001029,2490079,2490100)):
            with self.subTest(box=box,body=gender):
                fixture.actor=base_actor+gender;fixture.role['actor_id']=fixture.actor
                model=bytes.fromhex(fixture.role['model']);fixture.role['model']=(struct.pack('>I',gender)+model[4:]).hex()
                session,mall=fixture.enter();initial=deepcopy(mall.store.state.items)
                execute(mall,dict(action='grant',template_id=box,count=1,bound=0),f'{55000+gender:032x}')
                fixture.use(session,mall,box)
                item,=[i for i in mall.store.state.items if i.template_id in (6007054,6007055,6007082,6007083)]
                expected=(6007054,6007055,6007083)[gender]
                self.assertEqual((item.template_id,item.flags),(expected,1))
                fixture.tick+=1;ack=collect(session.handle_request,fixture.actor,item,fixture.tick);self.assertEqual(ack[0],0)
                fid=ack[2];ids=[0]*35;slot=session.fashion.definitions[fid]['allowed_set_slots'][0];ids[slot]=fid
                for opcode,body in [(2,bytes([1])+build_set_wire(ids)+struct.pack('>i',88)),(3,struct.pack('>Bi',1,89))]:
                    fixture.tick+=1;packets=session.handle_request(0x48A,wardrobe_request(fixture.actor,opcode,body,fixture.tick))
                    self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48B),12)[0],0)
                self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'][slot+16],expected)
                self.assertEqual(mall.store.state.items,initial)
                saved=deepcopy(mall.store.state);session.close();session,cold=fixture.enter()
                self.assertEqual(cold.store.state,saved)
                self.assertEqual(project_role_fashion(cold.store.state,now=fixture.wall[0])['equipment'][slot+16],expected)
                session.close()


if __name__=='__main__':unittest.main()
