"""Real paid Cast/issued positive Phase and temporary owner Store routes."""
from pathlib import Path
import copy,random,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
import native_career_driver_parent as driver
from native_gameplay import Skills
from native_dungeon_runtime import DungeonRuntime
from skill_protocol import decode_cast_request
from native_knack_effects import expand_groups
from native_zhenwu_shadow import CareerPuppet,shadow_actor_id

class DriverParentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profile=fixture.load_profiles(130)[0]
    def ready(self,group=None):
        profile=copy.deepcopy(self.profile);profile['_description_semantics_enabled']=True
        if group:profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group])
        f=fixture.RouteCase(profile);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
        r.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**kw:None)
        r.c.shadow.on_ground_sample(f.movement)
        take=f.f.terrain.take
        def ground(rid):
            call=next(c for c in f.f.terrain.calls if c['id']==rid)
            f.f.terrain.results[rid]=dict(scene=call['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in call['points']])
            return take(rid)
        f.f.terrain.take=ground
        # MAIN hooks are integrated. All routing, quotes and installs below
        # execute production source without monkeypatched source authorities.
        return f,r,e
    def prime(self,f,r,e,parent,flow=901):
        f.route(parent,flow)
        for _ in range(16):
            if driver.can_cast(e)and driver._service(e).window.ordinal:return
            if not e.pending:break
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001))
            r.accepted(f.skills.poll_replies())
        self.fail(('No actual positive driver parent',parent,f.events[-6:]))
    def drain(self,f,r,e):
        for _ in range(40):
            s=driver._service(e)
            if not s.active:return
            a=s.active;due=a['pending']['retry_at']if a['pending']else a['next_at']
            f.clock.advance(max(.001,due-f.clock()+.00001));r.accepted(f.skills.poll_replies())
    def test_daosheng_real_positive_parent_gives_one_append_hit_knockup_and_yang(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        hp=r.boss['hp'][0];yang=f.effect.powers[10];f.route(18102001,902);self.drain(f,r,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),1);self.assertGreater(events[0]['damage'],0)
        self.assertLess(r.boss['hp'][0],hp)
        self.assertEqual(f.effect.powers[10],(min(yang[1],yang[0]+1),yang[1]))
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockup')
        self.assertTrue(e._buff(e.state,r.boss['actor'],1004,f.clock()))
    def test_daosheng_target_approach_waits_for_ground_and_store_then_issues_once(self):
        from native_dungeon_packets import _cast_layout
        f,r,e=self.ready();x,y,z,layer=f.f.terrain.point
        r.boss['physical']=(x+1000,y,z,layer);r.boss['wire']=(x+1000,y,10,layer)
        f.route(18105001,940);hp=r.boss['hp'];saved=f.store.path.read_bytes()
        raw=f.skills.poll_replies()
        with patch.object(f.f.terrain,'take',return_value=None):self.assertEqual(r.accepted(raw),[])
        self.assertEqual(r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),saved)
        with patch.object(f.store,'_commit',side_effect=OSError('motion and damage Store failure')):
            self.assertEqual(r.accepted(raw),[])
        self.assertEqual(r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),saved)
        f.clock.advance(.31);out=r.accepted(f.skills.poll_replies())
        visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(sum(_cast_layout(p)[3].count(31)for p in visuals),1)
        self.assertEqual(e.state['status']['career_motion_issued']['endpoint'],(x+800,y,10,layer))
        self.assertLess(r.boss['hp'][0],hp[0]);after=r.boss['hp'];self.assertEqual(r.accepted(raw),[]);self.assertEqual(r.boss['hp'],after)
        self.assertEqual(f.f.terrain.point,(x,y,z,layer))
    def test_daosheng_low_hp_execute_carries_real_kill_event(self):
        from native_dungeon_packets import _cast_layout
        f,r,e=self.ready();r.boss['hp']=(1,r.boss['hp'][1]);s=copy.deepcopy(f.store.state)
        s.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp']);f.store._commit(s)
        f.route(18105001,941);out=r.accepted(f.skills.poll_replies())
        visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(sum(_cast_layout(p)[3].count(13)for p in visuals),1)
        self.assertEqual(r.boss['hp'][0],0)
    def test_daosheng_driver_opens_real_wuji_entry(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001);f.route(18102001,923);self.drain(f,r,e)
        f.route(18114001,924)
        self.assertTrue(e.last_result['accepted'],e.last_result)
    def test_wuji_gains_yin_only_after_actual_hit(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001);f.route(18102001,927);self.drain(f,r,e)
        maximum=f.effect.powers[9][1];f.effect.powers[9]=(20,maximum)
        f.route(18114001,928);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[9],(20,maximum))
        f.clock.advance(.01);r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[9],(20,maximum)) # 追空起手不提前返阴。
        f.clock.advance(.01);r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[9],(30,maximum))
    def test_driver_yin_cost_commits_once_and_insufficient_yin_keeps_window(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        maximum=f.effect.powers[9][1];f.effect.powers[9]=(49,maximum)
        f.route(18102001,925)
        self.assertEqual(f.effect.powers[9],(49,maximum));self.assertTrue(driver.can_cast(e))
        f.effect.powers[9]=(80,maximum);f.route(18102001,926)
        self.assertEqual(f.effect.powers[9],(30,maximum))
        f.route(18102001,926);self.assertEqual(f.effect.powers[9],(30,maximum))
    def test_weiming_only_completes_remaining_original_segments(self):
        f,r,e=self.ready();self.prime(f,r,e,18103001)
        s=driver._service(e);expected=[s.leaf for s in s.window.specs]
        self.assertEqual(expected,[18103201,18103301,18103401,18103501])
        self.assertEqual(len(s.paid.plan['stages']),1)
        original=copy.deepcopy(e.profile['skills']);f.route(18102001,903);self.drain(f,r,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),len(expected));self.assertEqual(e.profile['skills'],original)
    def test_heguang_six_and_selected_five_or_nine_launches(self):
        for group,count in ((None,6),(18108100,5),(18108300,9)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);self.prime(f,r,e,18108001)
                self.assertEqual(len(driver._service(e).window.specs),count)
                before=f.effect.powers[10];f.route(18102001,904);self.drain(f,r,e)
                events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
                self.assertEqual(len(events),count)
                self.assertEqual(f.effect.powers[10],(min(before[1],before[0]+1),before[1]))
                self.doCleanups()
    def test_parent_cast_arms_native_marker_before_damage_and_expiry_rejects(self):
        f,r,e=self.ready();out=f.route(18105001,905);self.assertTrue(driver.can_cast(e))
        marker=[p for p in out if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==180106]
        self.assertEqual(len(marker),1)
        self.prime(f,r,e,18108001,906);self.assertTrue(driver.can_cast(e));f.clock.advance(2)
        self.assertFalse(driver.can_cast(e));before=r.store.path.read_bytes();f.route(18102001,907)
        self.assertEqual(r.store.path.read_bytes(),before)
    def test_missed_parent_keeps_driver_window_without_yang(self):
        f,r,e=self.ready()
        e.profile['fight'][37]=-100000
        e.profile['level']=r._npc().level
        class MissRng(random.Random):
            def random(self):return .999999
        r.rng=MissRng(0)
        hp=r.boss['hp']
        yang=f.effect.powers[10]
        f.route(18105001,920)
        for _ in range(4):
            f.clock.advance(.1);r.accepted(f.skills.poll_replies())
            if driver._service(e).window.ordinal:break
        self.assertTrue(driver.can_cast(e));self.assertEqual(f.effect.powers[10],yang);self.assertEqual(r.boss['hp'],hp)
    def test_weiming_final_phase_closes_window_and_removes_marker(self):
        f,r,e=self.ready();out=[]
        for index in range(5):
            f.route(18103001,930+index);self.assertTrue(e.last_result['accepted'],e.last_result)
            for _ in range(30):
                if not e.pending:break
                f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.001));out.extend(r.accepted(f.skills.poll_replies()))
        self.assertFalse(driver.can_cast(e))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 and int.from_bytes(p[-4:],'big')==180101 for p in out))
    def test_weiming_each_input_then_driver_only_owns_unfinished_segments(self):
        import native_changsheng_five_source as chains
        for count in (2,3,4):
            with self.subTest(count=count):
                f,r,e=self.ready()
                for index in range(count):
                    f.route(18103001,950+index);self.assertTrue(e.last_result['accepted'],e.last_result)
                    while e.pending:
                        f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
                self.assertEqual([p['resolved']for k,p in f.events if k=='dungeon_player_hit'],[18103101+100*i for i in range(count)])
                self.assertEqual([p.leaf for p in driver._service(e).window.specs],[18103101+100*i for i in range(count,5)])
                f.route(18102001,960);self.assertIsNone(chains.lease(e,18103001,e.scope,f.clock()));self.drain(f,r,e)
                self.assertEqual(len([p for k,p in f.events if k=='career_driver_parent_phase_committed']),5-count)
                self.doCleanups()
    def test_empowered_weiming_survives_separate_inputs_and_driver_uses_same_bonus(self):
        f,r,e=self.ready();f.effect.powers[10]=(3,f.effect.powers[10][1]);f.route(18109001,970)
        while e.pending:
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        for index in range(2):
            f.route(18103001,971+index);self.assertTrue(e.last_result['accepted'],e.last_result)
            while e.pending:
                f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[10][0],0)
        original=driver._phase;factors=[]
        def phase(*args,**kwargs):
            result=original(*args,**kwargs)
            if result.math:factors.append(result.math.damage_factor)
            return result
        f.route(18102001,973)
        with patch.object(driver,'_phase',side_effect=phase):self.drain(f,r,e)
        self.assertEqual(factors,[2.,2.,2.])
    def test_driver_visuals_use_existing_shadow_and_original_puppet_children(self):
        for parent,skill in ((18103001,18103201),(18105001,18105101),(18108001,18108201)):
            with self.subTest(parent=parent):
                f,r,e=self.ready();self.prime(f,r,e,parent);f.route(18102001,922)
                if parent==18108001:f.clock.advance(1.201)
                out=r.accepted(f.skills.poll_replies())
                actual=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==skill]
                self.assertEqual(len(actual),1)
                caster=int.from_bytes(actual[0][16:24],'big')
                self.assertEqual(caster,shadow_actor_id(e.actor)if parent==18103001 else e.actor)
                self.doCleanups()
    def test_actual_driver_phase_store_failure_is_retryable_without_hp_rng_or_yang_change(self):
        f,r,e=self.ready();self.prime(f,r,e,18108001);f.route(18102001,908)
        f.clock.advance(1.201)
        packets=f.skills.poll_replies();self.assertTrue(any(driver.owns(r,p)for p in packets))
        before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,f.effect.powers));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('temporary driver phase failure')):r.accepted(packets)
        self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
        f.clock.advance(.31);r.accepted(f.skills.poll_replies())
        self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),1)
    def test_basic_paid_parent_retains_original181015_only(self):
        f,r,e=self.ready();f.route(18101001,909);f.clock.advance(.001);f.route(18102001,910)
        self.assertTrue(r.casts[(18102001,910)]['description_driver'])
        self.assertEqual([s.leaf for s in driver._service(e).active['window'].specs],[18101501])
        self.assertNotIn(18101501,e.profile['skills'])
    def test_parent_drivers_place_existing_shadow_before_ack(self):
        for parent in sorted(driver.PARENTS):
            with self.subTest(parent=parent):
                f,r,e=self.ready();self.prime(f,r,e,parent)
                expected=driver._context(r,e)['wire_position'];f.movement.position=(1,2,3,0)
                out=f.route(18102001,916)
                updates=[p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9]
                self.assertEqual(len(updates),1)
                state=struct.unpack_from('>QQIBBBiiiB',updates[0],24)
                self.assertEqual(state[0],shadow_actor_id(e.actor))
                self.assertEqual(tuple(state[6:]),expected)
                self.assertLess(out.index(updates[0]),next(i for i,p in enumerate(out)if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==18102001))
                self.doCleanups()
    def test_failed_parent_driver_store_does_not_move_shadow(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        with patch.object(r.store,'_commit',side_effect=OSError('driver visual store failure')):
            out=f.route(18102001,917)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 for p in out))
        self.assertIsNone(driver._service(e).active)
    def test_weiming_retreat_reuses_native_minus300_path_only_with_owned_heading_and_ground(self):
        f,r,e=self.ready();original=f.f.terrain.player_sample
        from types import SimpleNamespace
        r.c.skill_facts=SimpleNamespace(grounded=lambda *a:True,height=lambda *a:0)
        def sample(*args):
            value=original(*args)
            return dict(value,actor=str(e.actor),map_id=r.context['map_id'],scene=r.c.npcs.scene,
                native_facing=dict(policy='original-owned-actor-direction-read-only',known=True,getter=0x1a91640,
                    component_getter=0x182d6f0,direction_mode=0,vector=(-1,0),physical_vector=(-1,0),unit=(-1,0)))
        f.f.terrain.player_sample=sample;self.prime(f,r,e,18103001)
        physical=tuple(f.f.terrain.point);wire=tuple(r._sample()[1]);skills=copy.deepcopy(e.profile['skills'])
        out=f.route(18102001,911)
        retreat=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==18102201]
        self.assertEqual(len(retreat),1)
        self.assertEqual(f.skills.movement.position,(round(wire[0]+300),round(wire[1]),wire[2],wire[3]))
        self.assertEqual(tuple(f.f.terrain.point),physical);self.assertEqual(e.profile['skills'],skills)
        from static.combat.audit_normal_skill_routes import fixture as original_fixture
        pre=r.preflight(0x172,original_fixture.request(18102201,912,r.boss['actor']))
        out=pre if pre is not None else f.skills.handle_request(0x172,original_fixture.request(18102201,912,r.boss['actor']))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
    def public(self):
        from static.combat import test_entry_world as public
        public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;profile=copy.deepcopy(self.profile);profile['_description_semantics_enabled']=True
        # Explicit temporary low attack keeps original112HP registered mobs
        # alive for the whole neighborhood/selected-death sequence.
        from native_dungeon_damage import TYPE_WIRES
        for index in (2,3,7,8,91,*[p[0]for p in TYPE_WIRES.values()]):profile['fight'][index]=0
        profile['fight'][39]=0
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        effect=ItemEffects(w.mall.actor,{i:(v,v)for i,v in enumerate(profile['powers'])if v>0 or i in(0,1,4)},clock=f.f.clock)
        from native_power4 import aligned_pair
        effect.powers[4]=aligned_pair(profile)
        draft=copy.deepcopy(w.store.state);draft.powers={i:effect.powers[i]for i in(0,1,4)};w.store._commit(draft)
        w.c.profile=profile;w.c.active[1].bag.effect_handler=effect
        s=Skills(ROOT/'player_speed_candidate.dat',lambda kind,**kw:f.events.append((kind,kw)),profile=profile,actor=w.mall.actor,
            movement=MovementState(w.mall.actor,f.f.terrain.pos),clock=f.f.clock)
        s.skillbar.root=Path(f.f.tmp.name);s.skillbar.path=Path(f.f.tmp.name)/'driver.skillbar.json'
        s.bind_power_effect(effect);w.c.active[0]=s;f.skills=s;s.entry_skills.bind_authority(lambda action,p:authority(w,action,p))
        w.c.shadow=CareerPuppet(dict(actor_id=s.actor,career=0,model='00000000'),lambda *a,**kw:None)
        movement=MovementState(s.actor,f.f.terrain.pos);movement.sampled=True
        w.c.shadow.on_ground_sample(movement)
        f.clock=f.f.clock;f.clock.advance=lambda value:setattr(f.clock,'now',f.clock.now+value);f.effect=effect
        return f,w,s.entry_skills
    def test_public_selected_target_death_keeps_unrelated_actual_neighborhood_launches(self):
        f,w,e=self.public();self.prime(f,w,e,18108001);f.route(18102001,913)
        chosen=driver._service(e).active['window'].target
        node=w.state['mobs'][chosen];node['hp']=(0,node['hp'][1]);node['alive']=False
        w.entries[node['point_id']]['hp']=node['hp'];w.entries[node['point_id']]['alive']=False
        others=set(w.state['mobs'])-{chosen};before={a:w.state['mobs'][a]['hp'][0]for a in others}
        self.drain(f,w,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),6)
        self.assertTrue(all(set(v['targets'])<=others for v in events))
        self.assertTrue(any(w.state['mobs'][a]['hp'][0]<before[a]for a in others))
    def test_parent_kill_keeps_committed_heguang_window_and_live_neighborhood(self):
        f,w,e=self.public();self.prime(f,w,e,18108001)
        chosen=driver._service(e).window.target
        node=w.state['mobs'][chosen];node['hp']=(0,node['hp'][1]);node['alive']=False
        w.entries[node['point_id']]['hp']=node['hp'];w.entries[node['point_id']]['alive']=False
        self.assertTrue(driver.can_cast(e));f.route(18102001,929)
        self.assertIsNotNone(driver._service(e).active);self.drain(f,w,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),6);self.assertTrue(all(chosen not in v['targets']for v in events))
    def test_heguang_qisha_extra_dingli_uses_real_six_hit_sum_without_extra_hp_hit(self):
        f,r,e=self.ready(18108200);self.prime(f,r,e,18108001);before=r.boss['dingli'][0]
        f.route(18102001,914);self.drain(f,r,e)
        active=driver._service(e);tag=f'driver_hits:{driver.ROOT}:{e.generation}:914'
        history=e.state['career_semantics']['0']['statuses'][tag]
        self.assertEqual(history['ordinals'],list(range(1,7)))
        self.assertEqual(r.boss['dingli'][0],max(0,before-2*history['dingli_total']))
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),6)
    def test_daosheng_superarmor_resists_local_knockup(self):
        f,r,e=self.ready();r.boss['super_armor']=True;self.prime(f,r,e,18105001)
        f.route(18102001,915);self.drain(f,r,e)
        self.assertFalse(e.controlled(r.boss['actor']))

if __name__=='__main__':unittest.main()
