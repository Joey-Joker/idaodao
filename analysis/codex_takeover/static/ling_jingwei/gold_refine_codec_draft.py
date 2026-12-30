"""Unrouted research codecs. No live process or production module mutation.

Do not connect these to a route without atomic inventory replacement, pending
state persistence and source-aware recalculation of the cached item power.
"""
import struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from lingshi_protocol import item

def request_body(container,slot,multi=False):
    # 2930066/75 and2930038; 3A91260 proves two i32 plus u8.
    return struct.pack('>iiB',container,slot,int(multi))

def notify_body(container,slot,multi,guid,extension,ret=0):
    # Debug fields3B551E0..2CF: iRet,dwBag_type,dwBag_slot,
    # bMulti_refine,ullItem_guid,stRefine_pending_data.
    return struct.pack('>iiiBQ',ret,container,slot,int(multi),guid)+item(extension)

def confirm_body(container,slot,use_new):
    # 2929C49 and2929C89..BD; debug3B5534F..395 names bUse_new.
    return struct.pack('>iiB',container,slot,int(use_new))

def result_body(container,slot,use_new,guid,ret=0):
    # Original3B55550..5F5 has the same fields as notify minus extension.
    return struct.pack('>iiiBQ',ret,container,slot,int(use_new),guid)

def cpu_check():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
    from emulate_empty_actor import CPU,OUTPUT
    extension=dict(main_attr=8102012,refine=20,identified=1,lingli=55,
                   refining=1,entries=[dict(id=1012,refine=10)])
    bodies=[(request_body(52,0),0x3a91260),
            (confirm_body(52,0,True),0x3a91260),
            (notify_body(52,0,False,123,extension),0x3b550e0),
            (result_body(52,0,True,123),0x3b55460)]
    for body,codec in bodies:
        cpu=CPU(body);ret,used=cpu.run(codec)
        assert (ret,used)==(0,len(body)),(hex(codec),ret,used)
        if codec in (0x3b550e0,0x3b55460):
            assert cpu.read(OUTPUT+4,4)==52
            assert cpu.read(OUTPUT+8,4)==0
            assert cpu.read(OUTPUT+13,8)==123
        if codec==0x3b550e0:
            assert cpu.read(OUTPUT+21,4)==8102012
            assert cpu.read(OUTPUT+25,2)==20
    return len(bodies)

if __name__=='__main__':print('Unrouted original-decoder checks:',cpu_check())
