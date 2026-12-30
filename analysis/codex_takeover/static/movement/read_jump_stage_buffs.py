"""Owned fixed4 static Buff RPM candidate; --session only, no live on import.

Same exact-owner/image/ctime/module/SHA17-codeguard boundaries as the frozen
64-skill reader. One1MiB/10s batch. No MainPlayer/active Buff cache/Store read,
input, resource loading, native calls, injection or process writes.
"""
from pathlib import Path
import argparse,hashlib,json,sys,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.movement import read_special_jump_resources as owner
from static.movement.jump_stage_buff_reader import load_request,read_stage_buffs,BATCHES,REQUEST,FROZEN_BASE
from read_tiger_tail_skill_conditions import validate_session


def source_hashes(request):
    out=owner.source_hashes(request)
    paths=[Path(__file__),REQUEST,Path(__file__).with_name('jump_stage_buff_reader.py'),Path(__file__).with_name('build_jump_stage_buff_request.py')]
    paths.extend(Path(__file__).with_name(name)for name in FROZEN_BASE)
    out.update({str(p.relative_to(CORE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    return out


def capture(rd,base,proof,exe_hash,batch='stage_buffs'):
    if batch!='stage_buffs':raise ValueError('Fixed4 Buff capture batch')
    namespace=dict(owner.capture.__globals__)
    namespace.update(BATCHES=BATCHES,read_special_jump_resources=lambda rd,base,batch:read_stage_buffs(rd,base))
    parser=types.FunctionType(owner.capture.__code__,namespace,'capture_fixed4_buffs',owner.capture.__defaults__)
    return parser(rd,base,proof,exe_hash,batch)


def run(token):
    validate_session(token);load_request()
    namespace=dict(owner.run_part.__globals__)
    namespace.update(BATCHES=BATCHES,load_request=load_request,source_hashes=source_hashes,capture=capture)
    runner=types.FunctionType(owner.run_part.__code__,namespace,'owned_fixed4_stage_buff_run',owner.run_part.__defaults__)
    out=runner(token,'stage_buffs')
    out.update(schema='owned-fixed4-static-jump-stage-buffs-v1',static_definitions_only=True,
        active_buff_cache_read=False,current_buff_serial_read=False,lifecycle_recovered=False)
    return out


def output_paths(token):
    validate_session(token);p=CORE/'static/movement'/(token+'_jump_stage_buffs.json');return p,p.with_suffix('.error.json')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    out,error=output_paths(args.session)
    if out.exists()or error.exists():raise FileExistsError('Stage Buff capture/error already exists; never overwrite')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=args.session,error=repr(exc)[:4096]),f,ensure_ascii=False,indent=2)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(str(out))


if __name__=='__main__':main()
