"""Capture original ordinary weapon data from the owned offline client (RPM only)."""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned_reader


def capture(rd,base,proof,exe_hash,request):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x298)
    header=rd(table+0x78,16);begin,end=struct.unpack('<QQ',header)
    if not begin or (end-begin)%0x6e8 or not 0<(end-begin)//0x6e8<200000:
        raise ValueError('Equipment table bounds')
    wanted=json.loads((HERE/'catalog.json').read_bytes())['items']
    strings={}
    def string(pointer):
        if not pointer:return ''
        if pointer in strings:return strings[pointer]
        raw=b''
        for off in range(0,8192,32):
            part=rd(pointer+off,32);raw+=part
            if b'\0' in part:
                value=raw.split(b'\0',1)[0].decode('utf8');strings[pointer]=value;return value
        raise ValueError('Equipment string exceeds bound')
    def vector(raw,offset):
        start,stop,capacity=struct.unpack_from('<QQQ',raw,offset)
        size=stop-start
        if size<0 or size%4 or size>4096 or capacity<stop:raise ValueError('Equipment vector bounds')
        return list(struct.unpack('<'+'i'*(size//4),rd(start,size)))if size else []
    rows={};skills={2500400}
    for address in range(begin,end,0x6e8):
        tid=struct.unpack('<I',rd(address,4))[0]
        if str(tid)not in wanted:continue
        raw=rd(address,0x6e8);old=wanted[str(tid)]
        row=dict(id=tid,name=string(struct.unpack_from('<Q',raw,8)[0]),
            spells=vector(raw,0x440),decorators=vector(raw,0x428),
            condition_spells=vector(raw,0x600),condition_types=vector(raw,0x618),condition_params=vector(raw,0x630),
            avatar={name:string(struct.unpack_from('<Q',raw,off)[0])for name,off in [('male',0x480),('female',0x488),('loli',0x490),('z',0x498)]},
            raw_hex=raw.hex())
        if row['name']!=old['name']:raise ValueError('Equipment catalog identity changed')
        rows[str(tid)]=row
        if any(p in (0,1,2)for p in old['positions']):skills.update(row['spells'])
    if set(rows)!=set(wanted):raise ValueError('Incomplete ordinary equipment capture')
    from static.identity.skill_effect_reader import read_identity_skills
    skill_data=read_identity_skills(rd,base,sorted(skills),full_ids=sorted(skills))
    if rd(table+0x78,16)!=header:raise ValueError('Equipment table changed')
    cache=q(base+0x63efa30)
    context=dict(active_container=struct.unpack('<I',rd(cache+0x1238,4))[0]^0xa59cf5b6)
    return dict(conditions=dict(capture_complete=True,items=rows,skills=skill_data,context=context))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    sources=lambda request:{'static/equipment/read_weapon_resources.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    namespace=dict(owned_reader.run.__globals__)
    bounds=dict(owned_reader.BoundedRead.__call__.__globals__,MAX_BYTES=96*1024*1024,MAX_SECONDS=45)
    call=types.FunctionType(owned_reader.BoundedRead.__call__.__code__,bounds)
    init=types.FunctionType(owned_reader.BoundedRead.__init__.__code__,bounds)
    init.__kwdefaults__=owned_reader.BoundedRead.__init__.__kwdefaults__
    bounded=type('WeaponRead',(),{'__init__':init,'__call__':call})
    namespace.update(load_request=lambda:{},capture=capture,source_hashes=sources,BoundedRead=bounded,MAX_BYTES=96*1024*1024,MAX_SECONDS=45)
    runner=types.FunctionType(owned_reader.run.__code__,namespace)
    destination=HERE/(args.session+'_weapon_resources.json')
    try:result=runner(args.session)
    except Exception as error:
        destination.with_suffix('.error.json').write_text(json.dumps(dict(error=repr(error)),ensure_ascii=False),encoding='utf8')
        raise
    result['schema']='owned-equipment-weapon-resources-v1'
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(destination)


if __name__=='__main__':main()
