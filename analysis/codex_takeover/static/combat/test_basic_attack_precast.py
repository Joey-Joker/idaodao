"""Real EntrySkills planning/commit regressions using retained original rows."""
import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
import native_basic_attack_precast as adapter
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE/'static/mall'),str(CORE/'static')]

ACTOR=0x10001
SCOPE='basic-precast-pure-test'

class BasicChildPreCastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(200)
    def controller(self,career,root,index=0):
        e=EntrySkills(ACTOR,copy.deepcopy(self.profiles[career]),clock=lambda:10.)
        e.scope=SCOPE;e.state=e.fresh_state(SCOPE)
        e.state['combos'][str(root)]=dict(index=index,until=30.)
        return e
    def context(self):
        return dict(scope=SCOPE,powers={i:(1000,1000)for i in range(11)},target=None,battle=True,distance=0)
    def buff(self,e,bid,group=None,category=0):
        e.state['buffs'].setdefault(str(ACTOR),{})[str(bid)]=dict(id=bid,group=bid if group is None else group,
            categories=[category],category=category,until=50.,native=False,source=ACTOR,layers=1,group_verified=group is not None)
    def test_real_plan_zhenwu_first_child_clears_category_only_in_proposal(self):
        e=self.controller(0,18101001)
        self.buff(e,70001,category=23);self.buff(e,70002,category=24)
        old=copy.deepcopy(e.state);plan=e.plan(18101001,1,0,self.context())
        self.assertEqual(plan['stages'][0]['skill'],18101101)
        self.assertNotIn('70001',plan['state']['buffs'][str(ACTOR)])
        self.assertIn('70002',plan['state']['buffs'][str(ACTOR)])
        self.assertEqual(e.state,old)
        self.assertEqual(plan['costs'],{})
    def test_real_plan_zhenwu_second_child_original_strike_variant(self):
        e=self.controller(0,18101001,index=1)
        normal=e.plan(18101001,1,0,self.context())['stages'][0]
        self.assertEqual(normal['skill'],18101301)
        self.assertEqual(normal.get('strike_type',0),0)
        self.buff(e,70003,group=180103)
        old=copy.deepcopy(e.state);plan=e.plan(18101001,2,0,self.context());stage=plan['stages'][0]
        self.assertEqual((stage['skill'],stage['override'],stage['strike_type']),(18101301,181013,1))
        self.assertEqual(e.state,old)
        self.assertEqual(plan['costs'],{})
    def test_real_plan_changsheng_three_original_conditional_weapon_behaviors(self):
        for index,child,behavior in((0,11150002,11150602),(1,11150003,11150603),(2,11150004,11150604)):
            with self.subTest(child=child):
                e=self.controller(12,11150001,index=index)
                normal=e.plan(11150001,1,0,self.context())['stages'][0]
                self.assertEqual(normal['skill'],child)
                self.assertFalse(normal.get('override'))
                self.buff(e,260002)
                old=copy.deepcopy(e.state);plan=e.plan(11150001,2,0,self.context());stage=plan['stages'][0]
                self.assertEqual((stage['override'],stage['strike_type']),(behavior,0))
                metadata=stage['basic_child_precast']['operations']
                self.assertEqual([op['operation']for op in metadata],['ChangeSkillBehavior','highlight'])
                self.assertEqual(metadata[1]['arguments'],['5000'])
                self.assertEqual(plan['costs'],{});self.assertEqual(e.state,old)
    def test_real_handle_commit_failure_does_not_install_child_buff_removal(self):
        e=self.controller(0,18101001);self.buff(e,70001,category=23)
        old=copy.deepcopy(e.state);commits=[]
        def authority(kind,request):
            if kind=='snapshot':return self.context()
            if kind=='commit':
                commits.append(copy.deepcopy(request))
                raise ValueError('synthetic_authority_rejected')
            raise AssertionError(kind)
        e.bind_authority(authority)
        result=e.handle_entry(18101001,1,0,None)
        self.assertEqual(len(commits),1)
        self.assertNotIn('70001',commits[0]['state']['buffs'][str(ACTOR)])
        self.assertEqual(e.state,old);self.assertIsNone(e.pending)
        self.assertEqual(e.generation,0);self.assertFalse(e.last_result['accepted'])
        self.assertEqual(len(result),1)
    def test_real_handle_installs_proposed_removal_after_successful_authority_commit(self):
        e=self.controller(0,18101001);self.buff(e,70001,category=23)
        commits=[]
        def authority(kind,request):
            if kind=='snapshot':return self.context()
            if kind=='commit':
                self.assertIn('70001',e.state['buffs'][str(ACTOR)])
                self.assertNotIn('70001',request['state']['buffs'][str(ACTOR)])
                commits.append(request);return 'synthetic-committed-binding',[]
            raise AssertionError(kind)
        e.bind_authority(authority);e.handle_entry(18101001,1,0,None)
        self.assertEqual(len(commits),1);self.assertIs(e.state,commits[0]['state'])
        self.assertNotIn('70001',e.state['buffs'][str(ACTOR)])
        self.assertTrue(e.last_result['accepted'])
    def test_null_callback_child_retains_native_behavior_and_no_new_effects(self):
        e=self.controller(5,17100001)
        plan=e.plan(17100001,1,0,self.context());stage=plan['stages'][0]
        self.assertEqual(stage['skill'],17100101)
        self.assertFalse(stage.get('override'));self.assertEqual(stage['strike_type'],0)
        self.assertNotIn('basic_child_precast',stage)
        self.assertEqual(plan['costs'],{});self.assertEqual(plan['packets'],[])
    def test_real_handle_packet_encodes_original_behavior_and_strike_for_native_decoder(self):
        import emulate_empty_actor as em
        for career,root,index,buff,group,expected_behavior,expected_strike in(
            (0,18101001,1,70003,180103,181013,1),
            (12,11150001,0,260002,None,11150602,0)):
            with self.subTest(career=career):
                e=self.controller(career,root,index=index);self.buff(e,buff,group=group)
                committed=[]
                def authority(kind,request):
                    if kind=='snapshot':return self.context()
                    if kind=='commit':committed.append(request);return 'synthetic-committed-binding',[]
                    raise AssertionError(kind)
                e.bind_authority(authority);e.handle_entry(root,1,0,None)
                self.assertTrue(e.last_result['accepted']);self.assertEqual(len(committed),1)
                stage=committed[0]['stages'][0]
                for key in('open','default'):
                    packet=stage[key];cpu=em.CPU(packet[12:]);code,cursor=cpu.run(0x3befef0)
                    self.assertEqual((code,cursor),(0,len(packet)-12))
                    offset=em.OUTPUT+0x21a
                    events={cpu.read(offset+i*0x111,1):cpu.read(offset+i*0x111+1,4)
                            for i in range(cpu.read(em.OUTPUT+0x219,1))}
                    self.assertEqual(events[59],expected_behavior)
                    self.assertEqual(events[58]&0xff,expected_strike)
    def test_adapter_rejects_root_career_foreign_child_and_installed_state(self):
        e=self.controller(0,18101001);child=e.stage_row(18101001,18101101)
        proposed=copy.deepcopy(e.state);old=copy.deepcopy(proposed);packets=[]
        for root,bad in((17100001,child),(18101001,e.row(18101001))):
            with self.assertRaises(ValueError):adapter.prepare(e,root,bad,proposed,self.context(),packets)
        with self.assertRaisesRegex(ValueError,'proposed state'):
            adapter.prepare(e,18101001,child,e.state,self.context(),packets)
        self.assertEqual(proposed,old);self.assertEqual(packets,[])
    def test_changed_source_or_unexpected_cast_cost_fails_before_mutation(self):
        e=self.controller(0,18101001);self.buff(e,70001,category=23)
        original=e.stage_row(18101001,18101101)
        for operation in('CastSkill','cost','AddBuff'):
            with self.subTest(operation=operation):
                child=copy.deepcopy(original)
                child['functions']['PreCastFunc']['frames'][0]['operations'][0]['operation_name']=operation
                proposed=copy.deepcopy(e.state);old=copy.deepcopy(proposed);packets=[]
                with self.assertRaisesRegex(ValueError,'source changed'):
                    adapter.prepare(e,18101001,child,proposed,self.context(),packets)
                material=copy.deepcopy(adapter.resources());material['rows'][child['id']]=child
                with patch.object(adapter,'resources',return_value=material):
                    with self.assertRaisesRegex(ValueError,'Unexpected basic child PreCast operation'):
                        adapter.prepare(e,18101001,child,proposed,self.context(),packets)
                self.assertEqual(proposed,old);self.assertEqual(packets,[])
    def test_inactive_unknown_original_operation_also_rejected(self):
        e=self.controller(12,11150001);child=e.stage_row(11150001,11150002)
        child['functions']['PreCastFunc']['frames'][0]['operations'][0]['operation_name']='CastSkill'
        material=copy.deepcopy(adapter.resources());material['rows'][child['id']]=child
        proposed=copy.deepcopy(e.state);old=copy.deepcopy(proposed);packets=[]
        with patch.object(adapter,'resources',return_value=material):
            with self.assertRaisesRegex(ValueError,'Unexpected basic child PreCast operation'):
                adapter.prepare(e,11150001,child,proposed,self.context(),packets)
        self.assertEqual(proposed,old);self.assertEqual(packets,[])

if __name__=='__main__':unittest.main()
