"""Review-only candidate, isolated Store fixtures and real pure damage quotes."""
from pathlib import Path
import copy,sys,unittest
from dataclasses import replace
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_world as fixture
from static.combat import wudu_chuanfeng_hit_candidate as a
from static.combat import wudu_chuanfeng_candidate as fast
from native_entry_world import snapshot
from world_mob_combat import _mob,_context
from native_dungeon_damage import quote_player_attack,DamageRejected
from static.world_mobs.test_world_mob_runtime import request

class HitCandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.WorldEntryTests.setUpClass()
    def setUp(self):
        self.f=fixture.WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.e=self.f.skills.entry_skills;self.root=17102001
        self.w.preflight(0x172,request(self.root,91,0))
        self.ctx=snapshot(self.w,dict(spell=self.root,flow=91,target=0));self.e.scope=self.ctx['scope']
        self.state=self.e.fresh_state(self.e.scope)
        self.disk=self.f.f.store.path.read_bytes()
        self.caster=self.w._caster(self.w._sample())
        self.target=sorted(self.w.state['mobs'])[0]
        mob=self.w.state['mobs'][self.target]
        self.npc=_mob(mob,_context(self.w.state),generation=mob['generation'],service_actor_ids=self.w.c.npcs.by_actor)
    def quote(self,root=None,npc=None):
        root=self.root if root is None else root
        if root==a.FEIQUE:
            caster=replace(self.caster,learned_skills=(*self.caster.learned_skills,a.LANDING))
            return quote_player_attack(a.LANDING,caster,npc or self.npc,policy=a.DAMAGE_POLICY,rng=lambda:0.)
        return quote_player_attack(root,self.caster,npc or self.npc,policy=a.DAMAGE_POLICY,rng=lambda:0.)
    def propose(self,root=None,plan=None,context=None,state=None,receipt='phase:91'):
        root=self.root if root is None else root
        return a.propose_hit(self.e,root,plan or self.quote(root),context or self.ctx,
            self.state if state is None else state,receipt)
    def test_all_eight_human_confirmed_roots_use_qualified_leaf_closure(self):
        for root in sorted(a.ROOTS):
            plan=self.quote(root);state,packets,meta=self.propose(root,plan)
            self.assertTrue(meta['triggered'],(root,meta))
            self.assertEqual(state['buffs'][str(self.e.actor)][str(a.MARKER)]['until'],self.e.clock()+3)
            if root==17106001:self.assertEqual(meta['source_leaves'],[17106501])
            if root==a.FEIQUE:self.assertEqual(meta['source_leaves'],[a.LANDING])
            self.assertTrue(packets)
        self.assertEqual(self.f.f.store.path.read_bytes(),self.disk)
    def test_actual_hit_then_free_fast_roll_once_then_original_seventy(self):
        proposed,_,meta=self.propose();self.assertTrue(meta['triggered'])
        before=copy.deepcopy(proposed);ctx=copy.deepcopy(self.ctx);ctx['powers'][1]=(70,1000)
        row=self.e.row(1107005);self.e.check(row,proposed,ctx)
        _,costs=self.e.operations(row,'CostExtraFunc',proposed,ctx,[]);self.assertNotIn(1,costs)
        self.e.operations(row,'LogicFunc',proposed,ctx,[])
        got=fast.prepare_fast_roll(self.e,dict(spell=1107005,stages=[dict(skill=1107005,override=None)]),before)
        self.assertEqual(got['stages'][0]['override'],171191)
        self.assertNotIn(str(a.MARKER),proposed['buffs'][str(self.e.actor)])
        ctx['powers'][1]=(71,1000)
        _,costs=self.e.operations(row,'CostExtraFunc',proposed,ctx,[]);self.assertEqual(costs[1],(1,1000))
    def test_refresh_not_stack_and_expires_at_exact_original_three_seconds(self):
        first,_,_=self.propose();old=first['buffs'][str(self.e.actor)][str(a.MARKER)]
        self.f.f.clock.now+=1
        new,packets,meta=self.propose(state=first,receipt='phase:92')
        row=new['buffs'][str(self.e.actor)][str(a.MARKER)]
        self.assertGreater(row['serial'],old['serial']);self.assertEqual(len(new['buffs'][str(self.e.actor)]),1)
        self.assertEqual(row['until'],self.e.clock()+3);self.assertEqual(len(packets),2)
        self.f.f.clock.now+=3
        p=dict(spell=1107005,stages=[dict(skill=1107005,override=None)])
        self.assertEqual(fast.prepare_fast_roll(self.e,p,new),p)
    def test_duplicate_and_multitarget_same_phase_do_not_refresh_or_reallocate_serial(self):
        first,_,_=self.propose();serial=self.e.serial
        other=replace(self.npc,actor_id=self.npc.actor_id+1)
        repeated,packets,meta=self.propose(plan=self.quote(npc=other),state=first)
        self.assertFalse(meta['triggered']);self.assertEqual(meta['reason'],'duplicate_phase')
        self.assertEqual(repeated,first);self.assertFalse(packets);self.assertEqual(self.e.serial,serial)
    def test_proposal_not_installed_on_io_failure_and_serial_never_rewound(self):
        original=copy.deepcopy(self.state);serial=self.e.serial
        first,_,meta=self.propose();self.assertTrue(meta['triggered']);self.assertGreater(self.e.serial,serial)
        allocated=self.e.serial
        # Owner simulates an I/O failure by discarding its detached proposal.
        self.assertEqual(self.state,original);self.assertEqual(self.f.f.store.path.read_bytes(),self.disk)
        again,_,meta=self.propose();self.assertTrue(meta['triggered'])
        self.assertGreater(self.e.serial,allocated)
        self.assertGreater(again['buffs'][str(self.e.actor)][str(a.MARKER)]['serial'],first['buffs'][str(self.e.actor)][str(a.MARKER)]['serial'])
    def test_failed_whiff_wrong_owner_foreign_leaf_range_and_hp_transition_reject(self):
        baseline=self.quote()
        changes=[dict(damage=0),dict(caster=self.e.actor+1),dict(target=self.e.actor),dict(non_damaging=True),
            dict(policy='other'),dict(skill_id=17121901),dict(distance=900000),dict(new_hp=baseline['expected_hp']),
            dict(hits=[dict(skill_id=17121901,hit=True,damage=baseline['damage'])]),
            dict(hits=[dict(skill_id=17102101,hit=False,damage=baseline['damage'])])]
        for change in changes:
            p=dict(baseline,**change);state,packets,meta=self.propose(plan=p)
            self.assertFalse(meta['triggered'],change);self.assertEqual(state,self.state);self.assertFalse(packets)
    def test_unlearned_wrong_career_nonallowlisted_and_stale_scope_never_trigger(self):
        old=self.e.profile['skills'];self.e.profile['skills']=[s for s in old if s!=a.PASSIVE]
        self.assertFalse(self.propose()[2]['triggered']);self.e.profile['skills']=old
        self.e.profile['id']=1;self.assertFalse(self.propose()[2]['triggered']);self.e.profile['id']=5
        for root in (17111001,17130801,17109001):
            self.assertFalse(self.propose(root,plan=self.quote())[2]['triggered'])
        ctx=copy.deepcopy(self.ctx);ctx['scope']=(self.e.actor,10002,'changed',0)
        self.assertFalse(self.propose(context=ctx)[2]['triggered'])
        ctx=copy.deepcopy(self.ctx);ctx['powers'][0]=(0,100)
        self.assertFalse(self.propose(context=ctx)[2]['triggered'])
    def test_nonhostile_or_dead_npc_cannot_produce_authoritative_quote(self):
        for npc in (replace(self.npc,enemy=False),replace(self.npc,alive=False),replace(self.npc,hp=0)):
            with self.assertRaises(DamageRejected):self.quote(npc=npc)
    def test_initial_ordinary_first_hit_requires_owner_object_proof_and_only_proposes_scope(self):
        self.e.scope=None;self.e.state=None;self.state=self.e.fresh_state(self.ctx['scope'])
        ctx=copy.deepcopy(self.ctx)
        self.assertEqual(self.propose(root=17100001,context=ctx)[2]['reason'],'initial_scope_owner_proof_missing')
        ctx['_chuanfeng_initial_scope_proof']=True
        self.assertFalse(self.propose(root=17100001,context=ctx)[2]['triggered'])
        ctx['_chuanfeng_initial_scope_proof']=a.attest_initial_scope(self.w,self.e,ctx)
        state,packets,meta=self.propose(root=17100001,context=ctx)
        self.assertTrue(meta['triggered'],meta);self.assertEqual(meta['initialize_scope'],ctx['scope'])
        self.assertEqual(meta['expected_ledger_version'],0)
        self.assertIsNone(self.e.scope);self.assertIsNone(self.e.state)
        self.assertFalse(self.state['buffs']);self.assertTrue(state['buffs']);self.assertTrue(packets)
        self.assertEqual(self.f.f.store.path.read_bytes(),self.disk)
    def test_initial_owner_proof_expires_or_scene_changes_and_old_initialized_scope_stays_closed(self):
        self.e.scope=None;self.e.state=None;self.state=self.e.fresh_state(self.ctx['scope'])
        ctx=copy.deepcopy(self.ctx)
        ctx['_chuanfeng_initial_scope_proof']=a.attest_initial_scope(self.w,self.e,ctx)
        self.f.f.clock.now+=1.001
        self.assertFalse(self.propose(context=ctx)[2]['triggered'])
        self.f.f.clock.now-=1.001
        self.w.c.npcs.scene='other-scene'
        self.assertFalse(self.propose(context=ctx)[2]['triggered'])
        self.w.c.npcs.scene=self.w.scene
        old=dict(self.state,version=1)
        self.assertFalse(self.propose(context=ctx,state=old)[2]['triggered'])
        self.e.scope=(self.e.actor,10002,'old-scene',0)
        self.assertEqual(self.propose(context=ctx)[2]['reason'],'stale_or_foreign_scope')
        with self.assertRaisesRegex(ValueError,'already_initialized'):a.attest_initial_scope(self.w,self.e,ctx)
    def test_feique_visual_never_triggers_and_only_actual_qualified_landing_does(self):
        for sid in(17104001,17104101,17104201):
            caster=replace(self.caster,learned_skills=(*self.caster.learned_skills,sid))
            plan=quote_player_attack(sid,caster,self.npc,policy=a.DAMAGE_POLICY,rng=lambda:0.)
            self.assertTrue(plan['non_damaging'])
            self.assertFalse(self.propose(a.FEIQUE,plan=plan)[2]['triggered'])
        landing=self.quote(a.FEIQUE)
        self.assertTrue(self.propose(a.FEIQUE,plan=landing)[2]['triggered'])
        old=self.e.profile['script_casts'];self.e.profile['script_casts']=[s for s in old if s!=a.LANDING]
        self.assertEqual(self.propose(a.FEIQUE,plan=landing)[2]['reason'],'feique_original_landing_bridge_missing')
        self.e.profile['script_casts']=old
        row=next(r for r in self.e.profile['resources']['rows']if r['id']==a.LANDING)
        row['selection']['range']=601
        self.assertFalse(self.propose(a.FEIQUE,plan=landing)[2]['triggered'])
    def test_new_attack_roots_require_their_own_leaf_and_current_scope(self):
        for root in(17121901,17120001,a.FEIQUE):
            plan=self.quote(root)
            self.assertTrue(self.propose(root,plan=plan)[2]['triggered'])
            # Another allowed root is not permission for this root's child.
            self.assertFalse(self.propose(root,plan=self.quote(17102001))[2]['triggered'])
            ctx=copy.deepcopy(self.ctx);ctx['scope']=(self.e.actor,10002,'new',0)
            self.assertFalse(self.propose(root,plan=plan,context=ctx)[2]['triggered'])
        for sid in(17120101,17120701):
            caster=replace(self.caster,learned_skills=(*self.caster.learned_skills,sid))
            plan=quote_player_attack(sid,caster,self.npc,policy=a.DAMAGE_POLICY,rng=lambda:0.)
            self.assertTrue(plan['non_damaging'])
            self.assertFalse(self.propose(17120001,plan=plan)[2]['triggered'])

if __name__=='__main__':unittest.main()
