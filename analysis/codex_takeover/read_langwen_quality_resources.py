"""Owned fixed250 Langwen quality prefixes; <=256KiB/10s; no game input or writes."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original
from static.equipment_growth.craft_fragment_resource_reader import capture_templates
HERE=Path(__file__).resolve().parent
REQUEST=HERE/'static/equipment_growth/langwen_quality_read_request.json'
REQUEST_SHA='bfa6b5eb166b632a02851622ddd567491fcbb177c6c3f96278c65af1d544b71b'

def load_request():
    raw=REQUEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed250 Langwen request changed')
    request=json.loads(raw)
    for path,digest in request['evidence_files'].items():
        if hashlib.sha256((HERE/path).read_bytes()).hexdigest()!=digest:raise ValueError('Langwen quality original proof changed')
    from native_langwen import catalog
    if request['ids']!=sorted({int(r['nItemId'])for r in catalog()['items'].values()}):raise ValueError('Langwen quality request differs from original cultivate item set')
    return request

class BoundedRead(original.BoundedRead):
    def __call__(self,address,size):
        if type(size)is not int or self.bytes_read+size>262144:raise ValueError('Langwen quality256KiB read budget')
        return super().__call__(address,size)

def source_hashes(request):
    paths=[Path(__file__),REQUEST,HERE/'static/equipment_growth/craft_fragment_resource_reader.py',
        HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',
        HERE/'native_langwen.py',HERE/'static/equipment_growth/langwen_source_inventory.json']
    paths.extend(HERE/p for p in request['evidence_files'])
    return {p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def capture(read,base,unused_proof,exe_hash,request):return dict(conditions=capture_templates(read,base,request=request))

def run(token):
    original.validate_session(token);load_request()
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=load_request,capture=capture,source_hashes=source_hashes,BoundedRead=BoundedRead,MAX_BYTES=262144)
    result=types.FunctionType(original.run.__code__,namespace,'run_owned_langwen_quality',original.run.__defaults__)(token)
    result['schema']='owned-fixed250-langwen-quality-prefix20-v1';return result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args(argv)
    original.validate_session(args.session)
    target=HERE/'static/equipment_growth'/(args.session+'_langwen_quality_resources.json');error=target.with_suffix('.error.json')
    if target.exists()or error.exists():raise FileExistsError('Langwen quality capture for this session already exists')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf8')as stream:json.dump(dict(session=args.session,read_only=True,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with target.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(target)

if __name__=='__main__':main()
