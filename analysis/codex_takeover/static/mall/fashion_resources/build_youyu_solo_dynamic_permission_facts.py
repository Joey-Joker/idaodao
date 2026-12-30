from pathlib import Path
import hashlib,json,struct
import extract_cylinder_binary_schemas as n
from parse_youyu_fixed_original_behaviors import YouyuReader

HERE=Path(__file__).resolve().parent
STEM='youyu_solo_dynamic_permission_facts_20261112'
SPANS=[('dynamic_controller_vtable_data',0x54B3EF0,0x88),
       ('dynamic_begin',0x1A02170,0x80),('dynamic_end',0x1A021F0,0x90),
       ('dynamic_tick',0x1A02280,0x2F0),('dynamic_slot_switch',0x1A02580,0x4A5),
       ('conditional_camera_effect_skill_vector',0x1A02B60,0x110),
       ('dynamic_original_field_layout',0x4A2B870,0xDF3),
       ('group_resolver',0x2CC1750,0x165),('known_group_membership',0x1AB5E20,0x88),
       ('skill_manager_constructor',0x2CBFD40,0xD85),
       ('need_not_learn_field',0x49EA0B7,0xD4),('passive_field',0x49EA4F7,0xC4),
       ('availability_check',0x1A7A8F0,0x331),
       ('ui_add_slot',0x1AE5950,0x291),('ui_remove_slot',0x1AE5BF0,0x110),
       ('ui_find_slot',0x1AE5D00,0x184)]

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    source_path=HERE/'youyu_duet_follow_native_facts_20261112.json'
    source=json.loads(source_path.read_text('utf8'))
    solo_path=HERE/'youyu_solo_original_behavior401266_20261112.json'
    solo=json.loads(solo_path.read_text('utf8'));row=solo['row']
    carrier=HERE/solo['source_file'];carrier_raw=carrier.read_bytes()
    assert sha(carrier_raw)==solo['source_sha256']
    part=carrier_raw[row['_serialized_offset']:row['_serialized_offset']+row['_serialized_bytes']]
    assert sha(part)==row['_serialized_sha256']
    reader=YouyuReader(carrier_raw,row['_serialized_offset'])
    assert reader.record('buff_element')==row
    assert carrier_raw[reader.offset:reader.offset+2]==b'\x05\0'
    solo_bin=HERE/'youyu_solo_original_behavior401266_20261112.bin';solo_bin.write_bytes(part)
    blob=bytearray();segments=[];asm=[];strings={}
    for label,va,size in SPANS:
        raw=n.s.rd(va,size);assert len(raw)==size
        segments.append(dict(label=label,va=hex(va),length=size,blob_offset=len(blob),sha256=sha(raw)))
        blob.extend(raw);asm.append(f'\n[{label}] {va:#x} +{size:#x} SHA256={sha(raw)}\n')
        if label.endswith('_data'):
            asm.append(raw.hex()+'\n');continue
        for i in n.s.MD.disasm(raw,va):
            notes=[]
            for op in i.operands:
                if op.type==n.s.X86_OP_MEM and op.mem.base==n.s.X86_REG_RIP:
                    at=i.address+i.size+op.mem.disp;t=n.s.string(at)
                    if t:
                        b=t.encode('ascii')+b'\0';strings[hex(at)]=dict(text=t,hex=b.hex(),sha256=sha(b));notes.append(t)
            asm.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str} {"; ".join(notes)}\n')
    bp=HERE/(STEM+'.bin');bp.write_bytes(blob)
    ap=HERE/(STEM+'.asm.txt');ap.write_text(''.join(asm),encoding='utf8')
    a=row['mBehaviorCases'][0]['persistSection']
    raw_skill_flags=[]
    for sid in('20201198','20201199','20201200','20201204'):
        raw=bytes.fromhex(source['raw_skills'][sid]['raw_hex'])
        raw_skill_flags.append(dict(skill_id=int(sid),group=struct.unpack_from('<I',raw,8)[0],need_not_learn_at3D=raw[0x3D],passive_at3E=raw[0x3E],raw_sha256=sha(raw)))
    ops={}
    for bid in('401273','401274','401276'):
        ops[bid]=[]
        for fn,body in source['raw_buffs'][bid]['functions'].items():
            for frame in body.get('frames',[]):
                for op in frame['operations']:
                    if op['operation_name']=='LearnSkill':ops[bid].append(dict(function=fn,frame=frame['index'],operation=op['operation_name'],arguments=[dict(flag=x['flag'],value=x['value'])for x in op['arguments']]))
    f={
        'schema':'original-youyu-solo-dynamic-client-permission-v1',
        'method':'Static recovered solo BuffBehavior, original DynamicSkill controller/direct UI/resolver/membership/constructor chain, original retained QS source. No process reads, native execution, restart, actual actor-state write or production mutation.',
        'sources':[dict(path=str(p.resolve()),bytes=p.stat().st_size,sha256=sha(p.read_bytes()))for p in(n.s.EXE_PATH,n.s.DUMP_PATH,n.s.MAP_PATH,source_path,solo_path,HERE/'parse_youyu_fixed_original_behaviors.py',HERE/'peach_original_buff_behaviors_20261112.json')],
        'solo_record':dict(id=401266,buff_id=401273,name=row['szName'],full_object=str(solo_path.resolve()),full_object_sha256=sha(solo_path.read_bytes()),carrier=str(carrier.resolve()),carrier_sha256=sha(carrier_raw),offset=row['_serialized_offset'],bytes=len(part),sha256=sha(part),raw_file=str(solo_bin.resolve()),next_record_bytes=solo['next_bytes']),
        'native_blob':dict(path=str(bp.resolve()),bytes=len(blob),sha256=sha(blob)),
        'assembly':dict(path=str(ap.resolve()),sha256=sha(ap.read_bytes())),
        'native_segments':segments,'original_strings':strings,
        'solo_inventory':{
            'sex':0,'add_section_empty':True,'remove_section_empty':True,
            'persist_event_counts':{k:len(v)for k,v in a.items()if isinstance(v,list)and v},
            'dynamic_skills':a['m_kDynamicSkillBehaviorSet'],
            'state_animation':a['m_kStateAnimationSet'],'behavior_states':a['m_kBehaviorStateSet'],
            'morpheme_states':a['m_vecChangeMorphemeStateSet'],'key_mappings':a['m_kMapSkillToKeyBehaviorSet'],
            'effect':[dict(fxName=x['fxName'],node=x['nodeName'],scale=x['fScale'],leftTime=x['m_fLeftTime'])for x in a['m_vecEffectBehaviorSet']],
            'weapon_mount':a['m_vecSwitchWeaponMountBehaviorSet'],
            'custom_effects':a['m_kCustomEffectBehaviorSet'],
            'no_conventional_animation_sound_or_move3d':'Complete authored atom has no conventional Animation or Sound events and no Move3D event type; movement is not manufactured from a missing event.',
        },
        'raw_skill_flags':raw_skill_flags,
        'field_name_correction':'+3E is m_bPassive, explicitly registered0x49ea4fc..a55d. It is not the learning-permission flag. +3D is m_bNeedNotLearn, registered0x49ea0bc..a11d. All four fixed roots199/198/200/204 have both bytes0.',
        'retained_original_learn_operations':ops,
        'book_original_learning':dict(book_id=source['raw_book']['id'],condition=source['raw_book']['condition'],other_effect=source['raw_book']['other_effect'],learns=source['raw_book']['learns']),
        'controller_chain':[
            'CBuffDynamicSkillBehavior VT0x54b3ef0: begin+50=0x1a02170,end+68=0x1a021f0,tick+58=0x1a02280. Begin/end/tick call0x1a02580 with desired visible/add state. These are client controllers, not native server LearnSkill operations.',
            'bAddForSelf0 branch0x1a0245b..254a measures the Buff owner versus local main-player XYZ, tests distance against fActiveDistance, and requires selected target RID==Buff owner RID unless bEnableWithoutSelect1. Original199 has bEnableWithoutSelect0 and distance800. It gives nearby observers an eligible UI opportunity when selecting the owner; it does not unconditionally append a learned group.',
            '0x1a02580 gets local main player and World+6E0 skill manager. For each mSkillLevelGroups entry,0x1a0264e/2650 calls0x2cc1750; returned skill<=0 is skipped at0x1a02658/265a. This prerequisite is before dynamic UI add/remove.',
            '0x2cc1750 resolves group key in manager+90 hash map. If found, returns its current mapped skill at node+8. If absent, only manager+78 vector can return group itself; otherwise returns-1. The read does not create a missing learned group; its allocation branch only updates resolver cache for an already present group.',
            'Manager constructor0x2cbfd40 clears+78 vector;0x2cc00f5 tests each FullSkill m_bNeedNotLearn(+3D), and only true appends its groupID(+8) to+78.199 with+3D0 therefore has no authored no-learning exception through this path.',
            'After resolution, UI-visible add uses0x1ae5d00 to find category3 slot and0x1ae5950 to add; hide/remove uses0x1ae5bf0→0x1ae5c70, which calls original RemoveSlotUI. No learned-group-map insert/delete or Learn/Forget function is called by this fixed DynamicSkill path.',
            'The optional0x1a02b60/2bf0 append/remove local player+39E8 IDs only when dynamic config+1E (bShowForCameraEffect) is true. bBuffOwnerAsTarget is the separate config+20: when true0x1a028db..2913 updates player+3D50 skillID->BuffOwnerRID mapping, removed at0x1a02723..273e. All fixed199/200/204 records have both flags0, so neither optional camera list nor target override mapping is used. Neither is a learned-group grant.',
            'Original availability path0x1a7a8f0→0x1ab5e20 at0x1a7aa0f checks group membership from the same manager+90 map or+78 exception vector and returns false when absent. It contains no source-book or permanence test at this membership boundary.',
        ],
        'permission_conclusion':{
            'client_dynamic_grant':False,
            'meaning':'Original DynamicSkill creates/removes a temporary UI slot for a skill that already resolves in the local effective skill manager. bAddForSelf0 means UI distribution to eligible observers; it is not a LearnSkill/ForgetSkill permission grant.',
            'unlearned_observer':'An observer missing effective group20201199 and lacking a no-learning exception does not get an actionable199 entry from this controller alone: resolver returns-1 before UI add. Need an actual effective learning/grant source; do not synthesize one from the UI resource.',
            'provenance_boundary':'The native membership/read path accepts current effective group state and does not distinguish permanent book learning from any temporary server grant. This does not prove an original requirement to own book2020049, possess source_literalbook, or permanently learn JOIN on both actors.',
            'original_sources':'Book2020049 explicitly learns199/198/200. SoloBuff401273 QS explicitly LearnSkill204, matching its self dynamic204. The retained double-role Buff401274/401276 have no LearnSkill199/200 operation. No separate observer grant for199 was recovered in these fixed QS closures.',
            'implementation_admission':'Use the real authoritative effective skill context for the actor executing199 and the original two-actor Needs/PreCast/Buff-role context. A hard check of permanent book provenance is a reconstruction admission restriction unless supported separately; do not label it an original generic condition. Do not automatically remove all effective-learning checks based on DynamicSkill alone.',
        },
        'unknown':['Original server acceptance/authorization internals for a request from an unlearned observer are not present in this native client evidence.',
                   'Other original temporary199 grants outside these fixed QS closures are not exhaustively searched and must not be assumed absent globally.',
                   'No live observer without the book was exercised; no UI or cast success is claimed.',
                   'bAddForSelf1 double-role self200 is UI only in the same controller path; solo uses self204 and obtains its distinct explicit QS LearnSkill204.'],
    }
    assert all(x['need_not_learn_at3D']==0 and x['passive_at3E']==0 for x in raw_skill_flags)
    assert a['m_kDynamicSkillBehaviorSet'][0]['mSkillLevelGroups']==[20201199]
    assert a['m_kDynamicSkillBehaviorSet'][1]['mSkillLevelGroups']==[20201204]
    assert not a['m_vecAnimationBehaviorSet'] and not a['m_vecSoundBehaviorSet']
    assert any(x['text']=='RemoveSlotUI'for x in strings.values())
    out=HERE/(STEM+'.json');out.write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=sha(out.read_bytes()),segments=len(segments),native_bytes=len(blob),solo_bytes=len(part)),ensure_ascii=False))

if __name__=='__main__':main()
