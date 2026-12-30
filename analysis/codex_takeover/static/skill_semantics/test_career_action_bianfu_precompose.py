"""Actual BF+Action owners share one temporary Store/target transaction."""
from pathlib import Path
import copy,sys,unittest
from dataclasses import replace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import test_bianfu_local_bridge as bridge_fixture
from static.combat import audit_normal_skill_routes as private
from native_entry_runtime import _snapshot
from native_wudu_bianfu import ENTRY,WUQU,QISHA
from native_knack_effects import expand_groups
import native_bianfu_local_bridge as bf
import native_career_action_owner as ca

ROOT=17105001
class BianfuActionCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge_fixture.LocalBridgeWorldTests.setUpClass();private.fixture.RuntimeTests.setUpClass();cls.profiles=private.load_profiles(130)
    def world(self,kind='control',seconds=4):
        f=bridge_fixture.LocalBridgeWorldTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.e
        if kind=='control':f.opened(WUQU);f.f.clock.now=101
        else:f.select(QISHA)
        ctx=f.context();ctx.update(root=ROOT,now=e.clock(),flow=502,generation=e.generation,ordinal=1,event_id='real-BF-action-world')
        for node in w.state['mobs'].values():node.update(next_attack=ctx['now'],step=dict(fixture_original_step=True))
        transition=(f.shield.quote_cancel(ctx['scope'],502,ctx['powers'])if kind=='control'
            else f.shield.quote_open(ctx['scope'],502,e.profile,ctx['powers'],controlled=True))
        aux=bf.prepare(e,transition,ctx,registry=bf.world_registry(w,e,ctx));target=aux.targets[0].actor
        actions=[dict(kind='counter_attack',source_root=ROOT,target=target,multiplier=.0001),
                 dict(kind='control',source_root=ROOT,target=target,control='suppression',seconds=seconds)]
        p=ca.prepare_actions(w,e,actions,e.fresh_state(ctx['scope']),ctx,cooldowns=w.cooldowns)
        return f,w,e,ctx,aux,p,target
    def dungeon(self,kind='control',seconds=1):
        profile=copy.deepcopy(self.profiles[5]);variant=WUQU if kind=='control'else QISHA
        profile['_knack_deco_groups']=[variant];profile['deco_ids']=expand_groups([variant])
        f=private.RouteCase(profile);self.addCleanup(f.close);w=f.r;e=f.skills.entry_skills;shield=e.bianfu_controller
        if kind=='control':
            ctx=_snapshot(w,dict(spell=ENTRY,flow=501,target=0,observe_only=True))
            opening=bf.prepare(e,shield.quote_open(ctx['scope'],501,e.profile,ctx['powers'],controlled=True),ctx)
            w.store._commit(copy.deepcopy(w.store.state));bf.committed(opening,ctx['powers'],commit_shield=True);f.clock.advance(.1)
        ctx=_snapshot(w,dict(spell=ENTRY,flow=502,target=0,observe_only=True))
        ctx.update(root=ROOT,now=e.clock(),flow=502,generation=e.generation,ordinal=1,event_id='real-BF-action-private')
        w.boss.update(next_attack=ctx['now'],step=dict(begin=ctx['now'],end_at=ctx['now']+1,
            start=w.boss['physical'],end=w.boss['physical'],wire_end=w.boss['wire']))
        transition=(shield.quote_cancel(ctx['scope'],502,ctx['powers'])if kind=='control'
            else shield.quote_open(ctx['scope'],502,e.profile,ctx['powers'],controlled=True))
        aux=bf.prepare(e,transition,ctx,registry=bf.private_registry(w,e,ctx));target=w.boss['actor']
        p=ca.prepare_actions(w,e,[dict(kind='counter_attack',source_root=ROOT,target=target,multiplier=.0001),
            dict(kind='control',source_root=ROOT,target=target,control='suppression',seconds=seconds)],
            e.fresh_state(ctx['scope']),ctx,cooldowns=w.cooldowns)
        return f,w,e,ctx,aux,p,target
    def commit(self,w,e,ctx,aux,p):
        ca.validate(p,cooldowns=w.cooldowns);bf.validate(aux,ctx['powers']);draft=copy.deepcopy(p.after_store_state)
        for index,pair in aux.power_changes().items():
            if index in(0,1,4):draft.powers[index]=pair
        ca.validate_store_draft(p,draft);w.store._commit(draft);bf.committed(aux,ctx['powers'],commit_shield=True)
        return ca.install_after_store(p,cooldowns=w.cooldowns)

    def test_world_BF_control_and_action_HP_control_join_before_store_keep_BF_fields(self):
        f,w,e,c,aux,p,t=self.world(seconds=4);before=copy.deepcopy(w.state);p=ca.precompose_bianfu(p,aux)
        self.assertEqual(w.state,before);expected=c['now']+4
        self.assertEqual(p.after_world_state['mobs'][t]['next_attack'],expected)
        self.assertIsNone(p.after_world_state['mobs'][t]['step']);self.assertIn('bianfu_control',p.after_world_state['mobs'][t])
        result=self.commit(w,e,c,aux,p)
        self.assertEqual(w.state['mobs'][t]['next_attack'],c['now']+2)
        w._install_hit(result['after_world_state'],result['quotes'],(ROOT,502),dict(entry_controller=id(e)),dict(skill_id=ROOT))
        self.assertEqual(w.state['mobs'][t]['next_attack'],expected);self.assertIsNone(w.state['mobs'][t]['step'])
        self.assertEqual(w.state['mobs'][t]['hp'],p.quotes[0]['damage_plan']['new_hp'])
        for row in aux.targets:self.assertIn('bianfu_control',w.state['mobs'][row.actor])

    def test_private_longer_BF_cutoff_is_not_lowered_and_HP_only_original_quote(self):
        f,w,e,c,aux,p,t=self.dungeon(seconds=1);p=ca.precompose_bianfu(p,aux)
        oldhp=w.boss['hp'];self.assertEqual(dict(p.private_nodes)[t]['next_attack'],c['now']+2)
        self.commit(w,e,c,aux,p)
        self.assertEqual(w.boss['next_attack'],c['now']+2);self.assertIsNone(w.boss['step'])
        self.assertEqual(w.boss['hp'],p.quotes[0]['damage_plan']['new_hp']);self.assertLess(w.boss['hp'][0],oldhp[0]);self.assertIn('bianfu_control',w.boss)

    def test_world_and_private_threat_are_not_rolled_back_by_full_after_copy(self):
        for factory in(self.world,self.dungeon):
            f,w,e,c,aux,p,t=factory(kind='threat');p=ca.precompose_bianfu(p,aux);result=self.commit(w,e,c,aux,p)
            node=w.boss if p.registry.private else result['after_world_state']['mobs'][t]
            self.assertEqual(node['bianfu_threat'][str(e.actor)],.5)
            self.assertEqual(node['hp'],p.quotes[0]['damage_plan']['new_hp'])

    def test_store_failure_commits_neither_BF_nor_action_and_retry_same_proposal(self):
        for factory in(self.world,self.dungeon):
            f,w,e,c,aux,p,t=factory();p=ca.precompose_bianfu(p,aux)
            graph=w.boss if p.registry.private else w.state
            before=copy.deepcopy((graph,e.state,e.serial,w.rng.getstate(),e.bianfu_controller.state));disk=w.store.path.read_bytes()
            with patch.object(w.store,'_commit',side_effect=OSError('single original Store unavailable')):
                with self.assertRaises(OSError):self.commit(w,e,c,aux,p)
            graph=w.boss if p.registry.private else w.state
            self.assertEqual((graph,e.state,e.serial,w.rng.getstate(),e.bianfu_controller.state),before);self.assertEqual(w.store.path.read_bytes(),disk)
            self.assertTrue(self.commit(w,e,c,aux,p)['quotes'])

    def test_incompatible_prepared_movement_and_BF_step_clear_conflict_before_store(self):
        f,w,e,c,aux,p,t=self.world();draft=copy.deepcopy(w.state);draft['mobs'][t]['step']={'different_owner_motion':True}
        c=dict(c,world_draft=draft)
        p=ca.prepare_actions(w,e,[dict(kind='counter_attack',source_root=ROOT,target=t,multiplier=.0001)],e.fresh_state(c['scope']),c,cooldowns=w.cooldowns)
        disk=w.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError,'write conflict'):ca.precompose_bianfu(p,aux)
        self.assertEqual(w.store.path.read_bytes(),disk)

    def test_unknown_live_mutation_after_BF_is_not_loosely_ignored(self):
        for factory in(self.world,self.dungeon):
            f,w,e,c,aux,p,t=factory();p=ca.precompose_bianfu(p,aux);ca.validate(p,cooldowns=w.cooldowns);w.store._commit(p.after_store_state)
            bf.committed(aux,c['powers'],commit_shield=True);node=w.boss if p.registry.private else w.state['mobs'][t]
            node['next_attack']+=1;before=copy.deepcopy((e.state,e.serial,w.rng.getstate()))
            with self.assertRaisesRegex(ValueError,'exact approved external'):ca.install_after_store(p,cooldowns=w.cooldowns)
            self.assertEqual((e.state,e.serial,w.rng.getstate()),before)

    def test_unsealed_foreign_scope_or_controller_and_different_TargetSnapshot_reject_before_store(self):
        f,w,e,c,aux,p,t=self.world()
        for bad in(replace(aux,seal=object()),replace(aux,scope=(e.actor,1,'other',0)),replace(aux,controller=object())):
            with self.assertRaises(ValueError):ca.precompose_bianfu(p,bad)
        aux.targets[0].before['hp']=(1,aux.targets[0].before['hp'][1])
        with self.assertRaises(ValueError):ca.precompose_bianfu(p,aux)

    def test_BF_payload_HP_arbitrary_fields_or_invalid_control_cutoff_reject_before_store(self):
        for mutate in('hp','unknown','cutoff'):
            f,w,e,c,aux,p,t=self.world();row=aux.targets[0]
            if mutate=='hp':row.after['hp']=(0,row.after['hp'][1])
            elif mutate=='unknown':row.after['unapproved_extra_field']=True
            else:row.after['next_attack']=c['now']+999
            disk=w.store.path.read_bytes()
            with self.assertRaises(ValueError):ca.precompose_bianfu(p,aux)
            self.assertEqual(w.store.path.read_bytes(),disk)

    def test_exact_preapproved_BF_source_cannot_be_mutated_after_composition_or_omitted_at_install(self):
        f,w,e,c,aux,p,t=self.world();p=ca.precompose_bianfu(p,aux);aux.targets[0].after['next_attack']+=1
        with self.assertRaisesRegex(ValueError,'BF source proposal changed'):ca.validate(p,cooldowns=w.cooldowns)
        f,w,e,c,aux,p,t=self.world();p=ca.precompose_bianfu(p,aux);w.store._commit(p.after_store_state)
        with self.assertRaisesRegex(ValueError,'BF must install'):ca.install_after_store(p,cooldowns=w.cooldowns)

    def test_unapproved_unrelated_public_graph_changes_cannot_be_overwritten_by_after_copy(self):
        f,w,e,c,aux,p,t=self.world();p=ca.precompose_bianfu(p,aux);w.store._commit(p.after_store_state);bf.committed(aux,c['powers'],commit_shield=True)
        w.state['unapproved_same_frame_field']=True
        with self.assertRaisesRegex(ValueError,'exact approved external BF world'):ca.install_after_store(p,cooldowns=w.cooldowns)

    def test_real_incoming_shield_break_knockup_is_precomposed_not_only_manual_cancel(self):
        f,w,e,c,old_aux,old_p,t=self.world();f.effect.powers[9]=(10,1000)
        c=f.context();c.update(root=ROOT,now=e.clock(),flow=503,generation=e.generation,ordinal=1,event_id='actual-incoming-break')
        transition=f.shield.quote_damage(c['scope'],'actual-npc-incoming-hit',100,c['powers'])
        self.assertEqual(transition.control,'knockup')
        aux=bf.prepare(e,transition,c,registry=bf.world_registry(w,e,c))
        p=ca.prepare_actions(w,e,[dict(kind='counter_attack',source_root=ROOT,target=t,multiplier=.0001)],e.fresh_state(c['scope']),c,cooldowns=w.cooldowns)
        p=ca.precompose_bianfu(p,aux);result=self.commit(w,e,c,aux,p)
        self.assertEqual(result['after_world_state']['mobs'][t]['bianfu_control']['kind'],'knockup')

if __name__=='__main__':unittest.main()
