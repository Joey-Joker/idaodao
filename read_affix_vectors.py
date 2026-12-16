"""只读四张已核对原生vector布局的词缀表，保留原行字节。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original
from read_affix_table_headers import TABLES

HERE=Path(__file__).resolve().parent
VECTORS={'AffixTable':(0x78,0x108),'AffixResonateTable':(0x20,0x30),
         'AffixGenTable':(0x78,0x40),'AffixItemCfgTable':(0x20,0xb8)}


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);rows={}
    for name,(vector_offset,stride)in VECTORS.items():
        offset,indirect=TABLES[name];slot=world+offset;holder=u64(slot);table=u64(holder)if indirect else holder
        header=read(table+vector_offset,24);begin,end,capacity=struct.unpack('<QQQ',header)
        if not 0x10000<=begin<=end<=capacity or(end-begin)%stride or end-begin>1100000:
            raise ValueError('Original affix vector bounds: '+name)
        raw=read(begin,end-begin)
        if u64(slot)!=holder or(indirect and u64(holder)!=table)or read(table+vector_offset,24)!=header or read(begin,end-begin)!=raw:
            raise ValueError('Original affix vector changed: '+name)
        rows[name]=dict(world_offset=hex(offset),indirect=indirect,vector_offset=hex(vector_offset),stride=stride,
            count=(end-begin)//stride,raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
    if u64(world_slot)!=world:raise ValueError('Original table world changed')
    return dict(conditions=dict(capture_complete=True),stable=True,tables=rows,
        boundary='Complete raw vectors only; field semantics and consumer transactions remain unverified. Native destructor stride evidence is historical.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    out=HERE/'static/affix'/(args.session+'_vectors.json')
    if out.exists():raise FileExistsError('Retained affix vector capture already exists')
    paths=[Path(__file__),Path(original.__file__),HERE/'read_affix_table_headers.py',
        HERE/'static/affix/affix_row_stride_native_1111.txt',HERE/'static/affix/affix_final_strides_native_1111.txt']
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:dict(tables=list(VECTORS)),capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session);result['schema']='owned-affix-raw-vectors-v1'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('read_only',result['read_only'],'rows',{k:v['count']for k,v in result['tables'].items()},'bytes',result['bytes_read'])
