"""原属性注册、二进制排序与类别数组目标写入的固定静态代码证据。"""
from pathlib import Path
import hashlib,json,struct
import extract_cylinder_binary_schemas as reflection

HERE=Path(__file__).resolve().parent
SPANS=(('skill_table_element_type',0x49e96d7,0x49e97eb),
       ('skill_category_registration',0x49e9875,0x49e9fb7),
       ('struct_property_factory',0x70c6b0,0x70c770),
       ('base_property_offset',0x70bad0,0x70bb5b),
       ('struct_ctor_whitelist',0x710230,0x71049a),
       ('member_append',0x711230,0x711335),
       ('struct_binary_selector',0x7104e0,0x7105b6),
       ('struct_finalize_sort',0x7105c0,0x710986),
       ('hash_comparator',0x710990,0x710b19),
       ('sort_entry',0x723ba0,0x723ca0),
       ('sort_partition_comparator_link',0x729100,0x729177),
       ('sort_small_inline_hash',0x726c20,0x726d30),
       ('vector_factory_i32',0x76bac0,0x76bbc7),
       ('vector_property_binary',0x70f840,0x70f924),
       ('vector_child_registration',0x70f9f0,0x70fa16),
       ('adapter_bind_target',0x6eb1f0,0x6eb1f5),
       ('vector_iterator_setup',0x76c5b0,0x76c5d6),
       ('vector_iterator_at_i32',0x76c510,0x76c529),
       ('vector_iterator_resize',0x76c530,0x76c58b),
       ('vector_i32_resize',0x76f5a0,0x76f6db),
       ('scalar_property_binary',0x70c590,0x70c5ff),
       ('scalar_property_size',0x70c600,0x70c605),
       ('scalar_property_destination',0x72a060,0x72a068),
       ('decrypted_buffer_root_decode',0x6ff4b4,0x6ff572),
       ('object_binary_dispatch',0x6fd0b0,0x6fd10f),
       ('class_binary_dispatch',0x712300,0x712397),
       ('class_name_prefix',0x71f610,0x71f719),
       ('binary_buffer_copy_read',0x72a932,0x72a98d))


def main():
    native=reflection.s;blob=bytearray();segments=[];listing=[]
    complete=native.rd(0x49e95c0,30481)
    if len(complete)!=30481 or hashlib.sha256(complete).hexdigest()!='ee7e8d2b60d267b4e47e85ccaf122ccf32b277eae0cc1cdd2d8f0b27961a7629':
        raise ValueError('Complete original SkillLogical registration bytes changed')
    for label,start,end in SPANS:
        raw=native.rd(start,end-start)
        if len(raw)!=end-start:raise ValueError('Complete fixed traversal span required: '+label)
        segments.append(dict(label=label,va=hex(start),end=hex(end),length=len(raw),blob_offset=len(blob),sha256=hashlib.sha256(raw).hexdigest()))
        blob.extend(raw);listing.append(f'[{label}] {start:#x}..{end:#x}')
        listing.extend(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}'for i in native.MD.disasm(raw,start))
    stem=HERE/'skill_binary_member_traversal_20261112'
    stem.with_suffix('.bin').write_bytes(blob)
    stem.with_suffix('.asm.txt').write_text('\n'.join(listing)+'\n',encoding='utf8')
    order_path=HERE/'skill_element_binary_field_order_v2_20261112.json'
    order=json.loads(order_path.read_bytes())
    def q(va):return hex(struct.unpack('<Q',native.rd(va,8))[0])
    virtuals=dict(struct_property=dict(vtable='0x535d7b0',register=q(0x535d7b0+0x1b8),binary=q(0x535d7b0+0x158),finalize=q(0x535d7b0+0x168)),
        vector_property=dict(vtable='0x535da30',binary=q(0x535da30+0x158),register_child=q(0x535da30+0x1b8)),
        int_vector_adapter=dict(vtable='0x5367888',bind=q(0x5367888+0x58),iterator=q(0x5367888+0x60)),
        int_property=dict(vtable='0x535f728',binary=q(0x535f728+0x158),size=q(0x535f728+0x170),destination=q(0x535f728+0x208)))
    report=dict(schema='original-skill-binary-member-traversal-v1',
        method='Only original saved EXE/text and fixed local metadata/codec spans; no executable/native invocation, RPM, game, elevation, firewall or production edits.',
        sources=dict(exe=dict(path=str(native.EXE_PATH),sha256=hashlib.sha256(native.PE.__data__).hexdigest()),
            text=dict(path=str(native.DUMP_PATH),sha256=hashlib.sha256(native.DUMP).hexdigest()),
            field_order=dict(file=order_path.name,sha256=hashlib.sha256(order_path.read_bytes()).hexdigest()),
            complete_registration=dict(va='0x49e95c0',end='0x49f0cd1',bytes=len(complete),sha256=hashlib.sha256(complete).hexdigest())),
        native_segments=segments,virtuals=virtuals,
        root_chain=[
            'Original SkillLogical root registers stSkillLogicalTable.m_vecSkillElements and element type stSkillElement at49E96D7..49E97E5.',
            'After native decrypt,6FF512..6FF56B builds a memory stream with read flag0 and calls loaded object virtual+C0. Original common+C0=6FD0B0 consumes a class prefix and calls712300.',
            '712300 consumes/checks the second class prefix against class descriptor+110, then calls embedded class Struct metadata virtual+158 with actual runtime object base. This explains the retained duplicated stSkillLogicalTable prefix.',
            'Struct metadata binary7104E0 reads/writes a u16 field count, then iterates selected member-pointer array and invokes each member virtual+158 with the same actual object base plus Struct offset.'
        ],
        member_order_proof=[
            '711230 appends newly registered property pointers to Struct+50/+58/+60 in registration order. There is no registration-time sort.',
            '710230 Struct constructor interns its supplied type name;710391..710422 creates a fixed interned-name set containing stItemInfo,stBuff,stSkillElement,CommodityItem,GiftDropCfg,stEquipAdditionalProperty. stSkillElement is explicitly added at7103CB/7103D2.',
            '71032C..710346 looks up that interned type name and stores lookup_nonnull at Struct+80. Thus stSkillElement sorting is a fixed original class policy, not a live ACL/default guess.',
            '7105C0 finalization recursively prepares members. At710949..710976, when+80 is true, it copies+50 registration list into+68/+70 and sorts via723BA0.729100 proves comparator710990 is used;726C20 small-sort path inlines the same hash.',
            '7104E0 selects member vector+68 for+80!=0, otherwise+50. It serializes count and fields using that vector, so original source SkillElement order is sorted rather than registration order.',
            'Hash seedDADA5151, ASCII a..z to A..Z, h=(h*0x47+byte) modulo2^32, ascending unsigned; names are fallback on equal hash. No hash collision occurs among these114 fields.',
            'Therefore ordinal0=NeedsStatusFunc,70=CastGroupID,71=CastGroupSN,72=KuaiJieTip,73=SkillShowType,74=Passive,75=ClientSkill,76=CategoryArray,77=OnLearnFunc,78=SkillID. Initial EmbeddedObj/QSCompiledExpression is expected for ordinal0.'
        ],
        category_assignment_proof=[
            '49E9E93..49E9EE7 passes m_nCategoryArray offset0x10,size0x18 to vector factory76BAC0.76BB38 calls70BAD0;70BB2F stores property offset as u16 at+28.',
            'Vector factory installs VT535DA30. Its binary+158=70F840 reads property+28 and adds actual runtime base (70F861..70F868), then binds that exact vector address through adapter VT5367888+58=6EB1F0.',
            '49E9F8F creates the original signed int child property with offset0,size4. Vector register-child virtual+1B8=70F9F0 stores this inner property at vector-property+58.',
            '70F8B8..70F8C8 exchanges exactly4B count with stream. Read mode resizes the bound runtime vector through iterator virtual+10=76C530 ->76F5A0, which allocates/trims 4B elements and updates that vector begin/end/cap.',
            'Iterator76C510 addresses begin+index*4.70F8F1..70F8FE invokes stored inner int property+158 for each element. Scalar70C590 uses size virtual+170=70C600 and destination virtual+208=72A060, so offset0 gives that exact vector element address.',
            'Memory read stream72A932..72A950 copies the raw4B into destination and advances cursor, without an endian swap. It preserves original i32 values, ordering and duplicates; no additional compile category transform occurs in this property assignment chain.'
        ],
        type_boundary='6DADF0 is an enum/embedded-object wrapper, not a generic scalar codec. The v2 ordered-field file includes proven70C610/70C770 calls and leaves untraced clones null; parent owns full114 source row parser.',
        conclusion='Original sorted ordinal76 identity and direct assignment to runtime+10 vector are statically proved. Concrete Tea payload values still require the independent complete source-row parser; this report does not promote the earlier byte candidates by count matching.',
        validation=dict(segment_count=len(segments),all_fixed_spans_complete=True,complete_registration_sha_corrected=True,old_reports_preserved=True,live_reads=0))
    report['artifacts']={p.name:dict(bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in [stem.with_suffix('.bin'),stem.with_suffix('.asm.txt'),Path(__file__)]}
    out=stem.with_suffix('.json');out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),segments=len(segments),blob_sha256=hashlib.sha256(blob).hexdigest()),ensure_ascii=False))


if __name__=='__main__':main()
