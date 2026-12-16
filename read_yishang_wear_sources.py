"""Read original garment rows and names of source-declared Yishang marker buffs."""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original
from read_fashion_buff_resources import capture as read_buffs

HERE=Path(__file__).resolve().parent
SOURCE=HERE/'static/mall/fashion_resources/2c13436414c84a9688ae7fa3bd1aa92f_temporary_buffs.json'
CATALOG=HERE/'static/mall/fashion_resources/fashion_catalog.json'


def capture(rd,base,proof,exe_hash,request):
    result=read_buffs(rd,base,proof,exe_hash,request)
    for part in result['conditions']['parts']:
        for row in part['rows']:
            for label,p in row['string_pointers'].items():
                p=int(p,16);raw=b''
                for i in range(0,2048,16):
                    chunk=rd(p+i,16);raw+=chunk
                    if b'\0'in chunk:break
                else:raise ValueError('Original buff text bounds')
                row[label]=raw.split(b'\0')[0].decode('utf8')
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x790)
    header=rd(table+0x78,24);b,e,c=struct.unpack('<QQQ',header)
    if not b or e<b or c<e or(e-b)%0x130 or e-b>20000*0x130:raise ValueError('Original FashionTable bounds')
    rows=[]
    for p in range(b,e,0x130):
        tid=struct.unpack('<I',rd(p,4))[0]
        if tid not in request['fashion_ids']:continue
        raw=rd(p,0x130)
        rows.append(dict(id=tid,raw_hex=raw.hex(),definition=hex(p),raw_sha256=hashlib.sha256(raw).hexdigest()))
        if rd(p,0x130)!=raw:raise ValueError('Original FashionTable changed')
    if rd(table+0x78,24)!=header:raise ValueError('Original FashionTable header changed')
    result['conditions']['fashions']=rows
    from static.shenbing import active_resource_reader as skills
    req=dict(skill_ids=request['skill_ids'],source=request['source'])
    reader=types.FunctionType(skills.read_active_resources.__code__,dict(skills.read_active_resources.__globals__,load_request=lambda:req))
    reader.__kwdefaults__=skills.read_active_resources.__kwdefaults__
    data=reader(rd,base)
    for row in data['rows']:
        raw=bytes.fromhex(row['raw_hex']);vector=raw[0x140:0x158]
        b,e,c=struct.unpack('<QQQ',vector)
        if e<b or c<e or(e-b)%4 or e-b>4096:raise ValueError('Original additional category bounds')
        row['additional_categories']=list(struct.unpack('<'+'i'*((e-b)//4),rd(b,e-b)))if e>b else[]
        if rd(int(row['definition'],16)+0x140,24)!=vector:raise ValueError('Original skill categories changed')
    result['conditions']['skills']=data
    from static.combat.skill_cd_binding_reader import read_skill_cd_bindings
    result['conditions']['cooldowns']=read_skill_cd_bindings(rd,base,request['skill_ids'])
    result['conditions']['capture_complete'] &= data['capture_complete']
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    raw=SOURCE.read_bytes();data=json.loads(raw)
    request=dict(exact_buff_ids=sorted(r['id']for p in data['conditions']['parts']for r in p['rows']),
        source=dict(path=str(SOURCE.relative_to(HERE)),sha256=hashlib.sha256(raw).hexdigest()),fashion_ids=[4590,4591,4592,4593,4645,4660],
        skill_ids=[20200858,20200859,20200860])
    paths=[Path(__file__),SOURCE,CATALOG,HERE/'read_fashion_buff_resources.py']
    sources=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}
    runner=types.FunctionType(original.run.__code__,dict(original.run.__globals__,load_request=lambda:request,source_hashes=sources,capture=capture))
    result=runner(args.session)
    path=HERE/'static/mall/fashion_resources'/(args.session+'_yishang_wear_resources.json')
    with path.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(path)


if __name__=='__main__':main()
