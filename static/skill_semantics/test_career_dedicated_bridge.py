"""Real original controllers and PurchaseStore in temporary directories only."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
import native_career_dedicated_bridge as bridge
from native_career_mechanic_state import NAMESPACE

class DedicatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
    def ready(self,career=5):
        profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
        f=fixture.RouteCase(profile);self.addCleanup(f.close)
        if career==0:
            from native_zhenwu_shadow import CareerPuppet
            f.r.c.shadow=CareerPuppet(dict(actor_id=f.skills.actor,career=0,model='00000000'),lambda *a,**kw:None)
            f.r.c.shadow.on_ground_sample(f.movement)
        return f,f.r,f.skills.entry_skills
    def prepare(self,f,r,e,root,flow):
        raw=fixture.fixture.request(root,flow,r.boss['actor'])
        self.assertIsNone(r.preflight(0x172,raw))
        return bridge.prepare_wudu(r,e,f.skills.wudu_advanced,root,flow,0,r.boss['actor'])
    def commit(self,r,p):
        bridge.validate(p);r._commit(p.store);out=bridge.installed(p)
        r.casts[(p.root,p.flow)].update(accepted=True,charged=True)
        return out
    def test_feique_original_fee_marker_and_child_unchanged_once_after_store(self):
        f,r,e=self.ready();w=f.skills.wudu_advanced
        before=copy.deepcopy((w._buffs,w._seen,w._instance,f.effect.powers,e.state,e.generation))
        p=self.prepare(f,r,e,17104001,601)
        self.assertEqual((w._buffs,w._seen,w._instance,f.effect.powers,e.state,e.generation),before)
        out=self.commit(r,p)
        self.assertEqual(f.effect.powers[9][0],before[3][9][0]-before[3][9][1]//2)
        self.assertEqual(w._buffs[171041][1],f.clock()+1)
        self.assertTrue(w.permits(17104301));self.assertNotIn(17104301,e.profile['skills'])
        self.assertEqual([int.from_bytes(x[12:16],'big')for x in out if int.from_bytes(x[4:8],'big')==0x15f],[17104001,17104101])
        self.assertIn('feique_control_immunity',e.state[NAMESPACE]['5']['statuses'])
        with self.assertRaises(ValueError):bridge.installed(p)
    def test_stealth_current_five_seconds_native_marker_and_ghost_share_namespace(self):
        f,r,e=self.ready();p=self.prepare(f,r,e,17111001,602);self.commit(r,p)
        status=e.state[NAMESPACE]['5']['statuses']['stealth']
        self.assertEqual(status['until'],f.clock()+5)
        self.assertEqual(status['ghost_until'],f.clock()+1.5)
        self.assertEqual(f.skills.wudu_advanced._buffs[171110][1],status['until'])
        f.clock.advance(5)
        self.assertFalse(f.skills.wudu_advanced.permits(17111101))
    def test_failed_real_store_keeps_fee_mark_rng_and_entry_unchanged(self):
        f,r,e=self.ready();p=self.prepare(f,r,e,17104001,603);w=f.skills.wudu_advanced
        before=copy.deepcopy((bridge._wudu_view(w),f.effect.powers,e.state,e.scope,e.generation,r.rng.getstate(),r.boss))
        disk=r.store.path.read_bytes();bridge.validate(p)
        with patch.object(r.store,'_commit',side_effect=OSError('temporary dedicated disk failure')):
            with self.assertRaises(OSError):r._commit(p.store)
        self.assertEqual((bridge._wudu_view(w),f.effect.powers,e.state,e.scope,e.generation,r.rng.getstate(),r.boss),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
    def test_changed_source_and_changed_resource_reject_before_store(self):
        f,r,e=self.ready();p=self.prepare(f,r,e,17104001,604)
        f.effect.powers[9]=(1,f.effect.powers[9][1])
        with self.assertRaisesRegex(ValueError,'resource'):bridge.validate(p)
        f.effect.powers[9]=p.context['powers'][9];f.skills.wudu_advanced._instance+=1
        with self.assertRaisesRegex(ValueError,'source'):bridge.validate(p)
    def test_tracking_actual_boss_expiry_thirty_percent_remains_single_original_owner(self):
        f,r,e=self.ready();t=r.wudu_tracking;b=r.boss
        from static.skill_semantics.audit_description_forms import pump
        import native_career_tick_owner as ticks
        f.route(17121901,604);pump(f,.2);self.assertIn(b['actor'],t.marks)
        expires=t.marks[b['actor']][1];before=copy.deepcopy((t.marks,t.statuses._rows))
        p=self.prepare(f,r,e,17104001,605)
        self.assertEqual((t.marks,t.statuses._rows),before)
        self.commit(r,p)
        current,maximum=f.effect.powers[9]
        f.clock.now=expires+.01;ticks.commit(ticks.prepare(e))
        self.assertEqual(f.effect.powers[9],(min(maximum,current+maximum*30//100),maximum))
        f.clock.advance(.3);ticks.commit(ticks.prepare(e))
        self.assertEqual(f.effect.powers[9],(min(maximum,current+maximum*30//100),maximum))
    def patch_route(self,f,r,e):
        # Parent has integrated stable cast hooks. Exercise production routing
        # directly; no monkeypatched Wudu or Entry authority is installed.
        self.assertIsNotNone(e.authority)
    def test_actual_skills_route_feique_one_store_original_landing_and_no_extra_fee(self):
        f,r,e=self.ready();self.patch_route(f,r,e)
        with patch.object(r.store,'_commit',wraps=r.store._commit)as save:
            f.route(17104001,606)
        self.assertTrue(f.skills.wudu_advanced.last_result['accepted'])
        self.assertEqual(save.call_count,1)
        self.assertTrue(r.casts[(17104001,606)]['charged'])
        self.assertTrue(r.casts[(17104001,606)].get('landing'))
        power=f.effect.powers[9];hp=r.boss['hp'][0];f.drain()
        self.assertLess(r.boss['hp'][0],hp)
        self.assertEqual(f.effect.powers[9],power)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)
    def test_actual_skills_stealth_route_uses_current_marker_with_no_damage(self):
        f,r,e=self.ready();self.patch_route(f,r,e)
        f.route(17111001,607)
        self.assertEqual(f.skills.wudu_advanced._buffs[171110][1],f.clock()+5)
        self.assertFalse(any(k in ('dungeon_player_hit','dungeon_hit_rejected')for k,v in f.events))
    def test_real_delayed_feique_source_binds_math_and_rejects_forged_child(self):
        f,r,e=self.ready();self.patch_route(f,r,e);f.route(17104001,608)
        original=bridge.prepare_phase;observed=[]
        def capture(*args,**kwargs):
            p=original(*args,**kwargs)
            if p is not None:observed.append(p)
            return p
        with patch.object(bridge,'prepare_phase',side_effect=capture):f.drain()
        self.assertTrue(observed)
        self.assertEqual(observed[0].math.damage_factor,1.5)
        self.assertEqual(observed[0].facts['paid_costs'][9],e.profile['powers'][9]//2)
        from skill_protocol import build_cast_visual_probe
        bad=build_cast_visual_probe(17104301,e.actor,608,routine=0x101)
        with self.assertRaisesRegex(ValueError,'actual landing'):
            bridge.prepare_phase(r,e,(17104001,608),r.casts[(17104001,608)],bad,bridge.snapshot(r,e,17104001,608))
    def test_original_driver_tail_only_proves_basic_parent_and_no_owner_move_damage(self):
        import native_career_driver_parent as driver
        f,r,e=self.ready(0);f.route(18101001,609);f.clock.advance(.001)
        f.route(18102001,610)
        cast=r.casts[(18102001,610)];self.assertTrue(cast['description_driver'])
        f.clock.advance(.601);packets=f.skills.poll_replies()
        observed=[];original=driver._phase
        def capture(*args,**kwargs):
            p=original(*args,**kwargs);observed.append(p);return p
        with patch.object(driver,'_phase',side_effect=capture):r.accepted(packets)
        self.assertEqual(len(observed),1);p=observed[0]
        self.assertEqual(p.facts['driver_parent_root'],18101001)
        self.assertTrue(p.facts['shadow_hit']);self.assertEqual(p.actual_leaf,18101501)
        from skill_protocol import build_cast_visual_probe
        with self.assertRaisesRegex(ValueError,'delayed driver'):
            bridge.prepare_phase(r,e,(18102001,610),cast,build_cast_visual_probe(18102201,e.actor,610,routine=0x101),bridge.snapshot(r,e,18102001,610))
    def test_original_xp500_owner_and_real_issued_damage_stage(self):
        f,r,e=self.ready(3);state=copy.deepcopy(r.store.state);state.powers[4]=(1000,state.powers[4][1]);r._commit(state)
        f.effect.powers[4]=state.powers[4];f.route(13400001,611)
        self.assertTrue(f.skills.gaibang_xp.last_result['accepted'])
        self.assertEqual(r.store.state.powers[4][0],500)
        packets=f.skills.poll_replies();packet=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x15f)
        p=bridge.prepare_phase(r,e,(13400001,611),r.casts[(13400001,611)],packet,bridge.snapshot(r,e,13400001,611))
        self.assertEqual((p.issued['ordinal'],p.actual_leaf),(1,13400101))
        self.assertEqual(r.store.state.powers[4][0],500)
        from skill_protocol import build_cast_visual_probe
        with self.assertRaisesRegex(ValueError,'issued XP'):
            bridge.prepare_phase(r,e,(13400001,611),r.casts[(13400001,611)],build_cast_visual_probe(13400201,e.actor,611,routine=0x101),bridge.snapshot(r,e,13400001,611))
    def test_driver_real_primary_and_yang_effect_share_one_store_and_rng(self):
        f,r,e=self.ready(0);x,y,z,layer=f.f.terrain.point
        r.boss['physical']=(x+100,y,z,layer);r.boss['wire']=(x+100,y,10,layer)
        f.route(18101001,612);f.clock.advance(.001);f.route(18102001,613)
        f.clock.advance(.601);packets=f.skills.poll_replies()
        before=f.effect.powers[10];oldrng=r.rng.getstate()
        with patch.object(r.store,'_commit',wraps=r.store._commit)as writes:
            r.accepted(packets)
        self.assertEqual(writes.call_count,1)
        self.assertEqual(f.effect.powers[10],(min(before[1],before[0]+1),before[1]))
        self.assertNotEqual(r.rng.getstate(),oldrng)
        self.assertTrue(any(k=='career_description_phase_committed'for k,v in f.events))
    def test_public_feique_cast_joins_original_world_landing_without_new_child_permission(self):
        from static.combat.test_entry_world import WorldEntryTests
        WorldEntryTests.setUpClass();f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        r=f.w;e=f.skills.entry_skills;e.profile['_description_semantics_enabled']=True;e._refresh_resources()
        self.patch_route(f,r,e)
        with patch.object(r.store,'_commit',wraps=r.store._commit)as save:f.route(17104001,614)
        self.assertEqual(save.call_count,1)
        self.assertTrue(f.skills.wudu_advanced.last_result['accepted'])
        self.assertEqual(len(r.landings),1)
        self.assertTrue(r.casts[(17104001,614)]['charged'])
        self.assertNotIn(17104301,e.profile['skills'])
    def test_actual_front_direction_three_stealth_senses_extend_one_marker_and_lock_qinggong(self):
        f,r,e=self.ready();original=f.f.terrain.player_sample
        def sample(*args):
            value=original(*args)
            return dict(value,actor=str(e.actor),map_id=r.context['map_id'],scene=r.c.npcs.scene,
                native_facing=dict(policy='original-owned-actor-direction-read-only',known=True,
                    getter=0x1a91640,component_getter=0x182d6f0,direction_mode=0,
                    vector=(-1,0),physical_vector=(-1,0),unit=(-1,0)))
        f.f.terrain.player_sample=sample
        f.route(17111001,615);serial=f.skills.wudu_advanced._buffs[171110][0];base=f.clock()
        for n in range(1,4):
            f.clock.advance(.1);f.route(17111001,615+n)
            self.assertTrue(f.skills.wudu_advanced.last_result['accepted'],f.skills.wudu_advanced.last_result)
            current=e.state[NAMESPACE]['5']['statuses']['stealth']
            self.assertEqual((current['senses'],current['until']),(n,base+5+n*1.5))
            self.assertEqual(f.skills.wudu_advanced._buffs[171110],(serial,current['until']))
        from native_career_target_conditions import restrictions
        self.assertTrue(restrictions(e,r.boss['actor'])['deny_qinggong']);self.assertFalse(e.controlled(r.boss['actor']))
        lease=next(v for v in e.state['status']['career_target_conditions'].values()if v['target']==r.boss['actor']and v['status']=='qinggong_lock')
        self.assertEqual(lease['until'],f.clock()+3)
    def test_dedicated_accepted_cast_revokes_old_entry_pending_and_issued_generation(self):
        f,r,e=self.ready();f.route(17102001,620);self.assertIsNotNone(e.pending)
        old=list(e.issued.values());self.assertTrue(old)
        f.clock.advance(.1);f.route(17111001,621)
        self.assertTrue(f.skills.wudu_advanced.last_result['accepted'])
        self.assertIsNone(e.pending);self.assertTrue(all(p['valid']is False for p in old))
    def test_production_gaibang_all_original_stages_have_nine_hits_and_one_xp500_fee(self):
        f,r,e=self.ready(3);draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,draft.powers[4][1]);r._commit(draft)
        f.effect.powers[4]=draft.powers[4];f.route(13400001,622);gx=f.skills.gaibang_xp
        self.assertTrue(gx.last_result['accepted']);mp=r.store.state.powers[1]
        for _ in range(16):
            if gx.active is None:break
            f.clock.advance(max(0,gx.active['next_at']-f.clock())+.00001);r.accepted(f.skills.poll_replies())
        self.assertIsNone(gx.active);self.assertEqual(r.store.state.powers[4][0],500);self.assertEqual(r.store.state.powers[1],mp)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_xp_cost_committed']),1)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),9)
        from native_gaibang_xp import CHILDREN
        self.assertTrue(all(child not in e.profile['skills']for child in CHILDREN))
    def test_production_gaibang_phase_store_failure_then_same_issued_stage_retry_no_extra_xp(self):
        f,r,e=self.ready(3);draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,draft.powers[4][1]);r._commit(draft)
        f.effect.powers[4]=draft.powers[4];f.route(13400001,623);raw=f.skills.poll_replies()
        before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('actual GB stage Store failure')):
            with self.assertRaises(OSError):r.accepted(raw)
        self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers),before)
        self.assertEqual(r.store.path.read_bytes(),disk);r.accepted(raw)
        self.assertEqual(r.store.state.powers[4][0],500)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)
    def test_production_private_feique_store_failure_retains_actual_landing_and_once_only_fee(self):
        f,r,e=self.ready();f.route(17104001,624)
        from native_dungeon_runtime import FEIQUE_LANDING_DELAY
        f.clock.advance(FEIQUE_LANDING_DELAY+.00001)
        before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('actual private Feique Store failure')):
            with self.assertRaises(OSError):r._poll_feique_landing()
        self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers),before)
        self.assertEqual(r.store.path.read_bytes(),disk);self.assertIn('landing',r.casts[(17104001,624)])
        r._poll_feique_landing();self.assertEqual(f.effect.powers[9],before[4][9])
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)

    def test_delayed_dedicated_hits_keep_one_pose_while_owner_moves(self):
        from native_dungeon_runtime import FEIQUE_LANDING_DELAY
        for career,root in ((0,18102001),(5,17104001),(3,13400001)):
            with self.subTest(career=career,root=root):
                f,r,e=self.ready(career)
                if career==0:
                    x,y,z,layer=f.f.terrain.point
                    r.boss['physical']=(x+100,y,z,layer);r.boss['wire']=(x+100,y,10,layer)
                    f.route(18101001,630);f.clock.advance(.001)
                if career==3:
                    draft=copy.deepcopy(r.store.state);draft.powers[4]=(1000,draft.powers[4][1])
                    r._commit(draft);f.effect.powers[4]=draft.powers[4]
                f.route(root,631)
                f.clock.advance(FEIQUE_LANDING_DELAY+.001 if career==5 else .601 if career==0 else .001)
                original=f.f.terrain.player_sample;samples=[]
                def moving_sample(*args):
                    value=original(*args);offset=len(samples)+1;samples.append(value)
                    x,y,z=value['physical_position']
                    return dict(value,physical_position=(x+offset,y,z),
                        position=(value['position'][0]+offset,*value['position'][1:]))
                hp=r.boss['hp'];powers=copy.deepcopy(f.effect.powers);start=len(f.events)
                raw=f.skills.poll_replies()
                with patch.object(f.f.terrain,'player_sample',side_effect=moving_sample):
                    if career==5:out=r._poll_feique_landing()
                    else:out=r.accepted(raw)
                self.assertTrue(out);self.assertLess(r.boss['hp'][0],hp[0])
                hit_event='career_driver_parent_phase_committed'if career==0 else 'dungeon_player_hit'
                self.assertEqual(len([v for k,v in f.events[start:]if k==hit_event]),1)
                self.assertIsNone(r._wudu_entry_pose)
                self.assertEqual(f.effect.powers[9],powers[9])
                if career==3:self.assertEqual(r.store.state.powers[4][0],500)
                if career==0:self.assertEqual(f.effect.powers[10][0],min(powers[10][1],powers[10][0]+1))
                saved=r.store.path.read_bytes()
                if career==5:r._poll_feique_landing()
                else:r.accepted(raw)
                self.assertEqual(r.store.path.read_bytes(),saved)

if __name__=='__main__':unittest.main()
