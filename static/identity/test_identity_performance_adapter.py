"""Real original talent paths/tools; no manual seed of learned skills/proficiency."""
from pathlib import Path
import sys,unittest,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_performance as p
import identity_performance_protocol as wire
import identity_tools
from identity_core import initial_core,quote
from identity_catalog import IdentityCatalog

class FreePerformanceAdapterTests(unittest.TestCase):
    actor=0x10000034fa033
    def context(self,identity=1):
        gender='SEX_FEMALE' if identity==1 else 'SEX_MALE'
        role={'level':130,'gender':gender};core=initial_core(130,gender,100)
        core=quote(role,core,{'action':'change','identity_id':identity,'identity_index':1},100)['progress']
        # Fixture represents earned/payable exp, not an adapter reward. Every
        # actual node below is learned through the original ordinary quote.
        core['talent_exp']['exp']=100000
        path=[80,1,3,71,5] if identity==1 else [70,11,12,63,17]
        plans=[]
        for talent in path:
            plan=quote(role,core,{'action':'learn','identity_id':identity,'talent_id':talent,'talent_level':1},101)
            plans.append(plan);core=plan['progress']
        tid=4023001 if identity==1 else 4024001
        actions=identity_tools.row(tid)['equipment']['characteristics']
        return {'actor':self.actor,'scene':'scene-a','dead':False,'core':core,
            'tool':{'container':7,'position':3,'template_id':tid,'actions':actions,'guid':'123'}},plans
    def open(self,context):
        return p.quote(context,p.initial_state(),{'action':'music_mode','pattern':2},102)['progress']
    def frame(self,context,tick=10):
        return {'action':'music_free','frame':{'actor':context['actor'],'down':[(1,tick)],'up':[]},'listener_count':0,'listener_slots':[0]*8}
    def test_actual_empty_identity_to_instrument_and_free_play_paths(self):
        for iid,exp,tid,song in ((1,60850,4023001,6),(2,61850,4024001,7)):
            context,plans=self.context(iid)
            self.assertEqual(sum(x['costs']['talent_exp'] for x in plans),exp)
            self.assertEqual(context['core']['talent_exp']['exp'],100000-exp)
            self.assertTrue(any(g.get('type')=='ITE_ADD_ITEM' and g.get('param1')==tid for q in plans for g in q['effects']))
            abilities=p.capabilities(context['core'])
            self.assertEqual(abilities['music_ids'],[song])
            result=p.quote(context,p.initial_state(),{'action':'music_mode','pattern':2},102)
            p.validate_state(result['progress']);self.assertTrue(result['state_is_ephemeral'])
            self.assertEqual(result['owned_music_ids'],[song])
            self.assertEqual(wire.decode_snapshot(result['packets'][-1]),{'error':0,'pattern':2})
    def test_no_auto_selection_grants_or_free_play_without_real_nodes(self):
        context,_=self.context();core=context['core']
        core['identities'][0]['talents']=[]
        with self.assertRaises(p.PerformanceRuleError):self.open(context)
        core['identities'][0]['talents']=[{'talent_id':80,'talent_level':1},{'talent_id':1,'talent_level':1}]
        with self.assertRaises(p.PerformanceRuleError):self.open(context)
        normal=p.quote(context,p.initial_state(),{'action':'music_mode','pattern':1},102)
        self.assertEqual(normal['progress']['pattern'],1)
    def test_real_tool_domain_and_current_characteristics_are_enforced(self):
        context,_=self.context()
        for patch in ({'container':1},{'position':4},{'template_id':4024004},{'actions':[11]}):
            bad=copy.deepcopy(context);bad['tool'].update(patch)
            with self.assertRaises(p.PerformanceRuleError):self.open(bad)
        bad=copy.deepcopy(context);bad['dead']=True
        with self.assertRaises(p.PerformanceRuleError):self.open(bad)
    def test_frame_replay_is_not_sounded_twice_and_no_reward(self):
        context,_=self.context();state=self.open(context);before=copy.deepcopy((context,state))
        cmd=self.frame(context);q=p.quote(context,state,cmd,103)
        self.assertEqual(len(q['packets']),1);self.assertEqual(q['grants'],[]);self.assertEqual(q['effects'],[]);self.assertEqual(q['costs'],{})
        self.assertEqual(q['progress']['held'],[1]);self.assertEqual((context,state),before)
        again=p.quote(context,q['progress'],cmd,104)
        self.assertEqual(again['packets'],[]);self.assertEqual(again['progress'],q['progress'])
    def test_stop_releases_all_notes_and_can_stop_after_death(self):
        context,_=self.context();state=self.open(context)
        state=p.quote(context,state,self.frame(context),103)['progress']
        dead=dict(context,dead=True)
        stopped=p.quote(dead,state,{'action':'music_stop'},104)
        self.assertEqual([int.from_bytes(v[4:8]) for v in stopped['packets']],[0x4fae,0x4fb0,0x4fa8])
        self.assertEqual(wire.decode_snapshot(stopped['packets'][0])['up'],[(-1,0)])
        self.assertEqual(stopped['progress']['pattern'],0);self.assertIsNone(stopped['progress']['scope'])
    def test_scene_role_tool_and_reset_revoke_and_stale_frame_does_not_reopen(self):
        context,_=self.context();state=self.open(context)
        for changed in (dict(context,scene='scene-b'),dict(context,actor=self.actor+1),None,dict(context,dead=True)):
            result=p.reconcile(changed,state,103)
            self.assertTrue(result['packets']);self.assertEqual(result['progress']['pattern'],0)
        changed=copy.deepcopy(context);changed['tool']['guid']='456'
        self.assertEqual(p.reconcile(changed,state,103)['progress']['pattern'],0)
        changed=dict(context,scene='scene-b')
        result=p.quote(changed,state,self.frame(context),103)
        self.assertEqual(result['progress']['pattern'],0)
        reopened=self.open(changed)
        self.assertTrue(p.quote(changed,reopened,self.frame(changed),104)['packets'])
    def test_same_mode_retry_does_not_reset_replay_window(self):
        context,_=self.context();state=self.open(context)
        state=p.quote(context,state,self.frame(context),103)['progress']
        retry=p.quote(context,state,{'action':'music_mode','pattern':2},104)
        self.assertEqual(retry['progress'],state)
        self.assertFalse(p.quote(context,retry['progress'],self.frame(context),105)['packets'])
    def test_bounded_state_and_wrong_frame_owner_or_unimplemented_scores(self):
        context,_=self.context();state=self.open(context)
        for number in range(p.SEEN_LIMIT+1):state=p.quote(context,state,self.frame(context,number),103+number)['progress']
        self.assertEqual(len(state['seen']),p.SEEN_LIMIT);p.validate_state(state)
        bad=self.frame(context);bad['frame']['actor']+=1
        with self.assertRaises(p.PerformanceRuleError):p.quote(context,state,bad,1000)
        for action in ('music_play','music_prelude','music_join'):
            with self.assertRaises(p.PerformanceRuleError):p.quote(context,state,{'action':action},1000)
    def test_owned_music_filters_unknown_ownership_preserves_progress_not_max_seed(self):
        context,_=self.context();core=context['core']
        stored=[dict(id=6,proficiency=400,last_played_time=123,next_play_time=124),dict(id=7,proficiency=1000,last_played_time=100,next_play_time=200)]
        result=p.owned_music(core,stored)
        self.assertEqual([r['id'] for r in result['rows']],[6]);self.assertEqual(result['rows'][0]['proficiency'],400)
        new=p.owned_music(core,[])
        self.assertEqual(new['rows'],[dict(id=6,proficiency=0,last_played_time=0,next_play_time=0)])
        self.assertEqual(wire.decode_snapshot(result['packets'][0]),{'rows':result['rows']})

if __name__=='__main__':unittest.main()
