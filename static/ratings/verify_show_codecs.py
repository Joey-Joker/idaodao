"""Offline interpretation of original native selector/decoders, no process run."""
from pathlib import Path
import sys,json,hashlib,struct
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/'mall'))
sys.path.insert(0,str(HERE.parent/'jingmai'))
from ratings_protocol import build_show_sync,build_show_result,decode_show_query
from emulate_empty_actor import CPU,OUTPUT
from select_codec import select
import current_listen_static as native

ROUTES={0x1bb:(0x3bf233a,0x38f3320),0x1bc:(0x3bf234c,0x38f6bb0),0x1bd:(0x3bf235e,0x3a0d140)}

def fields(cpu,mid,offset=0):
    read=lambda o,n:cpu.read(OUTPUT+offset+o,n)
    if mid==0x1bb:return dict(shown=read(0,4),attr_type=read(4,4))
    if mid==0x1bc:return dict(target=read(0,8),requested_shown=read(8,4))
    return dict(result=read(0,4),target=read(4,8),shown=read(12,4),attr_type=read(16,4))

def main():
    actor=281475032260659
    request=bytes.fromhex('00000028000001bc0000000000001a4400010000034fa033000001bc00010000034fa03300000000')
    assert decode_show_query(request,actor)==dict(target=actor,requested_show_value=0)
    cases=[('gongli_sync',0x1bb,build_show_sync(12345,91)[12:],dict(shown=12345,attr_type=91)),
      ('pve_sync',0x1bb,build_show_sync(23456,99)[12:],dict(shown=23456,attr_type=99)),
      ('real_query',0x1bc,request[28:],dict(target=actor,requested_shown=0)),
      ('show_result',0x1bd,build_show_result(actor,67890,99)[12:],dict(result=0,target=actor,shown=67890,attr_type=99)),
      ('error_result',0x1bd,build_show_result(2**64-1,-567,91,error=-123)[12:],dict(result=2**32-123,target=2**64-1,shown=2**32-567,attr_type=91))]
    evidence=[]
    for label,mid,body,expected in cases:
        call,decoder=select(mid,start=0x3bf2080)
        assert (call,decoder)==ROUTES[mid]
        cpu=CPU(body);result,cursor=cpu.run(decoder)
        assert (result,cursor)==(0,len(body))
        decoded=fields(cpu,mid);assert decoded==expected,(label,decoded,expected)
        # The actual union wrapper reads selector first and passes output+4 to
        # the group dispatcher, matching the consumer's packet+4 access.
        wire=struct.pack('>I',mid)+body
        wrapper=CPU(wire);wr,wc=wrapper.run(0x3bf31e0)
        assert (wr,wc)==(0,len(wire))
        assert wrapper.read(OUTPUT,4)==mid and fields(wrapper,mid,4)==expected
        assert any(int(target,16)==decoder for _,target,*_ in wrapper.calls)
        rejected=0
        for n in range(len(body)):
            bad=CPU(body[:n]);error,_=bad.run(decoder)
            assert error!=0,(label,n)
            rejected+=1
        evidence.append(dict(label=label,mid=hex(mid),dispatcher='0x3bf2080',call=hex(call),decoder=hex(decoder),
          result=result,cursor=cursor,body_length=len(body),decoded=decoded,
          union_wrapper='0x3bf31e0',wrapper_result=wr,wrapper_cursor=wc,wrapper_wire_length=len(wire),
          truncated_lengths_rejected=rejected,wrapper_calls=wrapper.calls))
    doc=dict(scope='Offline bounded interpreter of saved native instructions; no target execution or runtime confirmation',
      text_dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),cases=evidence)
    (HERE/'show_codec_validation.json').write_text(json.dumps(doc,indent=2),encoding='utf-8')
    print('Native data decoders and full selector wrapper:5 fixtures passed; all shorter data bodies rejected')
if __name__=='__main__':main()
