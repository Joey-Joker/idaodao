"""Offline retained-artifact basic-attack audit; never opens a process.

Writes independent audit/normalized-old-material/fixed-capture-plan files only.
No production source, role save, game or feature flag is modified.
"""
from pathlib import Path
import copy,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
from native_entry_skills import resources
from static.learning.joint_condition_reader import FUNCTION_OFFSETS

BASIC_ROOTS=(18101001,16105001,15306001,13118001,14119001,17100001,11001001,
             12112001,19107001,20005001,11115001,11141018,11150001,11160001)
LEGACY_ROOTS=BASIC_ROOTS[:5]
SOURCES=('static/careers/career_runtime_profiles.json','static/careers/career_skill_profiles.json',
         'static/careers/SKILL_PROFILE_AUDIT.txt','static/careers/equipment_profiles.json',
         'static/skills/description_lua_audit.json','static/dungeons/runtime_20261031_091121/events.jsonl')

def read(name):return json.loads((CORE/name).read_text(encoding='utf8'))
def source(name):
    raw=(CORE/name).read_bytes();return dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def group(raw):
    return dict(type=struct.unpack_from('<i',raw,0x78)[0],id=struct.unpack_from('<i',raw,0x98)[0],
        sequence_number=struct.unpack_from('<i',raw,0x9c)[0],parameter=struct.unpack_from('<f',raw,0xa0)[0],
        raw_hex=raw[0x98:0xa4].hex(),parameter_unit=None)
def legacy_function(fn):
    """Preserve actual nulls and expose incomplete old argument capture."""
    if fn['pointer']=='0x0':return dict(pointer='0x0',null=True,frames=[],complete=True)
    frames=[];complete=True
    for old in fn.get('frames',[]):
        frame=dict(index=old['index'],raw=old['raw'])
        for name in('conditions','operations'):
            cells=[]
            for cell in old[name]:
                raw=bytes.fromhex(cell['raw']);begin,end,cap=struct.unpack_from('<QQQ',raw,0x10)
                if end<begin or (end-begin)%16 or cap<end:raise ValueError('Historical QS argument bounds')
                count=(end-begin)//16;payload=bytes.fromhex(cell.get('payload_raw',''));known={s['offset']:s.get('value')for s in cell.get('operand_strings',[])}
                arguments=[]
                for i in range(count):
                    arg=payload[i*16:i*16+16];flag=struct.unpack_from('<Q',arg)[0]if len(arg)==16 else None
                    captured=len(arg)==16 and i*16+8 in known and known[i*16+8]is not None
                    arguments.append(dict(index=i,flag=flag,value=known.get(i*16+8),raw=arg.hex()if len(arg)==16 else None,captured=captured))
                full=all(a['captured']for a in arguments);complete&=full
                cells.append(dict(operation_name=cell['operation_name'],raw=raw[:0x28].hex(),arguments=arguments,
                    argument_count_from_vector=count,complete=full,legacy_capture=copy.deepcopy(cell)))
            frame[name]=cells
        frames.append(frame)
    return dict(pointer=fn['pointer'],null=False,frames=frames,complete=complete,legacy_capture=copy.deepcopy(fn))

def build():
    profiles=read('static/careers/career_runtime_profiles.json')['profiles'];catalog=read('static/careers/career_skill_profiles.json')['careers']
    original={r['id']:r for r in profiles['5']['resources']['rows']}
    current=resources();compiled=current['rows'];tips={r['id']:r for r in read('static/skills/description_lua_audit.json')['rows']}
    documents=[json.loads(line)for line in(CORE/SOURCES[-1]).read_text('utf8').splitlines()]
    old=next(d['payload']['snapshot']for d in documents if d.get('payload',{}).get('snapshot',{}).get('statements'))
    old_skills={r['id']:r for r in old['skills']['rows']};old_statements={r['id']:r for r in old['statements']['rows']}
    wudu=[]
    for sid in(17100001,17100101,17100201,17100301):
        row=old_statements[sid];raw=bytes.fromhex(row['raw']);skill=old_skills[sid]
        if list(struct.unpack_from('<32I',raw))!=skill['words']or skill['definition']!=row['definition']:raise ValueError('Historical skill/statement mismatch')
        functions={name:legacy_function(row['functions'][name])for name in FUNCTION_OFFSETS}
        for name,off in FUNCTION_OFFSETS.items():
            if int(row['functions'][name]['pointer'],16)!=struct.unpack_from('<Q',raw,off)[0]:raise ValueError('Historical statement offset mismatch')
        wudu.append(dict(skill,raw_hex=raw.hex(),raw_size=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),cast_group=group(raw),
            functions=functions,compiled_complete=all(f['complete']for f in functions.values()),source=SOURCES[-1]))
    normalized={r['id']:r for r in wudu};rows=[];definitions={};legacy_ids=[]
    for cid,sid in enumerate(BASIC_ROOTS):
        career=catalog[cid];principal=next(s for s in career['principal_skills']if s['skill_id']==sid)
        row=original[sid];children=row['subSkills']['values'];members=[]
        for member in(sid,*children):
            source_row=compiled.get(member)or normalized.get(member);raw=bytes.fromhex(source_row.get('raw_hex',''))if source_row else b''
            old_functions=source_row.get('functions')if source_row else None
            members.append(dict(id=member,original=dict(original[member]),cast_group=group(raw)if len(raw)>=0xa4 else None,
                compiled_source='current_entry_resources'if member in compiled else SOURCES[-1]if member in normalized else None,
                compiled_complete=(source_row.get('compiled_complete',True)if source_row else False),
                function_summary={name:dict(null=fn.get('null',fn.get('pointer')=='0x0'),frames=len(fn.get('frames',[])),
                    operation_names=[o['operation_name']for fr in fn.get('frames',[])for o in fr.get('operations',[])])for name,fn in(old_functions or{}).items()}))
        if sid in LEGACY_ROOTS:
            for member in(sid,*children):
                if member not in legacy_ids:legacy_ids.append(member)
        rows.append(dict(career=cid,career_name=career['display_name'],root=sid,name=principal['name'],symbol=principal['symbol'],
            declared_children=children,tooltip=tips.get(sid),root_metadata_from_principal=True,members=members,
            current_entry_handled=sid in current['entries'],current_entry_mode=current['entries'].get(sid,{}).get('mode'),
            normal_press_sequence_proved_by_description=(sid in(18101001,16105001,15306001,13118001)),
            caution='Declared children can include variants;do not rotate every child blindly.'if sid==13118001 else
                    'Single-stage direct/strengthened reference;do not invent a three-stage chain.'if sid==14119001 else
                    'Exact native grouping and all stage gates must be retained;group parameter units/automatic dispatch unproved.'))
    assert len(legacy_ids)==18
    for sid in(*legacy_ids,17100001):
        row=original[sid]
        definitions[str(sid)]=dict(id=sid,group_at8=row['group_at8'],rank_byte=row['byte_at28'],behavior_id=row['behaviorID'],
            declared_children=row['subSkills']['values'],cast_group_type=row['words'][30],original_logic_function_null=row.get('logicFunction')=='0x0')
    manifest=dict(schema='fixed-original-basic-attack-conditions-v1',read_only=True,sources=[source(n)for n in SOURCES[:3]],
        roots=list(LEGACY_ROOTS)+[17100001],batches=[dict(name='legacy_basics',roots=list(LEGACY_ROOTS),skill_ids=legacy_ids),
        dict(name='wudu_precast',roots=[17100001],skill_ids=[17100001])],definitions=definitions,
        existing_material=dict(wudu_children_source=source(SOURCES[-1]),wudu_children=[17100101,17100201,17100301],
            root_precast_gap='Legacy IsHaveBuff vectors contain10 operands;old capture retained64B and first3 strings only.'),
        restrictions=['Fixed18+1 IDs only;not a runtime-computed scan or arbitrary address/ID reader.',
            'No condition evaluation,game/native call,input,MainPlayer/Portal/Store reads,loading,career switch or process writes.',
            'Original8 QS slots,raw0x238 and source atoms retained/rechecked;outer1MiB/10s bound.',
            'All19 original LogicFunc pointers were null in career runtime;unexpected changes are rejected,not expanded.'])
    findings=['Old explicit visual branches support only first basic stage in Wudang/Wudu/Gaibang;Huashan direct root also bypasses combo state.',
        'First six references are absent from current344-row compiled condition resource;last8 are present.',
        'Wudu root and three stages have retained448B rows;children have all8 originalnull callbacks and exactSN1/2/3.',
        'Wudu root PreCast two highlight-only frames are incompletely captured (condition vector10 args vs64B/first3strings).',
        'Basic roots are not uniformly COMBO_ENTRY:Shaolin/Yihua/Conglong are MULTI_ENTRY6 and stage MULTI7.',
        'Gaibang13118001 declares five children but original tooltip says3 presses;numbering/gates must select variants.',
        'Shenwei15306001 original text explicitly says2 presses;do not substitute18s CD five-hit15301001.',
        'Tangmen14119001 is direct strengthened milk-swallow reference;no declared children or3-press text.',
        'CastGroupParam units/terminal sentinels remain unproved;existingcombo_window is explicitoffline policy,not animation duration.',
        'Uniform.8s action hold is not original. Preserve originalCastType/CastLength and GCD values;release next basic input only after committed default phase.']
    report=dict(schema='retained-original-basic-attack-audit-v1',no_live_operations=True,no_production_changes=True,
        evidence_type='retained native rows/compiled-expressions/tooltips plus local source inspection;not REA tool Evidence',
        sources=[source(n)for n in SOURCES],rows=rows,findings=findings,
        unknown=['Actual authoritative combo window units and move-cancel/held-key auto-repeat policy are not established by these records.',
            'Tangmen normal unstrengthened NewbieAward ID14117001 is not in the current588-row principal runtime capture;do not invent its metadata.'])
    return report,dict(schema='retained-wudu-basic-material-v1',source=source(SOURCES[-1]),rows=wudu,
        complete_stage_ids=[r['id']for r in wudu if r['compiled_complete']],incomplete_root_ids=[r['id']for r in wudu if not r['compiled_complete']]),manifest

def main():
    report,wudu,manifest=build()
    for name,value in(('basic_attack_catalog_audit_20261102.json',report),('basic_attack_wudu_retained_material.json',wudu),('basic_attack_condition_manifest.json',manifest)):
        (HERE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['Basic attacks:offline retained-source audit,2026-11-02.','No live/native/UI/save/production changes.','']
    lines.extend(report['findings']);lines.append('')
    for row in report['rows']:
        lines.append(f"{row['career']} {row['career_name']} {row['root']} {row['name']}: declared={row['declared_children']}; compiled={[m['id']for m in row['members']if m['compiled_complete']]}")
    lines.extend(['','Still unknown:',*report['unknown']])
    (HERE/'basic_attack_catalog_audit_20261102.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps(dict(careers=len(report['rows']),batches={b['name']:len(b['skill_ids'])for b in manifest['batches']},
        normalized_wudu_complete=wudu['complete_stage_ids'],manifest_sha256=hashlib.sha256((HERE/'basic_attack_condition_manifest.json').read_bytes()).hexdigest()),ensure_ascii=False))

if __name__=='__main__':main()
