from pathlib import Path
import hashlib,json,struct
import extract_cylinder_binary_schemas as native

HERE=Path(__file__).resolve().parent
STEM='youyu_fixed_behavior_facts_20261112'

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    records_path=HERE/'youyu_fixed_original_behavior_records_20261112.json'
    rows=json.loads(records_path.read_text('utf8'))['rows']
    blob=bytearray();manifest=[];inventory=[]
    for item in rows:
        row=item['row'];carrier=HERE/item['source_file'];raw=carrier.read_bytes()
        assert sha(raw)==item['source_sha256']
        off=row['_serialized_offset'];length=row['_serialized_bytes'];part=raw[off:off+length]
        assert sha(part)==row['_serialized_sha256']
        manifest.append(dict(id=item['id'],source=str(carrier.resolve()),source_sha256=sha(raw),source_offset=off,length=length,blob_offset=len(blob),sha256=sha(part),next_bytes=item['next_bytes']))
        blob.extend(part)
        if item['kind']=='buff_element':
            inventory.append(dict(id=item['id'],name=row['szName'],cases=[dict(sex=c['enSex'],sections={p:{k:dict(count=len(v),enabled=sum(x['mEnable']!=0 for x in v)) for k,v in c[p].items()if isinstance(v,list)and v}for p in('addSection','persistSection','removeSection')})for c in row['mBehaviorCases']]))
    bp=HERE/'youyu_fixed_original_behavior_records_20261112.bin';bp.write_bytes(blob)
    native_blob=bytearray();reflect=[];asm=[]
    for key,name in [('state_animation','youyu_state_animation_reflection_probe_20261112.json'),('morpheme_param','youyu_morpheme_param_reflection_probe_20261112.json'),('map_skill_key','youyu_map_skill_key_reflection_probe_20261112.json')]:
        data=json.loads((HERE/name).read_text('utf8'));a=int(data['va'],16);b=int(data['end'],16);raw=native.s.rd(a,b-a)
        reflect.append(dict(kind=key,va=hex(a),end=hex(b),length=len(raw),blob_offset=len(native_blob),sha256=sha(raw),fields=data['fields']))
        native_blob.extend(raw);asm.append(f'\n[{key}] {a:#x}..{b:#x} SHA256={sha(raw)}\n')
        for i in native.s.MD.disasm(raw,a):asm.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}\n')
    np=HERE/'youyu_fixed_behavior_new_schemas_20261112.bin';np.write_bytes(native_blob)
    ap=np.with_suffix('.asm.txt');ap.write_text(''.join(asm),encoding='utf8')
    prerequisite_names=['cylinder_behavior_original_carriers_20261112.json','cylinder_binary_reflection_schemas_20261112.json','cylinder_extra_reflection_schemas_20261112.json','peach_original_buff_behaviors_20261112.json','parse_cylinder_serialized_behaviors.py','parse_peach_original_behaviors.py','parse_youyu_fixed_original_behaviors.py','youyu_duet_follow_native_facts_20261112.json','prologue_original_behavior_facts_20261112.json']
    f={
        'schema':'original-youyu-three-fixed-behaviors-v1',
        'method':'Static three fixed records from previously AES-decoded original SFC behavior carriers. Existing fixed-family retained behavior captures had no20201002/401265/401267. No process access, native execution, resource load, game restart, true actor state or production mutation.',
        'prerequisites':[dict(file=name,bytes=(HERE/name).stat().st_size,sha256=sha((HERE/name).read_bytes()))for name in prerequisite_names],
        'original_native_sources':[dict(path=str(p.resolve()),sha256=sha(p.read_bytes()))for p in(native.s.EXE_PATH,native.s.DUMP_PATH,native.s.MAP_PATH)],
        'complete_records':dict(file=str(records_path.resolve()),sha256=sha(records_path.read_bytes())),
        'record_blob':dict(file=str(bp.resolve()),bytes=len(blob),sha256=sha(blob)),
        'record_manifest':manifest,
        'new_reflection_schemas':reflect,
        'new_schema_native_blob':dict(file=str(np.resolve()),bytes=len(native_blob),sha256=sha(native_blob)),
        'new_schema_assembly':dict(file=str(ap.resolve()),sha256=sha(ap.read_bytes())),
        'buff_inventory':inventory,
        'established':[
            'Original root20201199 references SkillBehavior20201002; Buff401274 references BuffBehavior401265 and Buff401276 references401267. Raw QS mapping remains in existing youyu_duet_follow_native_facts; no invented replacement behavior IDs.',
            '20201002 is a complete527-byte skill record with precisely one usage1 EU_DEFAULT element, common sex0 attacker case. Its original strike m_fTime=183.0 is retained, without converting that field into an invented server timer. START/CHANT/defender/puppet/affected sets are absent.',
            'Root DEFAULT has only enabled AdjustPos and AdjustDir at m_fTime0/m_fLeftTime0. AdjustPos: mAdjustToInteractPos0,mAdjustToFollowPos0. AdjustDir: mRefTarget3,mRefAngle0,mDiscardInMove0,bAdjustCamera0,mAdjustPitch0,mAdjustYaw0. No animation/Move3D/sound/nativeBuff/model/transport event in the complete root atom.',
            '401265 is titled 举鱼跟随;401267 is 聚鱼排头. Each has one common sex0 case, empty addSection and removeSection; all nonempty authored events are in persistSection.',
            'Both persist sections have zero conventional Animation,Move3D,Sound,SoundMood,ToNPCModel or transport events. Both contain a StateAnimation record with mEnable0,m_fLeftTime=-0.01999999955,m_fTime0: follower state/message None; leader state JuYu_group/message None. Preserve disabled state; this is not an enabled JuYu_group animation request.',
            'Enabled BehaviorState:401265 has ForbidKey(signature0) and Follow_Src(signature2);401267 has ForbidKey(signature0) only. All at time0,roleFilter0. Both have enabled ChangeMorphemeState at time0,m_iState92,mSetState1,mSetAttached0,mOnlySetParams0,empty mParams and mInvalidParams. The original state92 controller is present even though the traditional animation list is empty.',
            'Both have enabled DynamicSkill20201199 for other players,bAddForSelf0,fActiveDistance800; and20201200 for self,bAddForSelf1,fActiveDistance0. Other dynamic flags,including bBuffOwnerAsTarget/bEnableWithoutSelect,are0. These are actual original temporary-skill controllers, not a substitute server grant implementation.',
            'Both attach fish-lantern weapon entity X_TY_San_0012b as weapon juyu on dummyWeaponZ with m_bEnableSkel1,m_bRevert1,mClearTransparent1 and original state visibility flags. Difference: follower mIdleStateHide1; leader mIdleStateHide0. Both conventional Weapon event mState5,m_bVisible0,m_bRevert1; other fields are retained in full records.',
            'Both have persistent effect at LeftTime~0.16,scale~0.8,node dummyWeaponZ,followTarget1,mForceFinish1: follower juyu_02,leader juyu_03. Both include three CustomEffect controllers juyu_lg_01 replacing weapon materials ending02/03/04_material,each m_fTime~3.78 and signatures0/1/2; signature2 LeftTime~0.002703. These finite resource fields are not asserted to end the full Buff lifetime.',
            'Follower has4 enabled MapSkillToKey records with action IDs1,4,2,3; leader has3 with4,2,3. Every mKeyDownSkillId,mKeyUpSkillId,mBehaviorId is0; mForbidMove1 for all. mIsPlayBehavior0 for actions1/4,1 for2/3. No extra server skill or behavior is referenced by these records.',
            'All native effect explodeBehavior fields0, flyObjBuffbId-1; native Buff event vectors empty. Additional nonzero client skill references are only20201199/20201200 dynamic controllers already in retained family. No new server resource closure is introduced by these three parsed behavior records.',
        ],
        'playback_implications':[
            'Play original root DEFAULT with real cast participants so original positional/directional adjustment can run. Do not invent a root animation or Move3D because the authored root has neither.',
            'Apply the correct original Buff IDs to both original roles, retaining full original BuffBehavior controller collections: state92,behavior states,temporary skill visibility,keyboard mapping,weapon mount and effects. A replacement161 carrying an invented visual-only body would omit these original controllers.',
            'Ordinary original161 that selects the intact BuffBehavior can activate that original client controller collection, but it alone does not implement server FollowLink,participant identity,target trajectories or D41/D42 relationship synchronization. Those remain separate required original paths.',
            'Removal uses original Buff/controller lifecycle. Empty authored removeSection does not prove absence of destructor restoration; weapon and mount events explicitly request revert. Controller-specific cleanup implementation was not expanded in this fixed source-record task.',
        ],
        'unknown':[
            'Original semantics/name of morpheme state92 beyond the exact set-state event, and lifecycle-specific native controller cleanup are not newly inferred.',
            'Action ID1/2/3/4 semantic key names, root AdjustDir ref enum3 semantics and strike183 clock units are left numeric; full raw fields are preserved.',
            'StateAnimation enable0 is not silently normalized into enable1; authored negative LeftTime is retained.',
            'No live animation/display/duet QA occurred. Original server FollowLink queue algorithm remains unknown as established separately.',
        ],
        'validation':dict(fixed_record_count=3,unique_u32_ids=True,each_complete_schema_decoded=True,next_record_field_count_checked=True,new_schemas_only_encountered_types=True),
    }
    out=HERE/(STEM+'.json');out.write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=sha(out.read_bytes()),record_bytes=len(blob),reflection_bytes=len(native_blob)),ensure_ascii=False))

if __name__=='__main__':main()
