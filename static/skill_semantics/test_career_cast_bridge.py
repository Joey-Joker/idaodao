"""Real Skills -> world/private authority, isolated atomic Store only."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import test_entry_world as public
from static.combat import audit_normal_skill_routes as private
from native_career_mechanic_state import NAMESPACE


class CastBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.WorldEntryTests.setUpClass();private.fixture.RuntimeTests.setUpClass()
        cls.profiles=private.load_profiles(130)
    def world(self):
        f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        e=f.skills.entry_skills;e.profile['_description_semantics_enabled']=True;e._refresh_resources()
        return f,f.w,e
    def dungeon(self,career):
        profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
        f=private.RouteCase(profile);self.addCleanup(f.close)
        if career==1:
            position=f.f.terrain.point;f.r.boss['physical']=(position[0]+100,*position[1:])
        return f,f.r,f.skills.entry_skills
    def test_bianfu_real_public_two_casts_remove_shield_one_initial_cooldown(self):
        f,w,e=self.world();f.route(17103001,181)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertTrue(e.bianfu_controller.can_cancel(e.scope))
        self.assertIn('5',e.state[NAMESPACE])
        cooldowns=copy.deepcopy(w.cooldowns)
        f.f.clock.now+=1;f.route(17103001,182)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.bianfu_controller.can_cancel(e.scope))
        self.assertEqual(w.cooldowns,cooldowns)
    def test_failed_real_public_store_leaves_every_owner_and_rng_unmodified(self):
        f,w,e=self.world();before=copy.deepcopy((e.state,e.scope,e.generation,e.serial,
            e.bianfu_controller.state,w.state,w.cooldowns,w.rng.getstate(),w.store.state,e.effect.powers))
        disk=w.store.path.read_bytes()
        with patch.object(w.store,'_commit',side_effect=OSError('disk unavailable')):f.route(17103001,183)
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual((e.state,e.scope,e.generation,e.serial,e.bianfu_controller.state,
            w.state,w.cooldowns,w.rng.getstate(),w.store.state,e.effect.powers),before)
        self.assertEqual(w.store.path.read_bytes(),disk)
    def test_bianfu_qisha_pojun_same_store_aux_allocator_then_career_install(self):
        from native_knack_effects import expand_groups
        for gid in(19005200,19005300):
            with self.subTest(group=gid):
                p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True
                p['_knack_deco_groups']=[gid];p['deco_ids']=expand_groups([gid])
                f=private.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;r=f.r
                serial=e.serial;f.route(17103001,184)
                self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(e.bianfu_controller.can_cancel(e.scope))
                self.assertEqual(e.serial,serial+1);self.assertTrue(getattr(e,'_career_action_installed',{}))
                self.assertTrue(e._buff(e.state,e.actor,171214 if gid==19005200 else 171091,e.clock()))
                cooldowns=copy.deepcopy(r.cooldowns);f.clock.advance(1);f.route(17103001,185)
                self.assertTrue(e.last_result['accepted'],e.last_result);self.assertFalse(e.bianfu_controller.can_cancel(e.scope))
                self.assertEqual(r.cooldowns,cooldowns)
    def test_bianfu_selected_speed_buff_save_failure_never_advances_either_allocator(self):
        from native_knack_effects import expand_groups
        p=copy.deepcopy(self.profiles[5]);p['_description_semantics_enabled']=True
        p['_knack_deco_groups']=[19005200];p['deco_ids']=expand_groups([19005200])
        f=private.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;r=f.r
        before=copy.deepcopy((e.state,e.scope,e.generation,e.serial,e.bianfu_controller.state,r.store.state,r.rng.getstate(),f.effect.powers))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('exact selected BF original Store failed')):f.route(17103001,186)
        self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.scope,e.generation,e.serial,e.bianfu_controller.state,r.store.state,r.rng.getstate(),f.effect.powers),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
        f.route(17103001,187);self.assertTrue(e.last_result['accepted'],e.last_result)
    def test_private_shenwei_cloud_uses_one_original_stage_per_input(self):
        f,r,e=self.dungeon(2)
        for flow in range(190,195):
            f.route(15301001,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            expected=e.row(15301001)['subSkills']['values'][flow-190]
            self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[expected])
            f.clock.now=r.c.fashion_summons.cooldowns[(e.actor,0)]+.0001
    def test_taibai_real_legacy_phase_gets_description_math_and_one_hit_receipt(self):
        f,r,e=self.dungeon(1);f.route(16108001,201)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        f.drain()
        events=[v for kind,v in f.events if kind=='career_description_phase_committed']
        self.assertTrue(events,f.events[-5:])
        hits=[v for kind,v in f.events if kind=='dungeon_player_hit']
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]['resolved'],e.profile.get('branches',{}).get(16108001,16108001))
    def test_primary_phase_store_failure_preserves_rng_hp_namespace_and_retry(self):
        f,r,e=self.dungeon(1);f.route(16108001,202)
        # This retained normal root has an original POSTPONE opening packet.
        r.accepted(f.skills.poll_replies());f.clock.now+=.05
        packets=f.skills.poll_replies();self.assertTrue(packets)
        before=copy.deepcopy((e.state,e.serial,e.generation,r.boss,r.rng.getstate(),r.store.state,e.effect.powers))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('phase disk unavailable')):
            self.assertEqual(r.accepted(packets),[])
        self.assertEqual((e.state,e.serial,e.generation,r.boss,r.rng.getstate(),r.store.state,e.effect.powers),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
        f.clock.now+=.3
        replay=f.skills.poll_replies();self.assertEqual(replay,packets)
        r.accepted(replay)
        self.assertNotEqual(r.rng.getstate(),before[4])
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)
        hp=tuple(r.boss['hp']);r.accepted(packets);self.assertEqual(tuple(r.boss['hp']),hp)
    def test_shaolin_stance_native_marker_and_following_active_skill_remain_consistent(self):
        f,r,e=self.dungeon(6);f.route(11015001,203)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertIsNotNone(e._buff(e.state,e.actor,110100,e.clock()))
        f.clock.now+=1;f.route(11007001,204)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        f.drain()
        self.assertTrue(any(k=='career_description_phase_committed'for k,v in f.events))
    def test_public_phase_position_race_requotes_same_phase_without_duplicate_charge(self):
        import native_career_action_owner as actions
        import native_career_area_owner as area
        for sampler in(actions,area):
            with self.subTest(sampler=sampler.__name__):
                from static.skill_semantics.test_career_area_owner import ActualOwnerTests
                ActualOwnerTests.setUpClass();fixture=ActualOwnerTests();self.addCleanup(fixture.doCleanups)
                f,w,e=fixture.world(1);f.skills.update_profile(e.profile);self.place_public(w)
                w.scene=f.c.npcs.scene='a'*32;w.state['scene']=w.scene
                for node in w.state['mobs'].values():node['scene']=w.scene
                draft=copy.deepcopy(w.store.state)
                for index in(0,1):
                    draft.powers[index]=(e.profile['powers'][index],e.profile['powers'][index])
                    f.effect.powers[index]=draft.powers[index]
                w.store._commit(draft)
                f.route(16108001,220);self.assertTrue(e.last_result['accepted'],e.last_result)
                w.accepted(f.skills.poll_replies());f.f.clock.now+=.05
                packets=f.skills.poll_replies();self.assertTrue(packets)
                before=copy.deepcopy((e.state,e.serial,e.generation,w.state,w.rng.getstate(),w.store.state,e.effect.powers,w.cooldowns))
                disk=w.store.path.read_bytes();original=sampler._sample
                moved=False
                def sample(owner,context,private):
                    nonlocal moved
                    value=original(owner,context,private)
                    if not moved:
                        moved=True
                        raise actions.StaleOwnerPosition('Owner moved after fixed phase snapshot')
                    return value
                with patch.object(sampler,'_sample',side_effect=sample):self.assertEqual(w.accepted(packets),[])
                self.assertTrue(moved);self.assertTrue(e._career_phase_retries)
                self.assertEqual((e.state,e.serial,e.generation,w.state,w.rng.getstate(),w.store.state,e.effect.powers,w.cooldowns),before)
                self.assertEqual(w.store.path.read_bytes(),disk)
                f.f.clock.now+=.26;retry=f.skills.poll_replies();self.assertEqual(retry,packets)
                out=w.accepted(retry);self.assertTrue(any(p[4:8]==b'\x00\x00\x01\x5f'for p in out))
                self.assertEqual(w.cooldowns,before[-1]);self.assertEqual(w.store.state.powers,before[5].powers)
                hits=[v for k,v in f.events if k=='world_mob_hit'];self.assertTrue(hits)
                after=copy.deepcopy((w.state,w.rng.getstate(),w.store.state));w.accepted(retry)
                self.assertEqual((w.state,w.rng.getstate(),w.store.state),after)
                self.assertEqual(len([v for k,v in f.events if k=='world_mob_hit']),len(hits))
    def test_private_area_position_race_retries_before_any_phase_commit(self):
        import native_career_area_owner as area
        from native_career_action_owner import StaleOwnerPosition
        f,r,e=self.dungeon(1);f.route(16108001,221)
        r.accepted(f.skills.poll_replies());f.clock.advance(.05);packets=f.skills.poll_replies()
        before=copy.deepcopy((r.boss,r.rng.getstate(),r.store.state,e.state));original=area._sample
        moved=False
        def sample(owner,context,private):
            nonlocal moved
            value=original(owner,context,private)
            if not moved:
                moved=True
                raise StaleOwnerPosition('Owner moved after fixed phase snapshot')
            return value
        with patch.object(area,'_sample',side_effect=sample):self.assertEqual(r.accepted(packets),[])
        self.assertTrue(moved);self.assertTrue(e._career_phase_retries)
        self.assertEqual((r.boss,r.rng.getstate(),r.store.state,e.state),before)
        f.clock.advance(.26);retry=f.skills.poll_replies();self.assertEqual(retry,packets)
        self.assertTrue(r.accepted(retry));self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)
    def test_persistent_position_race_is_bounded_and_other_value_errors_do_not_retry(self):
        import native_career_action_owner as actions
        for moving in(True,False):
            with self.subTest(moving=moving):
                f,r,e=self.dungeon(1);f.route(16108001,222)
                r.accepted(f.skills.poll_replies());f.clock.advance(.05);packets=f.skills.poll_replies()
                before=copy.deepcopy((r.boss,r.rng.getstate(),r.store.state,e.state));original=actions._sample
                def sample(owner,context,private):
                    if not moving:raise ValueError('invalid original action contract')
                    x,y,z,layer=original(owner,context,private)
                    return(x+1,y,z,layer)
                with patch.object(actions,'_sample',side_effect=sample):
                    for attempt in range(4 if moving else 1):
                        result=r.accepted(packets)
                        if moving and attempt<3:
                            self.assertEqual(result,[]);f.clock.advance(1)
                            self.assertEqual(f.skills.poll_replies(),packets)
                self.assertTrue(any(p[4:8]==b'\x00\x00\x01\x7d'for p in result));self.assertFalse(e._career_phase_retries)
                self.assertEqual((r.boss,r.rng.getstate(),r.store.state,e.state),before)
                self.assertFalse(any(k=='dungeon_player_hit'for k,v in f.events))
    def test_description_phase_persistent_save_failure_is_bounded_without_duplicate_hit(self):
        f,r,e=self.dungeon(1);f.route(16108001,206)
        r.accepted(f.skills.poll_replies());f.clock.now+=.05
        packets=f.skills.poll_replies();before=copy.deepcopy((r.boss,r.rng.getstate(),r.store.state,e.state))
        with patch.object(r.store,'_commit',side_effect=OSError('persistent disk failure')):
            for attempt in range(4):
                result=r.accepted(packets)
                if attempt<3:
                    self.assertEqual(result,[]);f.clock.now+=1
                    self.assertEqual(f.skills.poll_replies(),packets)
        self.assertTrue(result);self.assertFalse(e._career_phase_retries)
        self.assertEqual((r.boss,r.rng.getstate(),r.store.state,e.state),before)
        self.assertFalse(any(k=='dungeon_player_hit'for k,v in f.events))
    def test_unknown_target_facing_rejects_motion_without_disconnect_or_fabricated_damage(self):
        f,r,e=self.dungeon(13)
        for key in('owned_facing_radians','owned_facing_verified','owned_facing_origin'):r.boss.pop(key,None)
        before=copy.deepcopy((r.boss,r.rng.getstate()))
        f.route(11160901,207);self.assertTrue(e.last_result['accepted'],e.last_result);f.drain()
        errors=[v for k,v in f.events if k=='career_description_phase_exception']
        self.assertTrue(errors);self.assertIn('target facing',errors[0]['error'])
        self.assertEqual((r.boss,r.rng.getstate()),before)
        self.assertFalse(any(k=='dungeon_player_hit'for k,v in f.events))
    def test_real_shenwei_drinking_without_god_uses_once_and_keeps_own_heal(self):
        f,r,e=self.dungeon(2);root=15314001
        r.boss['row']=copy.deepcopy(r.boss['row'])
        r.boss['row']['original_definition']['attributes']['enumNpcType']='ET_ELITE'
        maximum=r.boss['hp'][1];r.boss['hp']=(1,maximum)
        state=copy.deepcopy(r.store.state);state.travel['instance']['hp'][str(r.boss['actor'])]=[1,maximum]
        hpmax=state.powers[0][1];state.powers[0]=(hpmax//2,hpmax)
        self.assertLess(state.shenbing['rows'].get(11,{}).get('level',0),4)
        r.store._commit(state);f.effect.powers.update(state.powers)
        import native_career_phase_bridge as bridge
        original=bridge.quote_player;plans=[]
        def capture(*args,**kw):
            result=original(*args,**kw);plans.append(result);return result
        with patch.object(bridge,'quote_player',side_effect=capture):f.route(root,208);f.drain()
        self.assertEqual(len(plans),1);self.assertTrue(plans[0]['career_drinking']['current_force_critical'])
        self.assertTrue(all(h['critical']for h in plans[0]['hits']))
        self.assertEqual(r.store.state.powers[0][0],hpmax//2+hpmax*25//100)
        self.assertEqual(len([v for k,v in f.events if k=='dungeon_player_hit']),1)
    def place_public(self,w,x=300):
        sample=w._sample();p=(*sample['physical_position'],sample['position'][3])
        for i,(actor,node)in enumerate(sorted(w.state['mobs'].items())):
            q=(p[0]+x,p[1]+i*50,p[2],p[3]);node['physical_position']=q
            node['wire_position']=(q[0],q[1],q[2]/2,q[3])
    def test_lingse_original_logic_child_damage_hits_each_actual_rectangle_target_once(self):
        f,w,e=self.world();self.place_public(w);before={a:n['hp'][0]for a,n in w.state['mobs'].items()}
        f.route(17106001,211);self.assertTrue(e.last_result['accepted'],e.last_result)
        f.drain()
        hits=[v for kind,v in f.events if kind=='world_mob_hit']
        self.assertEqual(len(hits),len(before),hits)
        for actor,hp in before.items():self.assertLess(w.state['mobs'][actor]['hp'][0],hp)
        self.assertEqual(len({h['actor']for h in hits}),len(hits))
        phases=[v for k,v in f.events if k=='career_description_phase_committed']
        # Damage is implemented here; terrain-checked pull remains separately
        # visible until its NPC movement owner is joined to the transaction.
        self.assertEqual({a['target']for v in phases for a in v['unexecuted']if a['kind']=='pull_target'},set(before))
    def test_lingse_empty_actual_rectangle_never_falls_back_to_selected_behind(self):
        f,w,e=self.world();self.place_public(w,x=-300)
        before={a:n['hp']for a,n in w.state['mobs'].items()};f.route(17106001,212);f.drain()
        self.assertEqual({a:n['hp']for a,n in w.state['mobs'].items()},before)
        self.assertFalse(any(k=='world_mob_hit'for k,v in f.events))
    def test_public_combat_lease_starts_on_actual_hit_and_expires_without_ui_selection(self):
        f,w,e=self.world();self.place_public(w)
        from native_entry_world import snapshot
        from native_career_owner_facts import augment
        context=snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True))
        self.assertFalse(augment(w,e,context)['battle'])
        f.route(17106001,214);f.drain()
        context=snapshot(w,dict(spell=0,flow=0,target=0,observe_only=True))
        self.assertTrue(augment(w,e,context)['battle'])
        before=w.store.path.read_bytes();f.f.clock.now+=10.1
        self.assertFalse(augment(w,e,context)['battle']);self.assertEqual(w.store.path.read_bytes(),before)
    def test_original_entry_poll_restores_self_effect_owner_without_spawn_catalog(self):
        f,w,e=self.world()
        class EmptyCatalog:
            def map(self,mid):return None
        w.catalog=EmptyCatalog();mid=123456;w.c.travel.location['map_id']=mid;w.c.npcs.map_id=mid
        packets=w.scene_loaded(mid);self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x597 for p in packets))
        self.assertTrue(w.active());self.assertEqual(w.state['mobs'],{});self.assertEqual(w.points,{})
        with patch.object(w.store,'_commit',wraps=w.store._commit)as save:e.poll()
        self.assertEqual(save.call_count,1)
        self.assertTrue(any(kind=='career_description_tick_committed'for kind,v in f.events))
        self.assertEqual(w.state['mobs'],{});self.assertEqual(w.visible,set())

if __name__=='__main__':unittest.main()
