"""Read existing original captures; no live process or gameplay mutations.

Declared child vectors, accepted offline profile branches and original compiled
CastSkill operations are deliberately different kinds of edges. A candidate is
not authorization to execute every child or bypass its original status gates.
"""
from pathlib import Path
import hashlib,json,sys
from copy import deepcopy

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from career_profiles import load_profiles
from static.combat.skill_damage_sources import damage_source
from native_dungeon_damage import catalog_from_profile,_resolve,_reach,DamageRejected


def read(relative):
    return json.loads((ROOT/relative).read_text(encoding='utf-8-sig'))


def stamp(relative):
    p=ROOT/relative;b=p.read_bytes()
    return {'path':relative,'length':len(b),'sha256':hashlib.sha256(b).hexdigest()}


def direct(row):
    f=row['fields']
    return f['m_eLifeDamageType']>0 and any(f[x]>0 for x in (
        'm_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'))


def compile_edges(node):
    out=[]
    logic=node.get('functions',{}).get('LogicFunc',{})
    for i,f in enumerate(logic.get('frames',[])):
        for op in f.get('operations',[]):
            args={x['offset']:x.get('value') for x in op.get('operands',[])}
            target=args.get(40)
            if op.get('function')=='CastSkill' and isinstance(target,str) and target.isdecimal():
                out.append({'child':int(target),'kind':'original_compiled_CastSkill',
                    'frame':i,'conditions':f.get('conditions',[]),
                    'source_operand':args.get(8),'target_operand':args.get(24)})
    return out


def compact_function(fn):
    return [{'frame':f.get('index',i),
        'conditions':[{'operation':c.get('operation_name'),
            'arguments':[a.get('value') for a in c.get('arguments',[])]} for c in f.get('conditions',[])],
        'operations':[{'operation':c.get('operation_name'),
            'arguments':[a.get('value') for a in c.get('arguments',[])]} for c in f.get('operations',[])]}
        for i,f in enumerate(fn.get('frames',[]))]


def main():
    profiles=load_profiles()
    prior=read('static/combat/minimal_damage_action_plans.json')['nodes']
    sources=['static/careers/career_runtime_profiles.json','static/careers/career_skill_profiles.json',
        'static/careers/zhenwu_shadow_cast_resources.json','static/advanced_skills/runtime_skills.json',
        'static/combat/minimal_damage_action_plans.json','static/combat/all_dungeon_npc_skills.json',
        'static/advanced_skills/tracking_runtime_audit.json','static/advanced_skills/feique_phase_audit.json']
    # Supplement closure only with actual captured rows. Never derive IDs by arithmetic.
    supplementary=read('static/combat/all_dungeon_npc_skills.json')['resources']['rows']
    base={r['id']:r for r in supplementary}
    candidates=[];careers=[];all_nodes={}
    for career,profile in profiles.items():
        raw=dict(base);raw.update({r['id']:r for r in profile['resources']['rows']})
        nodes={int(k):deepcopy(v) for k,v in prior.items()}
        for sid,r in raw.items():
            if not isinstance(r.get('words'),list) or len(r['words'])<29:continue
            n=damage_source(r);n['declared_subskills']=r.get('subSkills',{}).get('values',[])
            n['selection']=r.get('selection');n['functions']=prior.get(str(sid),{}).get('functions',{})
            nodes[sid]=n
        all_nodes.update(nodes)
        roots=sorted(set(profile['skills'])|set(profile.get('script_casts',[])))
        names={int(k):v for k,v in profile.get('skill_names',{}).items()}
        branches=profile.get('branches',{})
        missing=[];zero=[];unresolved=[];found=[]
        for sid in roots:
            if sid not in nodes:missing.append(sid);continue
            n=nodes[sid]
            if direct(n):continue
            zero.append(sid);paths=[];gaps=[]
            def visit(cur,path):
                if cur in path or len(path)>=8:return
                row=nodes.get(cur)
                if row is None:gaps.append(cur);return
                if cur!=sid and direct(row):
                    paths.append({'damage_skill':cur,'path':path+[cur],
                        'fields':row['fields'],'has_logic':row['has_logic'],
                        'selection':row['selection']});return
                edges=[{'child':x,'kind':'original_declared_subSkills'} for x in row['declared_subskills']]
                edges+=compile_edges(row)
                b=branches.get(cur)
                if type(b) is int and not any(e['child']==b for e in edges):
                    edges.append({'child':b,'kind':'current_offline_profile_branch'})
                for e in edges:
                    before=len(paths);visit(e['child'],path+[cur])
                    for p in paths[before:]:p.setdefault('edges',[]).insert(0,e)
            visit(sid,[])
            if paths:
                candidate={'career':career,'career_name':profile['name'],'entry':sid,
                    'name':names.get(sid),'root_fields':n['fields'],
                    'root_behavior':n['behavior_id'],'root_has_logic':n['has_logic'],
                    'damage_paths':paths,'missing_children':sorted(set(gaps)),
                    'execution_status':'candidate_only_preserve_branch_timing_and_gates'}
                current=catalog_from_profile(profile)
                accepted=branches.get(sid)
                try:
                    leaves,notes=_resolve(sid,current,accepted,True,accepted_branch=accepted is not None)
                    candidate['current_resource_resolver']={'resolved_branch':accepted,
                        'damage_skills':[r['skill_id'] for r in leaves],'notes':notes,
                        'status':'has_coefficients' if leaves else 'non_damaging'}
                    if leaves:
                        candidate['current_resource_resolver']['reach_cm']=list(_reach(current['nodes'][str(sid)],leaves))
                except DamageRejected as exc:
                    candidate['current_resource_resolver']={'resolved_branch':accepted,
                        'status':'rejected','reason':exc.code}
                candidates.append(candidate);found.append(sid)
            elif n['has_logic']:unresolved.append(sid)
        careers.append({'career':career,'name':profile['name'],'learned_count':len(profile['skills']),
            'cast_reference_count':len(roots),'zero_direct':zero,'delegation_candidates':found,
            'zero_direct_logic_unresolved':unresolved,'missing_roots':missing})
    advanced=read('static/advanced_skills/runtime_skills.json')
    by={r['id']:r for r in advanced['rows']};statements={r['id']:r for r in advanced['statements']}
    feique=[]
    for sid in (17104001,17104101,17104201,17104301,17104404):
        r=by[sid];n=damage_source(r)
        n.update(selection=r['selection'],declared_subskills=r['subSkills']['values'],
            original_words=r['words'],original_functions={k:compact_function(v) for k,v in statements[sid]['functions'].items()
                if v.get('pointer')!='0x0'})
        feique.append(n)
    tracking=read('static/advanced_skills/tracking_runtime_audit.json')
    report={'schema':'original-player-delegated-damage-audit-v1','read_only':True,
        'sources':[stamp(p) for p in sources],
        'field_layout':{'type':'0x60:i32','flat':'0x64:i32','factor':'0x68:f32',
            'param':'0x6c:f32','gongli_factor':'0x70:f32',
            'reflection':'static/protocol/skill_resource_reflection_full.txt:49EAEFB..49EB4C5'},
        'careers':careers,'candidates':candidates,
        'feique':{'rows':feique,'original_capture':advanced['source'],
            'original_capture_sha256':advanced['source_sha256'],
            'behavior_capture':{'path':tracking['source'],'sha256':tracking['sha256']},
            'original_behavior_summaries':[r for r in tracking['behaviors'] if r['id'] in (171040,171043)],
            'no_target_behavior':read('static/advanced_skills/feique_phase_audit.json')['behavior'],
            'proved':['17104001 has no original declared children; Logic adds 171041 and1065, no CastSkill.',
                '17104101 and17104201 have zero damage coefficients;17104301 has nonzero original poison coefficients.',
                'All three followups require171041 through original NeedsStatusFunc;17104404 is separately gated.',
                'Damage expressions are exact original coefficients, not proof of authoritative full server formula.'],
            'not_proved':['Original server entry-to-landing dispatch/timing is absent from these captures.',
                'FallDown or other visual event is not a proof of CastSkill17104301.',
                'Declared child vector alone establishes neither mutual exclusion nor full execution timing.']},
        'summary':{'careers':len(careers),'zero_direct_with_proven_resource_descendants':len(candidates),
            'cast_references':sum(x['cast_reference_count'] for x in careers),
            'zero_direct_cast_references':sum(len(x['zero_direct']) for x in careers),
            'unresolved_zero_direct_logic_references':sum(len(x['zero_direct_logic_unresolved']) for x in careers),
            'candidate_entries':[x['entry'] for x in candidates],
            'current_resolver_rejections':[{'career':x['career'],'entry':x['entry'],
                'reason':x['current_resource_resolver']['reason']} for x in candidates
                if x['current_resource_resolver']['status']=='rejected']},
        'boundaries':['Current offline profile branches are labeled separately from original declared subSkills and compiled CastSkill.',
            'The local aggregate8 bound and variant_children_require_resolved_spell diagnostic do not prove original mutual exclusion;13400001 native topology remains unknown.',
            'Logic pointers without captured complete expressions remain unresolved; zero damage does not imply a bug or permission to add damage.',
            'The scan uses only currently captured metadata; missing hidden roots/children must be read from original resources before execution.',
            'No gameplay, process, production code or save was modified.']}
    out=HERE/'player_delegated_damage_audit.json'
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report['summary'],ensure_ascii=False))


if __name__=='__main__':main()
