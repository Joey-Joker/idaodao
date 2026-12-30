"""使用保留的客户端原解码指令验证 SSR 字段和字节消耗。"""
from pathlib import Path
import sys,struct
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parents[1]),str(HERE.parent/'mall')]
from fitting_lottery_protocol import build_info,build_draw,build_reward,decode_request,INFO_REQ,DRAW_REQ
from emulate_empty_actor import CPU,OUTPUT


def main():
    packet=build_info()
    cpu=CPU(packet[12:]);assert cpu.run(0x3cb9e60)==(0,16)
    pools=[(101,7,5,(1,2,3,4,5),(11,12),((11,8,1),(12,9,2)),13,14)]
    packet=build_info(pools,[(101,1710000000,2,3,4,5)],[(1001,6)])
    cpu=CPU(packet[12:]);assert cpu.run(0x3cb9e60)==(0,len(packet)-12)
    assert [cpu.read(OUTPUT+8+i*4,4) for i in range(8)]==[101,7,5,1,2,3,4,5]
    assert [cpu.read(OUTPUT+0x230+i*4,4) for i in range(3)]==[11,8,1]
    assert cpu.read(OUTPUT+0x830,4)==13 and cpu.read(OUTPUT+0x834,4)==14
    assert cpu.read(OUTPUT+0x1060c,4)==101
    assert cpu.read(OUTPUT+0x10614,2)==2 and cpu.read(OUTPUT+0x1061a,4)==5
    assert cpu.read(OUTPUT+0x11810,4)==1001 and cpu.read(OUTPUT+0x11814,4)==6
    outputs=[(55,0,1,11,5,8,0,123456789012345),(56,1,0,12,4,9,4,(11,22)),(57,2,1,13,3,10,2,None)]
    packet=build_draw(1001,101,1,outputs)
    cpu=CPU(packet[12:]);assert cpu.run(0x3cb9ab0)==(0,len(packet)-12)
    assert [cpu.read(OUTPUT+i*4,4) for i in range(5)]==[0,1001,101,1,3]
    assert cpu.read(OUTPUT+20+28,8)==123456789012345
    assert cpu.read(OUTPUT+20+36+28,4)==11 and cpu.read(OUTPUT+20+36+32,4)==22
    packet=build_draw(1001,101,1,error=-1)
    cpu=CPU(packet[12:]);assert cpu.run(0x3cb9ab0)==(0,20)
    packet=build_draw(7,14,0,[(1900000,0,1,326,-1,1,0,123456)]*5)
    cpu=CPU(packet[12:]);assert cpu.run(0x3cb9ab0)==(0,len(packet)-12)
    assert cpu.read(OUTPUT+16,4)==5
    assert cpu.read(OUTPUT+20+16,4)==0xffffffff and cpu.read(OUTPUT+20+28,8)==123456
    assert build_reward(1001,6)[12:]==struct.pack('>iii',0,1001,6)
    actor=123456789
    for mid,values in ((INFO_REQ,(0,)),(DRAW_REQ,(1001,101,10))):
        body=struct.pack('>'+len(values)*'i',*values)
        packet=struct.pack('>IIIIQI',28+len(body),mid,0,0,actor,mid)+body
        assert decode_request(packet,actor)==(mid,values)
        for bad in (packet[:-1],packet+b'\0',packet[:16]+struct.pack('>Q',actor+1)+packet[24:]):
            try:decode_request(bad,actor)
            except ValueError:pass
            else:raise AssertionError('invalid SSR envelope accepted')
    print('SSR protocol: original INFO/DRAW decoders and request identity checks passed')


if __name__=='__main__':main()
