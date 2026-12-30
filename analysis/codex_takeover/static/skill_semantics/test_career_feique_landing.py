from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat.test_entry_world import WorldEntryTests
from static.combat import audit_normal_skill_routes as private
from skill_protocol import build_cast_visual_probe
from native_knack_effects import expand_groups
import native_career_feique_landing as landing

class LandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        WorldEntryTests.setUpClass();private.fixture.RuntimeTests.setUpClass();cls.profiles=private.load_profiles(130)
    def public(self,distances=(100,),group=None):
        f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;e=f.skills.entry_skills
        e.profile['_description_semantics_enabled']=True
        if group:e.profile['_knack_deco_groups']=[group];e.profile['deco_ids']=expand_groups([group])
        e._refresh_resources();sample=w._sample();cp=(*sample['physical_position'],sample['position'][3])
        for i,(actor,node)in enumerate(sorted(w.state['mobs'].items())):
            distance=distances[i]if i<len(distances)else 5000
            node['physical_position']=(cp[0]+distance,cp[1],cp[2],cp[3])
            node['wire_position']=(cp[0]+distance,cp[1],cp[2]/2,cp[3])
        f.route(17104001,701);f.f.clock.now+=.90001
        key=(17104001,701);cast=w.casts[key];job=w.landings[cast['serial']]
        packet=build_cast_visual_probe(17104301,e.actor,701,routine=0x101)
        return f,w,e,key,cast,job,packet
    def prepare(self,v):
        f,w,e,key,cast,job,packet=v
        return landing.prepare_public(w,key,cast,packet,w._sample(),job)
    def commit(self,v,p):
        f,w,e,key,cast,job,packet=v;landing.validate(p);w.store._commit(p.store)
        feedback,world,quotes=landing.installed(p)
        from static.world_mobs.world_mob_packets import accepted_identity
        w._install_hit(world,quotes,key,cast,accepted_identity(packet))
        return feedback,quotes
    def test_real_public_original_sphere_single_target_factor_and_one_store(self):
        v=self.public();p=self.prepare(v);self.assertEqual(len(p.quotes),1)
        self.assertEqual(p.commit.phase.math.damage_factor,1.5)
        before=copy.deepcopy(v[1].state)
        with patch.object(v[1].store,'_commit',wraps=v[1].store._commit)as write:self.commit(v,p)
        self.assertEqual(write.call_count,1)
        actor=p.quotes[0]['target'];self.assertLess(v[1].state['mobs'][actor]['hp'][0],before['mobs'][actor]['hp'][0])
        with self.assertRaises(ValueError):landing.installed(p)
    def test_wuqu_original_radius_reaches_six_metres_and_knocks_up_only_on_hit(self):
        for group in (None,19002100):
            for distance in (600,601):
                with self.subTest(group=group,distance=distance):
                    q=self.prepare(self.public((distance,),group))
                    self.assertEqual(len(q.quotes),int(distance==600))
                    if q.quotes:
                        self.assertEqual(q.quotes[0]['damage_plan']['maximum_reach'],600)
                        controls=[a['control']for a in q.commit.phase.builder.actions if a['kind']=='control']
                        self.assertEqual(controls,['knockup']if group else [])
    def selected_ground_batch(self,force_miss):
        from dataclasses import replace
        from static.skill_semantics.test_wudu_description_contract import WuduDescriptionTests
        from static.skill_semantics.test_tianxiang_mark_cooldown import FixedRolls
        import native_career_primary_batch as primary
        import native_dungeon_damage as damage
        test=WuduDescriptionTests();test.setUpClass();self.addCleanup(test.doCleanups)
        f,e=test.public(2,19002300);actors=sorted(f.w.state['mobs'])
        f.w.rng=FixedRolls(.5);captured=[]
        quote_damage=damage.quote_player_attack;quote_batch=primary.quote
        def attack(skill,caster,target,**kwargs):
            if force_miss and target.actor_id==actors[1]:
                target=replace(target,stats=replace(target.stats,evasion_rate=100.))
            return quote_damage(skill,caster,target,**kwargs)
        def batch(*args,**kwargs):
            result=quote_batch(*args,**kwargs)
            if result is not None:captured.append(result)
            return result
        with patch.object(damage,'quote_player_attack',attack),patch.object(primary,'quote',batch):
            test.cast(f,e,17104001,701);test.public_pump(f,1.2)
        self.assertTrue(captured)
        return captured[-1],actors
    def test_pojun_hits_two_npcs_without_player_count_bonus(self):
        batch,actors=self.selected_ground_batch(False)
        self.assertEqual([q['target'] for q in batch.quotes],actors)
        self.assertEqual(batch.phase.math.damage_factor,1.)
        self.assertEqual(batch.phase.facts['target_player_count'],0)
        self.assertEqual(batch.actual_hit_count,2)
    def test_pojun_one_npc_miss_does_not_activate_base_form_single_bonus(self):
        batch,actors=self.selected_ground_batch(True)
        self.assertEqual(batch.actual_hit_count,1)
        self.assertEqual(batch.phase.math.damage_factor,1.)
        hits={q['target']:any(h['hit'] for h in q['damage_plan']['hits']) for q in batch.quotes}
        self.assertEqual(hits,{actors[0]:True,actors[1]:False})
        controls=[a['target'] for a in batch.phase.builder.actions if a['kind']=='control']
        self.assertEqual(controls,[actors[0]])
    def test_real_empty_batch_refunds_half_of_original_paid_cost_once(self):
        v=self.public((5000,));w=v[1];before=w.c.active[1].bag.effect_handler.powers[9]
        p=self.prepare(v);self.assertEqual(p.quotes,())
        self.commit(v,p)
        self.assertEqual(w.c.active[1].bag.effect_handler.powers[9],(before[0]+1949//2,before[1]))
        with self.assertRaises(ValueError):self.prepare(v)
    def test_failed_landing_store_keeps_rng_hp_refund_namespace_atomic(self):
        v=self.public((5000,));p=self.prepare(v);w=v[1];e=v[2]
        before=copy.deepcopy((w.state,w.rng.getstate(),e.state,e.scope,w.c.active[1].bag.effect_handler.powers))
        disk=w.store.path.read_bytes();landing.validate(p)
        with patch.object(w.store,'_commit',side_effect=OSError('temporary landing disk failure')):
            with self.assertRaises(OSError):w.store._commit(p.store)
        self.assertEqual((w.state,w.rng.getstate(),e.state,e.scope,w.c.active[1].bag.effect_handler.powers),before)
        self.assertEqual(w.store.path.read_bytes(),disk)
    def test_private_expired_second_stage_empty_refund_keeps_twentypercent_separate(self):
        profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
        f=private.RouteCase(profile);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
        f.f.terrain.point=(r.boss['physical'][0]+700,*r.boss['physical'][1:])
        f.route(17104001,702);key=(17104001,702);cast=r.casts[key];pending=cast['landing']
        f.clock.advance(1.00001);before=f.effect.powers[9]
        p=landing.prepare_private_empty(r,key,cast,pending);landing.validate(p);r._commit(p.store);landing.installed(p)
        self.assertEqual(f.effect.powers[9],(before[0]+1949//2,before[1]))
        self.assertEqual(r.wudu_tracking.marks,{})
    def test_private_death_cleanup_never_refunds(self):
        profile=copy.deepcopy(self.profiles[5]);profile['_description_semantics_enabled']=True
        f=private.RouteCase(profile);self.addCleanup(f.close);r=f.r;f.route(17104001,703)
        cast=r.casts[(17104001,703)];f.clock.advance(1.00001);r.boss['hp']=(0,r.boss['hp'][1])
        with self.assertRaises(ValueError):landing.prepare_private_empty(r,(17104001,703),cast,cast['landing'])
    def test_production_public_poll_resolves_empty_batch_and_once_only_refund(self):
        v=self.public((5000,));f,w,e,key,cast,job,packet=v
        before=f.effect.powers[9]
        with patch.object(w.store,'_commit',wraps=w.store._commit)as write:out=w._poll_landings()
        self.assertEqual(write.call_count,1);self.assertTrue(out);self.assertEqual(w.landings,{})
        self.assertEqual(f.effect.powers[9],(before[0]+1949//2,before[1]))
        with patch.object(w.store,'_commit',wraps=w.store._commit)as repeat:self.assertEqual(w._poll_landings(),[])
        self.assertEqual(repeat.call_count,0)
    def test_production_public_poll_store_failure_retains_actual_job_rng_and_single_refund_retry(self):
        v=self.public((5000,));f,w,e,key,cast,job,packet=v
        before=copy.deepcopy((w.state,w.rng.getstate(),e.state,e.serial,f.effect.powers));disk=w.store.path.read_bytes()
        with patch.object(w.store,'_commit',side_effect=OSError('actual public landing Store failure')):
            with self.assertRaises(OSError):w._poll_landings()
        self.assertEqual((w.state,w.rng.getstate(),e.state,e.serial,f.effect.powers),before)
        self.assertEqual(w.store.path.read_bytes(),disk);self.assertIs(w.landings[cast['serial']],job)
        w._poll_landings();self.assertEqual(f.effect.powers[9],(before[4][9][0]+1949//2,3898))
    def test_production_public_poll_wuqu_hits_at_six_metres_and_misses_one_centimetre_farther(self):
        for distance in (600,601):
            f,w,e,key,cast,job,packet=self.public((distance,),19002100)
            before={a:n['hp'][0]for a,n in w.state['mobs'].items()}
            w._poll_landings()
            hits=[event for kind,event in f.events if kind=='world_mob_hit']
            self.assertEqual(len(hits),int(distance==600))
            if hits:
                self.assertEqual(hits[0]['resolved'],17104301)
                self.assertLess(w.state['mobs'][hits[0]['actor']]['hp'][0],before[hits[0]['actor']])
            else:
                self.assertEqual({a:n['hp'][0]for a,n in w.state['mobs'].items()},before)

if __name__=='__main__':unittest.main()
