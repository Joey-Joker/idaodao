import sys,json,copy,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_identity_hunting as h

class Hunting(unittest.TestCase):
    def setUp(self):
        from identity_core import initial_core,quote
        role=dict(level=130,gender='SEX_MALE');core=initial_core(130,'SEX_MALE',1000)
        core=quote(role,core,dict(action='change',identity_id=7,identity_index=1),1000)['progress']
        core=quote(role,core,dict(action='learn',identity_id=7,talent_id=120,talent_level=1),1000)['progress']
        self.policy=h.ShotPolicy(max_distance=10000,full_draw_ms=2000,min_draw_ms=100,max_draw_ms=10000)
        self.ctx=dict(actor=0x10000034fa033,scene='fixture-owned-scene',connection='fixture-connection',map_id=10011,instance_id=0,
            dead=False,level=130,gongli=20000,position=[0,0,0,0],sampled_at_ms=10000,
            core=core,
            bow=dict(container=7,position=1,template_id=4021001,guid='101'),
            quiver=dict(container=7,position=2,template_id=4022001,guid='102',use_count=50))
        source=json.loads(Path(__file__).with_name('hunting_source_join.json').read_text('utf8'))
        a=next(r for r in source['npc_rows']if r['attributes']['dwNpcID']=='30104001')
        self.target=dict(rid=999,generation=1,owner=self.ctx['actor'],scene=self.ctx['scene'],map_id=10011,
            animal_id=30104001,template_id=30104001,resource_verified=True,position=[1000,0,0,0],original_definition=a)
        self.prepare=dict(action='shoot_prepare',angle_x=1,angle_y=0,angle_z=0)
        self.release=dict(action='shoot_release',angle_x=1,angle_y=0,angle_z=0,strength=999,target=1234)
    def draw(self,token='shot1'):
        return h.quote(self.ctx,h.initial_state(),self.prepare,10000,policy=self.policy,shot_id=token)['state_after']
    def finish(self,state,targets=None,**kw):
        ctx=copy.deepcopy(self.ctx);ctx['sampled_at_ms']=12000
        return h.quote(ctx,state,self.release,12000,policy=self.policy,targets=[self.target]if targets is None else targets,**kw)
    def test_original_tools_nUseNum_and_authority_ray(self):
        before=self.draw();q=self.finish(before)
        self.assertEqual(q['damage'][0]['rid'],999)
        self.assertEqual(q['damage'][0]['hp'],300)
        self.assertEqual(q['tool_use_debits'][0]['expected_use_count'],50)
        self.assertEqual(q['tool_use_debits'][0]['amount'],1)
        self.assertFalse(q['official_formula_recovered']);self.assertFalse(q['grants'])
        self.assertEqual(before['animals'],{})
    def test_client_success_never_grants_or_changes_life(self):
        state=self.draw();q=h.quote(self.ctx,state,dict(action='shoot_success',target=999,strength=999999),10010,policy=self.policy)
        self.assertEqual(q['state_after'],state);self.assertEqual(q['grants'],[]);self.assertEqual(q['damage'],[])
    def test_no_draw_replay_and_tool_empty(self):
        with self.assertRaises(ValueError):self.finish(h.initial_state())
        q=self.finish(self.draw())
        with self.assertRaises(ValueError):self.finish(q['state_after'])
        ctx=copy.deepcopy(self.ctx);ctx['quiver']['use_count']=0
        with self.assertRaises(ValueError):h.quote(ctx,h.initial_state(),self.prepare,10000,policy=self.policy,shot_id='s')
    def test_miss_still_uses_one_arrow_and_no_client_target_override(self):
        target=copy.deepcopy(self.target);target['position']=[1000,1000,0,0]
        q=self.finish(self.draw(),[target])
        self.assertEqual(q['damage'],[]);self.assertEqual(len(q['tool_use_debits']),1)
        self.assertFalse(q['state_after']['receipts']['shot1']['hit'])
    def test_scope_staleness_direction_and_old_connection(self):
        state=self.draw();ctx=copy.deepcopy(self.ctx);ctx['scene']='other';ctx['sampled_at_ms']=12000
        with self.assertRaises(ValueError):h.quote(ctx,state,self.release,12000,policy=self.policy)
        with self.assertRaises(ValueError):h.quote(self.ctx,state,self.release,12000,policy=self.policy)
        bad=copy.deepcopy(self.prepare);bad['angle_x']=float('nan')
        with self.assertRaises(ValueError):h.quote(self.ctx,h.initial_state(),bad,10000,policy=self.policy,shot_id='x')
        self.assertEqual(h.reconcile(ctx,state,12000)['state_after']['pending'],{})
    def test_foreign_wrong_animal_layer_and_unverified_rejected_as_targets(self):
        for changes in(dict(owner=1),dict(resource_verified=False),dict(position=[1000,0,0,1]),dict(animal_id=30101001)):
            t=copy.deepcopy(self.target);t.update(changes)
            self.assertEqual(self.finish(self.draw(),[t])['damage'],[])
    def test_lethal_requires_actual_original_drop_resolver_and_once_only(self):
        q=self.finish(self.draw());state=q['state_after'];ctx=copy.deepcopy(self.ctx);ctx['sampled_at_ms']=13000;ctx['quiver']['use_count']=49
        state=h.quote(ctx,state,self.prepare,13000,policy=self.policy,shot_id='shot2')['state_after'];ctx['sampled_at_ms']=15000
        with self.assertRaises(ValueError):h.quote(ctx,state,self.release,15000,policy=self.policy,targets=[self.target])
        self.assertEqual(state['animals']['999:1']['hp'],300)
        calls=[]
        def resolver(entry,token):calls.append((entry['rid'],token));return dict(source='original-drop-resolver',grants=[])
        q=h.quote(ctx,state,self.release,15000,policy=self.policy,targets=[self.target],reward_resolver=resolver)
        self.assertTrue(q['state_after']['animals']['999:1']['rewarded']);self.assertEqual(calls,[(999,'shot2')])
        with self.assertRaises(ValueError):h.quote(ctx,q['state_after'],self.release,15000,policy=self.policy,targets=[self.target],reward_resolver=resolver)
        self.assertEqual(len(calls),1)
    def test_policy_explicit_no_fictional_server_defaults_or_free_skill(self):
        with self.assertRaises(ValueError):h.ShotPolicy(10000,2000,100,10000,policy_id='pretend-original').validate()
        ctx=copy.deepcopy(self.ctx);ctx['core']['identities'][0]['talents']=[]
        with self.assertRaises(ValueError):h.quote(ctx,h.initial_state(),self.prepare,10000,policy=self.policy,shot_id='x')
        self.assertEqual(h.damage_percent(h.catalog.animal(30104001),0),20)

if __name__=='__main__':unittest.main()
