"""Read five fixed Yanwu NPC definitions through the existing owned RPM runner."""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as original
from identity_contract_npc_reader import read_npc_metadata

IDS=(10112318,10112319,10112320,10112321,10112322)
MAX_BYTES=132*1024*1024
MAX_SECONDS=45

def capture(rd,base,unused_proof,exe_hash,request):
    data=read_npc_metadata(rd,base,ids=IDS)
    if data['missing']:raise ValueError('Requested Yanwu NPC definitions are absent: '+str(data['missing']))
    def text(pointer):
        if not pointer:return None
        chunks=[]
        for off in range(0,4096,16):
            raw=rd(pointer+off,16);chunks.append(raw)
            if b'\0' in raw:return b''.join(chunks).split(b'\0',1)[0].decode('utf-8','strict')
        raise ValueError('Yanwu NPC resource string exceeds bounds')
    begin=struct.unpack('<Q',bytes.fromhex(data['header'])[:8])[0]
    for row in data['rows']:
        raw=bytes.fromhex(row['raw_hex'])
        for key,offset in [('title',0x18),('default_dialog',0x178),('default_subtitle',0x180),('hide_condition',0x190)]:
            row[key]=text(struct.unpack_from('<Q',raw,offset)[0])
        for key,offset in [('gender',0x20),('show_type',0x34),('interactive_type',0x1f4)]:
            row[key]=struct.unpack_from('<i',raw,offset)[0]
        for key,offset in [('offset_z',0xc8),('scale_xy',0xe0),('scale_z',0xe4)]:
            row[key]=struct.unpack_from('<f',raw,offset)[0]
        row['use_position_directly']=raw[0x228]
        if rd(begin+row['source_index']*data['stride'],data['stride'])!=raw:
            raise ValueError('Yanwu NPC row changed during read')
    world=struct.unpack('<Q',rd(base+0x6ee5058-0x400000,8))[0]
    table=struct.unpack('<Q',rd(world+0x2f8,8))[0]
    if rd(table+0x78,24).hex()!=data['header']:raise ValueError('Yanwu NPC table changed during metadata reads')
    data.update(capture_complete=True)
    return dict(conditions=data)

def source_hashes(request):
    paths=[Path(__file__),CORE/'identity_contract_npc_reader.py',CORE/'read_entry_buff_conditions.py',
        CORE/'read_tiger_tail_skill_conditions.py',HERE.parent/'npc/read_npc_definitions.js']
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def run(session):
    request=dict(exact_npc_ids=list(IDS))
    bounds=dict(original.BoundedRead.__call__.__globals__,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    init=types.FunctionType(original.BoundedRead.__init__.__code__,bounds)
    init.__kwdefaults__=original.BoundedRead.__init__.__kwdefaults__
    bounded=type('YanwuNpcRead',(),{'__init__':init,'__call__':types.FunctionType(original.BoundedRead.__call__.__code__,bounds)})
    namespace=dict(original.run.__globals__,load_request=lambda:request,source_hashes=source_hashes,
        capture=capture,BoundedRead=bounded,MAX_BYTES=MAX_BYTES,MAX_SECONDS=MAX_SECONDS)
    runner=types.FunctionType(original.run.__code__,namespace)
    result=runner(session)
    result['schema']='owned-fixed-yanwu-npc-resources-v1'
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session',required=True)
    args=parser.parse_args()
    original.validate_session(args.session)
    destination=HERE/(args.session+'_native_npcs.json')
    error=destination.with_suffix('.error.json')
    if destination.exists() or error.exists():raise FileExistsError('Yanwu NPC capture already exists for this session')
    try:result=run(args.session)
    except Exception as exc:
        with error.open('x',encoding='utf-8') as stream:json.dump(dict(read_only=True,session=args.session,error=repr(exc)),stream,ensure_ascii=False,indent=2)
        raise
    with destination.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(destination)

if __name__=='__main__':main()
