"""Normal real Skills/Runtime routes, not quotes or hand-fed accepted15F.

Each case uses a new temporary PurchaseStore and captured original BossHP.
Typed172/native positions are synthetic fixtures; no live session is used.
"""
from pathlib import Path
from collections import Counter
import copy,hashlib,json,math,random,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE.parent/'dungeons')]
import test_dungeon_runtime as fixture
from career_profiles import load_profiles
from native_gameplay import Skills
from native_dungeon_runtime import DungeonRuntime
from native_dungeon_content import content
from native_movement_state import MovementState
from native_item_effects import ItemEffects

MAP=10352;PLANE=501399;ACTOR=fixture.ACTOR
SOURCES=('native_gameplay.py','native_dungeon_runtime.py','native_dungeon_damage.py','native_wudu_advanced.py',
    'native_zhenwu_window.py','native_zhenwu_dungeon.py','native_gaibang_xp.py','native_power4.py','skill_child_visuals.py','career_profiles.py','native_growth_profile.py',
    'skill_protocol.py','skill_support.py','native_skill_motion.py','skill_phase_policy.py','native_wudu_dungeon.py',
    'static/combat/audit_normal_skill_routes.py',
    'static/combat/audit_entry_conditions_and_delivery.py',
    'static/careers/career_runtime_profiles.json','static/careers/career_skill_profiles.json',
    'static/advanced_skills/runtime_skills.json','static/combat/gaibang_xp_stage_plan.json',
    'native_entry_skills.py','native_entry_runtime.py','native_entry_effects.py','native_entry_world.py','native_entry_motion.py',
    'native_entry_buff_drivers.py','native_common_skills.py','native_fusion.py','native_shared_buff_resources.py',
    'native_buff_extra_categories.py','native_career_enhancements.py','native_named_resources.py','skill_behavior_protocol.py',
    'native_skill_facts.py','common_motion_protocol.py','static/npc/terrain_bridge.js',
    'native_basic_attacks.py','native_basic_attack_precast.py','native_basic_attack_motion.py','native_entry_owned_authority.py',
    'native_basic_attack_damage.py','native_basic_attack_hit_effects.py','static/combat/basic_attack_damage_policy.json',
    'static/combat/basic_attack_entry_resources.json','static/combat/basic_attack_input_groups.json',
    'static/combat/basic_attack_later_motion_20261102.json','static/combat/basic_attack_shaolin_gaibang_motion_20261102.json',
    'native_entry_landing.py','native_autoselect_selection.py',
    'native_travel.py','native_instances.py','native_dungeon_debug_cast.py','native_skill_test_control.py','run_skill_autotest.py',
    'static/learning/status_water_reader.js','static/learning/native_water_status_proof.json','static/learning/common_motion_parameters.json',
    'static/combat/shared_buff_resources.json','static/learning/common_conditions.json','static/learning/fusion_catalog.json',
    'static/combat/career_enhancement_resources.json','static/combat/entry_roots_normal_baseline.json',
    'static/feature_resources/runtime_20261029_082307/skills.json',
    'static/learning/5aa04bf06ca9409c98864b9e1849ac20_joint_fusion_motion.json',
    'static/combat/65b19ffb1e734b85860f414ad20e25c2_tiger_tail_conditions.json',
    *(f'static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{i}.json'for i in range(1,7)))

def stamps():
    paths=set(SOURCES)
    for name in('basic_attack_entry_resources.json','basic_attack_input_groups.json'):
        d=json.loads((HERE/name).read_bytes());paths.update(ref['path']for ref in d['sources'])
    for name in('basic_attack_later_motion_20261102.json','basic_attack_shaolin_gaibang_motion_20261102.json'):
        d=json.loads((HERE/name).read_bytes());paths.update('static/combat/'+ref['path']for ref in d['sources'])
    return [dict(path=s,sha256=hashlib.sha256((CORE/s).read_bytes()).hexdigest())for s in sorted(paths)]

class RouteCase:
    def __init__(self,profile):
        self.profile=copy.deepcopy(profile);self.events=[];self.outputs=[];self.inputs=[]
        self.f=fixture.RuntimeTests('test_terrain_before_spawn_and_original_hp_and_physical_coordinates')
        self.f.setUp();self.c=self.f.c;self.clock=self.f.clock;self.store=self.f.store
        # Production scenes are 32 lowercase hex characters. Later bound
        # passive/mechanic owners deliberately retain this identity guard.
        self.c.npcs.scene='a'*32
        # This isolated dry-ground fixture states the native fact explicitly;
        # production never interprets an absent StatusWater sample as false.
        original_sample=self.f.terrain.player_sample
        def dry_sample(*args):
            sample=original_sample(*args)
            if sample is None:return None
            return dict(sample,native_status=dict(water=dict(known=True,value=False,status_enum=24,
                reason='explicit dry-ground test fixture',nodes=0,bytes=0),
                battle=dict(known=True,value=False,actor_state=0,reason='explicit nonbattle test fixture',bytes=298)))
        self.f.terrain.player_sample=dry_sample
        self.c.profile=self.profile
        self.effect=ItemEffects(ACTOR,{i:(v,v)for i,v in enumerate(self.profile['powers'])if i in (0,1)or v>0},clock=self.clock)
        from native_power4 import aligned_pair
        self.effect.powers[4]=aligned_pair(self.profile)
        self.c.active[1].bag.effect_handler=self.effect
        p=content(MAP)['bosses'][0]['position']
        self.movement=MovementState(ACTOR,(p['x']+100,p['y'],10,p['layer']));self.movement.sampled=True
        self.c.movement=self.movement
        self.skills=Skills(CORE/'player_speed_candidate.dat',self.emit,profile=self.profile,actor=ACTOR,movement=self.movement,clock=self.clock)
        self.skills.skillbar.root=Path(self.f.tmp.name);self.skills.skillbar.path=Path(self.f.tmp.name)/'isolated.skillbar.json'
        self.skills.bind_power_effect(self.effect);self.c.active[0]=self.skills
        state=copy.deepcopy(self.store.state);state.powers={i:tuple(self.effect.powers[i])for i in (0,1,4)}
        ctx=state.travel['instance'];ctx.update(map_id=MAP,plane_id=PLANE,hp={},dead=[],casts=[])
        ctx['location'].update(map_id=MAP,x=p['x']+100,y=p['y'],z=10,layer=p['layer'])
        self.store._commit(state)
        self.c.npcs.map_id=ctx['map_id']
        self.r=DungeonRuntime(self.c,self.f.terrain,self.emit,clock=self.clock,rng=random.Random(0),reward_provider=lambda *a:[])
        self.r.scene_loaded(MAP);self.r._spawn(self.r.rows[0],dict(wire_z=10,physical_z=1000))
        self.f.terrain.point=(p['x']+100,p['y'],1000,p['layer']);self.initial_profile=copy.deepcopy(self.profile)
    def close(self):self.f.doCleanups()
    def emit(self,event,**values):self.events.append((event,copy.deepcopy(values)))
    def route(self,spell,flow):
        # Generic schema-valid selected-currentBoss172. This is not a claim
        # every skill's UI uses this exact target-union selector in live input.
        raw=fixture.request(spell,flow,self.r.boss['actor']);self.inputs.append(dict(spell=spell,flow=flow,typed172=raw.hex()))
        pre=self.r.preflight(0x172,raw)
        out=pre if pre is not None else self.r.accepted(self.skills.handle_request(0x172,raw)or[])
        self.outputs.extend(out);return out
    def drain(self):
        until=self.clock()+5;rounds=0
        while rounds<16:
            deadlines=[row[0]for row in self.skills.pending]
            z=self.skills.zhenwu_window
            if z and z.driver_tail:deadlines.append(z.driver_tail[0])
            entry=getattr(self.skills,'entry_skills',None)
            if entry and entry.pending:deadlines.append(entry.pending['next_at'])
            deadlines.extend((p['due']if p['due']>self.clock()else p['deadline'])
                for c in self.r.casts.values()if (p:=c.get('landing')))
            if not deadlines:break
            future=max(self.clock(),min(deadlines))
            if future>until:break
            self.clock.advance(max(0.,future-self.clock())+.00001);rounds+=1
            self.outputs.extend(self.r.accepted(self.skills.poll_replies()))
            self.outputs.extend(self.r._poll_feique_landing())
        return rounds
    def result(self,spell,start_events,start_outputs,hp_before,mp_before,powers_before):
        events=self.events[start_events:];out=self.outputs[start_outputs:]
        visual=[int.from_bytes(p[12:16],'big')for p in out if len(p)>=16 and int.from_bytes(p[4:8],'big')==0x15F]
        rejected=[dict(event=e,**v)for e,v in events if e in ('skill_cast_restricted','unsupported_spell','dungeon_cast_rejected','dungeon_hit_rejected','native_jump_rejected','career_entry_rejected')]
        conditions=[x for x in rejected if x['event']in('dungeon_cast_rejected','career_entry_rejected') or x.get('reason')in ('wudu_followup_marker_missing','zhenwu_driver_window_closed')]
        restrictions=[x for x in rejected if x['event']=='skill_cast_restricted' and x.get('reason')=='unsupported_career_branch']
        unsupported=[x for x in rejected if x['event']=='unsupported_spell']
        casts=[v for k,v in self.r.casts.items()if k[0]==spell]
        hits=[v for e,v in events if e=='dungeon_player_hit']
        entry=next((r for r in self.profile['resources']['rows']if r['id']==spell),None)
        flag=((entry['words'][15]>>16)&255)if entry else None
        if unsupported:kind='unsupported_spell'
        elif restrictions:kind='passive_not_active_cast' if flag else 'unsupported_career_branch'
        elif conditions:kind='normal_condition_rejected'
        elif hits:kind='accepted_damage_committed' if hp_before>self.r.boss['hp'][0] else 'accepted_damage_plan_zero'
        elif visual and any(c['accepted']for c in casts):kind='accepted_unresolved_damage' if any(x['event']=='dungeon_hit_rejected'for x in rejected)else'accepted_visual_no_damage'
        else:kind='no_accepted_cast'
        failures=[]
        for p in out:
            if len(p)==22 and int.from_bytes(p[4:8],'big')==0x17D:
                sid,flow,code=struct.unpack_from('>IHI',p,12);failures.append(dict(spell=sid,flow=flow,error_bits=hex(code)))
        return dict(classification=kind,original_behavior=entry.get('behaviorID')if entry else None,original_flag_byte=flag,
            current_branch=self.profile['branches'].get(spell),visual_skills=visual,failures=failures,rejections=rejected,
            hit_events=hits,hp_before=[hp_before,self.r.boss['hp'][1]],hp_after=list(self.r.boss['hp']),
            damage=hp_before-self.r.boss['hp'][0],mp_before=list(mp_before),mp_after=list(self.store.state.powers[1]),
            native_power_changes={str(i):dict(before=list(powers_before[i])if i in powers_before else None,after=list(self.effect.powers[i])if i in self.effect.powers else None)
                for i in set(powers_before)|set(self.effect.powers)if powers_before.get(i)!=self.effect.powers.get(i)},
            saved_hp_matches_runtime=self.r.context['hp'].get(str(self.r.boss['actor']))==list(self.r.boss['hp']),
            original_parameters_unchanged=self.profile==self.initial_profile,
            exception=None)

def scenario(profile,spell,*,prepare=None):
    case=RouteCase(profile)
    try:
        prep=[]
        if prepare is not None:
            case.route(prepare,1)
            prep=copy.deepcopy(case.inputs);case.clock.advance(.001)
        start_events=len(case.events);start_outputs=len(case.outputs)
        hp=case.r.boss['hp'][0];mp=case.store.state.powers[1];powers=copy.deepcopy(case.effect.powers)
        try:
            case.route(spell,2);case.drain()
            result=case.result(spell,start_events,start_outputs,hp,mp,powers)
        except Exception as error:
            result=dict(classification='route_exception',exception=repr(error)[:1000],events=case.events[start_events:],
                visual_skills=[int.from_bytes(p[12:16],'big')for p in case.outputs[start_outputs:]if len(p)>=16 and int.from_bytes(p[4:8],'big')==0x15F])
        result['preparation']=prep;result['input']=copy.deepcopy(case.inputs[-1]);return result
    finally:case.close()

def audit():
    profiles=load_profiles(130);fixture.RuntimeTests.setUpClass();before=stamps();rows=[]
    for career,p in profiles.items():
        for spell in sorted(set(p['skills'])|set(p.get('script_casts',()))):
            baseline=scenario(p,spell);prepared=None
            if career==0 and spell in (18102001,18101501,18102201):prepared=scenario(p,spell,prepare=18101001)
            elif career==5 and spell in (17104101,17104201,17104301):prepared=scenario(p,spell,prepare=17104001)
            elif career==5 and spell in (17111101,17111201,17111301,17111401):prepared=scenario(p,spell,prepare=17111001)
            rows.append(dict(career=career,career_name=p['name'],spell=spell,name=p.get('skill_names',{}).get(str(spell)),
                kind='script_permission'if spell in p.get('script_casts',())else'learned_principal_reference',baseline=baseline,prepared=prepared))
    if before!=stamps():raise ValueError('Route source changed during audit; regenerate against stable source')
    return dict(schema='real-normal-skills-runtime-route-audit-v1',no_live_operations=True,level=130,sources=before,
        fixture=dict(temporary_real_store=True,real_skills=True,real_runtime=True,typed_c2s172=True,mocked_native_position=True,
            original_boss_map=MAP,original_boss_template=20110111,original_boss_max_hp=700000,hand_injected_accepted_child=False,
            conditions_prepared_only_by_real_requests=True,scheduler_window_seconds=5),rows=rows,
        summary=dict(careers=len(profiles),references=len(rows),baseline=dict(Counter(r['baseline']['classification']for r in rows)),
            prepared=dict(Counter(r['prepared']['classification']for r in rows if r['prepared'])),
            unsupported_roots=[dict(career=r['career'],spell=r['spell'])for r in rows if r['baseline']['classification']=='unsupported_career_branch'],
            exceptions=[dict(career=r['career'],spell=r['spell'],error=r['baseline']['exception'])for r in rows if r['baseline']['classification']=='route_exception']),
        limits=['This exercises current normal source routing,not all original server conditions or in-client keyboard/rendering.',
            'Zero-damage/passive/conditional entries are not automatically bugs. Classification retains exact current reasons.',
            'Synthetic fresh positions do not validate authored movement,LOS,puppet geometry or live target unions.',
            'Accepted damage is current explicit offline arithmetic,not recovered official formula.'])

if __name__=='__main__':
    result=audit();out=HERE/'normal_skill_route_audit.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    s=result['summary'];print(json.dumps({k:s[k]for k in ('careers','references','baseline','prepared','exceptions')},ensure_ascii=False,indent=2))
