from pathlib import Path
import sys,json,hashlib,struct,io,contextlib
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[2]
sys.path[:0]=[str(HERE),str(CORE),str(CORE/'static')]
import literal_skill_books as books
import current_listen_static as s
sha=lambda b:hashlib.sha256(b).hexdigest()
probe=json.loads((HERE/'prologue_behavior_parse_probe_20261112.json').read_text('utf-8'));behaviors=probe['rows'];assert len(behaviors)==5
blob=bytearray();records=[]
for r in behaviors:
 raw=(HERE/r['source']['file']).read_bytes();row=r['row'];at=row['_serialized_offset'];n=row['_serialized_bytes'];body=raw[at:at+n]
 assert sha(raw)==r['source']['sha256']and sha(body)==row['_serialized_sha256']
 tag=b'\x15\0'if r['id']>10000000 else b'\x05\0';assert raw[at+n:at+n+2]==tag
 records.append(dict(id=r['id'],source=r['source'],offset=at,length=n,sha256=sha(body),blob_offset=len(blob),next_record_tag=tag.hex()));blob.extend(body)
(HERE/'prologue_original_behavior_records_20261112.bin').write_bytes(blob)
material=books.material();skills=[material['rows'][id]for id in(20201402,20201403,20201405)];buffs=[books.buff_material()[id]for id in(401645,401646,401648,401649)]
for r in skills+buffs:assert sha(bytes.fromhex(r['raw_hex']))==r['raw_sha256']
assert buffs[-1]['behavior']==0
summary=[]
for r in behaviors:
 row=r['row'];out=dict(id=r['id'],record_sha256=row['_serialized_sha256'])
 if r['id']>10000000:
  elements=[]
  for e in row['mBehaviorElements']:
   strands=[]
   for typ in('mAttackerInfos','mDefenderInfos','mPuppetInfos','mAffectedInfos'):
    for strike in e[typ]:strands.append(dict(role=typ,strike={k:v for k,v in strike.items()if not k.startswith('_')and k!='mBehaviorCases'},cases=[dict(sex=c['enSex'],events={k:v for k,v in c['mBehaviorAtom'].items()if isinstance(v,list)and v})for c in strike['mBehaviorCases']]))
   elements.append(dict(usage=e['mElementUsage'],strands=strands))
  out['elements']=elements
 else:out['cases']=[dict(sex=c['enSex'],sections={ph:{k:v for k,v in c[ph].items()if isinstance(v,list)and v}for ph in('addSection','persistSection','removeSection')})for c in row['mBehaviorCases']]
 summary.append(out)
spans=[(0x1d13c60,9,'15F receive trampoline'),(0x3717d40,0xc9d,'15F full dispatcher and null behavior branch'),(0x3718c10,0x26f,'behavior construction lookup and null return'),(0x37196a7,0x14,'behavior lookup failure return'),(0x371a6a0,0x280,'default descriptor FullSkill behavior and flags'),(0x371acf4,44,'wire flag jump table'),(0x2cc3750,0x19a0,'fixed packet event processing'),(0x2cc77b0,0x114,'position-prepass only event40'),(0x2cc7d40,0x4f8,'per-descriptor flag callback dispatch'),(0x2cc8240,0x297,'original per-skill client script gate'),(0x62e440,0xfc,'register native flag callbacks'),(0xf6d1dc,6,'flag1 calls ISkillPlayer virtual30'),(0x26b12d0,6,'flag40 calls ISkillPlayer virtual58'),(0x1a7da70,0x48,'current preprocessor sn getter matching skill and flow'),(0x1a671a0,0x479,'existing behavior override map lookup'),(0x1a7b7f0,0x497,'mainplayer onSkillStart'),(0x1a7bcd0,0x1e9,'typed child cast callback branches'),(0x1a29390,0x3b1,'generic start facing/flags callback'),(0x1a299e0,0x18b,'mainplayer onSkillDefault script gate'),(0x19fc977,0x204,'Buff sound and mood native creation'),(0x19f88c0,0x112,'Buff mood enter and stop'),(0x19f8750,0x90,'Buff sound stop'),(0x19feb20,0x94,'Buff exact controller stop-before-delete')]
code=bytearray();manifest=[];asm=io.StringIO()
for va,n,why in spans:
 b=s.rd(va,n);assert len(b)==n;manifest.append(dict(va=hex(va),bytes=n,blob_offset=len(code),sha256=sha(b),purpose=why));code.extend(b)
 if va!=0x371acf4:
  with contextlib.redirect_stdout(asm):s.dis(va,n)
for va,n,why in((0x54af540,0x208,'MainPlayer ISkillPlayer vtable'),):
 b=s.rd(va,n);manifest.append(dict(va=hex(va),bytes=n,blob_offset=len(code),sha256=sha(b),purpose=why));code.extend(b)
(HERE/'prologue_native_consumer_20261112.bin').write_bytes(code);(HERE/'prologue_native_consumer_20261112.asm.txt').write_text(asm.getvalue(),encoding='utf-8')
paths=[Path(__file__),HERE/'parse_prologue_original_behaviors.py',HERE/'parse_cylinder_serialized_behaviors.py',HERE/'parse_peach_original_behaviors.py',HERE/'cylinder_binary_reflection_schemas_20261112.json',HERE/'cylinder_extra_reflection_schemas_20261112.json',HERE/'peach_original_buff_behaviors_20261112.json',HERE/'cylinder_original_behavior_facts_20261112.json',HERE/'starlight_sound_cleanup_facts_20261112.json',s.EXE_PATH,s.DUMP_PATH,s.MAP_PATH,books.CAPTURE,books.TEMP_SKILL_CAPTURE,books.BUFF_CAPTURE,books.CATEGORY_CAPTURE,books.TEMP_BUFF_CAPTURE,books.TEMP_CATEGORY_CAPTURE]
paths +=[HERE/n for n in('prologue_original_behavior_records_20261112.bin','prologue_native_consumer_20261112.bin','prologue_native_consumer_20261112.asm.txt')]
facts=dict(schema='original-prologue-static-fixed-family-closure-v1',static_only=True,no_RPM=True,native_calls=False,production_changes=False,book=material['books'][2020118],skills_full_raw=skills,buffs_full_raw=buffs,original_nonzero_behaviors=behaviors,behavior_records=records,behavior_inventory=summary,native_spans=manifest,sources={str(p.resolve()):sha(p.read_bytes())for p in paths},
 conclusions=[
 'Original2020118 learns20201402; CT_INSTANT0/castLength0. Root20201402 has precisely one usage1 EU_DEFAULT, no START/CHANT. Original hidden20201403 behaviorID0 has no independent authored animation;20201405 has only EU_DEFAULT.',
 'Root common sex0 DEFAULT strike45 contains animation88083 at0, time32.459999084, stateType3, loopType1, loopTime28.139999390; native client Buff1002 at0 duration18.139999390; weapon hidden at0 time32.459999084, revert1. Disabled KeyEvent enable0 is preserved. No movement/model/transport event appears.',
 'Stop20201405 DEFAULT strike0 contains animation base/extra=-1,stateType4,time1,StrongAttack priority at1,interruptByMove1;native client Buff1002 duration4.320000172. This is an authored stopping/state-change behavior; do not substitute an invented animation.',
 '401645 common sex0 persist has loopSound PC/suit/M_Fashion_BalletDance at1.1,resource time2.005,type0,useKeyOff0,mainPlayerOnly1;Mood11 resources at0.066667(enable1)and3.216667(enable0),both time0. Native persistent mode sets controller end to max float for sound/mood at19FCA15/19FCB15; do not treat resource m_fTime alone as confirmed sound completion.',
 '401646 common sex0 persist has only DynamicSkill at0.1,addForSelf1,mSkillLevelGroups=[20201405]. Server Persist separately learns20201403 and20201405 and changes SpeedWalk/SpeedBack by-250 each. The visible dynamic bar is only05; do not invent a03 bar entry.',
 '401648 has male/female/loli cases; each persist6FX at0 except foot trail at18,remove1FX WZ_TIANEWU_DIMIAN_A. Loli scale0.8; M/F1.0. All explode/randomSkill/embeddedBuff references remain0/0/-1. No additional nonzero server dependency is present.',
 '401649 is original behavior0,categories[0],param0. Its full original QS row is in236576dce2314172a51f36a00cf33a63_temporary_buffs.json and matching category capture. No new BuffBehavior401649 is required or found in the fixed WaiZhuang carrier.',
 'Root Logic sex Male/Loli CastSkill03 delay18140,Add64828140,Add64532460;Female19320/29320/33640.03 Needs645 elseBlock;Logic Add646 persist0.05 Clear646 then Add6495000.645/649 allow Category1=9 or03 or05;646 allow category9;648 allow category9 or03;other outgoing skills destruct. All four BuffIn1012/3101/12080 destruct. Raw QS postfix predicates preserved below.',
 'All actual nonzero behavior records parse to exact next-record tags. No new reflection schema was introduced. This resource inventory is fully closed to the fixed server roots/Buffs plus already-known native presentation1002,animation88083,sound path/Mood11 and effect assets.',
 'Existing one Entry timer can emit one immediate original root DEFAULT,execute root original Logic/AddBuff once,and schedule hidden03 original Logic at the gender delay. Do not delay the root DEFAULT until03;do not invent a separate03 action. Treat numeric server CastSkill delay as the existing explicit LOCAL milliseconds rule,not newly proved original server clock semantics.',
 'Stop05 clears only646 and adds649;645/648 have their own original lifetimes and callbacks. Do not manually clear645/648 just because05 was used. Exact-instance original Buff cleanup stops persistent sound/mood controllers; retain648 remove FX. No global StopSound/music reset is justified.',
 'Native15F:1D13C60→3717D40.371A701/707 initializes descriptor behavior fromFullSkill+1A0.03 full raw has+1A0=0,+58=0,+41/+45=0,+215=0,+21C=0.3718E37 missing-behavior lookup branches3718E42→37196A7 before behavior construction;second lookup3718604 miss→3718637→3718853 skips authored playback.',
 'Exact existing DEFAULT101 packet has no target/hit/state events. Its only optional direction36 looks up newcast SN via370FAE0 and skips at2CC4137→4187 when no behavior instance exists. It does not search or overwrite root1402 SN.',
 'STANDARD101 wire mapping is bit0→internal1 and bit8→internal0x40,so standard callbacks still run;do not label empty-behavior15F a complete no-op.2CC7D40 registers native1→ISkillPlayer30 and0x40→58. MainPlayer secondaryVT54AF54030=1A7B7F0,58=1A299E0. Start preprocessor teardown only matches same skillID/flow;root1402 differs03. Typed cast callback1A7BCD0 exits for03+58=0;default script callback exits on03+215=0. Checked fixed branches do not start a new animation or dispose an unrelated1402 behavior.',
 'Family data creates no player behavior replacement map entry.1A671A0 still consults existing replacement map keyed descriptor behavior before lookup;this static audit does not prove arbitrary external override state for key0 absent. The unchanged-behavior conclusion is limited to this fixed original family and no externally supplied behavior override.'
 ],boundaries=['Original root resource has sex0 common timing32.46/28.14 even though root QS gender values differ. This audit does not invent gender-specific native animation duration by replacing authored floats.','No auditory/render/physics/live15F observation or original server CastSkill scheduler execution was performed.','mSoundMoodEnable is original resource data;original CBuffSoundMood enter19F88C0 uses moodID atresource+14 and does not branch on that flag;stop19F8950/destructor disable via original audio manager. Do not assert resource second item alone globally disables mood at3.216667.','Raw sound/fx/network assets are referenced but not re-extracted or audited internally in this fixed behavior inventory.','Packet prepass may perform original UI/facing notifications. Missing behavior proves no authored replacement animation; it is not a claim all native state is untouched.'])
out=HERE/'prologue_original_behavior_facts_20261112.json';out.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(file=str(out),sha256=sha(out.read_bytes()),records=len(records),native_spans=len(manifest),skills=[r['id']for r in skills],buffs=[r['id']for r in buffs]),ensure_ascii=False))
