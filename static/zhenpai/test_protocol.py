"""解释执行保留的客户端解码器，独立核对 Python 回包布局。"""
from pathlib import Path
import struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/mall')]
from emulate_empty_actor import CPU,OUTPUT
import zhenpai_protocol as p


class NativeCodecTests(unittest.TestCase):
    def decode(self,packet,address):
        cpu=CPU(packet[12:]);status,used=cpu.run(address)
        self.assertEqual((status,used),(0,len(packet)-12))
        return cpu

    def test_query_and_sync_use_original_count_record_and_activity_layout(self):
        rows=[dict(position=0,group=70000,level=20,cuixing=True),dict(position=1,group=70001,level=7,cuixing=False)]
        for packet,address,offset in ((p.query(rows),0x3980620,4),(p.sync(rows),0x39801e0,0)):
            cpu=self.decode(packet,address);origin=OUTPUT+offset
            self.assertEqual(cpu.read(origin,4),2)
            for i,row in enumerate(rows):
                self.assertEqual([cpu.read(origin+4+16*i+j,4)for j in (0,4,8,12)],list(map(int,row.values())))
            self.assertEqual(cpu.read(origin+0x334,4),0);self.assertEqual(cpu.read(origin+0x338,8),0);self.assertEqual(cpu.read(origin+0x340,4),0)
        self.decode(p.query([]),0x3980620);self.decode(p.sync([]),0x39801e0)

    def test_short_query_and_sync_are_rejected_by_original_decoder(self):
        for packet,address in ((p.query([]),0x3980620),(p.sync([]),0x39801e0)):
            for end in range(len(packet)-12):
                self.assertNotEqual(CPU(packet[12:12+end]).run(address)[0],0)

    def test_batch_separation_has_original_per_item_result_and_refund_layout(self):
        packet=p.separate([dict(error=0,items=[dict(template_id=6501082,count=1),dict(template_id=6501041,count=1)]),dict(error=-120008,items=[])])
        cpu=self.decode(packet,0x397fcd0)
        self.assertEqual(cpu.read(OUTPUT,4),2)
        self.assertEqual([cpu.read(OUTPUT+i,4)for i in (4,8,12,16,20,24)],[0,2,6501082,1,6501041,1])
        self.assertEqual(cpu.read(OUTPUT+4+0xa8,8),0)
        self.assertEqual(cpu.read(OUTPUT+4+0xb0,4),(-120008)&0xffffffff)

    def test_closed_activity_error_uses_full_original_response(self):
        packet=p.operation('clear',5,-120008);cpu=self.decode(packet,0x39808d0)
        self.assertEqual([cpu.read(OUTPUT+i,4)for i in (0,4,8)],[(-120008)&0xffffffff,5,0])
        self.assertEqual(cpu.read(OUTPUT+0xac,8),0)


if __name__=='__main__':unittest.main()
