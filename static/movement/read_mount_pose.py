"""当前本地角色原生骑乘/朝向/速度缓存的一次 RPM；不发输入或调用。"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owner


def capture(rd,base,proof,exe_hash,request):
    at=lambda value:base+value-0x400000
    q=lambda address:struct.unpack('<Q',rd(address,8))[0]
    world=q(at(0x6ee5058));player=q(world+0x130)
    if q(player)!=at(0x54aee18):raise ValueError('当前本地角色类型不匹配')
    actor=q(player+0x508);mode=struct.unpack('<i',rd(player+0x514,4))[0]
    secondary=player+0x20;view=q(player+0x580)or q(player+0x578)
    if not view:raise ValueError('当前本地角色原生视图未就绪')
    vt=q(view);physics=q(view+0x100)
    if q(vt+0x1e8)!=at(0x182d240)or q(vt+0x230)!=at(0x182d6f0):raise ValueError('原生物理位置/方向读取链不匹配')
    if q(q(secondary)+0xd0)!=at(0x1a91640):raise ValueError('当前角色原方向虚函数不匹配')
    for va,raw in((0x1a91640,'40534883ec20488bc1488bda488b8960'),(0x182d6f0,'488b81000100004805e0000000c3cccc'),(0x182d240,'488b810001000048059c000000c3cccc')):
        if rd(at(va),16).hex()!=raw:raise ValueError('原客户端读取代码签名不匹配')
    vec=lambda offset,n:list(struct.unpack('<'+'f'*n,rd(physics+offset,4*n)))
    cached={}
    for name,offset in(('walk',0xc64),('back',0xc70)):
        raw=struct.unpack('<I',rd(player+offset,4))[0]^0xa59cf5b6
        cached[name]=struct.unpack('<f',struct.pack('<I',raw))[0]
    fields=dict(actor=actor,mode=mode,alternate=bool(q(player+0x580)),cached_speed=cached,
        physical_position=vec(0x9c,3),logical_facing=vec(0xe0,2),physical_facing=vec(0xd8,2),
        direction_mode=struct.unpack('<i',rd(physics+0x104,4))[0],mounted_flags=list(rd(player+0x1519,2)))
    if q(world+0x130)!=player or q(player+0x508)!=actor:raise ValueError('读取期间本地角色发生变化')
    return dict(conditions=dict(capture_complete=True,**fields))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--session',required=True);args=ap.parse_args()
    namespace=dict(owner.run.__globals__)
    namespace.update(load_request=lambda:{},capture=capture,source_hashes=lambda request:{'static/movement/read_mount_pose.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result=types.FunctionType(owner.run.__code__,namespace)(args.session)
    destination=Path(__file__).with_name(args.session+'_mount_pose.json')
    if destination.exists():raise FileExistsError('本会话姿态采集已存在')
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(destination)


if __name__=='__main__':main()
