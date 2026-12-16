"""Read the fixed original equipment tables using an injected read-only reader."""
from pathlib import Path
import hashlib,json,math,struct

REQUEST=Path(__file__).with_name('growth_table_request.json')
REQUEST_SHA='cbe2a521df386c1c13cbcd77cab6a64b4d3ccb10048dcc875532ebc510482995'

def load_request():
    raw=REQUEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=REQUEST_SHA:raise ValueError('Equipment table request changed')
    return json.loads(raw)

def capture_tables(read,base,*,request=None):
    request=load_request() if request is None else request
    at=lambda va:base+int(va,16)-0x400000
    def guards():
        for guard in request['guards']:
            expected=bytes.fromhex(guard['hex'])
            if read(at(guard['va']),len(expected))!=expected:raise ValueError('Equipment native layout code changed: '+guard['va'])
    def qword(address):return struct.unpack('<Q',read(address,8))[0]
    def vector(address,stride,maximum):
        header=read(address,16);begin,end=struct.unpack('<QQ',header)
        size=end-begin
        if size<0 or size%stride or size//stride>maximum:raise ValueError('Equipment table/vector bounds')
        if size and begin<0x10000:raise ValueError('Equipment table/vector null data')
        return header,begin,size
    guards();world=qword(at(request['world_global_va']))
    if not world:raise ValueError('Original equipment world is not initialized')
    tables={};missing=[]
    for spec in request['tables']:
        pointer_address=world+spec['world_offset'];table=qword(pointer_address)
        if not table:
            missing.append(spec['name']);continue
        header,begin,size=vector(table+spec['vector_offset'],spec['stride'],spec['max_rows'])
        raw=read(begin,size) if size else b'';rows=[]
        for offset in range(0,size,spec['stride']):
            item={}
            for field in spec['fields']:
                pos=offset+field['offset'];kind=field['type']
                if kind in ('i32','f32'):
                    value=struct.unpack_from('<i' if kind=='i32' else '<f',raw,pos)[0]
                    if kind=='f32' and not math.isfinite(value):raise ValueError('Nonfinite original equipment scalar')
                elif kind=='i32_vector':
                    address=begin+pos
                    child_header,child,child_size=vector(address,4,request['max_vector_elements'])
                    content=read(child,child_size) if child_size else b''
                    value=list(struct.unpack('<'+'i'*(child_size//4),content))
                    if read(address,16)!=child_header or (child_size and read(child,child_size)!=content):raise ValueError('Equipment nested vector changed during capture')
                else:raise ValueError('Unimplemented fixed equipment field type')
                item[field['name']]=value
            rows.append(item)
        if (read(table+spec['vector_offset'],16)!=header or qword(pointer_address)!=table or
                (size and read(begin,size)!=raw)):raise ValueError('Equipment table changed during capture')
        tables[spec['name']]=dict(address=hex(table),count=len(rows),stride=spec['stride'],rows=rows,
            raw_sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex())
        if not rows and not spec.get('allow_empty',False):missing.append(spec['name'])
    if qword(at(request['world_global_va']))!=world:raise ValueError('Equipment world changed during capture')
    guards()
    return dict(capture_complete=not missing,read_only=True,world=hex(world),tables=tables,missing_tables=missing,
        native_code_guards=[g['va'] for g in request['guards']],resource_loading=False)
