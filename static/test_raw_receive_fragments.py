"""解释原RawSocket收包指令，复现粘包尾部不足4字节的包头。"""
import struct,sys,unittest
from pathlib import Path
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as binary
import mall.emulate_empty_actor as emulator
from native_local_server import wire
from raw_socket_capacity import load_manifest,HEADER_REMAINDER_PATCH,build_hook

RAW=emulator.OUTPUT
BUFFER=0x8774670
RECV=0x7000000
DECODER=0x7000100
DECODER_OBJECT=RAW+0x210000
STAT=bytes.fromhex('0000001800001d6c00001d6c0000061d0000000000000001')
CAST=bytes.fromhex('000000350000015f0000015f0114330900010000034fa03400000000000000000000020001012400bff298e1010000000000000000')

class NativeReceive(emulator.CPU):
    def __init__(self,*,fixed):
        super().__init__(b'')
        self.mem={};self.completed=[];self.recv_size=0
        self.code={}
        patches=load_manifest()['patches']+([HEADER_REMAINDER_PATCH]if fixed else [])
        for row in patches:
            self.code.update((row['va']+i,v)for i,v in enumerate(bytes.fromhex(row['replacement_hex'])))
        self.write(RAW+0x200008,0xffffffff,4)
        self.write(RAW+0x200020,DECODER_OBJECT,8)
        self.write(DECODER_OBJECT,DECODER_OBJECT+0x100,8)
        self.write(DECODER_OBJECT+0x108,DECODER,8)
        self.write(self.reg['rsp'],0,8)

    def bytes(self,address,size):
        if address==0x4eb1af0:return struct.pack('<Q',RECV)
        if RECV<=address<RECV+15:return (b'\xb8'+struct.pack('<I',self.recv_size)+b'\xc3'+bytes(15))[address-RECV:address-RECV+size]
        if DECODER<=address<DECODER+15:return (bytes.fromhex('b8ffffffffc3')+bytes(15))[address-DECODER:address-DECODER+size]
        if 0x400000<=address<0x8774670:
            source=binary.rd(address,size)
            return bytes(self.code.get(address+i,v)for i,v in enumerate(source))
        return bytes(self.mem.get(address+i,0)for i in range(size))

    def write(self,address,value,size):
        if address==RAW+0x200008 and value==0xffffffff and self.mem:
            count=self.read(RAW+0x200004,4);expected=self.read(address,4)
            if count and count==expected:self.completed.append(self.bytes(RAW+4,count))
        for i,v in enumerate((value&((1<<(size*8))-1)).to_bytes(size,'little')):self.mem[address+i]=v

    def receive(self,chunk):
        self.steps=0
        self.recv_size=len(chunk)
        for i,v in enumerate(chunk):self.mem[BUFFER+i]=v
        self.put('rcx',RAW)
        with patch.object(emulator,'instruction',side_effect=lambda va:next(binary.MD.disasm(self.bytes(va,15),va,count=1))):
            self.run(0x38e7da0)

class RawReceiveFragmentTests(unittest.TestCase):
    def test_original_loop_loses_split_header_after_complete_packet(self):
        stream=wire(STAT)+wire(CAST)
        cpu=NativeReceive(fixed=False)
        cpu.receive(stream[:29]);cpu.receive(stream[29:])
        self.assertNotEqual(cpu.completed,[wire(STAT),wire(CAST)])

    def test_fixed_original_loop_preserves_all_two_chunk_splits(self):
        expected=[wire(STAT),wire(CAST),wire(STAT)]
        stream=b''.join(expected)
        for split in range(1,len(stream)):
            with self.subTest(split=split):
                cpu=NativeReceive(fixed=True);cpu.receive(stream[:split]);cpu.receive(stream[split:])
                self.assertEqual(cpu.completed,expected)
                self.assertEqual(cpu.read(RAW+0x200004,4),0)
                self.assertEqual(cpu.read(RAW+0x200008,4),0xffffffff)

    def test_fixed_original_loop_handles_4k_burst_and_bytewise_header(self):
        expected=[wire(STAT)]*180+[wire(CAST)]
        for width in (1,4096):
            cpu=NativeReceive(fixed=True);stream=b''.join(expected)
            for offset in range(0,len(stream),width):cpu.receive(stream[offset:offset+width])
            self.assertEqual(cpu.completed,expected)

    def test_startup_hook_checks_exact_original_header_instruction(self):
        row=HEADER_REMAINDER_PATCH
        self.assertEqual(binary.rd(row['va'],7),bytes.fromhex(row['expected_hex']))
        after=list(binary.MD.disasm(bytes.fromhex(row['replacement_hex']),row['va']))
        self.assertEqual([(ins.mnemonic,ins.op_str)for ins in after],[('cmp','r14d, esi'),('cmovl','esi, r14d')])
        self.assertIn('"replacement_hex":"443bf6410f4cf6"',build_hook())

if __name__=='__main__':unittest.main()
