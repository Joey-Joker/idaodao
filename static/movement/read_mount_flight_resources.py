"""固定62坐骑条件技能与原飞行入口/退场资源；纯RPM，不执行客户端。"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types,time
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owner
from static.movement import special_jump_resource_reader as source

CATALOG=CORE/'static/movement/mount_equipment_catalog.json'
SKILLS=(20201691,20201905,20202055,20202092,20201692,20201766,20201493)
BUFFS=(402081,402394,402635,402737,402045)


def capture(rd,base,proof,exe_hash,request):
    q=lambda p:struct.unpack('<Q',rd(p,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x298)
    header=rd(table+0x78,16);begin,end=struct.unpack('<QQ',header)
    if not begin or(end-begin)%0x6e8 or not 0<(end-begin)//0x6e8<200000:raise ValueError('坐骑原装备表边界')
    wanted={int(k)for k,v in json.loads(CATALOG.read_bytes())['items'].items()if 29 in v['positions']}
    def vector(raw,off):
        a,b,c=struct.unpack_from('<QQQ',raw,off)
        if b<a or(b-a)%4 or b-a>4096 or c<b:raise ValueError('原坐骑条件技能数组边界')
        return list(struct.unpack('<'+'i'*((b-a)//4),rd(a,b-a)))if b>a else[]
    mounts={}
    for p in range(begin,end,0x6e8):
        tid=struct.unpack('<I',rd(p,4))[0]
        if tid not in wanted:continue
        raw=rd(p,0x6e8)
        mounts[str(tid)]={name:vector(raw,off)for name,off in [('condition_spells',0x600),('condition_types',0x618),('condition_params',0x630)]}
        mounts[str(tid)]['raw_sha256']=hashlib.sha256(raw).hexdigest()
        if rd(p,0x6e8)!=raw:raise ValueError('坐骑原装备条件变化')
    if set(map(int,mounts))!=wanted or rd(table+0x78,16)!=header:raise ValueError('坐骑完整条件来源变化')
    spec=dict(name='mount_flight',skill_ids=list(SKILLS),buff_ids=list(BUFFS))
    namespace=dict(source.read_special_jump_resources.__globals__,BATCHES=('mount_flight',),
        load_request=lambda:dict(batches=[spec],expected_prefix={}),REQUEST_SHA=None)
    result=types.FunctionType(source.read_special_jump_resources.__code__,namespace)(rd,base,'mount_flight',clock=time.monotonic)
    def text(pointer):
        if not pointer:return ''
        raw=b''
        for offset in range(0,4096,32):
            part=rd(pointer+offset,32);raw+=part
            if b'\0'in part:return raw.split(b'\0',1)[0].decode('utf8')
        raise ValueError('固定飞行原始文本超过4KiB')
    for row in result['rows']:
        raw=bytes.fromhex(row['raw_hex'])
        row['texts']={name:text(struct.unpack_from('<Q',raw,offset)[0])for name,offset in(('tips',0x1a8),('name',0x1b8))}
    for row in result['buff_rows']:
        raw=bytes.fromhex(row['raw_hex'])
        row['texts']={name:text(struct.unpack_from('<Q',raw,offset)[0])for name,offset in(('name',8),('description',16))}
    return dict(conditions=dict(capture_complete=result['fixed_capture_complete'],mounts=mounts,resources=result))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);a=ap.parse_args()
    bounds=dict(owner.BoundedRead.__call__.__globals__,MAX_BYTES=8*1024*1024,MAX_SECONDS=20)
    init=types.FunctionType(owner.BoundedRead.__init__.__code__,bounds);init.__kwdefaults__=owner.BoundedRead.__init__.__kwdefaults__
    bounded=type('MountFlightRead',(),dict(__init__=init,__call__=types.FunctionType(owner.BoundedRead.__call__.__code__,bounds)))
    namespace=dict(owner.run.__globals__,capture=capture,load_request=lambda:{},BoundedRead=bounded,MAX_BYTES=8*1024*1024,MAX_SECONDS=20,
        source_hashes=lambda request:{p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in(Path(__file__),CATALOG,Path(source.__file__))})
    destination=Path(__file__).with_name(a.session+'_mount_flight_resources.json')
    if destination.exists():raise FileExistsError('本会话固定坐骑飞行采证已存在')
    try:result=types.FunctionType(owner.run.__code__,namespace)(a.session)
    except Exception:
        import traceback
        destination.with_suffix('.error.json').write_text(json.dumps(dict(error=traceback.format_exc()),ensure_ascii=False),encoding='utf8')
        raise
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(destination)


if __name__=='__main__':main()
