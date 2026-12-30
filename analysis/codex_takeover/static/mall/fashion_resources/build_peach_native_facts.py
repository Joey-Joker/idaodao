from pathlib import Path
import sys,json,hashlib,struct,io,contextlib,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parents[1]));sys.path.insert(0,str(HERE.parents[2]))
import current_listen_static as s
import literal_skill_books as l
sha=lambda b:hashlib.sha256(b).hexdigest()
spans=[(0x19f9170,0x72,'model activate and stop'),(0x19f3600,0x36,'active controller stop dispatch'),(0x19feb20,0x94,'stop all before delete controllers'),(0x1a3a480,0x7f2,'ToNPCModel activate'),(0x1a3ac80,0x982,'ToNPCModel restore'),(0x1a8d330,0x63d,'descriptor creation dispatch'),(0x1a8d9c0,0x2db,'replace actor base view'),(0x6a5932,0xbc,'initialize entity service slot5'),(0x182ba40,0x6f8,'GeEntityModuleImpl Create'),(0x583d19,0x12,'register QSActorMorphemeImpl allocator'),(0x183a290,0x44,'QSActorMorphemeImpl allocator'),(0x183bfd0,0xcba,'QSActorMorphemeImpl constructor'),(0x183eaa0,0x224,'QSActorMorphemeImpl Create from NetworkDesc'),(0x1ab3de0,0x125,'NetworkDesc constructor'),(0x6dac50,6,'NetworkDesc type2'),(0x1a8e7d0,0x4a,'original unit view-position getter'),(0x182d240,14,'original physics-position getter')]
blob=bytearray();manifest=[];asm=io.StringIO()
for va,n,why in spans:
 raw=s.rd(va,n);assert len(raw)==n
 manifest.append(dict(va=hex(va),bytes=n,blob_offset=len(blob),sha256=sha(raw),purpose=why));blob.extend(raw)
 with contextlib.redirect_stdout(asm):s.dis(va,n)
for va,n,why in ((0x54870e0,0x48,'GeEntityModuleImpl vtable'),(0x548b1f8,0x698,'QSActorMorphemeImpl vtable'),(0x54b4a48,0x80,'CBuffToNPCModelBehavior vtable'),(0x54ac490,0x10,'NetworkDesc vtable')):
 raw=s.rd(va,n);manifest.append(dict(va=hex(va),bytes=n,blob_offset=len(blob),sha256=sha(raw),purpose=why));blob.extend(raw)
binname='peach_model_native_20261112.bin';asmname='peach_model_native_20261112.asm.txt'
(HERE/binname).write_bytes(blob);(HERE/asmname).write_text(asm.getvalue(),encoding='utf-8')
behavior=json.loads((HERE/'peach_original_buff_behaviors_20261112.json').read_text('utf-8'))
summary=[]
for r in behavior['rows']:
 cases=[]
 for c in r['mBehaviorCases']:
  section=c['persistSection'];events={k:v for k,v in section.items()if isinstance(v,list)and v}
  assert len(events)==6
  assert not any(v for k,v in c['addSection'].items()if isinstance(v,list))
  assert not any(v for k,v in c['removeSection'].items()if isinstance(v,list))
  cases.append(dict(sex=c['enSex'],add_events=0,remove_events=0,persist_events=events))
 summary.append(dict(id=r['mID'],name=r['szName'],serialized_offset=r['_serialized_offset'],serialized_bytes=r['_serialized_bytes'],serialized_sha256=r['_serialized_sha256'],cases=cases))
qs=[]
for id in range(401655,401661):
 r=l.buff_material()[id];fns={}
 for name,fn in r['functions'].items():
  fns[name]=[dict(conditions=[dict(op=x['operation_name'],args=[a['value']for a in x['arguments']])for x in f['conditions']],operations=[dict(op=x['operation_name'],args=[a['value']for a in x['arguments']])for x in f['operations']])for f in fn['frames']]
 qs.append(dict(id=id,behavior=r['behavior'],group=r['group'],param=r['param'],all_categories=r['all_categories'],functions=fns))
avatars=[]
for row in json.loads((HERE/'peach_avatar_rows_20261112.json').read_text('utf-8'))['rows']:
 raw=(HERE/row['file']).read_bytes();assert sha(raw)==row['row_sha256']
 attrs=dict(re.findall(r'(\w+)="([^"]*)"',raw.decode('utf-8').split('>')[0]))
 avatars.append(dict(row,attributes=attrs))
sources={}
for path in (Path(__file__),s.EXE_PATH,s.DUMP_PATH,s.MAP_PATH,HERE/binname,HERE/asmname,HERE/'peach_original_buff_behaviors_20261112.json',HERE/'peach_avatar_rows_20261112.json',HERE/'parse_peach_original_behaviors.py',HERE/'starlight_sound_cleanup_facts_20261112.json',l.BUFF_CAPTURE,l.CATEGORY_CAPTURE,l.TEMP_BUFF_CAPTURE,l.TEMP_CATEGORY_CAPTURE,l.WEAR_BUFF_CAPTURE,l.WEAR_CATEGORY_CAPTURE):sources[str(path.resolve())]=sha(path.read_bytes())
facts=dict(schema='original-six-peach-model-and-cleanup-static-v1',static_only=True,no_live_RPM=True,native_calls=False,process_writes=False,sources=sources,spans=manifest,raw_blob=binname,assembly=asmname,buff_behaviors=summary,server_QS=qs,avatar_sources=avatars,
 conclusions=[
 'All six full BuffBehavior records have three sex cases and precisely six persist event kinds: Effect, ToNPCModel, BehaviorState, HeaderInfo, DynamicSkill, CustomEffect. Add and remove sections contain no events.',
 'No Sound/SoundMood/Animation/StateAnimation/transport event is present in these six records. This does not prove the referenced effect or Morpheme network internally has no looping assets.',
 'ToNPCModel targets sex1=170000553, sex2=170000554, sex3=170000555, with ChangeCareer and ChangeGender disabled. Original avatar rows all have BornBehaviorID=-1 and DeadBehaviorID=-1.',
 'DynamicSkill explicitly contains temporary skill20201410 at left_time0.5. CustomEffect duration is10.5 with expression wz_taozibiaoqing01..06. No additional nonzero server Buff/Skill reference appears in the six original behavior event trees.',
 'Original server definitions independently use group401655, category115, speed walk/back -150, StatusInteraction1 and LearnSkill20201410; callbacks are preserved below. Client DynamicSkill is presentation and does not replace server LearnSkill.',
 'Active model controller teardown is native, despite empty removeSection:19FEB20 stops every controller through vt18 before deletion; model vt18=19F3600, active-state2→vt68=19F91C0→1A3AC80. Actor/world gate must remain valid for restoration.',
 'Activation19F9170→1A3A480 and restore19F91C0→1A3AC80 call1A8D9C0 after saving position/rotation. Base view replacement at1A8DABB writes actor+578. Restore also clears actor+1408..1420 transformation state.',
 'Both activation descriptor+38 at1A3A7CA and restore descriptor+38 at1A3B010/1A3B1F9 are2. Descriptor2→NetworkDesc at1A8D41D. NetworkDesc constructor uses VT54AC490, whose vt0=6DAC50 returns2.',
 'Service initialization6A5932 reads67ED3C0,6A5964/6B installs GeEntityModuleImpl VT54870E0,6A59D6 writes service slot+28. Therefore1A8D457 service vt10 resolves182BA40.',
 '182BA40 calls desc vt0 and branches type2 at182BA65.182BA85 uses allocator6882DA8, set by583D19/20 to183A290, which calls constructor183BFD0. This constructs QSActorMorphemeImpl VT548B1F8.182C0FC invokes its vt690=183EAA0 NetworkDesc Create; successful path returns this same object at182C132.',
 'QSActorMorphemeImpl VT548B1F8+1E8 is182D240:488b810001000048059c000000c3. Getter returns *(view+100)+9C. TerrainBridge existing getter whitelist and physics pointer+100 / XYZ+9C,+A0,+A4 remain valid for the peach base view. No additional getter whitelist entry is required.',
 'Original unit secondary getter1A8E7D0 prefers this+560 then this+558, where this=actor+20, i.e. actor+580 then+578. Existing TerrainBridge view selection matches the original. An already active alternate transport view retains original precedence; this fixed peach investigation does not assert compatibility of every unrelated mounted view.',
 'Cleanup ordering recommendation: remove the exact original Buff while actor is alive, let native persistent-controller stop restore original model, then remove any owning actor. For same-group replacement, stop old Buff before applying new; do not synthesize a second root/default model event.'
 ],unknowns=['No live peach transformation, TerrainBridge sampling, input or native call was exercised in this static task. Parent QA is separate.','Referenced Morpheme networks/effect assets may internally loop; six behavior records contain no explicit sound or animation loop instruction.','Visual and actor teardown guards/creation failures remain original native branches; successful model creation static path is proved, not live timing.'])
out=HERE/'peach_native_model_facts_20261112.json';out.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(file=str(out),sha256=sha(out.read_bytes()),native_blob_sha256=sha(blob),spans=len(manifest),behaviors=len(summary),avatars=len(avatars)),ensure_ascii=False))
