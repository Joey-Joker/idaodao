"""Owned fixed18 Dongjian template RPM; only --session, <=256KiB/10 seconds."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original
from static.equipment_growth.craft_fragment_resource_reader import capture_templates,load_request,REQUEST
HERE=Path(__file__).resolve().parent

class BoundedRead(original.BoundedRead):
    def __call__(self,address,size):
        if type(size)is not int or self.bytes_read+size>262144:raise ValueError('Dongjian template256KiB read budget')
        return super().__call__(address,size)

def source_hashes(request):
    paths=[Path(__file__),REQUEST,HERE/'static/equipment_growth/craft_fragment_resource_reader.py',
        HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py']
    paths.extend(HERE/p for p in request['evidence_files'])
    return {p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def capture(read,base,unused_proof,exe_hash,request):return dict(conditions=capture_templates(read,base))

def run(token):
    original.validate_session(token);load_request()
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=load_request,capture=capture,source_hashes=source_hashes,BoundedRead=BoundedRead,MAX_BYTES=262144)
    runner=types.FunctionType(original.run.__code__,namespace,'run_owned_dongjian_templates',original.run.__defaults__)
    result=runner(token);result['schema']='owned-fixed18-dongjian-template-resources-v1';return result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    original.validate_session(args.session)
    target=HERE/'static/equipment_growth'/(args.session+'_craft_fragment_resources.json');error=target.with_suffix('.error.json')
    if target.exists() or error.exists():raise FileExistsError('Dongjian template capture for this session already exists')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8') as stream:json.dump(dict(session=args.session,read_only=True,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with target.open('x',encoding='utf8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(target)

if __name__=='__main__':main()
