from pathlib import Path
import ast,copy,hashlib,json,struct

HERE=Path(__file__).resolve().parent
CODE=HERE.parents[2]
OUT=HERE/'youyu_source_cast_original_contract_20261112.json'
IDS=(20201198,20201199,20201200,20201204)
BUFFS=(401273,401274,401276,401277,401279,401280)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def ref(path):
    raw=path.read_bytes()
    return dict(path=str(path.resolve()),bytes=len(raw),sha256=sha(raw))

def main():
    source=HERE/'youyu_duet_follow_native_facts_20261112.json'
    assert ref(source)['sha256']=='69e4c67094b5e93066f12e3f8f0caeb0a41f7920d0f21ff87e215bdf7e56849c'
    data=json.loads(source.read_bytes())
    captures={name:json.loads((HERE/name).read_bytes())for name in(
        'ecf7116d434d4b1eb65593a35afe7236_books_skills.json',
        '236576dce2314172a51f36a00cf33a63_buff_skills.json')}
    cooldowns={};capture_sources=[]
    for name,capture in captures.items():
        capture_sources.append(ref(HERE/name))
        for row in capture['conditions']['cooldowns']['rows']:
            if row['id']in IDS and row['id']not in cooldowns:
                cooldowns[row['id']]=dict(source=name,json_pointer='/conditions/cooldowns/rows',original=copy.deepcopy(row))
    skills={};metadata={}
    for sid in IDS:
        row=copy.deepcopy(data['raw_skills'][str(sid)]);raw=bytes.fromhex(row['raw_hex'])
        assert sha(raw)==row['raw_sha256'] and len(raw)==568
        assert row['costMP']==0 and row['cdCheckType']==2 and row['noCDCount']==0
        assert not row['subSkills']['values']
        assert not row['functions']['CostExtraFunc']['frames'] and not row['functions']['NeedsCostExtraFunc']['frames']
        casts=[dict(callback=fn,frame=f['index'],operation=op)for fn,cb in row['functions'].items()for f in cb['frames']for op in f['operations']if op['operation_name']=='CastSkill']
        assert not casts
        cd=cooldowns[sid]['original']
        assert cd['cd_id']==sid and cd['native_cd_ms']==int(row['cdLength'])
        assert cd['groups']==[dict(id=0,duration_ms=0.0,factor=0.0)]
        assert row['words'][11:15]==[0,0,0,0]
        skills[str(sid)]=row
        metadata[str(sid)]=dict(id=sid,group=row['group_at8'],costMP=row['costMP'],cdCheckType=row['cdCheckType'],
            cdLength=row['cdLength'],cd_id=cd['cd_id'],native_cd_ms=cd['native_cd_ms'],coldtime_share_evidence=copy.deepcopy(cd['groups']),
            behaviorID=row['behaviorID'],selection=copy.deepcopy(row['selection']),fixed_categories=row['words'][11:15],
            additional_categories_captured='additional_categories'in row,additional_categories=row.get('additional_categories'),
            raw_category_vector_at_10=dict(begin=hex(struct.unpack_from('<Q',raw,0x10)[0]),end=hex(struct.unpack_from('<Q',raw,0x18)[0]),capacity=hex(struct.unpack_from('<Q',raw,0x20)[0])),
            raw_134_u32=struct.unpack_from('<I',raw,0x134)[0],need_not_learn_byte_3d=raw[0x3d],passive_byte_3e=raw[0x3e],duet_interact_byte_49=raw[0x49],
            raw_cast_type_word21=row['words'][21],raw_cast_length_word23=row['words'][23],casts=casts,
            callback_frame_counts={name:len(cb['frames'])for name,cb in row['functions'].items()})
    callbacks={str(bid):dict(id=bid,group=data['raw_buffs'][str(bid)]['group'],behavior=data['raw_buffs'][str(bid)]['behavior'],
        raw_hex=data['raw_buffs'][str(bid)]['raw_hex'],raw_sha256=data['raw_buffs'][str(bid)]['raw_sha256'],
        SkillOutFunc=copy.deepcopy(data['raw_buffs'][str(bid)]['functions']['SkillOutFunc']))for bid in BUFFS}
    code_refs=[]
    specs=[('native_entry_skills.py',{'check','operations','plan','_description_legacy_plan'}),
        ('literal_skill_books.py',{'before_cast','outgoing'}),('native_common_skills.py',{'_event_predicate'}),
        ('native_shenbing_advanced.py',{'entry_categories'}),('native_skill_cooldowns.py',{'binding','build_skill_cooldown'}),
        ('native_entry_runtime.py',{'_metadata'}),('static/combat/skill_cd_binding_reader.py',{'read_skill_cd_bindings'})]
    for name,wanted in specs:
        path=CODE/name;raw=path.read_bytes();lines=raw.decode('utf8').splitlines();tree=ast.parse(raw.decode('utf8'));functions=[]
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))and node.name in wanted:
                text='\n'.join(lines[node.lineno-1:node.end_lineno])+'\n'
                functions.append(dict(name=node.name,line=node.lineno,end_line=node.end_lineno,sha256=sha(text.encode()),source=text))
        code_refs.append(dict(**ref(path),functions=functions))
    behavior_source=HERE/'youyu_fixed_original_behavior_records_20261112.json'
    behavior=next(r for r in json.loads(behavior_source.read_bytes())['rows']if r['id']==20201002)
    reflection_path=CODE/'static/protocol/skill_resource_reflection_full.txt'
    all_lines=reflection_path.read_text(encoding='utf8').splitlines()
    reflection=[]
    for start,end in((0x49e9b80,0x49e9fb7),(0x49ee2ac,0x49ee7b2)):
        chosen=[]
        for line in all_lines:
            head=line.split(' ',1)[0]
            try:address=int(head,16)
            except ValueError:continue
            if start<=address<end:chosen.append(line)
        text='\n'.join(chosen)+'\n'
        reflection.append(dict(start=hex(start),end_exclusive=hex(end),sha256=sha(text.encode()),original_assembly=text))
    facts=dict(
        schema='original-youyu-source-cast-contract-v1',
        method='Pure static reads of fixed retained original rows and existing implementation source. No production/test changes, Entry/quote invocation, real Store/actor writes, RPM, native invocation, client action/restart or REA setup.',
        original_source=ref(source),capture_sources=capture_sources,
        related_sources=[ref(HERE/name)for name in('youyu_fixed_behavior_facts_20261112.json','youyu_15f_participant_facts_20261112.json','youyu_solo_dynamic_permission_facts_20261112.json','youyu_speed_original_closure_20261112.json')],
        complete_original_skill_rows=skills,metadata=metadata,exact_derived_cooldown_rows={str(k):v for k,v in cooldowns.items()},
        original_skillout_callbacks=callbacks,complete_root199_behavior=behavior,behavior_source=ref(behavior_source),
        original_reflection=dict(source=ref(reflection_path),spans=reflection),implementation_read_snapshot=code_refs,
        source_plan_invariants=[
            'All four original roots have costMP0, empty CostExtra/NeedsCostExtra and no CastSkill in any callback, and empty subSkills. Source admission must still run NeedsStatus/SelectPosition/PreCast and the ordinary accepted-cast lifecycle; zero Mana does not turn a request into a free-standing Buff write.',
            'Derived cache proves four distinct cooldown IDs equal to each root:198=20000ms,199=3000ms,200=3000ms,204=10000ms. All contain only group0 duration0/factor0. There is no199/200 common cdID or nonzero shared GCD in these captured rows. Do not alias them by family or equal duration.',
            'The named ColdTime source table/share row is not separately recovered. The complete captured World+22A8 derived cache rows and FullSkill fields are preserved; raw+134 is0 but is not relabeled as a share field.',
            '199 is selected-target method0, view connectivity1, point model1, identity8, distanceMax100, cooperatorType0. Original duet flag+49=1 rejects own RID independently of identity8. 200 is self method5/identity4, cooperatorType0. Their exact full selection fields are above; a fixed room or peer snapshot must not silently convert199 into self selection.',
            '199 root behavior20201002 is present, with exactly one original DEFAULT element and strike m_fTime183.0/m_eStrikeType0. It has enabled AdjustPos/AdjustDir, not conventional animation or a server CastSkill callback. Preserve the root visual;183.0 is not promoted here to a183ms server Logic timer. Other three roots have behavior0.',
            'All four have m_bNeedNotLearn(+3D)=0 and m_bPassive(+3E)=0. Existing effective learned/group permissions must be honored; these flags do not impose permanent book ownership. DynamicSkill alone has no Learn/Forget call, as the separate retained permission report establishes.',
            'Every six-family old Buff has SkillOut Category1!=9 -> DestructBuff. Every four-family root has fixed Category1=0, so this DestructBuff predicate is unambiguously true for199/200. This conclusion does not depend on unknown broad extra categories.',
            '274/276 additionally block broad Category4 OR69. These are IsEventSkillAttrib(Category,4/69), not tests of the fourth fixed slot. 199 has an empty original+10 category vector and all fixed slots0. 200 has a one-element+10 vector whose contents are not in this old raw record; its broad membership is not inferred from four zero fixed slots.',
            'Apply the original SkillOut event only to the casting source actor, not to EventTarget merely because199 mutates that actor.199 target solo273 is instead explicitly cleared in Logic. Do not re-run source outgoing on the target and destroy its existing role.',
            'Outgoing must preserve instances newly created by this same199 transaction: the established local interpreter requires the same old ID+serial in prior and current before firing old SkillOut.199 newly created274/279 and recipient role Buffs must not be removed by a second unqualified pass.',
            '200 Logic explicitly clears source274/276/277. Source old279/280 also satisfy the original SkillOut DestructBuff condition and must be removed by the ordinary source event; retaining only the three explicit clears is an incomplete source cast. No original200 operation directly clears another actor.',
            'Run all blocking199 PreCast predicates against its invocation snapshot before publishing any of its additions. The late401513 BlockEvent cannot leak earlier PreCast additions, consume cooldown or publish successful172.',
            'Current local callback policy freezes conditions once per callback invocation and then applies ordered operations. PreCast and Logic use separate snapshots. This preserves both target273-dependent Logic frames despite frame0 clearing273. Original authored frame order is proved; exact original server predicate snapshot/event scheduling is not independently proved by this static read.',
        ],
        exact_needs_summary={
            '198':'Block when EventSource StatusBattle.',
            '199':'Block if target lacks all273/276/274; block if source has276 OR274; block if source has401515 OR401514. PreCast also blocks source401513 after ordered280-dependent frames.',
            '200':'Block if source lacks both276 and274. PreCast clears source1007 when present.',
            '204':'No NeedsStatus or PreCast frames; Logic clears source273.'},
        unknown=[
            'Original named ColdTime table/share-row provenance beyond retained exact derived cache rows is not available in this bounded source set.',
            '200 nonempty m_nCategoryArray one-element payload is absent from this old raw capture. A separate static classification follow-up is in progress; do not infer its value from successful desired leave behavior.',
            'This read does not establish original authoritative server SkillOut-versus-PreCast/Logic event timing or183.0 strike units. Current local transactional ordering is explicitly separated from original metadata.',
            'No live C2S172 success, target/collaborator behavior, cooldown commit or cleanup was executed by this task.'
        ])
    OUT.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(ref(OUT),ensure_ascii=False))

if __name__=='__main__':main()
