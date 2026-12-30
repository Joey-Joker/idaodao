"""Retained files only. Never invokes game or Store writer."""
from pathlib import Path
import hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from native_entry_skills import resources,fields
from world_mob_targeting import decode_geometry
from static.combat.wudu_xp_area_candidate import ROOT,LEAVES,POLICY
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def line(path,needle):
    return next((i for i,s in enumerate(path.read_text(encoding='utf8').splitlines(),1)if needle in s),None)
data=resources();session='97ee5dbdee424130bfc03c0e3d2b8a7d'
log=CORE/'offline_sessions'/(session+'.server.jsonl');rows=[]
for raw in log.open(encoding='utf8'):
    try:r=json.loads(raw)
    except ValueError:continue
    if r.get('spell_id')==ROOT or r.get('spell')==ROOT or r.get('root')==ROOT:rows.append(r)
source=CORE/'native_entry_world.py'
report=dict(schema='wudu-xp-world-readonly-audit-v1',date='2026-11-02',session=session,
    live_operations=False,production_changes=False,log_sha256=sha(log),
    observed_log_rows=rows,
    conclusion='Unselected world XP consumes500 and commits8 visual phases but cannot hit: adapter only quotes when context.target is nonzero.',
    source=dict(path=str(source),sha256=sha(source),
        target_gate_line=line(source,"if reason is None and context['target']and damaging(row)"),
        snapshot_selected_only_line=line(source,"target=request.get('target')or 0")),
    geometry_source_hashes=data['sources'],
    original_leaves=[dict(id=s,damage=fields(data['rows'][s]),geometry=decode_geometry(data['rows'][s]['raw_hex']))for s in [ROOT,*LEAVES]],
    native_enum_evidence=dict(path=str(CORE/'static/protocol/skill_resource_reflection_full.txt'),
        methods={'0x49ecadd':'SM_AREA_ORIENT=2'},models={'0x49ecde4':'SMT_ROUND=2','0x49ece0b':'SMT_SECTOR=3'},direction={'0x49ed0b0':'SD_CAMERA=2'}),
    distinction='Prior private-boss kill proves one selected private path only; not this unselected world path.',
    candidate=dict(path='static/combat/wudu_xp_area_candidate.py',policy=POLICY,
        exact_original_fields=True,official_collision_formula=False,
        offline_interpretation=['Center-point round radius800','Final round center offset300 along CAMERA','Angle180 retained; model remains ROUND, no invented sector','Conservative absZ<=300 plus existing physical3D scalar reach','No new targets beyond original cast RID/generation lock; all current hostile/visible/alive checks retained'],
        tests='9 isolated fixture tests pass; no real save or process write',
        unresolved='Full official collision/body-radius/height semantics and native offset math not established by saved code; reconstruction labeled explicitly.'),
    integration_requirements=['Authenticate exact e.issued default phase before quote','Area snapshot must not bind/cancel on selected target or dead first monster','Keep original request unchanged; selected service must not redirect area','One cost per root; phase receipt plus independent per-RID CAS receipts','Encode all targets before any install; no Store writes required for public mobHP','Do not cancel whole XP sequence merely because one area target dies'])
out=Path(__file__).with_name('wudu_xp_world_audit_20261102.json');out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(out,sha(out))
