"""Actual public/private owners and their temporary atomic Store fixtures."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_world as public
from static.combat import audit_normal_skill_routes as private
from native_entry_world import snapshot
from native_entry_runtime import _snapshot
from native_career_target_registry import bind
from native_career_state_patch import compose
from native_solo_team import SoloTeam
import native_career_action_owner as ca

ROOT=17105001
class CareerActionOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.WorldEntryTests.setUpClass();private.fixture.RuntimeTests.setUpClass();cls.profiles=private.load_profiles(130)
    def world(self):
        f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
        c=snapshot(w,dict(spell=ROOT,flow=0,target=0,observe_only=True));c.update(root=ROOT,now=e.clock(),flow=1,generation=e.generation,ordinal=1,event_id='actual-owner-derived')
        return f,w,e,c,next(iter(w.state['mobs']))
    def dungeon(self):
        f=private.RouteCase(self.profiles[2]);self.addCleanup(f.close);w=f.r;e=f.skills.entry_skills
        c=_snapshot(w,dict(spell=15305001,flow=0,target=0,observe_only=True));c.update(root=15305001,now=e.clock(),flow=1,generation=e.generation,ordinal=1,event_id='private-derived')
        return f,w,e,c,w.boss['actor']
    def prepare(self,w,e,c,*actions):
        return ca.prepare_actions(w,e,[dict(source_root=c['root'],**a)for a in actions],e.fresh_state(c['scope']),c,registry=bind(w,e,c),cooldowns=w.cooldowns)
    def commit(self,w,p,**kw):
        ca.validate(p,cooldowns=w.cooldowns);ca.validate_store_draft(p,p.after_store_state,death_owner_prepared=kw.get('death_owner_prepared',()))
        w.store._commit(copy.deepcopy(p.after_store_state));return ca.install_after_store(p,cooldowns=w.cooldowns,**kw)

    def test_public_counter_original_coefficient_detached_rng_and_world_single_install(self):
        f,w,e,c,t=self.world();before=copy.deepcopy((w.state,e.state,e.serial,w.store.state,w.rng.getstate()))
        p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001,trigger_recursive=False))
        self.assertEqual((w.state,e.state,e.serial,w.store.state,w.rng.getstate()),before);self.assertEqual(len(p.quotes),1)
        q=p.quotes[0];self.assertTrue(q['derived_event']);self.assertFalse(q['damage_plan']['trigger_recursive']);self.assertEqual(q['damage_plan']['coefficient_from_root'],ROOT)
        self.assertLess(p.after_world_state['mobs'][t]['hp'][0],w.state['mobs'][t]['hp'][0])
        with patch('native_career_action_owner.show_committed_damage') as display:
            result=self.commit(w,p)
        display.assert_called_once()
        self.assertEqual(list(display.call_args.args[2]),[q['damage_plan']])
        self.assertEqual(w.state,before[0]);w._install_hit(result['after_world_state'],result['quotes'],(ROOT,1),dict(entry_controller=id(e)),dict(skill_id=ROOT))
        self.assertEqual(w.state['mobs'][t]['hp'],q['damage_plan']['new_hp'])
        with self.assertRaisesRegex(ValueError,'already installed'):ca.install_after_store(p,cooldowns=w.cooldowns)

    def test_two_damage_actions_quote_sequential_hp_and_receipts_without_extra_costs(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001),dict(kind='followup_damage',target=t,multiplier=.0001))
        self.assertEqual(len(p.quotes),2);self.assertEqual(p.quotes[1]['damage_plan']['expected_hp'],p.quotes[0]['damage_plan']['new_hp'])
        self.assertNotEqual(p.quotes[0]['receipt'],p.quotes[1]['receipt']);self.assertEqual(p.after_store_state.powers,w.store.state.powers)
        self.assertEqual(len(p.after_world_state['receipts'])-len(w.state['receipts']),2)

    def test_existing_shenbing_drinking_owner_is_used_once_without_advancing_original_rng(self):
        f,w,e,c,t=self.world();c['root']=17121901;w.store.state.shenbing['rows'][11]=dict(level=32,zhiliao={},zhuhun=1)
        before=w.rng.getstate();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001))
        self.assertEqual(len(p.quotes),1);self.assertIn('shenbing_drinking',p.quotes[0]['damage_plan']);self.assertEqual(w.rng.getstate(),before)

    def test_periodic_absolute_amount_requires_explicit_original_coefficient_or_local_fallback(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='owned_periodic_damage',target=t,amount=999999))
        self.assertFalse(p.quotes);self.assertIn('explicit learned-root',p.unexecuted_deferred[0]['reason']);self.assertFalse(p.unexecuted_deferred[0]['executed'])
        p=self.prepare(w,e,c,dict(kind='owned_periodic_damage',target=t,amount=999999,coefficient_from_root=ROOT,multiplier=.0001))
        self.assertEqual(len(p.quotes),1);self.assertLess(p.quotes[0]['damage_plan']['damage'],999999)

    def test_missing_coefficients_do_not_invent_leaf_or_aggregate_variants(self):
        f,w,e,c,t=self.world();c['root']=17103001
        p=self.prepare(w,e,c,dict(kind='followup_damage',target=t));self.assertFalse(p.quotes);self.assertTrue(p.unexecuted_deferred)
        c['local_root_fallbacks']={17103001:dict(policy='LOCAL source-root damage fallback',root=ROOT)}
        p=self.prepare(w,e,c,dict(kind='followup_damage',target=t,multiplier=.0001));self.assertEqual(len(p.quotes),1)
        self.assertIn('LOCAL',p.quotes[0]['damage_plan']['coefficient_policy'])

    def test_unlearned_root_or_unauthorized_leaf_not_added_to_permissions(self):
        f,w,e,c,t=self.world();skills=copy.deepcopy(e.profile['skills'])
        p=self.prepare(w,e,c,dict(kind='followup_damage',target=t,coefficient_from_root=999999999));self.assertFalse(p.quotes)
        p=self.prepare(w,e,c,dict(kind='followup_damage',target=t,authorized_leaf=17105101));self.assertFalse(p.quotes)
        self.assertEqual(e.profile['skills'],skills)

    def test_derived_event_forbids_all_child_damage_and_no_rng_or_receipt_changes(self):
        f,w,e,c,t=self.world();c['derived_event']=True;rng=w.rng.getstate()
        p=self.prepare(w,e,c,dict(kind='counter_attack',target=t),dict(kind='followup_damage',target=t),dict(kind='owned_periodic_damage',target=t))
        self.assertFalse(p.quotes);self.assertEqual(w.rng.getstate(),rng);self.assertEqual(len(p.unexecuted_deferred),3)

    def test_store_failure_retains_target_rng_primitive_cooldown_and_transient(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001),dict(kind='control',target=t,control='knockdown',seconds=2))
        before=copy.deepcopy((w.state,e.state,e.serial,w.rng.getstate(),w.cooldowns));disk=w.store.path.read_bytes()
        with patch.object(w.store,'_commit',side_effect=OSError('isolated Store unavailable')):
            with self.assertRaises(OSError):self.commit(w,p)
        self.assertEqual((w.state,e.state,e.serial,w.rng.getstate(),w.cooldowns),before);self.assertEqual(w.store.path.read_bytes(),disk)
        result=self.commit(w,p);self.assertIn('career_control_until',result['after_world_state']['mobs'][t])

    def test_target_hp_position_generation_scene_and_real_owner_sample_CAS(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001));node=w.state['mobs'][t]
        for key,val in [('hp',(1,node['hp'][1])),('generation',999),('physical_position',(0,0,0,0))]:
            old=copy.deepcopy(node[key]);node[key]=val
            with self.assertRaises(ValueError):ca.validate(p,cooldowns=w.cooldowns)
            node[key]=old
        f.f.terrain.have_sample=False
        with self.assertRaisesRegex(ValueError,'fresh owner'):ca.validate(p,cooldowns=w.cooldowns)

    def test_service_or_dead_or_foreign_targets_cannot_become_counter_targets(self):
        f,w,e,c,t=self.world();node=w.state['mobs'][t]
        for changes in(dict(service=True),dict(enemy=False),dict(alive=False),dict(scene='other')):
            old=copy.deepcopy(node);node.update(changes)
            with self.assertRaises(ValueError):self.prepare(w,e,c,dict(kind='counter_attack',target=t))
            node.clear();node.update(old)

    def test_damage_whiff_receipt_is_once_even_when_callback_repeated_with_zero_multiplier(self):
        f,w,e,c,t=self.world();a=dict(kind='counter_attack',target=t,multiplier=0)
        p=self.prepare(w,e,c,a);self.assertEqual(p.quotes[0]['damage_plan']['damage'],0);result=self.commit(w,p)
        w._install_hit(result['after_world_state'],result['quotes'],(ROOT,1),dict(entry_controller=id(e)),dict(skill_id=ROOT))
        p2=self.prepare(w,e,c,a);self.assertFalse(p2.quotes)

    def test_original_counter_receipt_cannot_reapply_under_new_callback_event_id(self):
        f,w,e,c,t=self.world();a=dict(kind='counter_attack',target=t,multiplier=.0001,counter_receipt='original-incoming-hit-123')
        p=self.prepare(w,e,c,a);result=self.commit(w,p);w._install_hit(result['after_world_state'],result['quotes'],(ROOT,1),dict(entry_controller=id(e)),dict(skill_id=ROOT))
        c.update(event_id='duplicate-callback-different-wrapper',flow=2,ordinal=99)
        p2=self.prepare(w,e,c,a);self.assertFalse(p2.quotes)

    def test_self_heal_current_actual_hp_CAS_no_fake_ally_and_no_revive(self):
        f,w,e,c,t=self.world();hp=w.store.state.powers[0];w.store.state.powers[0]=(hp[1]-50,hp[1]);c['powers'][0]=w.store.state.powers[0]
        p=self.prepare(w,e,c,dict(kind='heal_target',target=e.actor,expected_hp=list(c['powers'][0]),amount=30))
        self.assertEqual(p.after_store_state.powers[0],(hp[1]-20,hp[1]));self.assertEqual(w.store.state.powers[0],(hp[1]-50,hp[1]))
        result=self.commit(w,p);self.assertEqual(result['power_changes'][0],(hp[1]-20,hp[1]))
        p=self.prepare(w,e,dict(c,event_id='ally'),dict(kind='heal_target',target=999,amount=30),dict(kind='revive_target',target=e.actor,amount=30))
        self.assertEqual(len(p.unexecuted_deferred),2)

    def test_heal_after_incoming_store_draft_merges_only_heal_delta_and_rejects_old_hp(self):
        f,w,e,c,t=self.world();draft=copy.deepcopy(w.store.state);hp=draft.powers[0];draft.powers[0]=(hp[1]-100,hp[1]);c['store_draft']=draft
        p=self.prepare(w,e,c,dict(kind='heal_target',target=e.actor,expected_hp=list(draft.powers[0]),amount=30))
        merged=ca.merge_store_state(p,draft);self.assertEqual(merged.powers[0],(hp[1]-70,hp[1]))
        with self.assertRaisesRegex(ValueError,'HP CAS'):self.prepare(w,e,c,dict(kind='heal_target',target=e.actor,expected_hp=list(hp),amount=30))
        draft.powers[0]=(0,hp[1]);c['store_draft']=draft;p=self.prepare(w,e,c,dict(kind='heal_target',target=e.actor,amount=30));self.assertFalse(p.power_changes);self.assertIn('cannot revive',p.unexecuted_deferred[0]['reason'])

    def test_actual_solo_team_means_self_once_not_additional_member(self):
        f,w,e,c,t=self.world();w.c.team=SoloTeam(dict(actor_id=e.actor),'isolated',lambda:None,lambda *a,**kw:None);w.c.team.team_id=1
        hp=w.store.state.powers[0];w.store.state.powers[0]=(hp[1]-50,hp[1])
        p=self.prepare(w,e,c,dict(kind='heal_target',target='party',amount=10));self.assertEqual(dict(p.power_changes)[0],(hp[1]-40,hp[1]))
        self.assertEqual(len([a for a in p.applied if a['kind']=='heal_target']),1)

    def test_disjoint_transient_patch_keeps_primary_buff_deletion_and_rejects_conflicting_receipt(self):
        f,w,e,c,t=self.world();base=e.fresh_state(c['scope']);e.state=copy.deepcopy(base)
        p=ca.prepare_actions(w,e,[dict(kind='counter_attack',source_root=ROOT,target=t,multiplier=.0001)],copy.deepcopy(base),c,cooldowns=w.cooldowns)
        current=copy.deepcopy(base);current.setdefault('status',{})['another_owner']=True;merged=ca.merge_state(p,current)
        self.assertTrue(merged['status']['another_owner']);self.assertTrue(merged['status']['career_action_receipts'])
        current['status']['career_action_receipts']=['conflicting']
        with self.assertRaisesRegex(ValueError,'write conflict'):ca.merge_state(p,current)

    def test_same_store_primary_first_scope_adoption_and_disjoint_state_install(self):
        f,w,e,c,t=self.world();self.assertIsNone(e.scope)
        p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001))
        ca.validate(p,cooldowns=w.cooldowns);w.store._commit(p.after_store_state)
        e.state=e.fresh_state(c['scope']);e.state.setdefault('status',{})['primary_owner']='kept';e.scope=c['scope']
        result=ca.install_after_store(p,cooldowns=w.cooldowns)
        self.assertEqual(e.state['status']['primary_owner'],'kept');self.assertEqual(len(result['quotes']),1)

    def test_payload_mutation_rng_race_or_uncommitted_heal_rejects_before_install(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001));w.rng.random()
        with self.assertRaisesRegex(ValueError,'RNG'):ca.validate(p,cooldowns=w.cooldowns)
        p=self.prepare(w,e,c,dict(kind='heal_target',target=e.actor,amount=1));p.state['status']['career_action_receipts'].append('tamper')
        with self.assertRaisesRegex(ValueError,'payload'):ca.validate(p,cooldowns=w.cooldowns)

    def test_private_original_quote_updates_same_instance_hp_and_cast_receipt_after_store(self):
        f,w,e,c,t=self.dungeon();before=copy.deepcopy((w.boss,e.state,w.store.state,w.rng.getstate()))
        p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001));self.assertEqual(len(p.quotes),1)
        self.assertEqual((w.boss,e.state,w.store.state,w.rng.getstate()),before)
        self.assertEqual(p.after_store_state.travel['instance']['hp'][str(t)],list(p.quotes[0]['damage_plan']['new_hp']))
        self.assertIn(p.quotes[0]['receipt'],p.after_store_state.travel['instance']['casts']);self.commit(w,p)
        self.assertEqual(w.boss['hp'],p.quotes[0]['damage_plan']['new_hp'])

    def test_nested_private_snapshot_and_damage_payload_mutation_rejects(self):
        f,w,e,c,t=self.dungeon()
        for kind in ('node','quote'):
            p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001))
            if kind=='node':p.private_nodes[0][1]['row']['original_definition']['attributes']['tamper']=1
            else:p.quotes[0]['damage_plan']['damage']+=1
            with self.assertRaisesRegex(ValueError,'payload'):ca.validate(p,cooldowns=w.cooldowns)

    def test_private_same_rid_new_spawn_cannot_receive_old_proposal(self):
        f,w,e,c,t=self.dungeon();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001));w.boss=copy.deepcopy(w.boss)
        with self.assertRaisesRegex(ValueError,'lifetime changed'):ca.validate(p,cooldowns=w.cooldowns)

    def test_private_kill_exposes_original_death_owner_request_not_new_reward_writer(self):
        f,w,e,c,t=self.dungeon();w.boss['hp']=(1,w.boss['hp'][1]);w.store.state.travel['instance']['hp'][str(t)]=list(w.boss['hp'])
        p=self.prepare(w,e,c,dict(kind='followup_damage',target=t));self.assertTrue(p.death_requests);self.assertNotIn(t,p.after_store_state.travel['instance']['dead'])
        ca.validate(p,cooldowns=w.cooldowns)
        disk=w.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'death/reward'):ca.validate_store_draft(p,p.after_store_state)
        self.assertEqual(w.store.path.read_bytes(),disk)
        self.assertEqual(w.boss['hp'][0],1)

    def test_private_existing_death_journal_and_staged_reward_rng_share_single_original_commit(self):
        import dungeon_journal
        f,w,e,c,t=self.dungeon();w.boss['hp']=(1,w.boss['hp'][1]);w.store.state.travel['instance']['hp'][str(t)]=list(w.boss['hp'])
        p=self.prepare(w,e,c,dict(kind='counter_attack',target=t));before=w.rng.getstate();rd=ca.staged_owner_rng(p)
        # Existing owner keeps original reward provider/journal;this adapter
        # only extends the cloned stream for that owner,never rolls loot.
        loot=w.reward_provider(w.context['map_id'],w.boss['row']['boss_id'],rd.rng);rd.rng.random()
        p=ca.with_owner_rng(p,rd);self.assertEqual(w.rng.getstate(),before)
        proposed=copy.deepcopy(p.after_store_state);ctx=proposed.travel['instance'];ctx['dead'].append(t)
        final=w.index==len(w.rows)-1
        if final:ctx['phase']='complete'
        dungeon_journal.death(proposed,w.instance,ctx['map_id'],w.boss['row']['boss_id'],loot,final=final,now=int(w.clock()))
        ca.validate(p,cooldowns=w.cooldowns);ca.validate_store_draft(p,proposed,death_owner_prepared=[d['receipt']for d in p.death_requests]);w.store._commit(proposed)
        result=ca.install_after_store(p,cooldowns=w.cooldowns,death_owner_prepared=[d['receipt']for d in p.death_requests])
        self.assertEqual(w.boss['hp'][0],0);self.assertEqual(w.rng.getstate(),rd.rng.getstate())
        self.assertIn(str(w.instance),w.store.state.travel['dungeons']['runs']);self.assertEqual(len(result['death_requests']),1)

    def test_real_fight_cache_and_authorized_branch_change_reject_stale_action_quote(self):
        f,w,e,c,t=self.world();p=self.prepare(w,e,c,dict(kind='counter_attack',target=t,multiplier=.0001))
        old=e.profile['fight'];e.profile['fight']=list(old);e.profile['fight'][7]+=1
        try:
            with self.assertRaisesRegex(ValueError,'profile changed'):ca.validate(p,cooldowns=w.cooldowns)
        finally:e.profile['fight']=old

    def test_original_precast_allocator_continuation_forwards_without_changing_actual_before_serial(self):
        f,w,e,c,t=self.world();clone=copy.copy(e);draft=e.fresh_state(c['scope']);packets=[]
        clone.add_buff(draft,e.actor,171091,5000,packets);self.assertGreater(clone.serial,e.serial)
        c['_career_allocator_start']=clone.serial
        p=ca.prepare_actions(w,e,[dict(kind='buff_lease_request',source_root=ROOT,buff=171214,seconds=5)],draft,c,cooldowns=w.cooldowns)
        rows=p.state['buffs'][str(e.actor)];self.assertNotEqual(rows['171091']['serial'],rows['171214']['serial'])
        self.assertEqual(p.primitive.before_serial,e.serial);self.assertGreater(p.primitive.after_serial,clone.serial)
        for invalid in(e.serial-1,True,e.serial+8193):
            c['_career_allocator_start']=invalid
            with self.assertRaisesRegex(ValueError,'allocator continuation'):ca.prepare_actions(w,e,[],draft,c,cooldowns=w.cooldowns)

if __name__=='__main__':unittest.main()
