"""容器9/批注/升级纯计划，及未启用的随机规则审查候选。"""
import copy,hashlib,sys,unittest
from dataclasses import asdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_items import NormalItem
import native_canpian as adapter
import xinfa_fragment_item as fragment
import xinfa_catalog
from static.equipment_growth import canpian_uniform_candidate as candidate


class NativeCanpianTests(unittest.TestCase):
    def item(self,tid=450021001,*,position=0,container=9,guid=700):
        return asdict(NormalItem(tid,guid,1,position,container=container,flags=1,subtype=13,xinfa_fragment=fragment.initial(tid)))

    def fixture(self):
        role=dict(inventory=[],xinfa_fragments=[self.item()],lingshi_seed=bytes(32))
        progress=dict(page_names=['心法一'],page=0,bag={'0':dict(id=401,level=10,cycle=1)},pages={'0':{'0':0}})
        return role,progress

    def test_original_container_nine_move_preserves_guid_binding_and_payload(self):
        role,progress=self.fixture();role['inventory']=[self.item(position=35,container=2,guid=800)]
        before=copy.deepcopy((role,progress));plan=adapter.quote(role,progress,dict(mid=0x4360,bag_pos=35),0)
        transfer=plan['canpian_transfer'];moved=next(r for r in transfer['fragments']if r['guid']==800)
        self.assertEqual((moved['container'],moved['position'],moved['flags']),(9,1,1))
        self.assertEqual(moved['xinfa_fragment'],before[0]['inventory'][0]['xinfa_fragment'])
        self.assertEqual(transfer['inventory'],[]);self.assertEqual((role,progress),before)
        self.assertEqual(plan['costs'],{})

    def test_source_group_type_and_unmount_retains_owned_fragment(self):
        role,progress=self.fixture();plan=adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=0,cont_pos=0),0)
        self.assertEqual(plan['progress']['canpian']['pages'][0][0],0)
        self.assertNotIn('canpian_transfer',plan)
        removed=adapter.quote(role,plan['progress'],dict(mid=0x4364,canpian_pos=0),0)
        self.assertEqual(removed['progress']['canpian']['pages'][0][0],-1)
        self.assertEqual(role['xinfa_fragments'][0]['guid'],700)
        with self.assertRaisesRegex(ValueError,'类型不能'):
            adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=1,cont_pos=0),0)

    def test_no_heart_wrong_location_and_nonfragment_rejected(self):
        role,progress=self.fixture()
        with self.assertRaisesRegex(ValueError,'先在对应位置装备心法'):
            adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=2,cont_pos=0),0)
        for command in (dict(mid=0x4362,canpian_pos=10,cont_pos=0),dict(mid=0x4362,canpian_pos=0,cont_pos=65536)):
            with self.assertRaises(ValueError):adapter.quote(role,progress,command,0)
        role['inventory']=[asdict(NormalItem(520051,800,1,3))]
        with self.assertRaisesRegex(ValueError,'独立洞见'):
            adapter.quote(role,progress,dict(mid=0x4360,bag_pos=3),0)

    def test_swap_applies_original_group_gates_and_final_page(self):
        role,progress=self.fixture();sid=next(int(r['m_nID'])for r in xinfa_catalog.rows('XinFaTable')if r['m_nID']!='401'and r.get('m_nCanpianGroupID1')=='1001')
        progress['bag']['1']=dict(id=sid,level=10,cycle=1);progress['pages']['0']['1']=1
        progress=adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=0,cont_pos=0),0)['progress']
        plan=adapter.quote(role,progress,dict(mid=0x436e,source_pos=0,destination_pos=2),0)
        self.assertEqual(plan['progress']['canpian']['pages'][0][:3],[-1,-1,0])
        with self.assertRaisesRegex(ValueError,'类型不能'):
            adapter.quote(role,progress,dict(mid=0x436e,source_pos=0,destination_pos=1),0)

    def test_current_page_and_reuse_on_another_page(self):
        role,progress=self.fixture();progress['page_names'].append('心法二');progress['pages']['1']={'0':0}
        progress=adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=0,cont_pos=0),0)['progress']
        progress['page']=1
        second=adapter.quote(role,progress,dict(mid=0x4362,canpian_pos=0,cont_pos=0),0)['progress']
        self.assertEqual([p[0]for p in second['canpian']['pages']],[0,0])

    def test_unreferenced_or_duplicate_saved_containers_are_rejected(self):
        role,progress=self.fixture();progress['canpian']=dict(pages=[[0]+[-1]*9],teji_unlock_fail_times=0)
        adapter.validate_saved(progress,[NormalItem(**role['xinfa_fragments'][0])])
        with self.assertRaisesRegex(ValueError,'不存在'):adapter.validate_saved(progress,[])
        progress['canpian']['pages'][0][1]=0
        with self.assertRaisesRegex(ValueError,'重复'):adapter.state(progress)

    def test_partial_upgrade_charges_original_xiuwei_and_float32_silver(self):
        role,progress=self.fixture();before=copy.deepcopy(role)
        plan=adapter.quote(role,progress,dict(mid=0x4366,cont_pos=0,xiuwei=100),0)
        self.assertEqual(plan['costs'],dict(xiuwei=100,bound_silver=20))
        item=plan['canpian_transfer']['fragments'][0]
        self.assertEqual(item['xinfa_fragment'],dict(exp=100,prime_attr_id=35,sub_attr_ids=[],teji_attr_ids=[]))
        self.assertEqual(role,before)

    def test_exact_original_level_boundary_and_per_level_exp_reset(self):
        role,progress=self.fixture()
        plan=adapter.quote(role,progress,dict(mid=0x4366,cont_pos=0,xiuwei=300000),0)
        self.assertEqual(plan['source']['new_level'],2)
        item=plan['canpian_transfer']['fragments'][0]
        self.assertEqual((item['xinfa_fragment']['exp'],item['xinfa_fragment']['prime_attr_id']),(0,36))
        self.assertEqual(plan['costs']['bound_silver'],60000)

    def test_explicitly_disabled_random_unlock_does_not_mutate(self):
        role,progress=self.fixture();c=adapter._catalog();cost=sum(int(c['levels'][('ITEM_QUALITY_3',n)]['nExpLimit'])for n in range(1,5))
        before=copy.deepcopy((role,progress))
        with self.assertRaisesRegex(ValueError,'显式禁用'):
            adapter.quote(role,progress,dict(mid=0x4366,cont_pos=0,xiuwei=cost),0,draw=None)
        self.assertEqual((role,progress),before)

    def test_over_cap_and_nonpositive_amount_rejected(self):
        role,progress=self.fixture()
        for amount in (0,-1,True,2**31-1):
            with self.assertRaises(ValueError):adapter.quote(role,progress,dict(mid=0x4366,cont_pos=0,xiuwei=amount),0)

    def test_uniform_candidate_is_explicit_deterministic_and_source_bounded(self):
        role,progress=self.fixture();role['xinfa_fragments']=[self.item(450023001)]
        c=adapter._catalog();amount=sum(int(c['levels'][('ITEM_QUALITY_5',n)]['nExpLimit'])for n in range(1,20))
        command=dict(mid=0x4366,cont_pos=0,xiuwei=amount);seed=hashlib.sha256(b'temporary-store-offline-review').digest()
        a=candidate.quote(role,progress,command,0,server_seed=seed);b=candidate.quote(role,progress,command,0,server_seed=seed)
        self.assertEqual(a,b);self.assertFalse(a['source']['original_probability_recovered'])
        self.assertTrue(a['source']['production_activation_authorized']);self.assertEqual(a['source']['new_level'],20)
        self.assertEqual(a['source']['offline_probability_policy'],candidate.POLICY)
        self.assertEqual(len(a['source']['random_events']),5)
        for event in a['source']['random_events']:self.assertIn(event['selected'],event['pool'])
        item=a['canpian_transfer']['fragments'][0]
        self.assertEqual(len(item['xinfa_fragment']['sub_attr_ids']),4)
        self.assertEqual(len(item['xinfa_fragment']['teji_attr_ids']),1)
        fragment.validate_item(item['template_id'],item['xinfa_fragment'])


    def test_attribute_sources_use_heart_cycle_not_training_level(self):
        role,progress=self.fixture();item=role['xinfa_fragments'][0];c=adapter._catalog()
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450021001'and r['nLevel']=='5')
        sub=next(r for r in c['tables']['XinfaCanpianSubAttrTable']['rows']if r['nAttrPos']=='0'and any(v['v']=='450021001'for v in r['arrays']['nItemIDArray']))
        item['xinfa_fragment'].update(prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[int(sub['nAttrID'])])
        progress['canpian']=dict(pages=[[0]+[-1]*9],teji_unlock_fail_times=0)
        threshold=int(sub['nEffectXinfaLevel']);progress['bag']['0'].update(level=130,cycle=threshold-1)
        before=adapter.attribute_sources(progress,role['xinfa_fragments'],{})
        self.assertEqual([r['source']for r in before['sources']],['canpian_prime'])
        progress['bag']['0'].update(level=1,cycle=threshold)
        after=adapter.attribute_sources(progress,role['xinfa_fragments'],{})
        self.assertEqual([r['source']for r in after['sources']],['canpian_prime','canpian_sub'])
        self.assertEqual(after['sources'][0]['weight'],after['sources'][1]['weight'])

    def test_modern_heart_uses_original_source_cycle(self):
        role,progress=self.fixture();item=role['xinfa_fragments'][0];c=adapter._catalog()
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450021001'and r['nLevel']=='5')
        sub=next(r for r in c['tables']['XinfaCanpianSubAttrTable']['rows']if r['nAttrPos']=='0'and any(v['v']=='450021001'for v in r['arrays']['nItemIDArray']))
        item['xinfa_fragment'].update(prime_attr_id=int(prime['nAttrID']),sub_attr_ids=[int(sub['nAttrID'])])
        progress.update(canpian=dict(pages=[[0]+[-1]*9],teji_unlock_fail_times=0),pages={'0':{}},
            pages_new={'0':{'0':0}},new_bag={'0':dict(source_id=401,source_position=0,cycle=0)})
        progress['bag']['0']['cycle']=int(sub['nEffectXinfaLevel'])
        self.assertEqual(len(adapter.attribute_sources(progress,role['xinfa_fragments'],{})['sources']),2)

    def test_teji_base_is_unweighted_and_unknown_extra_is_explicit(self):
        role,progress=self.fixture();item=self.item(450023001);role['xinfa_fragments']=[item];c=adapter._catalog()
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450023001'and r['nLevel']=='15')
        item['xinfa_fragment'].update(prime_attr_id=int(prime['nAttrID']),teji_attr_ids=[1])
        progress['bag']['0']['id']=519
        progress['canpian']=dict(pages=[[0]+[-1]*9],teji_unlock_fail_times=0)
        plan=adapter.attribute_sources(progress,role['xinfa_fragments'],{})
        self.assertEqual(next(r['weight']for r in plan['sources']if r['source']=='canpian_teji'),'1')
        self.assertEqual(plan['pending_effects'][0]['attr_id'],20300431)
        self.assertNotIn(20300431,[r['attr_id']for r in plan['sources']])

    def test_only_current_page_and_compatible_equipped_hearts_contribute(self):
        role,progress=self.fixture();progress.update(canpian=dict(pages=[[0]+[-1]*9,[-1]*10],teji_unlock_fail_times=0),page_names=['一','二'])
        self.assertEqual(len(adapter.attribute_sources(progress,role['xinfa_fragments'],{})['sources']),1)
        progress['page']=1
        self.assertEqual(adapter.attribute_sources(progress,role['xinfa_fragments'],{})['sources'],[])
        progress['page']=0;progress['pages']['0']={}
        plan=adapter.attribute_sources(progress,role['xinfa_fragments'],{})
        self.assertEqual(plan['sources'],[]);self.assertEqual(plan['skipped'][0]['reason'],'no_equipped_xinfa')

    def test_query_keeps_progress_and_no_container_mutation(self):
        role,progress=self.fixture();before=copy.deepcopy(progress)
        plan=adapter.quote(role,progress,dict(mid=0x435e,reserved=0),0)
        self.assertEqual(plan['progress'],before);self.assertNotIn('canpian',plan['progress'])
        self.assertNotIn('canpian_transfer',plan);self.assertEqual(plan['grants'],[])

    def test_recycle_each_quality_uses_original_base_and_repair_xiuwei_package(self):
        for tid,count in ((450021001,10),(450022001,50),(450023001,100)):
            with self.subTest(tid=tid):
                role,progress=self.fixture();role['xinfa_fragments']=[self.item(tid)]
                before=copy.deepcopy((role,progress))
                plan=adapter.quote(role,progress,dict(mid=0x436c,positions=[dict(container=9,position=0)]),0)
                self.assertEqual(plan['grants'],[dict(template_id=18020010,count=count,flags=1)])
                self.assertEqual(plan['canpian_transfer']['fragments'],[]);self.assertEqual(plan['costs'],{})
                self.assertEqual((role,progress),before)

    def test_recycle_trained_gold_uses_float32_ratio_and_batch_floor(self):
        role,progress=self.fixture();c=adapter._catalog();item=self.item(450023001)
        prime=next(r for r in c['prime'].values()if r['nItemID']=='450023001'and r['nLevel']=='2')
        item['xinfa_fragment'].update(prime_attr_id=int(prime['nAttrID']),exp=17);role['xinfa_fragments']=[item]
        plan=adapter.quote(role,progress,dict(mid=0x436c,positions=[dict(container=9,position=0)]),0)
        # 原2500000级间经验×0.8，加原基值1000000，再截断；17仅返13点，余数不虚增修为丹。
        self.assertEqual(plan['source']['returned_exp'],3000013)
        self.assertEqual(plan['grants'][0]['count'],300)

    def test_recycle_rejects_current_mount_duplicates_wrong_item_and_retains_input(self):
        role,progress=self.fixture();command=dict(mid=0x436c,positions=[dict(container=9,position=0)])
        progress['canpian']=dict(pages=[[0]+[-1]*9],teji_unlock_fail_times=0)
        with self.assertRaisesRegex(ValueError,'先卸下'):adapter.quote(role,progress,command,0)
        progress.pop('canpian');command['positions']*=2
        with self.assertRaisesRegex(ValueError,'重复'):adapter.quote(role,progress,command,0)
        command['positions']=[dict(container=1,position=0)]
        with self.assertRaisesRegex(ValueError,'仅支持'):adapter.quote(role,progress,command,0)
        role['inventory']=[asdict(NormalItem(520051,800,1,3))];command['positions']=[dict(container=2,position=3)]
        before=copy.deepcopy((role,progress))
        with self.assertRaisesRegex(ValueError,'独立洞见'):adapter.quote(role,progress,command,0)
        self.assertEqual((role,progress),before)

    def test_recycle_clears_other_page_references_and_supports_real_bag_guid(self):
        role,progress=self.fixture();progress.update(page_names=['一','二'],canpian=dict(pages=[[-1]*10,[0]+[-1]*9],teji_unlock_fail_times=0))
        role['inventory']=[self.item(position=40,container=2,guid=801)];role['inventory'][0]['flags']=0
        plan=adapter.quote(role,progress,dict(mid=0x436c,positions=[dict(container=9,position=0),dict(container=2,position=40)]),0)
        self.assertEqual(plan['progress']['canpian']['pages'],[[-1]*10,[-1]*10])
        self.assertEqual(plan['canpian_transfer']['inventory'],[])
        self.assertEqual(plan['source']['recycled_guids'],[700,801]);self.assertEqual(plan['grants'][0]['flags'],1)

    def reset_fixture(self,tid=450023001,kind='sub'):
        role,progress=self.fixture();item=self.item(tid);role['xinfa_fragments']=[item];c=adapter._catalog()
        level=5 if kind=='sub'else 15
        prime=next(r for r in c['prime'].values()if int(r['nItemID'])==tid and int(r['nLevel'])==level)
        table='XinfaCanpianSubAttrTable'if kind=='sub'else'XinfaCanpianTejiAttrTable'
        pool=sorted(int(r['nAttrID'])for r in c['tables'][table]['rows']if r['nAttrPos']=='0'and any(int(v['v'])==tid for v in r['arrays']['nItemIDArray']))
        item['xinfa_fragment'].update(prime_attr_id=int(prime['nAttrID']))
        item['xinfa_fragment']['sub_attr_ids'if kind=='sub'else'teji_attr_ids']=[pool[0]]
        material,count,mid=(450031001,1,0x4368)if kind=='sub'else(450031002,100,0x436a)
        role['inventory']=[asdict(NormalItem(material,990,count,31,flags=1))]
        command=dict(mid=mid,cont_pos=0,cost_items=[dict(position=31,count=count)])
        if kind=='sub':command['attr_pos']=0
        return role,progress,command,pool

    def test_reset_explicitly_disabled_random_without_any_mutation(self):
        for kind in ('sub','teji'):
            role,progress,command,pool=self.reset_fixture(kind=kind);before=copy.deepcopy((role,progress))
            with self.assertRaisesRegex(ValueError,'显式禁用'):adapter.quote(role,progress,command,0,draw=None)
            self.assertEqual((role,progress),before)

    def test_sub_reset_candidate_costs_each_original_quality_and_source_pool(self):
        for tid,money in ((450021001,30000),(450022001,300000),(450023001,3000000)):
            role,progress,command,pool=self.reset_fixture(tid);before=copy.deepcopy((role,progress))
            plan=candidate.quote(role,progress,command,0,server_seed=bytes(32))
            self.assertEqual(plan['costs'],dict(bound_silver=money))
            self.assertEqual(plan['consumes'],[dict(guid=990,count=1)])
            self.assertIn(plan['source']['new_attr_id'],pool)
            self.assertEqual(plan['source']['random_events'][0]['pool'],pool)
            self.assertEqual((role,progress),before)

    def test_teji_reset_candidate_cost_and_new_unlock_are_explicitly_offline(self):
        role,progress,command,pool=self.reset_fixture(kind='teji');role['xinfa_fragments'][0]['xinfa_fragment']['teji_attr_ids']=[]
        plan=candidate.quote(role,progress,command,0,server_seed=bytes(32))
        self.assertEqual(plan['costs'],dict(bound_silver=20000000));self.assertEqual(plan['consumes'],[dict(guid=990,count=100)])
        self.assertIsNone(plan['source']['old_attr_id']);self.assertIn(plan['source']['new_attr_id'],pool)
        self.assertTrue(plan['source']['production_activation_authorized']);self.assertFalse(plan['source']['original_probability_recovered'])

    def test_reset_client_cost_rows_cannot_substitute_or_overdraw_items(self):
        for change in ('wrong_id','too_few','too_many','duplicate','locked'):
            role,progress,command,pool=self.reset_fixture(kind='teji')
            if change=='wrong_id':role['inventory'][0]['template_id']=520051
            if change=='too_few':command['cost_items'][0]['count']=99
            if change=='too_many':command['cost_items'][0]['count']=101
            if change=='duplicate':command['cost_items']*=2
            if change=='locked':role['xinfa_fragments'][0]['xinfa_fragment']=fragment.initial(450023001)
            before=copy.deepcopy((role,progress))
            with self.assertRaises(ValueError):candidate.quote(role,progress,command,0,server_seed=bytes(32))
            self.assertEqual((role,progress),before)

    def test_default_approved_rule_matches_reviewed_policy_and_unlocks_all_slots(self):
        role,progress=self.fixture();role['xinfa_fragments']=[self.item(450023001)];c=adapter._catalog()
        amount=sum(int(c['levels'][('ITEM_QUALITY_5',n)]['nExpLimit'])for n in range(1,20))
        command=dict(mid=0x4366,cont_pos=0,xiuwei=amount)
        production=adapter.quote(role,progress,command,0)
        reviewed=candidate.quote(role,progress,command,0,server_seed=role['lingshi_seed'])
        self.assertEqual(production,reviewed)
        self.assertEqual(production['costs'],dict(xiuwei=75000000,bound_silver=85690000))
        self.assertEqual(len(production['source']['random_events']),5)
        self.assertTrue(production['source']['production_activation_authorized'])
        self.assertFalse(production['source']['original_probability_recovered'])

    def test_default_approved_push_uses_original_pool_and_may_repeat(self):
        role,progress,command,pool=self.reset_fixture()
        first=adapter.quote(role,progress,command,0)
        self.assertTrue(first['source']['production_activation_authorized'])
        self.assertEqual(first['source']['random_events'][0]['pool'],pool)
        role['xinfa_fragments']=first['canpian_transfer']['fragments']
        repeated=adapter.quote(role,progress,command,0)
        self.assertEqual(repeated['source']['old_attr_id'],repeated['source']['new_attr_id'])
        self.assertEqual(repeated['consumes'],[dict(guid=990,count=1)])


if __name__=='__main__':unittest.main()
