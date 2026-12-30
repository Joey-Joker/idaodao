"""One-shot owned passive65 Skills/96 Buffs with the fixed read-only owner."""
from pathlib import Path
import argparse,hashlib,json,types
import read_shenbing_combat_resources as owner
from static.shenbing.passive_resource_reader import request,read_passive_skills,read_passive_buffs

HERE=Path(__file__).resolve().parent

def source_hashes():
    inputs=[Path(__file__),Path(owner.__file__),HERE/'static/shenbing/passive_resource_reader.py',
        HERE/'static/shenbing/passive_read_request.json',HERE/'static/shenbing/active_resource_reader.py',
        HERE/'static/combat/entry_buff_condition_reader.py',owner.PROOF,HERE/'read_tiger_tail_skill_conditions.py']
    inputs.extend(HERE/ref['path'] for ref in request()['sources'])
    return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in inputs}

def run(token):
    # Private function globals reuse only the established process/identity/
    # permission/code-guard/budget/final-close implementation, never mutate it.
    namespace=dict(owner.run.__globals__)
    namespace.update(load_request=request,hashes=source_hashes,
        read_active_resources=read_passive_skills,read_advanced_decos=read_passive_buffs,
        read_skill_cd_bindings=lambda *args:dict(status='not_requested',rows=[],missing=[]))
    capture=types.FunctionType(owner.run.__code__,namespace,'run_fixed_passive_resources')
    result=capture(token);result['schema']='owned-shenbing-passive-resources-v1'
    result['skills']=result.pop('active');result['buffs']=result.pop('advanced');result.pop('cooldowns')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args();owner.validate_session(a.session)
    out=HERE/'static/shenbing'/(a.session+'_passive_resources.json');error=out.with_suffix('.error.json')
    if out.exists()or error.exists():raise FileExistsError('Passive capture already exists; no overwrite')
    try:result=run(a.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=a.session,error=repr(exc)),f)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(out)

if __name__=='__main__':main()
