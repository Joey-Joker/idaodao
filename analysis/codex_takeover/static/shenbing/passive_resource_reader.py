"""Fixed source-bound passive Skill/Buff supplied-RPM adapters.

No process APIs, attachment, UI/native calls, memory writes or QS evaluation.
Each adapter privately reuses an already bounded decoder; it never changes a
shared imported reader's globals. Caller owns process/build identity.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,time

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PATH=HERE/'passive_read_request.json'

def request():
    raw=PATH.read_bytes();data=json.loads(raw)
    if data.get('schema')!='shenbing-passive-read-request-v1'or data.get('read_only')is not True:
        raise ValueError('fixed passive request schema')
    for ref in data['sources']:
        source=(ROOT/ref['path']).resolve()
        if not source.is_relative_to((ROOT/'static').resolve())or hashlib.sha256(source.read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('passive resource source changed')
    for name,count in (('skill_ids',65),('exact_buff_ids',96)):
        values=data[name]
        if values!=sorted(set(values))or len(values)!=count or any(type(v)is not int or not 0<v<2**31 for v in values):
            raise ValueError('fixed passive IDs/count')
    data['request_sha256']=hashlib.sha256(raw).hexdigest()
    return data

def _private(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def read_passive_skills(rd,base,*,clock=time.monotonic,max_seconds=15.):
    data=request();reader=_private('shenbing_passive_skill_source',HERE/'active_resource_reader.py')
    source=next(r for r in data['sources']if r['path']=='static/shenbing/catalog.json')
    reader.load_request=lambda:dict(skill_ids=data['skill_ids'],optional_skill_ids=[],source=source)
    result=reader.read_active_resources(rd,base,clock=clock,max_seconds=max_seconds)
    result.update(schema='original-shenbing-passive-skill-capture-v1',request_sha256=data['request_sha256'],
                  source_request='static/shenbing/passive_read_request.json')
    return result

def read_drinking_skills(rd,base,*,clock=time.monotonic,max_seconds=15.):
    """Optional next14 source-qualified roots; does not mutate the65 manifest."""
    from native_shenbing_passives import resources
    data=resources();ids=sorted(r['skill_id']for r in data['drinking_roots'])
    if len(ids)!=14:raise ValueError('fixed fourteen original drinking roots')
    reader=_private('shenbing_drinking_skill_source',HERE/'active_resource_reader.py')
    source=next(r for r in data['sources']if r['path']=='static/skills/description_lua_audit.json')
    reader.load_request=lambda:dict(skill_ids=ids,optional_skill_ids=[],source=source)
    result=reader.read_active_resources(rd,base,clock=clock,max_seconds=max_seconds)
    result.update(schema='original-shenbing-drinking-skill-capture-v1',
                  source_request='static/shenbing/passive_catalog.json:drinking_roots')
    return result

def read_passive_buffs(rd,base,*,clock=time.monotonic,max_seconds=10.):
    if type(base)is not int or base<=0 or not 0<max_seconds<=10:raise ValueError('bounded passive Buff base/deadline')
    data=request();reader=_private('shenbing_passive_buff_source',ROOT/'static/combat/entry_buff_condition_reader.py')
    source=next(r for r in data['sources']if r['path']=='static/combat/shared_buff_resources.json')
    reader.load_request=lambda:dict(exact_buff_ids=data['exact_buff_ids'],buff_group_references=[],source=source)
    reader.REQUEST_SHA=data['request_sha256']
    started=clock();deadline=started+max_seconds
    result=reader.read_entry_buffs(rd,base,clock=clock,max_seconds=max_seconds*.85)
    used=result['read_bytes'];limit=4*1024*1024;name_bytes=0;immutable={};name_errors=[]
    def read(at,n):
        nonlocal used,name_bytes
        if(type(at)is not int or not 0x10000<=at<0x800000000000 or type(n)is not int or
           not 0<=n<=65536 or used+n>limit or name_bytes+n>512*1024 or clock()>deadline):
            raise ValueError('passive Buff string4MiB/512KiB/deadline bound')
        value=rd(at,n);used+=n;name_bytes+=n
        if type(value)is not bytes or len(value)!=n:raise ValueError('partial passive Buff string RPM')
        return value
    def fixed(at,n):
        key=at,n
        if key not in immutable:immutable[key]=read(at,n)
        return immutable[key]
    def text(at):
        if not at:return None
        result=b''
        for offset in range(0,4096,16):
            value=fixed(at+offset,16);result+=value
            if b'\0'in value:return result.split(b'\0',1)[0].decode('utf-8')
        raise ValueError('passive Buff string4096 bound')
    for row in result['rows']:
        for field in('name','description'):
            try:row[field+'_utf8']=text(int(row['string_pointers'][field],16))
            except (ValueError,UnicodeError)as error:
                row[field+'_error']=str(error);name_errors.append(dict(id=row['id'],field=field,error=str(error)))
    # A stable pointer with changing string contents is not a stable resource.
    for(at,n),value in immutable.items():
        if read(at,n)!=value:raise ValueError('passive Buff string changed')
    for row in result['rows']:
        prefix=bytes.fromhex(row['raw_hex'])
        if read(int(row['definition'],16),0xc0)!=prefix:raise ValueError('passive Buff prefix changed after name read')
    result.update(schema='original-shenbing-passive-buff-capture-v1',source_request='static/shenbing/passive_read_request.json',
        string_errors=name_errors,capture_complete=result['capture_complete']and not name_errors,
        read_bytes=used,read_byte_limit=limit,string_bytes=name_bytes,elapsed_seconds=clock()-started)
    return result
