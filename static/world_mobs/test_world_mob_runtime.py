"""Isolated public-map spawn, accepted casts, death and original respawn timer."""
import copy,json,random,struct,sys,tempfile,unittest
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_world_mob_runtime import WorldMobRuntime,MAX_VISIBLE,FEIQUE_LANDING_SECONDS
from native_purchase_store import PurchaseStore
from native_dungeon_damage import skill_metadata
from career_profiles import load_profiles
from skill_protocol import build_cast_visual_probe
from static.world_mobs.native_world_mob_catalog import catalog

ACTOR=0x10000034fa033
SERVICE=0x2000000000123
def op(p):return int.from_bytes(p[4:8],'big')
def request(spell,flow,target,actor=ACTOR,*,direction=0.,target_type=3,target_raw=b''):
    body=struct.pack('>IIHB',spell,spell,flow,target_type)+target_raw+struct.pack('>ffQB',direction,0.,target,0)
    return struct.pack('>IIQQI',28+len(body),0x172,0,actor,0x172)+body
class Clock:
    now=100.
    def __call__(self):return self.now
class Terrain:
    def __init__(self):self.calls=[];self.results={};self.have_sample=True;self.pos=(1000,1000,1000,0)
    def activate(self,*a):pass
    def player_sample(self,*a):
        return dict(physical_position=self.pos[:3],position=(*self.pos[:2],500,self.pos[3]),z_factor=2) if self.have_sample else None
    def request(self,scene,owner,mid,points,z,*,reply_deadline=None):
        key=str(len(self.calls)+1);self.calls.append((key,scene,points));return key
    def take(self,key):return self.results.pop(key,None)
    def cancel_height(self,key):self.results.pop(key,None)
    def complete(self,*,scene=None,ok=True):
        key,token,points=self.calls[-1]
        self.results[key]=dict(scene=token if scene is None else scene,points=[dict(**p,ok=ok,wire_z=500,physical_z=1000,z_factor=2) for p in points])
class Catalog:
    def __init__(self):
        source=catalog().map(10011);p=next(p for p in source['points'] if p['point_id']==888)
        d=source['definitions'][p['definition_key']];d['native_verified']=True
        self.data=dict(map_id=10011,definitions={'original':d},points=[dict(p,point_id=i,x=1200+(i-1)*100,y=1000,definition_key='original') for i in (1,2)])
    def map(self,mid):return copy.deepcopy(self.data) if mid==10011 else None
class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profile=load_profiles(130)[5]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.clock=Clock();self.clock.now=100.;self.terrain=Terrain();self.events=[];self.catalog=Catalog()
        self.profile=copy.deepcopy(type(self).profile)
        self.store=PurchaseStore(Path(self.tmp.name)/'role.mall.json',ACTOR,{},
            initial_powers={0:(self.profile['fight'][0],self.profile['fight'][0]),1:(1000,1000)})
        self.store._commit(self.store.state)
        self.effect=NS(powers={0:self.store.state.powers[0],1:self.store.state.powers[1]})
        self.mall=NS(actor=ACTOR,store=self.store,_restore=lambda:self.effect.powers.update(self.store.state.powers))
        self.c=NS(active=[NS(entry_skills=None),NS(bag=NS(effect_handler=self.effect)),self.mall],profile=self.profile,
            npcs=NS(scene='scene-A',map_id=self.catalog.data['map_id'],ready=True,by_actor={SERVICE:{}}),scene_ready=True,travel=NS(location={'map_id':10011}))
        from native_fashion_summons import FashionSummons
        self.c.fashion_summons=FashionSummons(self.c,self.terrain,lambda e,**kw:self.events.append((e,kw)),clock=self.clock)
        self.rt=WorldMobRuntime(self.c,self.terrain,lambda e,**kw:self.events.append((e,kw)),catalog=self.catalog,clock=self.clock,rng=random.Random(0))
    def spawn(self):
        self.rt.scene_loaded(10011);self.rt.poll_replies();self.assertFalse(self.rt.visible)
        self.terrain.complete();return self.rt.poll_replies()
    def target(self):return sorted(self.rt.visible)[0]
    def cast(self,flow,target=None,spell=17121901,routine=0x101):
        target=self.target() if target is None else target
        pre=self.rt.preflight(0x172,request(spell,flow,target))
        if pre is not None:return pre
        return self.rt.accepted([build_cast_visual_probe(spell,ACTOR,flow,routine=routine)])
    def feique(self,flow=70):
        from native_wudu_advanced import WuduAdvanced,enhance_profile
        self.c.profile=enhance_profile(self.profile)
        if not hasattr(self.c.active[0],'wudu_advanced'):
            self.c.active[0].wudu_advanced=WuduAdvanced(ACTOR,self.clock)
            self.c.active[0].seen=OrderedDict();self.c.active[0].pending=[]
            self.c.active[0].wudu_advanced.bind_power_effect(self.effect)
        self.effect.powers[9]=(100,100);w=self.c.active[0].wudu_advanced
        self.assertIsNone(self.rt.preflight(0x172,request(17104001,flow,0)))
        packets=w.handle_entry(17104001,flow,0.)
        self.c.active[0].seen[(17104001,flow)]=packets
        return w,self.rt.accepted(packets)
    def test_native_verified_original_spawns_wait_for_terrain_and_set_positive_hp(self):
        out=self.spawn();self.assertEqual([op(p) for p in out],[0x58d,0xda3]*2)
        self.assertEqual(len(self.rt.visible),2)
        for mob in self.rt.state['mobs'].values():
            self.assertEqual(mob['hp'],(112,112));self.assertEqual(mob['physical_position'][2],1000)
            self.assertEqual(mob['wire_position'][2],500)
        self.assertFalse(any(i in self.rt.visible for i in self.c.npcs.by_actor))
    def test_unverified_or_wrong_map_never_spawns(self):
        self.catalog.data['definitions']['original']['native_verified']=False
        self.rt.scene_loaded(10011);self.assertEqual(self.rt.poll_replies(),[]);self.assertEqual(self.terrain.calls,[])
        self.c.npcs.scene='scene-B';self.c.npcs.map_id=10002;self.c.travel.location['map_id']=10002
        self.rt.scene_loaded(10002);self.assertFalse(self.rt.active());self.assertEqual(self.rt.poll_replies(),[])
    def test_original_numeric_true_candidates_wait_for_native_identity_verification(self):
        self.rt.catalog=catalog()
        source=self.rt.catalog.map(10003)
        self.assertEqual(len(source['points']),20)
        self.assertTrue(all(source['definitions'][p['definition_key']]['attributes']['bFighting']=='1' for p in source['points']))
        self.c.travel.location['map_id']=10003;self.c.npcs.map_id=10003
        self.rt.scene_loaded(10003)
        self.assertEqual(self.rt.points,{})
        self.assertEqual(self.rt.poll_replies(),[])
        self.assertFalse(self.rt.visible)
        self.assertEqual(self.terrain.calls,[])
    def test_private_instance_never_uses_public_map_monsters_or_camp_policy(self):
        self.store.state.travel['instance']={'id':123} #No disk mutation; active private-plane guard.
        self.assertEqual(self.rt.scene_loaded(10011),[])
        self.assertFalse(self.rt.active());self.assertEqual(self.rt.poll_replies(),[])
        self.assertFalse(self.rt.points);self.assertFalse(self.terrain.calls)
    def test_sample_or_height_not_ready_has_no_airborne_actor(self):
        self.rt.scene_loaded(10011);self.terrain.have_sample=False
        self.assertEqual(self.rt.poll_replies(),[]);self.assertFalse(self.terrain.calls)
        self.terrain.have_sample=True;self.rt.poll_replies();self.terrain.complete(ok=False)
        self.assertEqual(self.rt.poll_replies(),[]);self.assertFalse(self.rt.visible)

    def test_expired_world_height_query_retries_when_terrain_has_no_result(self):
        from npc_terrain import HEIGHT_QUERY_SECONDS

        self.rt.scene_loaded(10011)
        self.rt.poll_replies()
        obsolete = self.rt.pending
        self.assertIsNotNone(obsolete)
        self.clock.now += HEIGHT_QUERY_SECONDS
        self.assertEqual(self.rt.poll_replies(), [])
        self.assertIsNone(self.rt.pending)
        self.clock.now += 2.05
        self.rt.poll_replies()
        self.assertIsNotNone(self.rt.pending)
        self.assertNotEqual(self.rt.pending, obsolete)
        self.terrain.complete()
        self.assertEqual([op(p) for p in self.rt.poll_replies()], [0x58d, 0xda3] * 2)
    def test_one_selected_monster_takes_damage_and_retry_does_not_hit_twice(self):
        self.spawn();target=self.target();other=next(a for a in self.rt.visible if a!=target)
        before=copy.deepcopy(self.rt.state);raw=self.store.path.read_bytes();out=self.cast(1,target)
        self.assertTrue(any(op(p)==0xda3 for p in out));self.assertLess(self.rt.state['mobs'][target]['hp'][0],112)
        self.assertEqual(self.rt.state['mobs'][other],before['mobs'][other])
        after=copy.deepcopy(self.rt.state);self.assertEqual(self.cast(1,target),[]);self.assertEqual(after,self.rt.state)
    def test_service_foreign_and_unselected_casts_do_not_damage_any_monster(self):
        self.spawn();before=copy.deepcopy(self.rt.state)
        for flow,target in enumerate((SERVICE,0,0x2000000111111,ACTOR),10):self.cast(flow,target)
        self.assertEqual(self.rt.state,before)
    def test_delayed_default_is_required_and_preserves_cast_time_target(self):
        self.spawn();target=self.target();other=next(a for a in self.rt.visible if a!=target)
        self.cast(20,target,routine=1);self.assertEqual(self.rt.state['mobs'][target]['hp'][0],112)
        out=self.rt.accepted([build_cast_visual_probe(17121901,ACTOR,20,routine=0x100)])
        self.assertLess(self.rt.state['mobs'][target]['hp'][0],112);self.assertEqual(self.rt.state['mobs'][other]['hp'][0],112)
    def test_death_corpse_removal_and_original_15_second_respawn_have_new_identity(self):
        self.spawn();target=self.target();mob=self.rt.state['mobs'][target];key=mob['point_id']
        self.rt.entries[key]['hp']=mob['hp']=(1,112)
        out=self.cast(30,target);self.assertIn(0x533,[op(p) for p in out]);self.assertFalse(self.rt.entries[key]['alive'])
        deadline=self.rt.entries[key]['respawn_at'];self.assertEqual(deadline,115.)
        self.clock.now=104.;out=self.rt.poll_replies();self.assertIn(0x597,[op(p) for p in out]);self.assertNotIn(target,self.rt.visible)
        self.clock.now=114.;self.rt.poll_replies();self.assertFalse(self.rt.entries[key]['alive'])
        self.clock.now=115.;out=self.rt.poll_replies();self.assertIn(0x58d,[op(p) for p in out])
        e=self.rt.entries[key];self.assertTrue(e['alive']);self.assertEqual(e['generation'],2);self.assertNotEqual(e['actor'],target)
        self.assertEqual(e['hp'],(112,112));self.assertEqual(self.cast(30,target),[])
    def test_leave_and_reenter_visibility_preserve_hp_and_service_registry(self):
        self.spawn();target=self.target();key=self.rt.state['mobs'][target]['point_id']
        self.rt.state['mobs'][target]['hp']=self.rt.entries[key]['hp']=(71,112)
        self.terrain.pos=(50000,50000,1000,0);out=self.rt.poll_replies();self.assertEqual([op(p) for p in out],[0x597]*2)
        self.terrain.pos=(1000,1000,1000,0);self.rt.poll_replies()
        self.assertEqual(self.rt.state['mobs'][target]['hp'],(71,112));self.assertIn(SERVICE,self.c.npcs.by_actor)
    def test_wrong_owner_dead_player_cooldown_and_stale_scene_are_guarded(self):
        self.spawn();target=self.target()
        self.assertEqual(self.rt.preflight(0x172,request(17106001,41,target,actor=ACTOR+1)),[])
        hp=self.store.state.powers[0];self.store.state.powers[0]=(0,hp[1])
        self.assertEqual(op(self.rt.preflight(0x172,request(17106001,44,target))[0]),0x17d)
        self.store.state.powers[0]=hp
        self.cast(42,target,spell=17106001);pre=self.rt.preflight(0x172,request(17106001,43,target))
        if skill_metadata(17106001,self.profile)['cooldown_ms']:self.assertEqual(op(pre[0]),0x17d)
        self.c.npcs.scene='scene-B';before=copy.deepcopy(self.rt.state)
        self.rt.accepted([build_cast_visual_probe(17106001,ACTOR,42,routine=0x100)])
        self.assertEqual(self.rt.state,before);self.assertFalse(self.rt.active())
    def test_io_failure_never_applies_target_damage_or_consumes_live_mp(self):
        self.spawn();target=self.target();before=copy.deepcopy(self.rt.state);saved=self.store.path.read_bytes()
        original=skill_metadata
        def known_cost(spell,profile):return dict(original(spell,profile),mp_cost=1)
        with patch('native_world_mob_runtime.skill_metadata',side_effect=known_cost):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
                with self.assertRaises(OSError):self.cast(50,target)
        self.assertEqual(self.rt.state,before);self.assertEqual(self.store.path.read_bytes(),saved)
    def test_visibility_is_bounded_and_late_old_height_results_are_ignored(self):
        p=self.catalog.data['points'][0]
        self.catalog.data['points']=[dict(p,point_id=i,x=1000+i,y=1000) for i in range(100)]
        self.rt.scene_loaded(10011);self.rt.poll_replies();self.assertEqual(len(self.terrain.calls[-1][2]),MAX_VISIBLE)
        self.terrain.complete(scene='other-scene');self.assertEqual(self.rt.poll_replies(),[]);self.assertFalse(self.rt.visible)
    def test_all_verified_catalog_points_encode_with_original_identity_pools(self):
        from npc_protocol import NpcSpawn
        from native_world_mob_runtime import actor_id
        from static.world_mobs.world_mob_packets import spawn_feedback
        source=catalog();identities=set();total=0
        for mid in source.map_ids():
            scene=source.map(mid)
            for p in scene['points']:
                d=scene['definitions'][p['definition_key']]
                if not d['native_verified']:
                    self.assertFalse(d['spawn_allowed'])
                    continue
                self.assertTrue(d['spawn_allowed'])
                actor=actor_id('fixture',mid,p['point_id'],1);self.assertNotIn(actor,identities);identities.add(actor)
                spawn=NpcSpawn(actor,p['template_id'],p['x'],p['y'],p['z'],name=d['name'],level=d['level'],
                    instance_id=p['point_id'],hp=(d['hp'],d['hp']),camp=d['camp'],nature=d['nature'],direction=p['heading_radians'])
                self.assertEqual([op(x) for x in spawn_feedback(spawn,dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2)],[0x58d,0xda3])
                total+=1
        self.assertEqual(total,530)
    def test_unselected_and_selected_lingshe_both_hit_the_original_forward_group(self):
        for target_present in (False,True):
            with self.subTest(selected=target_present):
                self.rt.reset();self.spawn();target=self.target() if target_present else 0
                before={a:m['hp'][0] for a,m in self.rt.state['mobs'].items()}
                out=self.cast(60+target_present,target,spell=17106001)
                hits=[p for p in out if op(p)==0x15f]
                self.assertEqual(len(hits),1)
                from native_dungeon_packets import _cast_layout
                targets,_,_,tags=_cast_layout(hits[0]);self.assertEqual(tags.count(37),2)
                self.assertEqual(set(targets),set(before));self.assertEqual(len(self.rt.state['receipts']),1)
                self.assertTrue(all(m['hp'][0]<before[a] for a,m in self.rt.state['mobs'].items()))
    def test_lingshe_selected_behind_does_not_override_forward_rectangle(self):
        self.spawn();target=self.target();mob=self.rt.state['mobs'][target]
        mob['physical_position']=(900,1000,1000,0)
        out=self.cast(62,target,spell=17106001)
        self.assertEqual(self.rt.state['mobs'][target]['hp'],(112,112))
        self.assertEqual(len(self.rt.state['receipts']),1)
        self.assertIn(0xda3,[op(p) for p in out]) #the other forward mob
    def test_lingshe_batch_io_failure_changes_neither_target_nor_mp_or_file(self):
        self.spawn();before=copy.deepcopy(self.rt.state);saved=self.store.path.read_bytes();powers=copy.deepcopy(self.store.state.powers)
        original=skill_metadata
        with patch('native_world_mob_runtime.skill_metadata',side_effect=lambda s,p:dict(original(s,p),mp_cost=1)):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
                with self.assertRaises(OSError):self.cast(63,0,spell=17106001)
        self.assertEqual(self.rt.state,before);self.assertEqual(self.store.state.powers,powers);self.assertEqual(self.store.path.read_bytes(),saved)
    def test_feique_visual_is_zero_damage_and_900ms_landing_is_one_group_commit(self):
        self.spawn();before=copy.deepcopy(self.rt.state);w,out=self.feique()
        self.assertEqual(self.rt.state,before);self.assertEqual(self.effect.powers[9],(50,100));self.assertEqual(len(self.rt.landings),1)
        self.assertNotIn(0x533,[op(p) for p in out]);self.clock.now=100.899;self.rt.poll_replies();self.assertEqual(self.rt.state,before)
        self.clock.now=100.9;out=self.rt.poll_replies()
        hit=[p for p in out if op(p)==0x15f];self.assertEqual(len(hit),1);self.assertEqual(int.from_bytes(hit[0][12:16],'big'),17104301)
        from native_dungeon_packets import _cast_layout
        self.assertEqual(_cast_layout(hit[0])[3].count(37),2);self.assertEqual(len(self.rt.state['receipts']),1)
        self.assertEqual(len(self.rt.state['deaths']),2);self.assertEqual([op(p) for p in out].count(0x533),2)
        after=copy.deepcopy(self.rt.state);self.assertEqual(self.rt.poll_replies(),[])
        self.rt.accepted([build_cast_visual_probe(17104101,ACTOR,70,routine=0x101)])
        self.assertEqual(self.rt.state,after);self.assertEqual(self.effect.powers[9],(50,100))
    def test_feique_unaccepted_child_or_foreign_owner_cannot_schedule_landing(self):
        self.spawn();self.rt.preflight(0x172,request(17104001,71,0));before=copy.deepcopy(self.rt.state)
        self.rt.accepted([build_cast_visual_probe(17104101,ACTOR,71,routine=0x101)])
        self.assertFalse(self.rt.landings);self.assertEqual(self.rt.state,before)
        # A valid new entry, followed by a foreign-caster visual, still creates
        # no second authorization and cannot advance the original900ms deadline.
        w,_=self.feique(72);deadline=next(iter(self.rt.landings.values()))['due']
        self.rt.accepted([build_cast_visual_probe(17104101,ACTOR+1,72,routine=0x101)])
        self.assertEqual(next(iter(self.rt.landings.values()))['due'],deadline)
    def test_feique_clear_replacement_death_owner_and_scene_each_cancel(self):
        actions=('clear','replace','dead','owner','scene','short_marker')
        for action in actions:
            with self.subTest(action=action):
                self.rt.reset();self.c.scene_ready=True;self.c.npcs.scene='scene-A';self.mall.actor=ACTOR
                maximum=self.store.state.powers[0][1];self.store.state.powers[0]=(maximum,maximum)
                self.spawn();w,_=self.feique(80+actions.index(action));before=copy.deepcopy(self.rt.state)
                if action=='clear':w.clear()
                elif action=='replace':w._buffs[171041]=(w._buffs[171041][0]+1,101.)
                elif action=='dead':self.store.state.powers[0]=(0,maximum)
                elif action=='owner':self.mall.actor=ACTOR+1
                elif action=='scene':self.c.npcs.scene='scene-B'
                else:w._buffs.pop(171041)
                self.clock.now=100.9;self.rt.poll_replies()
                self.assertEqual(self.rt.state,before);self.assertFalse(self.rt.landings)
                self.clock.now=100.
    def test_feique_natural_expiry_can_use_frozen_authorization_but_late_deadline_cannot(self):
        for late,lands in ((1.2,True),(2.901,False)):
            with self.subTest(late=late):
                self.rt.reset();self.clock.now=100.;self.spawn();w,_=self.feique(90+int(late))
                before=copy.deepcopy(self.rt.state);self.clock.now=100.+late
                expired=w.poll();self.assertNotIn(171041,w._buffs);self.rt.accepted(expired)
                self.rt.poll_replies();self.assertFalse(self.rt.landings)
                self.assertEqual(bool(self.rt.state['receipts']),lands)
                if not lands:self.assertEqual(self.rt.state,before)
    def test_feique_new_generation_is_excluded_from_preflight_lock(self):
        self.spawn();old=self.target();key=self.rt.state['mobs'][old]['point_id'];w,_=self.feique(94)
        self.rt._leave(old);e=self.rt.entries[key];e['generation']+=1;e['actor']=old+999
        new=copy.deepcopy(self.rt.state['mobs'][next(iter(self.rt.visible))]);new.update(actor=e['actor'],generation=e['generation'],point_id=key)
        self.rt.state['mobs'][e['actor']]=new;self.rt.visible.add(e['actor'])
        self.clock.now=100.9;self.rt.poll_replies()
        self.assertEqual(self.rt.state['mobs'][e['actor']]['hp'],(112,112));self.assertEqual(len(self.rt.state['receipts']),1)
    def test_feique_io_failure_restores_owned_entry_marker_resource_and_seen(self):
        self.spawn();before=copy.deepcopy(self.rt.state);saved=self.store.path.read_bytes();original=skill_metadata
        from native_wudu_advanced import WuduAdvanced,enhance_profile
        self.c.profile=enhance_profile(self.profile);w=WuduAdvanced(ACTOR,self.clock);self.effect.powers[9]=(100,100)
        w.bind_power_effect(self.effect);self.c.active[0].wudu_advanced=w;self.c.active[0].seen=OrderedDict();self.c.active[0].pending=[]
        with patch('native_world_mob_runtime.skill_metadata',side_effect=lambda s,p:dict(original(s,p),mp_cost=1)):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
                with self.assertRaises(OSError):self.feique(96)
        self.assertEqual(self.rt.state,before);self.assertFalse(self.rt.landings);self.assertFalse(w._buffs);self.assertFalse(w._seen)
        self.assertEqual(self.effect.powers[9],(100,100));self.assertEqual(self.store.path.read_bytes(),saved)

if __name__=='__main__':unittest.main()
