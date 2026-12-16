"""Six source-declared panda templates, fixed bounded owned RPM only."""
from pathlib import Path
import argparse,hashlib,json,math,struct,types
import read_entry_buff_conditions as owned

HERE=Path(__file__).resolve().parent
FOLDER=HERE/'static/mall/fashion_resources'
PROOF=FOLDER/'pendant_npc_lookup_20261111.json'
IDS=(20186052,20186053,20186054,20186055,20186056,20186060)


def capture(rd,base,proof,exe_hash,request):
    layout=json.loads(PROOF.read_bytes());tracked={}
    if layout['exe_sha256']!=exe_hash:raise ValueError('Original NPC lookup executable changed')
    def read(p,n):
        raw=rd(p,n)
        if(p,n)in tracked and tracked[p,n]!=raw:raise ValueError('Original NPC resource changed')
        tracked[p,n]=raw;return raw
    def q(p):return struct.unpack('<Q',read(p,8))[0]
    def string(p):
        address=q(p)
        if not address:return None
        result=b''
        for offset in range(0,4096,32):
            part=read(address+offset,32);result+=part
            if b'\0'in part:return result.split(b'\0',1)[0].decode('utf8')
        raise ValueError('Original NPC string bound')
    for guard in layout['guards']:
        if read(base+int(guard['va'],16)-0x400000,16).hex()!=guard['expected']:
            raise ValueError('Original NPC lookup code mismatch')
    world=q(base+0x6ae5058);manager=q(world+0x2f8)
    if not world or not manager:raise ValueError('Original NPC resource manager unavailable')
    begin,end,capacity=struct.unpack('<QQQ',read(manager+0x78,24))
    if(not begin or end<=begin or capacity<end or(end-begin)%0x288 or end-begin>200000*0x288):
        raise ValueError('Original NPC row vector bounds')
    tree_root=q(manager+0xa0);rows=[]
    for sid in IDS:
        node=tree_root;seen=set();definition=None
        while node:
            if node in seen or len(seen)>=128:raise ValueError('Original NPC tree bound')
            seen.add(node);raw=read(node,0x30);key=struct.unpack_from('<i',raw,0x20)[0]
            if key==sid:definition=struct.unpack_from('<Q',raw,0x28)[0];break
            node=struct.unpack_from('<Q',raw,0 if key<sid else 8)[0]
        if definition is None:raise ValueError('Original panda template missing: '+str(sid))
        if not begin<=definition<end or(definition-begin)%0x288:raise ValueError('Original NPC definition outside proved vector')
        raw=read(definition,0x288)
        if struct.unpack_from('<I',raw)[0]!=sid:raise ValueError('Original NPC identity mismatch')
        u=lambda off:struct.unpack_from('<i',raw,off)[0]
        f=lambda off:struct.unpack_from('<f',raw,off)[0]
        floats={k:f(o)for k,o in(('offset_z',0xc8),('scale_xy',0xe0),('scale_z',0xe4))}
        if not all(math.isfinite(v)for v in floats.values()):raise ValueError('Nonfinite original NPC scalar')
        rows.append(dict(id=sid,definition=hex(definition),raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest(),
            symbol=string(definition+8),name=string(definition+0x10),gender=u(0x20),level=u(0x24),type=u(0x30),
            avatar_id=u(0xc4),head_behavior=u(0xe8),default_dialog=string(definition+0x178),default_subtitle=string(definition+0x180),
            special_ownership_effect=raw[0x1b0],special_ownership_path=string(definition+0x1b8),special_ownership_behavior=u(0x1c0),
            exclusive_summon=raw[0x1c4],puppet_ref_npc=u(0x1e8),interactive_type=u(0x1f4),delete_radius=u(0x1f8),
            use_position_directly=raw[0x228],first_single_owner=raw[0x230],custom_face=raw[0x240],custom_career=u(0x244),
            custom_gender=u(0x248),custom_fashion_set=u(0x24c),selectable=raw[0x27c],**floats))
    for(p,n),raw in tuple(tracked.items()):
        if rd(p,n)!=raw:raise ValueError('Original NPC resource changed at final validation')
    return dict(conditions=dict(schema='original-six-panda-npc-definitions-v1',rows=rows,capture_complete=True,stable=True,read_only=True))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    sources=[Path(__file__),PROOF,HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',
        HERE/'static/npc/read_npc_definitions.js',FOLDER/'pendant_npc_birth_20261111.json',FOLDER/'pendant_child_npc_birth_20261111.json']
    root=json.loads(sources[-2].read_bytes());children=json.loads(sources[-1].read_bytes())
    if tuple(sorted(r['id']for r in root['rows']+children['rows']))!=IDS:raise ValueError('Source panda NPC closure changed')
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:dict(npc_ids=list(IDS)),
        source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(args.session);path=FOLDER/(args.session+'_pendant_npc_definitions.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),capture_complete=result['capture_complete'],bytes_read=result['bytes_read'])))


if __name__=='__main__':main()
