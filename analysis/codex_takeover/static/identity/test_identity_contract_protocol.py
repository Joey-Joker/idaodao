import struct,sys,unittest,inspect,textwrap
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
import identity_contract_protocol as p
import emulate_empty_actor as emulator
from emulate_empty_actor import CPU,OUTPUT,STREAM
# This decoder's discriminated-union path uses CDQE. Extend only this test
# interpreter with that exact integer sign extension; retain native bytes.
_ns=vars(emulator).copy()
_source=textwrap.dedent(inspect.getsource(CPU.run)).replace(
    "elif s=='lea':", "elif s=='cdqe':self.put('rax',self.get('eax')-(1<<32)if self.get('eax')&(1<<31)else self.get('eax'))\n  elif s=='lea':")
exec(compile(_source,'<offline-contract-cdqe-interpreter>','exec'),_ns)
class ContractCPU(CPU):run=_ns['run']
ACTOR=7
def request(mid,b):return struct.pack('>IIQQI',28+len(b),mid,1,ACTOR,mid)+b
def native(a,b):
    c=ContractCPU(b);c.run(a)
    if c.get('eax')!=0 or c.read(STREAM+8,8)!=len(b):raise AssertionError((hex(a),c.get('eax'),c.read(STREAM+8,8),len(b)))
    return c
class ContractCodecTests(unittest.TestCase):
    def test_actual_solo_member_response_native_count_and_four_flags(self):
        packet=p.arrest_member_check(0,[dict(actor=2**48+1,remain_times=1,in_cd=0,have_item=1,actor_state=1)])
        c=native(0x3c58720,packet[12:]);self.assertEqual(c.read(OUTPUT+4,4),1)
        self.assertEqual(c.read(OUTPUT+8,8),2**48+1)
        self.assertEqual(bytes(c.read(OUTPUT+16+i,1)for i in range(4)),b'\x01\0\x01\x01')
        native(0x3c58720,p.arrest_member_check(-1,[])[12:])
    def test_original_escort_start_and_controls(self):
        b=struct.pack('>QiiBB',2**49+3,90115,1,1,0)
        c=native(0x3c48050,b)
        self.assertEqual(c.read(OUTPUT+8,4),90115);self.assertEqual(c.read(OUTPUT+16,1),1)
        r=p.decode_request(0x48FA,request(0x48FA,b),ACTOR);self.assertEqual(r['npc'],2**49+3)
        for mid in p.ESCORT_CONTROL:
            self.assertEqual(p.decode_request(mid,request(mid,struct.pack('>Q',9)),ACTOR)['session_id'],9)
        for mid in(0x4903,0x4906,0x4907,0x4908,0x4909):native(0x38f24d0,p.escort_result(mid,0)[12:])
    def test_original_escort_sync57_not_padded(self):
        r=dict(session_id=7,cart_rid=8,dart_type=1,map_id=10012,npc_id=1000013,path_id=90115,dart_id=1,status=0)
        b=p.escort_sync(r)[12:];self.assertEqual(len(b),57)
        c=native(0x3c48e60,b);self.assertEqual(c.read(OUTPUT+0x1c,4),90115)
        self.assertEqual(c.read(OUTPUT+0x35,4),1)
    def test_arrest_take12_and_check11_original_nested_entry(self):
        for mid,a in((0x515F,0x3c58340),(0x5161,0x3c585b0)):
            b=struct.pack('>BBBQ',0,3,0,2**49+1)+(b'\x01'if mid==0x515F else b'')
            r=p.decode_request(mid,request(mid,b),ACTOR);self.assertEqual(r['arrest_type'],3)
            c=native(a,b);self.assertEqual(c.read(OUTPUT+3,8),2**49+1)
        for mid in(0x5163,0x5166,0x516D):self.assertEqual(p.decode_request(mid,request(mid,struct.pack('>i',2)),ACTOR)['value'],2)
    def test_arrest_battle_union_and_five_states(self):
        b=p.arrest_battle_plane_info(group_type=0,arrest_type=3,round_number=1,map_id=10001,map_region_id=80000001,
            x=100,y=200,random_npc=[1,2,3],states=[0,1,2,0,0])[12:]
        self.assertEqual(len(b),63)
        c=native(0x3c58930,b)
        self.assertEqual(c.read(OUTPUT+3+0x18,4),2)
        self.assertEqual(c.read(OUTPUT+0x2b+8,4),2)
        for mid in(0x5160,0x5164,0x5165,0x5167,0x516B,0x516C,0x516E):native(0x38f24d0,p.arrest_scalar(mid,0)[12:])
    def test_wrong_actor_truncated_trailing_and_nonintegers(self):
        b=struct.pack('>QiiBB',7,90115,1,1,0);r=request(0x48F9,b)
        for bad in(r[:-1],r+b'x'):
            with self.assertRaises(ValueError):p.decode_request(0x48F9,bad,ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x48F9,r,ACTOR+1)
        with self.assertRaises(ValueError):p.arrest_scalar(0x516C,True)
if __name__=='__main__':unittest.main()
