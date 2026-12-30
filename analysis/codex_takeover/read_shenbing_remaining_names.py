"""Owned fixed14 drinking trees and bounded original God-Buff name evidence."""
from pathlib import Path
import argparse,hashlib,json,types
import read_shenbing_combat_resources as owner
from static.shenbing.passive_resource_reader import request,read_drinking_skills
from static.shenbing.passive_name_only_reader import read_passive_candidate_names
HERE=Path(__file__).resolve().parent

def source_hashes():
    paths=[Path(__file__),Path(owner.__file__),HERE/'static/shenbing/passive_resource_reader.py',
        HERE/'static/shenbing/passive_name_only_reader.py',HERE/'static/shenbing/active_resource_reader.py',
        HERE/'static/shenbing/passive_catalog.json',HERE/'native_shenbing_passives.py',
        HERE/'static/combat/entry_buff_condition_reader.py',owner.PROOF,HERE/'read_tiger_tail_skill_conditions.py']
    paths.extend(HERE/ref['path']for ref in request()['sources'])
    return {str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def run(token):
    namespace=dict(owner.run.__globals__)
    namespace.update(load_request=request,hashes=source_hashes,read_active_resources=read_drinking_skills,
        read_advanced_decos=read_passive_candidate_names,
        read_skill_cd_bindings=lambda *args:dict(status='not_requested',rows=[],missing=[]))
    result=types.FunctionType(owner.run.__code__,namespace,'run_fixed_drinking_names')(token)
    result.update(schema='owned-shenbing-drinking-name-resources-v1')
    result['drinking']=result.pop('active');result['candidate_names']=result.pop('advanced');result.pop('cooldowns')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);a=p.parse_args();owner.validate_session(a.session)
    out=HERE/'static/shenbing'/(a.session+'_drinking_names.json');error=out.with_suffix('.error.json')
    if out.exists()or error.exists():raise FileExistsError('One-shot drinking/name capture already exists')
    try:result=run(a.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as f:json.dump(dict(read_only=True,session=a.session,error=repr(exc)),f)
        raise
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(out)

if __name__=='__main__':main()
