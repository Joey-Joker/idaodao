"""One owned fixed cached-resource RPM batch, role-selection allowed.

Only --session and five fixed --batch values. No MainPlayer, Portal or Store
reads; no injection, native/getter calls, resource loading or gameplay writes.
Aggregate guard/resource/recheck RPM is bounded by 1MiB and 10 seconds.
"""
from pathlib import Path
import argparse,ctypes as c,hashlib,json,time
from ctypes import wintypes as w
from read_gaibang_phase_resources import validate_session,validate_record,validate_code_guards,validate_behavior_guards,BoundedRead,MAX_BYTES,MAX_SECONDS
from read_joint_skill_conditions import verify_record_unchanged
from static.combat.basic_attack_motion_reader import read_basic_motion,BATCHES,PAIRS,KEYFRAME_BATCHES,BUFF_BATCH

HERE=Path(__file__).resolve().parent
SOURCE_PATHS=('read_basic_attack_motion_resources.py','static/combat/basic_attack_motion_reader.py',
 'read_gaibang_phase_resources.py','read_joint_skill_conditions.py','read_tiger_tail_skill_conditions.py',
 'static/combat/gaibang_skill_lookup_native.json','static/combat/gaibang_behavior_lookup_native.json',
 'static/combat/gaibang_xp_event_type_evidence.json','static/careers/WUDU_NATIVE_MOVEMENT_AUDIT.txt',
 'static/careers/TAIBAI_DASH_FINDINGS.txt','static/careers/read_all_career_motion.js',
 'static/combat/basic_keyevent_layout_20261102.json','static/combat/basic_keyevent_layout_20261102.txt',
 'static/combat/build_basic_keyevent_layout_20261102.py',
 'static/combat/shaolin_buff_behavior_layout_20261102.json','static/combat/shaolin_buff_behavior_layout_20261102.txt')

BUFF_PROOF_SHA='9e22de7b5222496f92b070f52477a75ec094a236b2e11153331696d636e920ee'

def validate_buff_guards(rd,base,exe_hash):
 path=HERE/'static/combat/shaolin_buff_behavior_layout_20261102.json';raw=path.read_bytes()
 if len(raw)>32768 or hashlib.sha256(raw).hexdigest()!=BUFF_PROOF_SHA:raise ValueError('Frozen original Buff28 proof SHA256 required')
 proof=json.loads(raw);layout=proof.get('original_layout',{})
 if(proof.get('schema')!='native-stBuffBehavior-reflection-layout-20261102-v1'or proof.get('exe_sha256')!=exe_hash or
    proof.get('no_live_operations')is not True or layout.get('size')!=28 or layout.get('vtable')!='0x537f990'or
    layout.get('rtti')!='.?AUstBuffBehavior@@'or len(proof.get('guards',{}))!=6):raise ValueError('Exact original Buff28 proof required')
 checked=[]
 for name,row in proof['guards'].items():
  va=int(row['va'],16);size=row['bytes'];expected=bytes.fromhex(row['hex'])
  if not 0x400000<=va<0x8000000 or type(size)is not int or not 0<size<=128 or len(expected)!=size:raise ValueError('Buff layout native guard bounds')
  if hashlib.sha256(expected).hexdigest()!=row['sha256']or rd(base+va-0x400000,size)!=expected:raise ValueError('Original Buff layout code guard mismatch')
  checked.append(dict(name=name,va=row['va'],size=size))
 # Exact original virtual getter binding; never calls that getter.
 if rd(base+0x537f990-0x400000+8,8)!=(base+0x84f680-0x400000).to_bytes(8,'little'):raise ValueError('Buff exact typegetter vtable binding mismatch')
 return checked

KEY_GUARDS=((0x4a30072,'41b91000000041b810000000'),(0x4a3013a,'4883c108'),
 (0x4a30188,'41b802000000'),(0x4a301fe,'4883c10a'),(0x4a3024c,'41b801000000'),
 (0x4a30316,'4883c10c'),(0x4a30364,'41b804000000'))

def validate_keyevent_guards(rd,base,exe_hash):
 path=HERE/'static/combat/basic_keyevent_layout_20261102.json';blob=path.read_bytes()
 if len(blob)>32768:raise ValueError('Bounded KeyEvent layout proof required')
 proof=json.loads(blob)
 expected=[dict(va=hex(p),size=len(raw)//2,expected_hex=raw)for p,raw in KEY_GUARDS]
 if(proof.get('schema')!='original-keyevent16-layout-proof-20261102-v1'or proof.get('read_only')is not True or
    proof.get('original_exe_sha256')!=exe_hash or proof.get('type')!=49 or proof.get('vtable')!='0x537f840'or
    proof.get('size')!=16 or proof.get('duration_field')is not False or proof.get('guards')!=expected):raise ValueError('Exact KeyEvent16 native proof required')
 for row in expected:
  if rd(base+int(row['va'],16)-0x400000,row['size'])!=bytes.fromhex(row['expected_hex']):raise ValueError('Original KeyEvent layout code mismatch')
 return expected

def source_hashes():
 return {p:hashlib.sha256((HERE/p).read_bytes()).hexdigest()for p in SOURCE_PATHS}

def capture(rd,base,proof,behavior_proof,exe_hash,batch):
 if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic motion batch required')
 raw=(HERE/'static/combat/gaibang_skill_lookup_native.json').read_bytes()
 if json.loads(raw)!=proof:raise ValueError('Exact original lookup proof required')
 proof_sha=hashlib.sha256(raw).hexdigest()
 guards=validate_code_guards(rd,base,proof,exe_hash)
 behavior_guards=validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
 keyevent_guards=validate_keyevent_guards(rd,base,exe_hash)if batch in KEYFRAME_BATCHES else []
 buff_guards=validate_buff_guards(rd,base,exe_hash)if batch==BUFF_BATCH else []
 data=read_basic_motion(rd,base,batch)
 if(data.get('requested_skills')!=[s for s,b in PAIRS[batch]]or data.get('requested_behaviors')!=[b for s,b in PAIRS[batch]]or
    data.get('stable')is not True or data.get('read_only')is not True or data.get('truncated')is not False):raise ValueError('Exact immutable fixed motion scope required')
 validate_code_guards(rd,base,proof,exe_hash);validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
 if batch in KEYFRAME_BATCHES:validate_keyevent_guards(rd,base,exe_hash)
 if batch==BUFF_BATCH:validate_buff_guards(rd,base,exe_hash)
 return dict(resources=data,native_lookup_code_guards=guards,native_behavior_code_guards=behavior_guards,native_keyevent_layout_guards=keyevent_guards,native_buff_layout_guards=buff_guards)

def run(token,batch):
 validate_session(token)
 if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic motion batch required')
 import offline_prototype as owned
 from read_panel_attributes import MODULEENTRY32W
 sources=source_hashes()
 proof=json.loads((HERE/'static/combat/gaibang_skill_lookup_native.json').read_text(encoding='utf8'))
 behavior_proof=json.loads((HERE/'static/combat/gaibang_behavior_lookup_native.json').read_text(encoding='utf8'))
 path=owned.RUNS/(token+'.json');record=owned.load_record(path);game=validate_record(record,token,owned.EXE,owned.EXPECTED_EXE)
 if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Exact executable SHA256 required')
 def owned_pair():
  for key in('owner','game'):
   h=owned.owned_handle(record[key])
   if not h:raise ValueError('Exact owner/game PID image creation changed')
   owned.close(h)
 owned_pair()
 api=owned.api;read=api('ReadProcessMemory',w.BOOL,w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t))
 snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
 first=api('Module32FirstW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W));following=api('Module32NextW',w.BOOL,w.HANDLE,c.POINTER(MODULEENTRY32W))
 handle=owned.open_process(0x1000|0x10,False,game['pid']);owned.checked(handle)
 try:
  expected={k:game[k]for k in('exe','created')}
  if owned.identity(handle)!=expected:raise ValueError('Read handle exact game identity required')
  snap=snapshot(0x8|0x10,game['pid'])
  if not snap or snap==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
  try:
   item=MODULEENTRY32W();item.dwSize=c.sizeof(item);ok=first(snap,c.byref(item));base=None;seen=0
   while ok:
    seen+=1
    if seen>4096:raise ValueError('Module enumeration bound')
    if Path(item.szExePath).resolve()==owned.EXE.resolve():base=item.modBaseAddr;break
    ok=following(snap,c.byref(item))
   if type(base)is not int or not base:raise ValueError('Exact owned main module absent')
  finally:owned.close(snap)
  def raw_read(address,size):
   buffer=c.create_string_buffer(size);got=c.c_size_t();owned.checked(read(handle,address,buffer,size,c.byref(got)))
   if got.value!=size:raise ValueError('Partial owned static-resource read')
   return buffer.raw
  rd=BoundedRead(raw_read);result=capture(rd,base,proof,behavior_proof,owned.EXPECTED_EXE,batch)
  final=owned.load_record(path);validate_record(final,token,owned.EXE,owned.EXPECTED_EXE);verify_record_unchanged(record,final);owned_pair()
  if owned.identity(handle)!=expected or owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('Final executable/process identity changed')
  if source_hashes()!=sources:raise ValueError('Resource capture source changed')
  return dict(schema='owned-fixed-basic-motion-resources-v1',read_only=True,method='ReadProcessMemory',session=token,batch=batch,
   game=game,owner=record['owner'],module_base=hex(base),exe_sha256=owned.EXPECTED_EXE,sources=sources,
   bytes_read=rd.bytes_read,rpm_calls=rd.calls,rpm_elapsed_seconds=rd.last_read_at-rd.started,max_rpm_bytes=MAX_BYTES,max_rpm_seconds=MAX_SECONDS,
   capture_complete=not result['resources']['missing_skills']and not result['resources']['missing_behaviors'],
   mainplayer_required=False,role_store_read=False,portal_read=False,native_calls=False,process_writes=False,resource_loading=False,**result)
 finally:owned.close(handle)

def output_paths(token,batch):
 validate_session(token)
 if type(batch)is not str or batch not in BATCHES:raise ValueError('Fixed basic motion batch required')
 out=HERE/'static/combat'/(token+'_basic_motion_'+batch+'.json')
 return out,out.with_suffix('.error.json')

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);parser.add_argument('--batch',required=True,choices=BATCHES);args=parser.parse_args(argv)
 out,error=output_paths(args.session,args.batch)
 if out.exists()or error.exists():raise FileExistsError('This session capture exists; refusing overwrite')
 claim=out.with_suffix('.claim.json')
 with claim.open('x',encoding='utf8')as stream:json.dump(dict(session=args.session,batch=args.batch,read_only=True,sources=source_hashes()),stream)
 try:result=run(args.session,args.batch)
 except Exception as exc:
  with error.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,session=args.session,batch=args.batch,error=repr(exc)[:4096]),stream,ensure_ascii=False,indent=2)
  raise
 with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
 print(str(out))

if __name__=='__main__':main()
