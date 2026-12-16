"""Original raw skill merge and conservative, explicitly offline attack choices."""
from pathlib import Path
import argparse,collections,copy,hashlib,json,math,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
from native_dungeon_damage import _raw_node,_reach,DamageRejected
CAPTURE=HERE/'all_dungeon_skills_runtime_20261101_010200.json'
CONTENT=CORE/'static/dungeons/all_offline_content.json'
POLICY='offline-all-resolved-direct-npc-attacks-v1'

def evidence(path):
    path=path.resolve()
    raw=path.read_bytes();return dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest(),length=len(raw))

def usable(row):
    if str(row.get('logicFunction','0x0'))!='0x0':return None,'unparsed_compiled_Logic_not_a_direct_attack'
    node=_raw_node(row)
    if node is None:return None,'incomplete_original_fields'
    fields=node['fields']
    if not 1<=fields['m_eLifeDamageType']<=15 or not any(fields[k]>0 for k in ('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor')):return None,'no_positive_original_damage_coefficients'
    if not all(math.isfinite(fields[k]) and fields[k]>=0 for k in ('m_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor')):return None,'invalid_original_damage_coefficients'
    if type(row.get('behaviorID')) is not int or row['behaviorID']<=0:return None,'no_original_animation_behavior'
    if row.get('selection',{}).get('identity')!=0:return None,'selection_identity_not_verified_for_single_hostile_target'
    try:minimum,maximum=_reach(node,[dict(node=node)])
    except DamageRejected as e:return None,e.code
    cd=row.get('cdLength')
    if type(cd) not in (int,float) or not math.isfinite(cd) or not 0<=cd<=86400000:return None,'invalid_original_cooldown'
    return dict(skill_id=row['id'],behavior_id=row['behaviorID'],minimum_range=minimum,maximum_range=maximum,
        cooldown_ms=int(math.ceil(cd)),original_cooldown_ms=cd,cost_mp=row.get('costMP'),fields=fields,
        selection=copy.deepcopy(row['selection']),source_kind='original_AI_literal_direct_coefficients',
        precast_function_not_executed=str(row.get('preCastFunction','0x0'))!='0x0',
        scope='Only original direct coefficients/behavior/range; offline arithmetic/targeting/scheduler, no original cast eligibility or buff execution claim'),None

def build(extra_captures=()):
    rows={};capture_sources=[];requested=set()
    for path in (CAPTURE,*map(Path,extra_captures)):
        raw=path.read_bytes();source=json.loads(raw)
        if source.get('read_only') is not True or source.get('method')!='ReadProcessMemory' or source['snapshot_meta'].get('truncated') or source['snapshot_meta'].get('missing'):raise ValueError('incomplete/unowned raw skill source')
        checksum=path.with_suffix('.sha256.json')
        if checksum.exists() and json.loads(checksum.read_bytes())['sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('raw capture hash changed')
        if len({r['id'] for r in source['rows']})!=len(source['rows']):raise ValueError('duplicate original skill rows')
        rows.update({r['id']:r for r in source['rows']});requested.update(source['snapshot_meta']['requested']);capture_sources.append(evidence(path))
    for sid,row in rows.items():
        blob=bytes.fromhex(row['raw_hex'])
        if len(blob)!=0x1a4 or row['raw_size']!=len(blob) or row['raw_sha256']!=hashlib.sha256(blob).hexdigest() or struct.unpack_from('<I',blob)[0]!=sid:raise ValueError('raw definition identity/hash mismatch')
    fallback,why=usable(rows[62105])
    if why:raise ValueError('fallback original basic attack unavailable')
    content=json.loads(CONTENT.read_bytes());members=[];missing=set();selected=set();excluded=collections.Counter()
    for map_id,area in content['maps'].items():
        for boss in area['bosses']:
            safe=[];rejected=[]
            for sid in dict.fromkeys(boss['skills']):
                selected.add(sid)
                if sid not in rows:missing.add(sid);rejected.append(dict(skill_id=sid,reason='original_skill_row_missing'));continue
                attack,reason=usable(rows[sid])
                if reason:rejected.append(dict(skill_id=sid,reason=reason));excluded[reason]+=1
                else:safe.append(attack)
            preferred=boss.get('basic_skill') or boss.get('basic_attack_skill')
            safe.sort(key=lambda r:(r['skill_id']!=preferred,r['cooldown_ms'] if r['cooldown_ms']>0 else 2500,r['minimum_range'],r['skill_id']))
            substitute=None
            if not safe:
                substitute=copy.deepcopy(fallback);substitute.update(source_kind='offline_cross_template_basic_fallback',source_template_id=10105649,
                    difference='No safely resolved original AI direct attack; explicitly reuse original Xiejin62105 parameters with this NPC own original stats. Not its recovered original move.')
            choices=safe or [substitute]
            members.append(dict(map_id=int(map_id),boss_id=boss['boss_id'],ui_boss_id=boss.get('ui_boss_id'),template_id=boss['template_id'],name=boss['name'],
                original_ai_id=int(boss['original_definition']['attributes'].get('dwFightingAI',0)),
                original_skill_literals=list(boss['skills']),safe_direct_attacks=safe,rejected_original_skills=rejected,
                offline_fallback=substitute,recommended_skill_id=choices[0]['skill_id'],
                recommendation_policy='Prefer explicit original basic; otherwise lowest positive original CD, then minimum range and ID. This ordering is offline, not original AI priority.'))
    return dict(schema='all-original-dungeon-npc-skill-capture',version=1,policy=POLICY,read_only=True,
        requested=sorted(requested),selected_requested=sorted(selected),resources=dict(rows=[copy.deepcopy(rows[k]) for k in sorted(rows)]),
        missing=sorted(missing),selected_complete=not missing,complete_requested=True,sources=[*capture_sources,evidence(CONTENT)],session=source['session'],
        recommendations=members,summary=dict(raw_rows=len(rows),selected_skills=len(selected),encounters=len(members),
            original_direct_encounters=sum(bool(m['safe_direct_attacks']) for m in members),offline_fallback_encounters=sum(m['offline_fallback'] is not None for m in members),missing_selected_skills=len(missing),excluded_reasons=dict(excluded)),
        boundaries=['Never execute raw compiled function pointers; conditional/dynamic child Logic remains unparsed and excluded from recommendations.',
            'PreCast effects and original eligibility are not executed. Original row/function pointers and raw bytes retained as evidence.',
            'Declared child closure captured, but its vector is not treated as a damage hit list or arbitrary phase selector.',
            'Each recommended direct cast yields one explicitly offline coefficient-based hit; official damage engine/scheduler not recovered.'])

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--capture',action='append',default=[]);args=parser.parse_args()
    d=build(args.capture);p=HERE/'all_dungeon_npc_skills.json';p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    if d['missing']:
        resume=dict(schema='all-original-dungeon-skill-requests',version=1,read_only=True,
            source=dict(path=str(CONTENT.relative_to(HERE.parent)),sha256=hashlib.sha256(CONTENT.read_bytes()).hexdigest()),
            skill_ids=d['missing'],scope='Only exact selected235-member original AI literals missing from current FullSkill capture')
        (HERE/'all_selected_skill_resume_request.json').write_text(json.dumps(resume,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(p),summary=d['summary']),ensure_ascii=False))
