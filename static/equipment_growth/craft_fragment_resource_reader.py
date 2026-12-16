"""Original lower-bound lookup of the fixed eighteen Dongjian templates."""
from pathlib import Path
import hashlib,json,struct

REQUEST=Path(__file__).with_name('craft_fragment_read_request.json')
REQUEST_SHA='f16876ce56c31d6041ae303e5a96925b774b7941d5ad2b6c63684ac27242aa0c'

def load_request():
    raw=REQUEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Fixed Dongjian template request changed')
    request=json.loads(raw)
    for path,digest in request['evidence_files'].items():
        if hashlib.sha256((REQUEST.parents[2]/path).read_bytes()).hexdigest()!=digest:raise ValueError('Dongjian original lookup evidence changed')
    return request

def capture_templates(read,base,*,request=None):
    request=load_request()if request is None else request
    at=lambda va:base+va-0x400000
    def guards():
        for guard in request['code_guards']:
            expected=bytes.fromhex(guard['hex'])
            if read(at(guard['va']),len(expected))!=expected:raise ValueError('Dongjian original lookup code changed')
    def qword(p):return struct.unpack('<Q',read(p,8))[0]
    def text(pointer,maximum):
        if not pointer:return ''
        content=b''
        for offset in range(0,maximum,32):
            block=read(pointer+offset,min(32,maximum-offset));end=block.find(b'\0')
            if end>=0:return (content+block[:end]).decode('utf8')
            content+=block
        raise ValueError('Dongjian template string bound')
    guards();world=qword(at(request['world_global_va']))
    if not world:raise ValueError('Dongjian resource world not initialized')
    manager=qword(world+request['manager_offset'])
    if not manager:raise ValueError('Dongjian normal item manager not initialized')
    header=read(manager+request['vector_offset'],16);begin,end=struct.unpack('<QQ',header);stride=request['stride']
    size=end-begin
    if size<0 or size%stride or size//stride>request['lookup']['max_count']:raise ValueError('Dongjian original item table bounds')
    count=size//stride;rows={};missing=[];selected=[]
    for wanted in request['ids']:
        low=0;high=count;steps=0
        while low<high:
            steps+=1
            if steps>request['lookup']['max_steps_per_id']:raise ValueError('Dongjian original lower-bound step limit')
            mid=(low+high)//2;key=struct.unpack('<i',read(begin+mid*stride,4))[0]
            if key<wanted:low=mid+1
            else:high=mid
        if low==count or struct.unpack('<i',read(begin+low*stride,4))[0]!=wanted:
            missing.append(wanted);continue
        address=begin+low*stride;read_size=request.get('read_prefix_bytes',stride)
        raw=read(address,read_size)
        row={'template_id':wanted,'raw_hex'if read_size==stride else'raw_prefix_hex':raw.hex()}
        if struct.unpack_from('<i',raw)[0]!=wanted:raise ValueError('Dongjian selected template identity changed')
        for name,field in request['fields'].items():
            offset=field['offset']
            if field['kind']=='signed32':value=struct.unpack_from('<i',raw,offset)[0]
            elif field['kind']=='pointer_utf8':value=text(struct.unpack_from('<Q',raw,offset)[0],field['max_bytes'])
            else:raise ValueError('Unknown fixed Dongjian template field')
            row[name]=value
        rows[str(wanted)]=row;selected.append((address,raw))
    for address,raw in selected:
        if read(address,len(raw))!=raw:raise ValueError('Dongjian selected resource changed during capture')
    if (qword(at(request['world_global_va']))!=world or qword(world+request['manager_offset'])!=manager or
            read(manager+request['vector_offset'],16)!=header):raise ValueError('Dongjian resource context changed during capture')
    guards()
    return dict(read_only=True,capture_complete=not missing,rows=rows,missing_ids=missing,world=hex(world),manager=hex(manager),
        table_count=count,requested_ids=request['ids'],native_code_guards=[hex(g['va'])for g in request['code_guards']])
