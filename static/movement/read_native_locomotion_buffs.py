"""Bounded, read-only current yuan1 locomotion Buff snapshot; no native calls."""
from pathlib import Path
import argparse, hashlib, json, struct, sys, types
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(Path(__file__).parent))
import read_jump_mount_state as transport
import read_entry_buff_conditions as original
ACTOR=transport.ACTOR
PHASES=('initial','run','run_stop','mounted','dismounted','final','resource','resource_events','jumps')
RESOURCE=False
JUMPS=False

def capture(rd,base,proof,exe_hash,request):
    result=transport.capture(rd,base,proof,exe_hash,request)
    at=lambda va:base+va-0x400000
    u64=lambda p:struct.unpack('<Q',rd(p,8))[0]
    def pointer(p):
        if not 0x10000<=p<0x800000000000 or p%8:raise ValueError('Fixed cache pointer bound')
        return p
    # Original19D58F0 -> singleton1CFDF70 returns static64396A0, no getter call.
    for va,raw in ((0x19D58F0,'48895c2408574883ec20488bfa8bd9e8'),
                   (0x1CFDF99,'488d0500b773044883c438c3')):
        if rd(at(va),len(bytes.fromhex(raw))).hex()!=raw:raise ValueError('Original Buff getter changed')
    maps=pointer(u64(at(0x64396A0)+8));table=pointer(u64(maps+8))
    buckets=pointer(u64(table+0x10));count=struct.unpack('<I',rd(table+0x18,4))[0]
    if not 1<=count<=1048576:raise ValueError('Fixed actor hash bound')
    sentinel=u64(buckets+count*8);node=u64(buckets+(ACTOR%count)*8);seen=set();cache=None
    while node and node!=sentinel:
        pointer(node)
        if node in seen or len(seen)>=64:raise ValueError('Fixed actor hash chain bound')
        seen.add(node);raw=rd(node,24);rid,value,node=struct.unpack('<QQQ',raw)
        if rid==ACTOR:cache=pointer(value);break
    if cache is None:raise ValueError('Current owned actor Buff cache absent')
    vectors={}
    for name,offset in (('pending',0x3A0),('active',0x3B8)):
        before=rd(cache+offset,16);begin,end=struct.unpack('<QQ',before)
        if end<begin or (end-begin)%0xB0 or end-begin>0xB0*128:raise ValueError('Fixed Buff vector bound')
        raw=rd(pointer(begin),end-begin)if end>begin else b''
        if rd(cache+offset,16)!=before:raise ValueError('Native Buff vector changed while reading')
        rows=[]
        for off in range(0,len(raw),0xB0):
            buff,source,instance=struct.unpack_from('<IQI',raw,off)
            rows.append(dict(buff=buff,source=source,instance=instance,
                             forever=raw[off+0x10],expires_ms=struct.unpack_from('<I',raw,off+0x11)[0],
                             stack=struct.unpack_from('<H',raw,off+0x15)[0]))
        vectors[name]=rows
    result['conditions']['native_buff_vectors']=vectors
    result['conditions']['locomotion_buff_ids']=[r['buff']for r in vectors['active']if r['buff']in (11010,11012,11017,11021,11028,11049,11054,19014)]
    if RESOURCE:
        from static.movement.read_buff_behavior11028 import read_buff_behavior11028
        result['conditions']['mount_resource']=read_buff_behavior11028(rd,base)
    if JUMPS:
        # Reuse the bounded original-QS parser with three fixed outgoing IDs
        # from original1101011, not its old14-root manifest or live context.
        import static.learning.common_client_roots_reader as parser
        from static.learning.resource_reader import resource_context
        context=resource_context(rd,base)
        ids=(1101091,1101291,1101391)
        graph=CORE/'static/movement/jump_native_branch_graph_20261102.json'
        g=json.loads(graph.read_bytes())
        calls={int(op[1][2])for frame in g['1101011']['functions']['LogicFunc']
               for op in frame['operations']if op[0]=='CastSkill'}
        if not set(ids)<=calls:raise ValueError('Fixed native jump source changed')
        request=dict(parts=[dict(name='client_prediction',roots=list(ids))])
        source=dict(native_before=context,conditions=dict(rows=[]))
        env=dict(parser.read_common_client_roots.__globals__)
        env.update(FIXED_ROOTS=ids,load_request=lambda:(request,source),SOURCE_SESSION='current-owned-resource-read',
                   MANIFEST_SHA256=hashlib.sha256(graph.read_bytes()).hexdigest())
        data=types.FunctionType(parser.read_common_client_roots.__code__,env)(rd,base,clock=parser.time.monotonic)
        data.update(schema='original-fixed3-native-jump-outgoing-resources-v1',scope='three-original1101011-outgoing-rows-no-recursion',
                    source_graph=graph.relative_to(CORE).as_posix())
        result['conditions']['jump_resources']=data
    return result

def sources(ignored):
    paths=(Path(__file__),Path(transport.__file__),transport.PROOF,CORE/'read_entry_buff_conditions.py',
           CORE/'static/movement/read_buff_behavior11028.py',CORE/'static/movement/buff_behavior11028_layout.json')
    if JUMPS:paths=(*paths,CORE/'static/learning/common_client_roots_reader.py',CORE/'static/movement/jump_native_branch_graph_20261102.json')
    return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}

def main():
    global RESOURCE,JUMPS
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);ap.add_argument('--phase',choices=PHASES,required=True);args=ap.parse_args()
    RESOURCE=args.phase in ('resource','resource_events')
    JUMPS=args.phase=='jumps'
    ns=dict(original.run.__globals__);ns.update(capture=capture,source_hashes=sources,BoundedRead=transport.BoundedRead,MAX_BYTES=transport.LIMIT)
    try:
        data=types.FunctionType(original.run.__code__,ns,'fixed_native_locomotion_buffs',original.run.__defaults__)(args.session)
    except Exception as exc:
        out=Path(__file__).with_name(args.session+'_buff_'+args.phase+'.error.json')
        if out.exists():out=out.with_name(out.stem+'.retry.json')
        with out.open('x',encoding='utf8')as stream:json.dump(dict(read_only=True,phase=args.phase,error=repr(exc)),stream,ensure_ascii=False)
        raise
    data.update(schema='owned-native-locomotion-buff-snapshot-v1',mainplayer_required=True,phase=args.phase)
    out=Path(__file__).with_name(args.session+'_buff_'+args.phase+'.json')
    with out.open('x',encoding='utf8')as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
    print(out)

if __name__=='__main__':main()
