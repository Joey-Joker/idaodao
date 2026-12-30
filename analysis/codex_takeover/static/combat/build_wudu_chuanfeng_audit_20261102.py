"""Bounded disk-source extraction; no game/Store/process actions."""
from pathlib import Path
import json,hashlib,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_common_skills import material
from career_profiles import load_profiles
from static.combat.wudu_chuanfeng_candidate import original_mapping
SOURCE=CORE/'static/cultivation/runtime_20261101_004626/events.jsonl'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compact(function):
    return [dict(conditions=[[c['operation_name'],[a['value']for a in c.get('arguments',[])]]for c in f.get('conditions',[])],
        operations=[[c['operation_name'],[a['value']for a in c.get('arguments',[])]]for c in f.get('operations',[])])for f in function.get('frames',[])]
snap=next(d['payload']['snapshot']for line in SOURCE.open(encoding='utf8-sig')if(d:=json.loads(line)).get('payload',{}).get('kind')=='wudu_regeneration_resources')
rows=snap['wudu_buff_domain']['actual_rows_data']
producers=[]
for row in rows:
    for name,fn in row['functions'].items():
        for frame in compact(fn):
            for op in frame['operations']:
                if op[0]=='AddBuff'and '171084'in op[1]:producers.append(dict(buff=row['id'],callback=name,frame=frame))
skill_audit=CORE/'static/advanced_skills/wudu_shenlou_runtime_audit.json'
skill=next(r for r in json.loads(skill_audit.read_bytes())['skill_statements']if r['id']==17130801)
buffs=[]
for r in rows:
    if r['id']in(171080,171081,171083,171084,171085,171308):
        buffs.append(dict(id=r['id'],name=r['name'],description=r['description'],group=r['group'],
            functions={k:compact(f)for k,f in r['functions'].items()if f.get('frames')}))
common=[]
for sid in range(1107001,1107009):
    r=material()['rows'][sid]
    common.append(dict(id=sid,behavior=r['behaviorID'],functions={k:compact(f)for k,f in r['functions'].items()if f.get('frames')}))
def line(p,s):return next((i for i,t in enumerate(p.read_text(encoding='utf8').splitlines(),1)if s in t),None)
profile=load_profiles(130)[5];known={r['id']:r for r in profile['resources']['rows']}
report=dict(schema='wudu-chuanfeng-static-audit-v1',date='2026-11-02',no_live_operations=True,no_production_changes=True,
    source=dict(path=str(SOURCE),sha256=sha(SOURCE),actual_buff_rows=len(rows),callbacks=9*len(rows)),
    passive=skill,learned130=17130801 in profile['skills'],buffs=buffs,roll_original_functions=common,
    original_behavior_mapping=original_mapping(),
    bounded_marker_producer_search=dict(scope='all119captured Wudu Buff rows, all9callbacks each',addbuff171084_matches=producers,
        behavior_scope='004626 only retained behaviors5520/171030/171043;171191..194 behavior bodies are not retained there'),
    current_missing_links=[
        dict(file='native_common_skills.py',line=line(CORE/'native_common_skills.py',"interesting={op['operation_name']"),
            finding='apply_skill_out executes only DestructBuff/BlockEvent, not original171084 ChangeSkillBehavior'),
        dict(finding='No owned successful melee-hit to171084 producer exists in current reviewed Wudu/Entry/world/dungeon effects; passive skill callback itself is null')],
    cautions=[
        'Skill17130801 and Buff171308 are different domains; Buff171308 is Shenlou rank8, not Chuanfeng.',
        '171083 SkillOut Category39 grants171080 forward-dash marker1100ms; not proof of melee-hit to171084.',
        'No need to gift/relearn17130801 to130Wudu; already in actual profile.skills.',
        'Generic Category1 values observed on171001/171021 do not alone prove a canonical melee semantic enum.',
        'Native model/collision, hit-vs-damage-zero semantics, complete passive activation server route and exact fast animation durations remain unknown.'],
    proposed_minimal_reconstruction=dict(original_tooltip_seconds=3,require_learned=17130801,
        trigger='Only an authenticated successful actual melee hit on current hostile within valid scene; not cast request, whiff, blocked cast, range reject, UI selection or timer.',
        effect='Own171084 for3seconds; original Common cost exemption and one ClearBuff consumption remain intact.',
        classification='Prefer explicitly audited actual leaf IDs with source-supported melee semantics, not all skills/range-only guess.',
        persistent_state='None: scene transient, clear on role/scene/death change; no login grant or Store addition.',
        status='Missing authoritative server producer; proposed integration is explicitly offline reconstruction, not recovered OnLearn callback.'),
    candidate=dict(path='static/combat/wudu_chuanfeng_candidate.py',grants_marker=False,tests=4,
        semantics='Uses pre-Logic171084 ledger to preserve exact original eight-ID/four-DEFAULT-behavior projection; cost/refund/duration/distance/learning unchanged.'))
out=Path(__file__).with_name('wudu_chuanfeng_audit_20261102.json');out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(out,sha(out))
