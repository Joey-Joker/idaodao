"""茶戏四类别候选的有界静态审计；不把源位置候选升格成运行时类别。"""
from pathlib import Path
import collections,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]))
import extract_cylinder_binary_schemas as reflection
from literal_skill_books import material


def main():
    native=reflection.s;registration_start=0x49e95c0;registration_end=0x49f0cd1
    registration_bytes=native.rd(registration_start,registration_end-registration_start)
    if len(registration_bytes)!=registration_end-registration_start:raise ValueError("Complete registration bytes required")
    registrations=reflection.schema(registration_start,registration_end)
    counts=collections.Counter(f['field']for f in registrations)
    unique=[]
    for field in registrations:
        if field['field']!='m_vecSkillElements'and not any(f['field']==field['field']for f in unique):
            unique.append(field)
    if(len(registrations),len(counts),len(unique))!=(121,115,114):
        raise ValueError('Original full SkillLogical registration count changed')
    source=HERE/'youyu_source_Data_Table_SkillLogical_SkillLogical_Fashion.decrypted.bin'
    plain=source.read_bytes();sha=hashlib.sha256(plain).hexdigest()
    if sha!='33f19886b9f416269e69661447a586b55b68fbd13cbadaae2299a9aa6aa69fed':
        raise ValueError('Original SkillLogical source carrier changed')
    rows=material()['rows'];observations=[]
    for sid in(20201813,20201814,20201815,20201826):
        needle=struct.pack('<I',sid);hits=[];pos=-1
        while(pos:=plain.find(needle,pos+1))>=0:hits.append(pos)
        if len(hits)!=3:raise ValueError('Fixed source tea ID occurrence shape changed')
        pos=hits[1];rid,zero=struct.unpack_from('<II',plain,pos)
        if rid!=sid or zero!=0 or plain[pos+8]!=0xc0:raise ValueError('Fixed tea candidate prefix changed')
        count_pos=pos+15;count=struct.unpack_from('<I',plain,count_pos)[0]
        if count!=(4 if sid==20201826 else 2):raise ValueError('Tea candidate vector count changed')
        end_pos=count_pos+4+count*4
        if plain[end_pos:end_pos+5]!=b'\xc4None':raise ValueError('Fixed candidate suffix changed')
        values=list(struct.unpack_from('<'+'i'*count,plain,count_pos+4))
        row=rows[sid];raw=bytes.fromhex(row['raw_hex']);begin,end,cap=struct.unpack_from('<QQQ',raw,0x10)
        if(end-begin)//4!=count or row.get('additional_categories')is not None:
            raise ValueError('Expected retained runtime count-only observation changed')
        context=plain[pos-32:end_pos+5]
        observations.append(dict(id=sid,id_occurrences=hits,candidate_segment_offset=pos,
            candidate_count_offset=count_pos,candidate_payload_offset=count_pos+4,
            candidate_count=count,candidate_i32_values=values,context_offset=pos-32,
            context_hex=context.hex(),context_sha256=hashlib.sha256(context).hexdigest(),
            runtime=dict(raw_sha256=row['raw_sha256'],vector_offset='0x10',begin=hex(begin),
                end=hex(end),capacity=hex(cap),count=count,fixed_categories=row['words'][11:15],
                payload_captured=False),classification='candidate_only_not_admissible_runtime_category'))
    reflection_path=HERE.parents[1]/'protocol/skill_resource_reflection_full.txt'
    old=HERE/'youyu_source_category_static_addendum_20261112.json'
    previous=HERE/'tea_source_category_static_audit_20261112.json'
    result=dict(previous_report=dict(path=previous.name,sha256=hashlib.sha256(previous.read_bytes()).hexdigest(),correction='v1 loop overwrote registration end with the last runtime vector end; v1 registration range/hash were invalid; v2 keeps separate bounds and validates complete byte length.'),schema='original-tea-categories-static-bounded-audit-v2',
        method='Only fixed retained carrier, original saved EXE/text and four captured FullSkill raw rows. No new process/RPM/native/client/admin/firewall/Store/production edit.',
        sources=dict(carrier=dict(path=source.name,bytes=len(plain),sha256=sha),
            reflection_text=dict(path=str(reflection_path),sha256=hashlib.sha256(reflection_path.read_bytes()).hexdigest()),
            old_report=dict(path=old.name,sha256=hashlib.sha256(old.read_bytes()).hexdigest()),
            helper=dict(path=Path(__file__).name,sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())),
        original_registration=dict(va=hex(registration_start),end=hex(registration_end),bytes=len(registration_bytes),sha256=hashlib.sha256(registration_bytes).hexdigest(),
            registrations=len(registrations),unique_names=len(counts),parent_vector_registrations=2,
            element_fields=len(unique),duplicate_counts={k:v for k,v in counts.items()if v>1},fields=unique),
        observations=observations,
        established=[
            'Original complete registration has121 member registrations,115 unique names including parent m_vecSkillElements; removing parent and vector-inner duplicates gives114 element fields. The old report109 count is incorrect, preserved unchanged as historical evidence.',
            'Original source row-leading114 therefore does not have the previously claimed109/114 count mismatch. Count equality alone still does not identify the candidate vector ordinal.',
            'Original runtime m_nCategoryArray is a vector registered at+0x10 (49E9E93..49E9EE7); four fixed Category1..4 are separate+2C/+30/+34/+38 members. The GCD vector+138 is unrelated.',
            'Four retained Tea FullSkill rows have nonempty runtime vectors with counts2/2/2/4 and fixed categories all zero, but the vector payload bytes were not captured in these rows.',
            'Fixed source byte candidates are813:[59,49],814:[59,9],815:[59,9],826:[49,59,175,175]. These preserve order and duplicates as byte observations only; no category overlay or production policy is emitted.'
        ],
        exact_gap=dict(
            source_field='No completed source BIN stSkillElement serialization order/property grouping identifies the anchored source vector as m_nCategoryArray. Source element begins EmbeddedObj/QSCompiledExpression data, while retained registration listing begins SkillID/WeakSkillID/Level/LevelGroup; the existing behavior record parser cannot treat this as a directly matching field stream.',
            runtime_field='Runtime+0x10 field identity is already proved; uncertainty is not the reader offset or vector count. It is mapping this exact source vector payload into that member through original deserialize/compile path.',
            minimum_next_static='Recover the original SkillLogical source Binary property traversal/ordinal or fixed original deserialize/compile assignment for m_nCategoryArray. A matching count or the later independently verified Youyu49 value does not alone prove Tea payload identity.',
            retained_payload_alternative='Only already retained exact historical runtime payload bytes at813:4C11AC10/8B,814:4C11AC90/8B,815:4C11ACF0/8B,826:4C11B110/16B would settle those original captures directly. These are historical pointers, not current live addresses or authorization for a new read.'),
        conclusion='Not statically closed; do not use candidates as proven runtime additional categories. Treat broad Category gates as unresolved until a source mapping or retained exact payload is obtained.')
    out=HERE/'tea_source_category_static_audit_v2_20261112.json'
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
        runtime_category_proved=False,registration_count=len(registrations),element_fields=len(unique)),ensure_ascii=False))


if __name__=='__main__':main()
