"""Pure-data compiler rejection and original-selection preservation tests."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from select_gift_catalog import SIDE_EFFECTS,EXPIRY,compile_select,build_catalog,load_catalog

class SelectCatalogTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(id=10,name='choice',other_effect='ItemUseSelectMultiReward() ',use_num=1,
            multi_select=1,choose_num=1,condition='',other_batch_effect='',client_effect='',skill=0,
            quest=0,preprocess=0,gift_drop_ctrl=0,reward_id=0,cost_item=0,cost_item_id=0,
            cost_item_counts=[],extra_type=0,extra_param=0,sex=[1,2,3],careers=[-1],
            use_rewards=[101,102],batch_max=999,min_level=0,max_level=0,cooldown=200)
        self.items={str(i):dict(kind='normal',template_id=i) for i in (10,20,30)}
        def policy(i,binding):return dict(id=i,kind='normal',binding=binding,characteristics=[9,10000],count_limit_id=0,**{k:0 for k in EXPIRY})
        def reward(i,tid,bound):
            r={k:[] if k.endswith('s') else 0 for k in SIDE_EFFECTS}
            r.update(id=i,item_ids=[tid],item_counts=[2],item_bind=[bound]);return r
        self.res=dict(schema='tianya-choice-bag-resources-v1',read_only=True,stable=True,
            missing_rewards=[],missing_items=[],item_policies={'10':policy(10,2),'20':policy(20,0),'30':policy(30,2)},
            rewards={'101':reward(101,20,0),'102':reward(102,30,0)})
    def compile(self):return compile_select(self.row,self.items,self.res)
    def test_retains_all_original_indices_counts_and_binding(self):
        row=self.compile();self.assertEqual([c['index'] for c in row['choices']],[0,1])
        self.assertEqual([c['reward_id'] for c in row['choices']],[101,102])
        self.assertEqual([c['grants'][0]['count'] for c in row['choices']],[2,2])
        self.assertFalse(row['choices'][0]['grants'][0]['bound']) # source BIND_GET does not rewrite explicit reward0
        self.assertTrue(row['choices'][1]['grants'][0]['bound'])  # reward target BIND_GET is mandatory
        self.assertEqual(row['min_level'],0)
    def test_preserves_multiple_physical_lines_in_each_option(self):
        r=self.res['rewards']['101'];r['item_ids']+=[30];r['item_counts']+=[3];r['item_bind']+=[1]
        self.assertEqual(len(self.compile()['choices'][0]['grants']),2)
    def test_missing_second_option_rejects_whole_source(self):
        del self.res['rewards']['102'];doc=build_catalog({'10':self.row},self.items,self.res)
        self.assertEqual(doc['items'],{});self.assertEqual(doc['unsupported']['10']['reason'],'missing_common_reward')
    def test_nonphysical_side_effect_rejects_whole_source(self):
        for field in SIDE_EFFECTS:
            with self.subTest(field=field):
                old=self.res['rewards']['102'][field];self.res['rewards']['102'][field]=[1] if type(old) is list else 1
                with self.assertRaisesRegex(ValueError,'non_physical_reward_effect'):self.compile()
                self.res['rewards']['102'][field]=old
    def test_source_and_reward_expiry_all_fields_reject(self):
        for tid in ('10','20','30'):
            for field in EXPIRY:
                with self.subTest(tid=tid,field=field):
                    self.res['item_policies'][tid][field]=1
                    with self.assertRaisesRegex(ValueError,'expiration'):self.compile()
                    self.res['item_policies'][tid][field]=0
    def test_unknown_template_or_policy_rejects_whole_source(self):
        for which in ('items','policy'):
            with self.subTest(which=which):
                target=self.items if which=='items' else self.res['item_policies'];old=target.pop('30')
                with self.assertRaises(ValueError):self.compile()
                target['30']=old
    def test_malformed_reward_arrays_rejected(self):
        self.res['rewards']['101']['item_counts']=[]
        with self.assertRaisesRegex(ValueError,'arrays'):self.compile()
    def test_binding_flag_is_not_arbitrary_truthy_or_bool(self):
        for bad in (-1,2,True,'1'):
            with self.subTest(bad=bad):
                self.res['rewards']['101']['item_bind']=[bad]
                with self.assertRaisesRegex(ValueError,'binding_flag'):self.compile()
    def test_additional_condition_or_cost_never_removed(self):
        for key,value in [('condition','LevelAbove(1)'),('cost_item_id',20),('preprocess',1),('other_batch_effect','Other()'),('extra_param',20)]:
            with self.subTest(key=key):
                old=self.row[key];self.row[key]=value
                with self.assertRaises(ValueError):self.compile()
                self.row[key]=old
    def test_nonchoice_script_and_choose_two_rejected(self):
        self.row['other_effect']='ItemUseSelectMultiReward();AddGoods(20,1)'
        with self.assertRaises(ValueError):self.compile()
        self.row['other_effect']='ItemUseSelectMultiReward()';self.row['choose_num']=2
        with self.assertRaisesRegex(ValueError,'choice_or_consumption'):self.compile()
    def test_reward_and_policy_identity_mismatch_rejected(self):
        self.res['rewards']['101']['id']=102
        with self.assertRaisesRegex(ValueError,'identity'):self.compile()
        self.res['rewards']['101']['id']=101;self.res['item_policies']['20']['id']=30
        with self.assertRaisesRegex(ValueError,'identity'):self.compile()
    def test_unstable_snapshot_fails_closed(self):
        self.res['stable']=False
        with self.assertRaisesRegex(ValueError,'unstable'):build_catalog({'10':self.row},self.items,self.res)
    def test_catalog_roundtrip_uses_only_temporary_directory(self):
        doc=build_catalog({'10':self.row},self.items,self.res)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'catalog.json';path.write_text(json.dumps(doc),encoding='utf8')
            self.assertEqual(load_catalog(path),doc)
    def test_source_count_limit_rejected_target_counter_retained_for_later_use(self):
        self.res['item_policies']['20']['count_limit_id']=27
        self.assertEqual(len(self.compile()['choices']),2)
        self.res['item_policies']['10']['count_limit_id']=27
        with self.assertRaisesRegex(ValueError,'source_use_count_limit'):self.compile()
    def test_categories_do_not_become_arbitrary_use_conditions(self):
        self.res['item_policies']['10']['characteristics']=[10000,41000]
        self.assertEqual(self.compile()['categories'],[10000,41000])
        del self.res['item_policies']['10']['characteristics']
        with self.assertRaisesRegex(ValueError,'categories'):self.compile()

if __name__=='__main__':unittest.main()
