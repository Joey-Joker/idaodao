"""Pure 1D6B wire builder and offline original-instruction verification."""
from pathlib import Path
import json,struct,sys,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'mall'))
sys.path.insert(0,str(HERE.parent))
from emulate_empty_actor import CPU,OUTPUT
from select_codec import select
import current_listen_static as native

def u32(n):
    n=int(n)
    if not 0<=n<=0xffffffff:raise ValueError('u32')
    return struct.pack('>I',n)

def full_sync_body(point,money,completed=(),levels=(),conditions=()):
    """Preserve actual values. levels is a sequence of original 3x32bit records."""
    completed,levels,conditions=list(completed),list(levels),list(conditions)
    if len(completed)>7000 or len(levels)>8 or len(conditions)>5700:raise ValueError('original count bound')
    out=u32(point)+u32(money)+u32(len(completed))
    out+=b''.join(u32(i)+u32(v) for i,v in completed)
    out+=u32(len(levels))
    for row in levels:
        if len(row)!=3:raise ValueError('level record')
        out+=b''.join(u32(n) for n in row)
    out+=u32(len(conditions))
    for i,v in conditions:
        v=int(v)
        if not 0<=v<=0xffffffffffffffff:raise ValueError('u64 value')
        typ=0 if v<=0xffffffff else 1
        out+=u32(i)+u32(typ)+(u32(v) if typ==0 else struct.pack('>Q',v))
    return out

def main():
    assert select(0x1d6b,start=0x3bf80e0)==(0x3bf8114,0x3bf5b70)
    rows=[('empty',0,0,[],[],[]),('preserved_values',7,9,[(11,22)],[(3,4,5)],[(1,130),(17,2**40+9)])]
    success=[]
    for name,point,money,completed,levels,conditions in rows:
        payload=full_sync_body(point,money,completed,levels,conditions)
        cpu=CPU(payload);r,c=cpu.run(0x3bf5b70);assert (r,c)==(0,len(payload))
        actual=[cpu.read(OUTPUT+x,4) for x in [0,4,8,0xdacc,0xdb30]]
        assert actual==[point,money,len(completed),len(levels),len(conditions)]
        if conditions:
            assert cpu.read(OUTPUT+0xdb34,4)==1
            assert cpu.read(OUTPUT+0xdb38,4)==0
            assert cpu.read(OUTPUT+0xdb3c,4)==130
            assert cpu.read(OUTPUT+0xdb44,4)==17
            assert cpu.read(OUTPUT+0xdb48,4)==1
            assert cpu.read(OUTPUT+0xdb4c,8)==2**40+9
        wrapper=CPU(u32(0x1d6b)+payload);wr,wc=wrapper.run(0x3bf87d0)
        assert (wr,wc)==(0,len(payload)+4)
        assert wrapper.read(OUTPUT,4)==0x1d6b
        rejected=0
        for n in range(len(payload)):
            bad=CPU(payload[:n]);error,_=bad.run(0x3bf5b70);assert error!=0;rejected+=1
        success.append(dict(name=name,body_hex=payload.hex(),length=len(payload),result=r,cursor=c,wrapper_result=wr,wrapper_cursor=wc,fields=actual,truncated_rejected=rejected))
    doc=dict(scope='Offline original CPU decoder validation; no runtime or save mutation',text_dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),
      opcode='1D6B',name='SCENE_MSGID_ACHV_ACTOR_SYNC_INFO',wrapper='3BF87D0',union='3BF80E0',leaf='3BF5B70',handler='224C5B0',initializer='1F06420',
      fields=['dwAchv_point:u32','dwAchv_money:u32','dwAchv_count:u32<=7000','completed[count]:(u32,u32)','iAchv_level_count:i32=0..8','level_records[count]:3xu32','dwAchv_req_count:u32<=5700','conditions[count]:id:u32,value_type:i32,type0:u32/type1:u64'],
      ready_effect='1F06420 completes by writing manager+8=true. This unblocks per-frame1F07CF0 condition queue consumption.',
      cache_layout=dict(point='manager+98',money='manager+9C',completed='manager+40/+48 vector stride8',levels='manager+B8 tree/node+20 index,node+28 pointer to12bytes',conditions='manager+78 buckets,manager+80 bucket count,node+0id,+8u64value,+10next'),
      caution='Full sync replaces completed list and point/money. Only send values supported by current actual cache/backend state; empty20bytes is not a universal reset tool.',success=success)
    (HERE/'achievement_init_cpu_validation.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print('1D6B original leaf+wrapper: empty and preserved nonzero fixtures pass, all truncations rejected')
if __name__=='__main__':main()
