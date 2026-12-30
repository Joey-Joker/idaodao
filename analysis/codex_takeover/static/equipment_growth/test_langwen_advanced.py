from pathlib import Path
import copy,sys,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import langwen_advanced as a,native_langwen as b,longzhu_protocol as lp


class AdvancedPlans(unittest.TestCase):
    def setUp(self):
        self.role=dict(actor_id=281475032260659,career=7,level=130,inventory=[dict(guid=111,container=2,position=35,template_id=432110101,count=10,subtype=0)])
        self.progress=lp.read_slot_info(lp.slot_info([dict(jinggong_level=3,zhuomo_level=2,teji_id=0,fumo=[])for _ in range(13)])[12:])
        self.progress=b.quote(self.role,self.progress,dict(action='langwen_unlock',slot=0,position=0),0)['progress']
    def quote(self,command,progress=None):return a.quote(self.role,progress or self.progress,command,0)
    def mount(self):return b.quote(self.role,self.progress,dict(action='langwen_operation',operations=[dict(type=0,slot=0,position=0,id=432110101,source_id=0)],costs=[dict(position=35,count=1,in_bag=1)]),0)['progress']
    def operation(self,kind,tid,src=0,cost=()):return dict(action='langwen_operation',operations=[dict(type=kind,slot=0,position=0,id=tid,source_id=src)],costs=list(cost))
    def test_mounted_upgrade_and_decompose_no_mutation(self):
        old=self.mount();saved=copy.deepcopy(old)
        plan=self.quote(self.operation(3,432110102,cost=[dict(position=35,count=2,in_bag=1)]),old)
        self.assertEqual(plan['costs'],{'bound_silver':50000});self.assertEqual(plan['consumes'],[dict(guid=111,count=2)])
        self.assertEqual(plan['progress']['slots'][0]['langwen'],[[0,432110102]])
        down=self.quote(self.operation(4,432110101,432110102),plan['progress'])
        self.assertEqual(down['progress']['langwen']['bag'],[[432110101,2]])
        self.assertEqual(down['wallet_grants'],{'bound_silver':50000});self.assertEqual(old,saved)
        for count in(1,3):
            with self.assertRaises(ValueError):self.quote(self.operation(3,432110102,cost=[dict(position=35,count=count,in_bag=1)]),old)
        with self.assertRaisesRegex(ValueError,'目标无效'):self.quote(self.operation(3,432110103,cost=[dict(position=35,count=5,in_bag=1)]),old)
        level3=self.quote(self.operation(3,432110103,cost=[dict(position=35,count=3,in_bag=1)]),plan['progress'])
        self.assertEqual(level3['costs'],{'bound_silver':100000})
        with self.assertRaises(ValueError):self.quote(self.operation(4,432110101,0),plan['progress'])
    def test_unmounted_upgrade_decompose_target_must_be_funded(self):
        command=dict(action='langwen_swap',type=0,target=dict(position=35,id=432110102,in_bag=1),costs=[dict(position=35,count=3,in_bag=1)])
        plan=self.quote(command);self.assertEqual(plan['progress']['langwen']['bag'],[[432110102,1]])
        self.assertEqual(plan['costs'],{'bound_silver':50000})
        down=self.quote(dict(action='langwen_swap',type=1,target=dict(position=432110102,id=432110101,in_bag=0),costs=[dict(position=432110102,count=1,in_bag=0)]),plan['progress'])
        self.assertEqual(down['progress']['langwen']['bag'],[[432110101,3]])
        self.assertEqual(down['wallet_grants'],{'bound_silver':50000})
        upgraded=self.quote(dict(action='langwen_swap',type=0,target=dict(position=432110102,id=432110103,in_bag=0),costs=[dict(position=432110102,count=1,in_bag=0),dict(position=35,count=3,in_bag=1)]),plan['progress'])
        self.assertEqual(upgraded['progress']['langwen']['bag'],[[432110103,1]])
        self.role['inventory'].append(dict(self.role['inventory'][0],guid=112,position=36))
        command['costs']=[dict(position=36,count=3,in_bag=1)]
        with self.assertRaisesRegex(ValueError,'来源'):self.quote(command)
    def test_smelt_original_prohibition_and_offline_settlement(self):
        plan=self.quote(dict(action='langwen_smelt',costs=[dict(position=35,count=3,in_bag=1)]))
        self.assertEqual(plan['consumes'],[dict(guid=111,count=3)])
        self.assertEqual(plan['grants'],[dict(template_id=432340007,count=3,flags=1)])
        prohibited=next(int(r['nId'])for r in b.catalog()['items'].values()if r.get('bAllowRonglian')=='FALSE')
        self.role['inventory'][0]['template_id']=prohibited
        with self.assertRaisesRegex(ValueError,'不能熔炼'):self.quote(dict(action='langwen_smelt',costs=[dict(position=35,count=1,in_bag=1)]))
    def test_large_smelt_splits_without_losing_materials(self):
        row=next(r for r in b.catalog()['items'].values()if int(r['nCultivateCost'])>10 and r.get('bAllowRonglian')!='FALSE')
        self.role['inventory'][0].update(template_id=int(row['nId']),count=9999)
        plan=self.quote(dict(action='langwen_smelt',costs=[dict(position=35,count=9999,in_bag=1)]))
        self.assertEqual(sum(r['count']for r in plan['grants']),9999*int(row['nCultivateCost']))
        self.assertTrue(all(1<=r['count']<=65535 for r in plan['grants']))
    def test_scheme_copy_switch_rename_delete_conservation(self):
        mounted=self.mount();plan=self.quote(dict(action='langwen_scheme_create',name='备用',copy_from=0),mounted)
        self.assertEqual(plan['consumes'],[]);self.assertEqual(plan['progress']['langwen']['bag'],[])
        empty=self.quote(dict(action='langwen_scheme_create',name='空装',copy_from=-1),plan['progress'])['progress']
        removed=self.quote(dict(action='langwen_scheme_switch',index=2),empty)['progress']
        self.assertEqual(removed['langwen']['bag'],[[432110101,1]])
        restored=self.quote(dict(action='langwen_scheme_switch',index=1),removed)['progress']
        self.assertEqual(restored['langwen']['bag'],[]);self.assertEqual(restored['slots'][0]['langwen'],[[0,432110101]])
        renamed=self.quote(dict(action='langwen_scheme_rename',index=1,name='同一件'),restored)['progress']
        self.assertEqual(renamed['langwen']['schemes'][1]['name'],'同一件')
        deleted=self.quote(dict(action='langwen_scheme_delete',index=2),renamed)['progress']
        self.assertEqual(len(deleted['langwen']['schemes']),2)
        for i in(0,1):
            with self.assertRaises(ValueError):self.quote(dict(action='langwen_scheme_delete',index=i),deleted)
        missing=copy.deepcopy(removed);missing['langwen']['bag']=[]
        with self.assertRaisesRegex(ValueError,'库存不足'):self.quote(dict(action='langwen_scheme_switch',index=1),missing)
    def test_authorized_production_and_candidate_api_identical(self):
        command=dict(action='langwen_smelt',costs=[dict(position=35,count=3,in_bag=1)])
        before=copy.deepcopy(self.progress)
        self.assertEqual(self.quote(command),a.quote_offline_candidate(self.role,self.progress,command,0))
        self.assertEqual(self.progress,before)
        self.assertIn('全部接受',a.OFFLINE_POLICY['authorization'])
    def test_resonance_uses_injected_quality_priority_and_minimum_level(self):
        # Fixture qualities are intentional; production must inject original raw enum.
        groups=b.catalog()['groups'];items=b.catalog()['items']
        tian=[r for r in items.values()if groups[int(r['nGroupId'])]['nTypeId']=='1'and r['nLevel']=='1']
        entries=[(i,int(row['nId']))for i,row in enumerate(tian[:3])]
        q={int(row['nItemId']):quality for row,quality in zip(tian[:3],[2,3,3])}
        result=a.resonance(0,entries,q)
        self.assertEqual(result['chart']['nChartId'],'1004');self.assertEqual(result['level']['nLevel'],'1')
        self.assertIsNone(a.resonance(0,entries[:1],q))
        earth=next(r for r in items.values()if groups[int(r['nGroupId'])]['nTypeId']=='2'and r['nLevel']=='1')
        mixed=[entries[0],(1,int(earth['nId']))]
        self.assertIsNone(a.resonance(0,mixed,dict(q,**{str(earth['nItemId']):3})))
    def test_sources_flat_plus_same_equipment_scale(self):
        p=copy.deepcopy(self.progress);items=b.catalog()['items'];groups=b.catalog()['groups']
        tian=[r for r in items.values()if groups[int(r['nGroupId'])]['nTypeId']=='1'and r['nLevel']=='1'][:3]
        entries=[[i,int(r['nId'])]for i,r in enumerate(tian)];p['slots'][0]['langwen']=entries;p.pop('langwen',None)
        q={int(r['nItemId']):v for r,v in zip(tian,[2,3,3])};sources=a.sources(p,q)
        self.assertEqual(len([r for r in sources if r['source_key'].startswith('langwen:')]),3)
        self.assertEqual(len([r for r in sources if r['source_kind']=='langwen_chart']),1)
        scaled=[r for r in sources if r['source_kind']=='langwen_chart_scale'];self.assertTrue(scaled)
        indiv=[r for r in sources if r['source_key'].startswith('langwen:')]
        self.assertEqual(scaled[0]['primary'][0],a.f32(a.f32(sum(r['primary'][0]for r in indiv))*a.f32(0.2)))
    def test_all_original_flat_sources_resolve_and_chart_priority_is_unique(self):
        tables=a.tables();items=b.catalog()['items']
        ids={int(r['nAttribId'])for r in items.values()}|{int(r['nAttribId'])for r in tables['levels']}
        self.assertEqual(len(ids),271)
        for tid in ids:self.assertFalse(a.normalize(tid)['unresolved_nonzero'],tid)
        self.assertEqual(len({(r['eEquipPos'],r['nPriority'])for r in tables['charts']}),len(tables['charts']))

if __name__=='__main__':unittest.main()
