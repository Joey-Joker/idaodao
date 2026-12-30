"""固定衣柜坐骑、马具原始装备表采集；仅 RPM，无输入或客户端调用。"""
from pathlib import Path
import argparse,hashlib,json,struct,sys,types

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import read_entry_buff_conditions as owned_reader

CATALOG=CORE/'static/mall/fashion_resources/fashion_catalog.json'


def capture(rd,base,proof,exe_hash,request):
    q=lambda address:struct.unpack('<Q',rd(address,8))[0]
    world=q(base+0x6ae5058);table=q(world+0x298)
    header=rd(table+0x78,16);begin,end=struct.unpack('<QQ',header)
    if not begin or (end-begin)%0x6e8 or not 0<(end-begin)//0x6e8<200000:
        raise ValueError('原装备表边界错误')
    if 'item_ids'in request:wanted=set(request['item_ids'])
    else:
        fashions=json.loads(CATALOG.read_bytes())['fashions']
        wanted={row['item_id'] for row in fashions.values()if set(row['allowed_set_slots']or())&{13,14}}
    strings={}
    def string(pointer):
        if not pointer:return ''
        if pointer in strings:return strings[pointer]
        raw=b''
        for off in range(0,8192,32):
            part=rd(pointer+off,32);raw+=part
            if b'\0'in part:
                content=raw.split(b'\0',1)[0]
                if rd(pointer,len(content)+1)!=content+b'\0':raise ValueError('原坐骑说明字符串发生变化')
                value=content.decode('utf8');strings[pointer]=value;return value
        raise ValueError('坐骑装备字符串超过原采集边界')
    def vector(raw,offset):
        start,stop,capacity=struct.unpack_from('<QQQ',raw,offset);size=stop-start
        if size<0 or size%4 or size>4096 or capacity<stop:raise ValueError('坐骑装备数组边界错误')
        if not size:return []
        value=rd(start,size)
        if rd(start,size)!=value:raise ValueError('原坐骑数组发生变化')
        return list(struct.unpack('<'+'i'*(size//4),value))
    rows={}
    for address in range(begin,end,0x6e8):
        tid=struct.unpack('<I',rd(address,4))[0]
        if tid not in wanted:continue
        raw=rd(address,0x6e8)
        row=dict(id=tid,name=string(struct.unpack_from('<Q',raw,8)[0]),positions=vector(raw,0x2a8),
            categories=vector(raw,0x1a0),properties=[struct.unpack_from('<i',raw,off)[0]for off in(0x3c8,0x3d4,0x3e0)],
            conditions=[struct.unpack_from('<ii',raw,off)for off in(0x3cc,0x3d8)],
            type_param=struct.unpack_from('<i',raw,0x288)[0],
            spells=vector(raw,0x440),decorators=vector(raw,0x428),
            explain=string(struct.unpack_from('<Q',raw,0x4d0)[0]),background=string(struct.unpack_from('<Q',raw,0x4d8)[0]),
            special_explain=string(struct.unpack_from('<Q',raw,0x510)[0]),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        if not set(row['positions'])&{29,30}:raise ValueError('衣柜坐骑或马具位置与原装备表不匹配')
        if rd(address,len(raw))!=raw:raise ValueError('原坐骑装备行发生变化')
        rows[str(tid)]=row
    if set(map(int,rows))!=wanted:raise ValueError('坐骑、马具装备原表采集不完整')
    if rd(table+0x78,16)!=header or q(base+0x6ae5058)!=world:raise ValueError('采集期间原资源表发生变化')
    return dict(conditions=dict(capture_complete=True,items=rows,requested_ids=sorted(wanted)))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    sources=lambda request:{p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in(Path(__file__),CATALOG)}
    bounds=dict(owned_reader.BoundedRead.__call__.__globals__,MAX_BYTES=8*1024*1024,MAX_SECONDS=20)
    call=types.FunctionType(owned_reader.BoundedRead.__call__.__code__,bounds)
    init=types.FunctionType(owned_reader.BoundedRead.__init__.__code__,bounds)
    init.__kwdefaults__=owned_reader.BoundedRead.__init__.__kwdefaults__
    bounded=type('MountEquipmentRead',(),{'__init__':init,'__call__':call})
    namespace=dict(owned_reader.run.__globals__)
    namespace.update(load_request=lambda:{},capture=capture,source_hashes=sources,BoundedRead=bounded,MAX_BYTES=8*1024*1024,MAX_SECONDS=20)
    runner=types.FunctionType(owned_reader.run.__code__,namespace)
    destination=Path(__file__).with_name(args.session+'_mount_equipment_resources.json')
    if destination.exists():raise FileExistsError('本会话坐骑采集已存在')
    result=runner(args.session);result['schema']='owned-mount-equipment-resources-v1'
    destination.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(destination)


if __name__=='__main__':main()
