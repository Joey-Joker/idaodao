from pathlib import Path
import ast,hashlib,inspect,json,sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[2]
sys.path.insert(0,str(BASE))
import literal_skill_books as literal

ROOTS=(20200709,20200714,20162407,20182872,20200902,20200914,20201813,20201814,20201815,20201826)

def cells(frame):
    return {key:[dict(name=o['operation_name'],arguments=[a['value']for a in o['arguments']])for o in frame[key]]for key in('conditions','operations')}

def main():
    material=literal.material();buffs=literal.buff_material();rows={sid:material['rows'][sid]for sid in ROOTS}
    selected_buffs={int(o['arguments'][2]['value'])for row in rows.values()for fn in row['functions'].values()for frame in fn['frames']for o in frame['operations']if o['operation_name']=='AddBuff'}
    assert selected_buffs=={400690,402237,402238,402239,402240}
    behavior_ids={row['behaviorID']for row in rows.values()if row['behaviorID']}
    behavior_ids|={int(o['arguments'][0]['value'])for row in rows.values()for fn in row['functions'].values()for frame in fn['frames']for o in frame['operations']if o['operation_name']=='ChangeSkillBehavior'}
    behavior_ids|={buffs[b]['behavior']for b in selected_buffs}
    assert 20200717 in behavior_ids and 20200718 in behavior_ids
    source_paths=[Path(inspect.getfile(literal)),literal.CAPTURE,literal.BUFF_CAPTURE,literal.CATEGORY_CAPTURE,literal.TEMP_SKILL_CAPTURE,literal.TEMP_BUFF_CAPTURE,literal.TEMP_CATEGORY_CAPTURE,literal.WEAR_CAPTURE,literal.WEAR_BUFF_CAPTURE,literal.WEAR_CATEGORY_CAPTURE]
    sources=[]
    for p in source_paths:
        raw=p.read_bytes();sources.append(dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    profile=dict(id=1,_literal_book_skills=list(ROOTS))
    before=literal.entry_resources(profile)
    # Exercise only the existing compiler with one isolated admission-set change.
    # This does not install or execute a condition implementation or edit production.
    node=ast.parse(inspect.getsource(literal.entry_resources))
    conditions=next(x for x in ast.walk(node)if isinstance(x,ast.Assign)and any(isinstance(t,ast.Name)and t.id=='conditions'for t in x.targets))
    conditions.value.elts.append(ast.Constant('CheckBoundingCylinder'))
    namespace=dict(literal.__dict__)
    exec(compile(ast.fix_missing_locations(node),'<isolated-cylinder-admission-audit>','exec'),namespace)
    after=namespace['entry_resources'](profile)
    captures=('25051243a1b0468d81948f9f9adbfe31_fashion_stop_behaviors_v2.json','25051243a1b0468d81948f9f9adbfe31_pendant_buff_behaviors_v2.json','73160853deca42f893023adfb675f924_agua_behaviors_v2.json','2c0ffc0eb77f4df09ddf92e2c8b497b7_starlight_family_behaviors_v2.json','6d2f68035bf141a1adf3f19b898ac37f_white_egret_resources.json')
    capture_inventory=[]
    for name in captures:
        p=HERE/name;raw=p.read_bytes();d=json.loads(raw)
        found=[]
        def walk(v,path):
            if isinstance(v,dict):
                for k,a in v.items():
                    if k in('behavior','behaviorID','id')and type(a)is int and a in behavior_ids:found.append(dict(path=path+[k],value=a))
                    if isinstance(a,(dict,list)):walk(a,path+[k])
            elif isinstance(v,list):
                for i,a in enumerate(v):walk(a,path+[i])
        walk(d,[])
        capture_inventory.append(dict(path=str(p),sha256=hashlib.sha256(raw).hexdigest(),matching_identifiers=found))
    summary={sid:dict(behavior=r['behaviorID'],cast_type=r['words'][21],cast_word22=r['words'][22],cast_length_ms=r['words'][23],selection=r['selection'],functions={name:[cells(f)for f in fn['frames']]for name,fn in r['functions'].items()if fn['frames']})for sid,r in rows.items()}
    buff_summary={b:dict(behavior=buffs[b]['behavior'],group=buffs[b]['group'],param=buffs[b]['param'],all_categories=buffs[b]['all_categories'],visual_validator_result=literal._visual_buff(b,learning=True),functions={name:[cells(f)for f in fn['frames']]for name,fn in buffs[b]['functions'].items()if fn['frames']})for b in sorted(selected_buffs)}
    result=dict(schema='original-fixed-cylinder-self-action-closure-audit-v1',method='Existing retained fixed raw skill/Buff captures only; isolated AST admission check. No RPM/native invocation, resource loading, grant, restart or production edit.',sources=sources,roots=summary,buffs=buff_summary,raw_rows=rows,raw_buffs={b:buffs[b]for b in sorted(selected_buffs)},
        books={b:row for b,row in material['books'].items()if set(row['learns'])&set(ROOTS)},
        compiler_check=dict(current_entries=sorted(before['entries']),with_only_CheckBoundingCylinder_in_condition_admission=sorted(after['entries']),boundary='Admission is not a condition evaluator or proof of full presentation/exit safety.'),retained_specific_behavior_captures_checked=capture_inventory,needed_behavior_ids=sorted(behavior_ids),
        conclusions=[
            'Six priority roots 20200709/20200714/20162407/20182872/20200902/20200914 have castType0 and self method5/identity4. No CastSkill, summoned actor or LearnSkill closure is required by their QS.',
            '20200709 展裳: behavior20200709; Battle block; cylinder(300,0,0.4,0). 20162407 揽月: behavior20162021; Battle/map260003 block; cylinder(350,1506,0.4,0). 20200902 执今世: behavior20200861; cylinder(150,500,0.2,0). 20200914 千家愿: behavior20200915; same cylinder.',
            '20200714 司命舞: default behavior20200714; Female changes to behavior20200717/ST_DEFAULT, Loli to20200718/ST_DEFAULT. These two numbers are behavior IDs, not missing child skills. Root CT_INSTANT0; original QS does not request CHANT or START for these overrides.',
            '20182872 独舞: behavior20182871; cylinder(240,500,0.2,0). AddBuff400690 for Male23230/Female26400/Loli26100 (existing original AddBuff duration domain). Buff400690 behavior400624, param0/categories[0], all nine QS functions null; no Persist or exit callback dependency.',
            '20201813 茶戏 root has behavior0 and adds402240+402237 at persist0. Tea book2020338 also learns20201814/15/26.14 clears402237 then adds402238;15 clears402238 then adds402239, all persist0. Buff402237/238/239 all nine functions null, each same-ID behavior.',
            '402240 Persist applies StatusInteraction1 and StatusBind1. SkillOut destructs for every skill except20201814/15; BuffIn1012/3101/12080 destructs. This existing QS form passes current visual validator, but that validator does not prove behavior cleanup.',
            '20201826 has InterruptSkill(EventSource) then ClearBuff402240, requires402240 and has behavior20201491. Current literal Entry allowlist rejects InterruptSkill, while the only existing special common InterruptSkill bypass is exact1103200. Exit QS does not clear402237/238/239.',
            'The five checked dedicated retained behavior captures contain none of these requested behavior IDs. DEFAULT event inventories, finite/loop durations and native Buff teardown side effects for this family remain unverified; CT_INSTANT/ST_DEFAULT do not by themselves establish what events are present.'
        ],recommendation=dict(priority='Admit the six priority roots once the existing CheckBoundingCylinder evaluator is narrowly wired and their original behavior availability is confirmed. 独舞 needs no new Buff QS implementation; preserve native behavior400624 and original duration.',tea='Defer complete tea release until fixed behavior402237/238/239/240 teardown and20201491 are verified, and exact20201826 InterruptSkill is handled transactionally. Do not invent extra sibling-Buff ClearBuff as recovered original semantics.',minimal_missing_original_inventory=dict(skill_behaviors=[20162021,20182871,20200709,20200714,20200717,20200718,20200861,20200915,20201491],buff_behaviors=[400624,402237,402238,402239,402240])))
    out=HERE/'cylinder_self_action_closures_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with out.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('\n\n'.join(result['conclusions'])+'\n\nJSON SHA256 '+hashlib.sha256(out.read_bytes()).hexdigest()+'\n')
    print(json.dumps(dict(file=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),compiler=result['compiler_check'],needed_behavior_ids=sorted(behavior_ids),behavior_hits=sum(len(c['matching_identifiers'])for c in capture_inventory)),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
