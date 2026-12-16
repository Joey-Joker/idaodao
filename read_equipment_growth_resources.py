"""Owned fixed-nine/fixed-six equipment-table RPM; optional fixed batch selection."""
from pathlib import Path
import argparse,hashlib,json,types
import read_entry_buff_conditions as original
from static.equipment_growth.growth_resource_reader import capture_tables,load_request,REQUEST
HERE=Path(__file__).resolve().parent
FUMO=HERE/'static/equipment_growth/fumo_table_request_v4.json'
FUMO_SHA='4c660982dc63f5941c39576e65545fba1b1c431667f6f0f81aab59bcb0d9012e'

class BoundedRead(original.BoundedRead):
    def __call__(self,address,size):
        if type(size)is not int or self.bytes_read+size>2*1024*1024:raise ValueError('Equipment aggregate2MiB read budget')
        return super().__call__(address,size)

def source_hashes(request):
    paths=[Path(__file__),REQUEST,HERE/'static/equipment_growth/growth_resource_reader.py',
        HERE/'static/equipment_growth/growth_metadata_native.txt',HERE/'read_entry_buff_conditions.py',
        HERE/'read_tiger_tail_skill_conditions.py',FUMO,HERE/'static/equipment_growth/fumo_metadata_native.txt']
    return {p.relative_to(HERE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def capture(read,base,unused_proof,exe_hash,request):
    if exe_hash!=request['source_exe_sha256']:raise ValueError('Equipment original executable mismatch')
    return dict(conditions=capture_tables(read,base,request=request))

def run(token,batch):
    original.validate_session(token)
    if batch=='growth':request=load_request()
    elif batch=='fumo':
        raw=FUMO.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=FUMO_SHA:raise ValueError('Fixed Fumo table request changed')
        request=json.loads(raw)
    else:raise ValueError('Unknown fixed equipment read batch')
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:request,capture=capture,source_hashes=source_hashes,BoundedRead=BoundedRead,MAX_BYTES=2*1024*1024)
    runner=types.FunctionType(original.run.__code__,namespace,'run_owned_equipment_tables',original.run.__defaults__)
    result=runner(token);result['schema']='owned-fixed-equipment-growth-tables-v1';result['batch']=batch
    return result

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True)
    parser.add_argument('--batch',choices=('growth','fumo'));args=parser.parse_args(argv)
    original.validate_session(args.session)
    batches=(args.batch,) if args.batch else ('growth','fumo')
    targets=[(batch,HERE/'static/equipment_growth'/(args.session+'_'+batch+'_resources.json')) for batch in batches]
    if any(p.exists() or p.with_suffix('.error.json').exists() for _,p in targets):raise FileExistsError('Equipment capture for this session already exists')
    identity=None
    for batch,target in targets:
        error=target.with_suffix('.error.json')
        try:
            result=run(args.session,batch);current={k:result[k] for k in ('game','owner','module_base','exe_sha256','sources')}
            if identity is not None and current!=identity:raise ValueError('Owned equipment process or source changed across batches')
            identity=current
        except Exception as exc:
            with error.open('x',encoding='utf8') as stream:json.dump(dict(session=args.session,batch=batch,read_only=True,error=repr(exc)),stream,ensure_ascii=False,indent=2)
            raise
        with target.open('x',encoding='utf8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
        print(target)

if __name__=='__main__':main()
