"""读取资讯原始筛选条件、开关与时钟；不调用客户端函数或写进程。"""
import argparse,hashlib,json,struct,types
from pathlib import Path
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent

def capture(read,base,proof,exe_hash,request):
    at=lambda va:base+va-0x400000
    u64=lambda p:struct.unpack('<Q',read(p,8))[0]
    def vector(p,stride,maximum):
        a,b,c=struct.unpack('<QQQ',read(p,24))
        if not a<=b<=c or(b-a)%stride or(b-a)//stride>maximum:raise ValueError('资讯运行时向量范围不符')
        return a,b
    clock=u64(at(0x67efa28));offset=struct.unpack('<i',read(clock+0x100,4))[0]
    import ctypes
    kernel=ctypes.WinDLL('kernel32');kernel.GetTickCount64.restype=ctypes.c_uint64
    tick=kernel.GetTickCount64()
    consumer=u64(at(0x67f0748));table=u64(consumer+0x308)
    a,b=vector(table+0x28,0xc0,2048);rows=[]
    channel=u64(at(0x67f0dc8));native_channel=list(read(channel+0x2a,3))
    for index,pos in enumerate(range(a,b,0xc0)):
        identity=struct.unpack('<i',read(pos,4))[0]
        if identity!=1012:continue
        row=dict(index=index,id=identity,address=hex(pos))
        for key,off in(('channels',0x18),('start',0x90),('end',0xa8)):
            x,y=vector(pos+off,4,256)
            row[key]=list(struct.unpack('<'+str((y-x)//4)+'i',read(x,y-x)))if y>x else[]
        rows.append(row)
    switches=u64(at(0x6ee5078));begin,end=struct.unpack('<QQ',read(switches+0x10,16))
    if not begin<=end or(end-begin)%0x29 or(end-begin)//0x29>10000:raise ValueError('资讯开关范围不符')
    blocked=[]
    for pos in range(begin,end,0x29):
        values=struct.unpack('<iii',read(pos,12))
        if values[1]==181:blocked.append(values)
    return dict(conditions=dict(capture_complete=True),news=dict(rows=rows,native_channel=native_channel,blocked=blocked,clock_offset=offset,tick_ms=tick,estimated_epoch=(offset+tick//1000),table_count=(b-a)//0xc0))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    ns=dict(original.run.__globals__);ns.update(load_request=lambda:{},capture=capture,source_hashes=lambda request:{Path(__file__).name:hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    result=types.FunctionType(original.run.__code__,ns)(args.session)
    out=HERE/'static/welfare'/(args.session+'_news_runtime.json')
    with out.open('x',encoding='utf8')as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(out)
