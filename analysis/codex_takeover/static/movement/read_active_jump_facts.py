"""Owned fixed659 active jump facts candidate; --session and fixed --phase only.

One-shot <=128KiB/10s; selected player's identity fields and active Buff headers
only. Never inputs, attaches, calls native code or reads Store/Portal. Import
and fixtures open no process; sole owner coordinates any eventual live run.
"""
from pathlib import Path
import argparse,hashlib,json,sys,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.movement import read_special_jump_resources as owner
from static.movement.active_jump_fact_reader import read_active_jump_facts,load_request,REQUEST,PHASES
from read_tiger_tail_skill_conditions import BoundedRead as OriginalBoundedRead,validate_session,validate_code_guards
LIMIT=128*1024


class BoundedRead(OriginalBoundedRead):
    def __call__(self,address,size):
        if type(size)is not int or self.bytes_read+size>LIMIT:raise ValueError('Active fact aggregate128KiB budget')
        return super().__call__(address,size)


def sources(request):
    paths=[Path(__file__),REQUEST,Path(__file__).with_name('active_jump_fact_reader.py'),Path(__file__).with_name('build_active_jump_fact_request.py'),
        Path(owner.__file__),CORE/'read_tiger_tail_skill_conditions.py',CORE/'read_learning_skill_resources.py',owner.PROOF]
    paths.extend(CORE/ref['path']for ref in request['sources'])
    return {str(p.relative_to(CORE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}


def capture(rd,base,proof,exe_hash,phase):
    request=load_request()
    if request['exe_sha256']!=exe_hash:raise ValueError('Fixed active fact original image hash mismatch')
    guards=validate_code_guards(rd,base,proof,exe_hash);d=read_active_jump_facts(rd,base,phase)
    validate_code_guards(rd,base,proof,exe_hash);d['fixed_capture_complete']=d['capture_complete']
    return dict(conditions=d,native_lookup_code_guards=guards)


def run(token,phase):
    validate_session(token)
    if type(phase)is not str or phase not in PHASES:raise ValueError('Fixed active observation phase required')
    load_request();namespace=dict(owner.run_part.__globals__)
    namespace.update(BATCHES=PHASES,load_request=load_request,source_hashes=sources,capture=capture,
        BoundedRead=BoundedRead,MAX_BYTES=LIMIT)
    runner=types.FunctionType(owner.run_part.__code__,namespace,'owned_fixed659_active_jump_facts',owner.run_part.__defaults__)
    out=runner(token,phase);out.update(schema='owned-fixed659-active-jump-facts-v1',phase=phase,
        mainplayer_required=True,current_buff_headers_read=True,static_definition_capture=False,active_buff_cache_read=True)
    return out


def output_paths(token,phase):
    validate_session(token)
    if type(phase)is not str or phase not in PHASES:raise ValueError('Fixed output phase required')
    p=CORE/'static/movement'/(token+'_active_jump_'+phase+'.json');return p,p.with_suffix('.error.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);parser.add_argument('--phase',required=True,choices=PHASES);args=parser.parse_args(argv)
    out,error=output_paths(args.session,args.phase)
    if out.exists()or error.exists():raise FileExistsError('Observation phase result/error already exists; never overwrite')
    try:result=run(args.session,args.phase)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=args.session,phase=args.phase,error=repr(exc)[:4096]),f,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(str(out))


if __name__=='__main__':main()
