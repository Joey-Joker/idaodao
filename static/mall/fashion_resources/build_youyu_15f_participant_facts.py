from pathlib import Path
import hashlib,json,struct
import extract_cylinder_binary_schemas as n

HERE=Path(__file__).resolve().parent
STEM='youyu_15f_participant_facts_20261112'
SPANS=[('15f_decoder',0x3BEFEF0,0x1C0),('15f_named_dump',0x3BF00B0,0x2E0),
       ('15f_wrapper',0x1D13C60,9),('cooperator_derivation',0x3717EFF,0xEA),
       ('descriptor_setup',0x371818E,0xA4),('descriptor_from_packet',0x371A6A0,0x480),
       ('target_array_consumer',0x3718A10,0x200),('instance_actor_fields',0x37195B0,0xA0),
       ('adjust_dir_ref_enum',0x4A2B6E0,0x188),('adjust_pos_callback',0x2A06DC0,0x65),
       ('adjust_dir_callback',0x2A06E70,0x4B0),('adjust_dir_participant_resolution',0x3712FF0,0x520),
       ('adjust_pos_player_consumer',0x3714280,0x2A0),('main_actor_participant_vtable',0x54AF540,0x208)]

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    raw_source=HERE/'youyu_duet_follow_native_facts_20261112.json'
    old=json.loads(raw_source.read_text('utf8'))
    skill=old['raw_skills']['20201199'];skill_raw=bytes.fromhex(skill['raw_hex'])
    assert struct.unpack_from('<I',skill_raw,0xB0)[0]==0
    blob=bytearray();segments=[];asm=[];strings={}
    for label,va,size in SPANS:
        raw=n.s.rd(va,size);assert len(raw)==size
        segments.append(dict(label=label,va=hex(va),length=size,blob_offset=len(blob),sha256=sha(raw)))
        blob.extend(raw);asm.append(f'\n[{label}] {va:#x} +{size:#x} SHA256={sha(raw)}\n')
        if 'vtable' in label:
            asm.append(raw.hex()+'\n');continue
        for i in n.s.MD.disasm(raw,va):
            notes=[]
            for op in i.operands:
                if op.type==n.s.X86_OP_MEM and op.mem.base==n.s.X86_REG_RIP:
                    at=i.address+i.size+op.mem.disp;text=n.s.string(at)
                    if text:
                        b=text.encode('ascii')+b'\0';strings[hex(at)]=dict(text=text,hex=b.hex(),sha256=sha(b));notes.append(text)
            asm.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str} {"; ".join(notes)}\n')
    bp=HERE/(STEM+'.bin');bp.write_bytes(blob)
    ap=HERE/(STEM+'.asm.txt');ap.write_text(''.join(asm),encoding='utf8')
    f={
        'schema':'original-youyu-15f-participants-v1',
        'method':'Fixed native15F decoder/named dump, existing saved consumer and directly reached AdjustPos/AdjustDir chains, saved EXE/text only. No native calls, RPM, state writes, restart or production edits.',
        'sources':[dict(path=str(p.resolve()),sha256=sha(p.read_bytes()))for p in(n.s.EXE_PATH,n.s.DUMP_PATH,n.s.MAP_PATH,raw_source,HERE/'youyu_fixed_behavior_facts_20261112.json',HERE/'youyu_fixed_original_behavior_records_20261112.json')],
        'native_blob':dict(path=str(bp.resolve()),bytes=len(blob),sha256=sha(blob)),
        'assembly':dict(path=str(ap.resolve()),sha256=sha(ap.read_bytes())),
        'native_segments':segments,'original_rip_strings':strings,
        'wire_prefix':{
            'body_fields':[dict(offset=0,name='dwSkillID',type='BE u32'),dict(offset=4,name='ullCasterID',type='BE u64'),dict(offset=12,name='ullCooperatorID',type='BE u64'),dict(offset=20,name='bTargetNum',type='u8'),dict(offset=21,name='targetList',type='bTargetNum BE u64 RIDs')],
            'target_limit':64,'prefix_bytes':'21+8*bTargetNum; normal request/routine/events/color trailer follows',
            'name_evidence':'Original named dump0x3bf00c1/00fd/0136/0163/01c2 explicitly labels skill/caster/cooperator/count/list. Decoder0x3befef0 writes native body+0/+4/+C/+14/+15 and enforces targetNum<=64.',
            'second_qword_result':'The secondQ is a distinct cooperator RID. It is not the ordinary selected target RID and does not replace targetList.',
        },
        'fixed_youyu_skill':dict(id=20201199,full_raw_sha256=sha(skill_raw),cooperator_type_at_B0=0,selection=skill['selection']),
        'cooperator_consumer':{
            'dataflow':'0x3717eff reads FullSkill+B0; r12 cooperator starts0 at0x3717f06. With type0,0x3717fcc/fcf jumps0x3717fe9 without reading body+0C. The selected cooperator value is stored descriptor+20 at0x3718216.',
            'wire_read_gate':'The explicit packet cooperator read0x3717fe5 is reached for cooperator-type18..33. Other nonzero modes can obtain an actor-associated RID via caster virtual+230; event0x39 can change the mode. This is a separate authored cooperation mechanism.',
            'youyu_result':'For original20201199 type0 without extra authored mode-changing event, changing secondQ from0 to the other player does not populate its cooperator descriptor. Keep0 for this source family; do not invent a different FullSkill type or event merely to consume this field.',
        },
        'target_consumer':{
            'dataflow':'0x371a946 copies body+4 casterRID to descriptor+18, inserts caster and derived cooperator into participant vector.0x371a9bb calls0x3718a10; it loops body+14 count and body+15+n*8 RIDs and appends them both to the participant vector and distinct target vector at descriptor+28.',
            'array_zero_result':'bTargetNum0 produces no target-array participants; filling ullCooperatorID is not an equivalent way to provide a defender.',
            'necessary_fill':'For successful20201199 directed at another player, original field-level mapping is dwSkillID20201199,ullCasterID=actual initiator RID,ullCooperatorID0,bTargetNum1,targetList[0]=actual selected other-player RID. Preserve the existing valid original DEFAULT flags/request/routine/event/color trailer. This encodes actual ordinary target participation; it does not recover an unobserved original server packet byte-for-byte.',
        },
        'adjust_consumers':{
            'ref_enum':'Original0x4a2b6e0..b868 registers ADM_REF_ATTACKER1,ADM_REF_COOPERATOR2,ADM_REF_DEFENDER3,ADM_REF_POINT4,ADM_REF_MOVE5,ADM_REF_SERVER6. Root20201002 AdjustDir mRefTarget3 therefore means DEFENDER, not COOPERATOR.',
            'dir_direct_chain':'CAdjustDirBehavior VT0x56533c8 +C8=0x2a06e70; at0x2a06f92/f96/fa1 it passes ref enum3 and current castSN to0x3712ff0. That routine resolves ADM_REF_DEFENDER via current skill instance+A0 (0x3713162/69 or0x3713336/3d), while refCOOPERATOR2 uses instance+98. Original code distinguishes them.',
            'instance_fields':'0x371961a/21/2c copies caster/derived cooperator/defender slot to instance+90/+98/+A0; target collection is copied separately from descriptor+28 at0x371963a. The complete selector that fills descriptor+40 first-defender slot is not closed in this bounded pass; targetList presence alone is not claimed sufficient to make that slot nonzero in every native pathway.',
            'pos_direct_chain':'CAdjustPosBehavior VT0x56532d8 +C8=0x2a06dc0 -> player secondary VT0x54af540 +1E0=0x3714280. Root has both AdjustToInteractPos0 and AdjustToFollowPos0: consumer skips those special branches and uses current cast-instance position pointer+30. No secondQ access or automatic teleport-to-selected-player is proved here.',
        },
        'follow_src_boundary':{
            'authored_fields':'BuffBehavior401265 Follow_Src is a BehaviorState event with state name,signature,enabled,time and roleFilter0. Its full original record has no other-player RID field or callback reading15F secondQ.',
            'relationship':'This named state flag does not replace original server FollowLink or D41/D42 manager relationships. Required relationship participants still come from real server-side two-actor context and original relation packets; previous movement/snapshot boundaries remain.',
        },
        'unknown':['Exact original successful server15F event/trailer payload and complete native first-defender-slot selection remain unobserved/unclosed here. Do not claim the proposed normal target array alone proves all AdjustDir/Pos effects execute.',
                   'No live duet playback or packet delivery occurred; this is original static field semantics and fixed type0 branch proof.'],
    }
    assert any(v['text']=='[ullCooperatorID]'for v in strings.values())
    assert struct.calcsize('>IQQB')==21
    out=HERE/(STEM+'.json');out.write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=sha(out.read_bytes()),segments=len(segments),bytes=len(blob)),ensure_ascii=False))

if __name__=='__main__':main()
