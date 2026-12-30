"""Offline interpreter verification of original 1D79 codec; no game execution."""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'mall'))
sys.path.insert(0,str(HERE.parent))
from emulate_empty_actor import CPU,OUTPUT
from select_codec import select
import current_listen_static as native

def body(condition_ids):
    ids=tuple(condition_ids)
    if len(ids)>200 or any(type(i) is not int or i<0 or i>0xffffffff for i in ids):
        raise ValueError('original 1D79 bounds')
    return struct.pack('>i',len(ids))+b''.join(struct.pack('>I',i) for i in ids)

def main():
    assert select(0x1d79,start=0x3ce90c0)==(0x3ce957e,0x3bf87d0)
    assert select(0x1d79,start=0x3bf80e0)==(0x3bf826c,0x3bf7d30)
    cases=[]
    for ids in [[],[1],[1]*200]:
        payload=body(ids);cpu=CPU(payload);result,cursor=cpu.run(0x3bf7d30)
        assert (result,cursor)==(0,len(payload))
        assert cpu.read(OUTPUT,4)==len(ids)
        assert [cpu.read(OUTPUT+4+i*4,4) for i in range(len(ids))]==ids
        wrapper=CPU(struct.pack('>I',0x1d79)+payload);wr,wc=wrapper.run(0x3bf87d0)
        assert (wr,wc)==(0,len(payload)+4)
        assert wrapper.read(OUTPUT,4)==0x1d79
        assert wrapper.read(OUTPUT+4,4)==len(ids)
        cases.append(dict(count=len(ids),body_hex=payload.hex() if len(ids)<2 else None,result=result,cursor=cursor,wrapper_result=wr,wrapper_cursor=wc))
    rejected=[]
    for label,payload,want in [('negative_count',struct.pack('>i',-1),-6),('count_201',struct.pack('>i',201),-7)]:
        cpu=CPU(payload);error,cursor=cpu.run(0x3bf7d30)
        assert error&0xffffffff==want&0xffffffff
        rejected.append(dict(label=label,result=error,cursor=cursor))
    payload=body([1])
    for n in range(len(payload)):
        cpu=CPU(payload[:n]);error,cursor=cpu.run(0x3bf7d30)
        assert error!=0
        rejected.append(dict(label='truncated_'+str(n),result=error,cursor=cursor))
    doc=dict(scope='Offline CPU interpretation of original saved native instructions, not runtime game validation',
      text_dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),opcode='0x1D79',native_name='SCENE_MSGID_ACHV_REQ_CLEAR_SYNC',
      wrapper='0x3BF87D0',union='0x3BF80E0',leaf='0x3BF7D30',handler='0x224CB10',
      fields=[dict(name='iAchv_req_count',type='BE i32',minimum=0,maximum=200),dict(name='achv_req_id_arr',type='BE u32[count]')],
      semantic='Handler dispatches each ID to condition manager 1F097D0(id,value=0,update=true), which invokes meridian eligibility 1F5B4F0(id). For original condition1 the evaluator reads actual local actor level; this packet does not itself set meridian lock mask.',
      success=cases,rejected=rejected)
    (HERE/'condition_notify_cpu_validation.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print('1D79 native leaf + group wrapper: 3 valid fixtures; 10 invalid/truncated fixtures rejected')

if __name__=='__main__':main()
