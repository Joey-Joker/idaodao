"""Read two cached Yanwu behavior records using the existing owned RPM runner."""
from pathlib import Path
import argparse,hashlib,json,sys,types

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned
import read_basic_attack_motion_resources as motion_guards
from static.combat import basic_attack_motion_reader as motion

IDS=(122504463,122504464)
BATCH='yanwu_mode_behaviors'
MAX_BYTES=2*1024*1024
MAX_SECONDS=15


def source_hashes(request):
    paths=[Path(__file__),CORE/'read_entry_buff_conditions.py',
        CORE/'read_basic_attack_motion_resources.py',CORE/'read_gaibang_phase_resources.py',
        CORE/'read_tiger_tail_skill_conditions.py',CORE/'static/combat/basic_attack_motion_reader.py',
        CORE/'static/combat/gaibang_skill_lookup_native.json',CORE/'static/combat/gaibang_behavior_lookup_native.json',
        CORE/'static/combat/basic_keyevent_layout_20261102.json',CORE/'static/combat/shaolin_buff_behavior_layout_20261102.json',
        HERE/'mode_39b50831f00e4222a0cfe423adca1a49_native.json']
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def capture(rd,base,proof,exe_hash,request):
    behavior_proof=json.loads((CORE/'static/combat/gaibang_behavior_lookup_native.json').read_bytes())
    proof_sha=hashlib.sha256(owned.PROOF.read_bytes()).hexdigest()
    guards=owned.validate_code_guards(rd,base,proof,exe_hash)
    behavior_guards=motion_guards.validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
    key_guards=motion_guards.validate_keyevent_guards(rd,base,exe_hash)
    buff_guards=motion_guards.validate_buff_guards(rd,base,exe_hash)
    namespace=dict(motion.read_basic_motion.__globals__,BATCHES=(BATCH,),PAIRS={BATCH:tuple((i,i) for i in IDS)},
        BUFF_BATCH=BATCH,KEYFRAME_BATCHES=frozenset((BATCH,)))
    reader=types.FunctionType(motion.read_basic_motion.__code__,namespace)
    reader.__kwdefaults__=motion.read_basic_motion.__kwdefaults__
    resources=reader(rd,base,BATCH)
    if resources['missing_skills'] or resources['missing_behaviors']:
        raise ValueError('Yanwu cached behavior missing: '+str((resources['missing_skills'],resources['missing_behaviors'])))
    owned.validate_code_guards(rd,base,proof,exe_hash)
    motion_guards.validate_behavior_guards(rd,base,behavior_proof,proof_sha,exe_hash)
    motion_guards.validate_keyevent_guards(rd,base,exe_hash)
    motion_guards.validate_buff_guards(rd,base,exe_hash)
    return dict(conditions=dict(capture_complete=True,motion=resources),native_lookup_code_guards=guards,
        native_behavior_code_guards=behavior_guards,native_keyevent_layout_guards=key_guards,native_buff_layout_guards=buff_guards)


def run(session):
    request=dict(exact_skill_ids=list(IDS),exact_behavior_ids=list(IDS))
    bounds=dict(owned.BoundedRead.__call__.__globals__,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    init=types.FunctionType(owned.BoundedRead.__init__.__code__,bounds)
    init.__kwdefaults__=owned.BoundedRead.__init__.__kwdefaults__
    bounded=type('YanwuBehaviorRead',(),{'__init__':init,'__call__':types.FunctionType(owned.BoundedRead.__call__.__code__,bounds)})
    namespace=dict(owned.run.__globals__,load_request=lambda:request,source_hashes=source_hashes,
        capture=capture,BoundedRead=bounded,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    result=types.FunctionType(owned.run.__code__,namespace)(session)
    result.update(schema='owned-fixed-yanwu-mode-behaviors-v1',request=request)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    args=parser.parse_args();owned.validate_session(args.session)
    destination=HERE/('mode_'+args.session+'_behaviors.json');error=destination.with_suffix('.error.json')
    if destination.exists() or error.exists():raise FileExistsError('Yanwu behavior capture already exists for this session')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf-8') as stream:json.dump(dict(read_only=True,session=args.session,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with destination.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)


if __name__=='__main__':main()
