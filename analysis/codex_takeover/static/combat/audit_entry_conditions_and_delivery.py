"""Retained325 eight-QS classification plus real normal-route delivery audit.

No original condition is evaluated against an invented Buff/LI/deco state.
The transport audit uses only synthetic native positions and temporary Stores.
"""
from pathlib import Path
from collections import Counter
import copy,hashlib,json,sys
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE)]
import audit_normal_skill_routes as a
from native_dungeon_damage import catalog_from_profile,quote_player_attack

SESSION='65b19ffb1e734b85860f414ad20e25c2'
def stamp(path):return dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
def compact(function):
    if function.get('error'):return dict(error=function['error'])
    if function.get('null'):return dict(null=True,frames=[])
    return dict(null=False,pointer=function['pointer'],frames=[dict(index=f['index'],**{
        k:[dict(name=c['operation_name'],arguments=[v['value']for v in c['arguments']],flags=[v['flag']for v in c['arguments']])for c in f[k]]
        for k in('conditions','operations')})for f in function['frames']])
def positive(node):
    f=node.get('fields',{})
    return f.get('m_eLifeDamageType',0)>0 and any(f.get(k,0)>0 for k in('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor'))
def source_audit():
    before=[];rows={};sources={}
    for i in range(1,7):
        path=HERE/f'{SESSION}_entry_conditions_batch{i}.json';d=json.loads(path.read_bytes());before.append(stamp(path))
        if not d['stable']or not d['capture_complete']or d['conditions']['expression_errors']or d['conditions']['missing']:raise ValueError('Incomplete original condition batch')
        for r in d['conditions']['rows']:
            if r['id']in rows:raise ValueError('Duplicate capturedID')
            rows[r['id']]=r;sources[r['id']]=dict(file=before[-1],raw_sha256=r['raw_sha256'])
    supplemental={};child_path=HERE/f'{SESSION}_tiger_tail_conditions.json'
    child_capture=json.loads(child_path.read_bytes())
    if (not child_capture['stable']or not child_capture['capture_complete']or child_capture['conditions']['missing']or
        child_capture['conditions']['expression_errors']or child_capture['conditions']['requested']!=[13122001,13120101]):raise ValueError('Fixed2 child dependency capture incomplete')
    before.append(stamp(child_path))
    for r in child_capture['conditions']['rows']:supplemental[r['id']]=r
    baseline=HERE/'entry_roots_normal_baseline.json';before.append(stamp(baseline));base=json.loads(baseline.read_bytes())
    roots=[r for r in base['rows']if r['baseline']['classification']=='unsupported_career_branch'];out=[];ps=a.load_profiles(130)
    for old in roots:
        sid=old['spell'];r=rows[sid];gates={k:compact(v)for k,v in r['functions'].items()};logic=gates['LogicFunc'];calls=[]
        for f in logic.get('frames',[]):
            for op in f['operations']:
                if op['name']=='CastSkill':calls.append(dict(frame=f['index'],conditions=f['conditions'],arguments=op['arguments']))
        allops=[op for v in gates.values()for f in v.get('frames',[])for op in f['operations']]
        xp=any(op['name']=='cost'and op['arguments']==['EventSource','Add','XP','500']for op in allops)
        data=catalog_from_profile(ps[old['career']]);node=data['nodes'].get(str(sid),{});children=r['subSkills']['values']
        unknown=set()
        for v in gates.values():
            for f in v.get('frames',[]):
                for c in f['conditions']:
                    if c['name']=='IsHaveBuff':unknown.add('authoritative_buff_membership_or_category')
                    elif c['name']=='MatchRes'and len(c['arguments'])>1 and c['arguments'][1]not in('XP','Mana'):unknown.add('resource_'+c['arguments'][1]+'_authoritative_mapping')
                    elif c['name']=='CompareHeight':unknown.add('native_ground_relative_height')
                    elif c['name']=='IsHaveSkillDeco':unknown.add('exact_skill_deco_rank_state')
                    elif c['name']=='IsHaveLabel':unknown.add('native_target_label_state')
                    elif c['name']=='IsInStatus':unknown.add('native_status_state')
        if sid==13400001:kind='implemented_explicit_offline_xp_sequence'
        elif calls:kind='original_conditional_CastSkill_captured_authority_unavailable'
        elif xp:kind='original_xp500_gate_proved_dispatch_unknown'
        elif positive(node):kind='original_positive_root_dynamic_behavior_and_cost_required'
        elif children:kind='original_child_membership_proved_execution_topology_unknown'
        else:kind='no_proven_direct_damage_or_declared_child'
        targets=[int(c['arguments'][2])for c in calls if len(c['arguments'])>2 and c['arguments'][2].isdigit()]
        out.append(dict(career=old['career'],entry=sid,name=old['name'],classification=kind,source=sources[sid],
            original_behavior=r['behaviorID'],declared_children=children,functions=gates,original_CastSkill=calls,
            original_CastSkill_targets=targets,missing_CastSkill_targets=[s for s in targets if s not in rows and s not in supplemental],
            supplemental_child_resources=[dict(id=s,behavior=supplemental[s]['behaviorID'],words=supplemental[s]['words'],
                selection=supplemental[s]['selection'],costMP=supplemental[s]['costMP'],cdLength=supplemental[s]['cdLength'],
                functions={k:compact(v)for k,v in supplemental[s]['functions'].items()},raw_sha256=supplemental[s]['raw_sha256'],
                source=stamp(child_path),learned_permission_granted=False)for s in targets if s in supplemental],
            unresolved_authority=sorted(unknown),no_guessed_condition_defaults=True))
    return dict(schema='original325-entry-conditions-route-audit-v1',no_live_operations=True,
        scope='historical-original-resource-boundaries-not-current-offline-runtime-support',sources=before,
        definitions=len(rows),supplemental_definitions=len(supplemental),function_pointer_slots=sum(len(r['functions'])for r in rows.values()),expression_errors=[],roots=out,
        summary=dict(original_unsupported_baseline=len(out),historical_remaining_after_gaibang=78,classification=dict(Counter(r['classification']for r in out)),
            roots_with_original_CastSkill=[r['entry']for r in out if r['original_CastSkill']],
            missing_CastSkill_targets=sorted({s for r in out for s in r['missing_CastSkill_targets']})),
        limits=['An original null gate is not an original child dispatcher. No simultaneous all-child damage is added.',
            'Buff,LI,JI,deco,ground-relative height and labels are not evaluated from fake default false/zero.',
            '12 other XP gates are original;their child topology/animation timing/cost application still needs explicit reconstruction or more source.'])

def delivery_case(profile,spell,prepare=None):
    case=a.RouteCase(profile);plans=[]
    def quote(*args,**kwargs):
        plan=quote_player_attack(*args,**kwargs);plans.append(dict(skill=plan['skill_id'],resolved=plan['resolved_spell'],
            leaves=[h['skill_id']for h in plan['hits']],damage=plan['damage']));return plan
    try:
        if prepare is not None:case.route(prepare,1);case.clock.advance(.001)
        start=len(case.outputs);hp=case.r.boss['hp'][0]
        with patch('native_dungeon_runtime.quote_player_attack',side_effect=quote),patch('native_entry_runtime.quote_player_attack',side_effect=quote):
            case.route(spell,2);case.drain()
            # A seven-stage channel can emit its last original postponed
            # CHANT just before the old five-second audit cutoff. Finish the
            # already accepted source-owned sequence,not an injected child.
            entry=case.skills.entry_skills;deadline=case.clock()+60
            for _ in range(64):
                if not entry or not entry.pending:break
                due=max(case.clock(),entry.pending['next_at'])
                if due>deadline:break
                case.clock.advance(due-case.clock()+.00001)
                case.outputs.extend(case.r.accepted(case.skills.poll_replies()))
        data=catalog_from_profile(profile);packets=[p for p in case.outputs[start:]if len(p)>=24 and int.from_bytes(p[4:8],'big')==0x15f]
        visuals=[int.from_bytes(p[12:16],'big')for p in packets]
        candidates=sorted({s for s in visuals if positive(data['nodes'].get(str(s),{}))});covered={s for p in plans for s in p['leaves']}
        rejects=[dict(event=e,**v)for e,v in case.events if e in('dungeon_hit_rejected','dungeon_cast_rejected','skill_cast_restricted','unsupported_spell')]
        return dict(career=profile['id'],spell=spell,prepare=prepare,typed172=True,real_Skills=True,real_Runtime=True,
            visual_skills=visuals,positive_visual_ids=candidates,quotes=plans,quoted_leaf_ids=sorted(covered),
            positive_visual_unquoted=sorted(set(candidates)-covered),rejections=rejects,hp_delta=hp-case.r.boss['hp'][0],
            profile_unchanged=case.profile==case.initial_profile,entry_scheduler_bound_seconds=60)
    finally:case.close()
def delivery_audit():
    ps=a.load_profiles(130);a.fixture.RuntimeTests.setUpClass();sources=a.stamps();rows=[]
    for cid,p in ps.items():
        for spell in sorted(set(p['skills'])|set(p.get('script_casts',()))):
            rows.append(delivery_case(p,spell))
            prepare=None
            if cid==0 and spell in(18102001,18101501,18102201):prepare=18101001
            elif cid==5 and spell in(17104101,17104201,17104301):prepare=17104001
            elif cid==5 and spell in(17111101,17111201,17111301,17111401):prepare=17111001
            if prepare is not None:rows.append(delivery_case(p,spell,prepare))
    if a.stamps()!=sources:raise ValueError('Normal route source changed during delivery audit')
    return dict(schema='real-normal-route-positive-visual-delivery-audit-v1',no_live_operations=True,sources=sources,rows=rows,
        summary=dict(references=len(rows),prepared=sum(r['prepare']is not None for r in rows),
            unmatched_positive_visual=[dict(career=r['career'],spell=r['spell'],prepare=r['prepare'],ids=r['positive_visual_unquoted'])for r in rows if r['positive_visual_unquoted']],
            profile_mutations=sum(not r['profile_unchanged']for r in rows)),
        limits=['Mocked native positions,temporary real Stores;not a live keyboard/render test.',
            'Matching quoted leaf means the existing explicit offline aggregate already accounts for that coefficient;replaying its visual is not an extra hit.',
            'A positive packet rejected for original range/normal condition is recorded separately,not automatically a missing damage bug.'])
if __name__=='__main__':
    source=source_audit();(HERE/'entry_conditions_route_audit.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),encoding='utf8')
    delivery=delivery_audit();(HERE/'normal_skill_delivery_audit.json').write_text(json.dumps(delivery,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(conditions=source['summary'],delivery=delivery['summary']),ensure_ascii=False,indent=2))
