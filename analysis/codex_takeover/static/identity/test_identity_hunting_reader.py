import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_reader as reader

class Fake:
    def __init__(self):self.mem={};self.world=0x10000000;self.table=0x11000000;self.begin=0x12000000;self.global_world=0x6ee5058
    def put(self,p,b):self.mem.update({p+i:v for i,v in enumerate(b)})
    def u64(self,p,v):self.put(p,struct.pack('<Q',v))
    def rd(self,p,n):return bytes(self.mem.get(p+i,0)for i in range(n))
    def normal(self,ids):
        self.u64(self.global_world,self.world);self.u64(self.world+0x230,self.table)
        self.put(self.table+0x78,struct.pack('<QQ',self.begin,self.begin+0x6e8*len(ids)))
        for index,tid in enumerate(ids):
            raw=bytearray(0x6e8);struct.pack_into('<I',raw,0,tid);p=0x20000000+index*0x100
            struct.pack_into('<Q',raw,8,p);struct.pack_into('<Q',raw,0x4d0,p+0x40)
            self.put(p,b'original-item\0');self.put(p+0x40,'狩猎来源'.encode()+bytes(16))
            self.put(self.begin+index*0x6e8,raw)
    def trap(self):
        self.u64(self.global_world,self.world);self.u64(self.world+0x318,self.table)
        self.put(self.table+0x78,struct.pack('<QQQ',self.begin,self.begin+64,self.begin+64))
        raw=bytearray(64);struct.pack_into('<I',raw,0,30102001);name='初级兽夹'.encode();raw[8:8+len(name)]=name;raw[23]=15-len(name)
        struct.pack_into('<9i',raw,0x18,300,50,70,0,0,0,0,0,31);self.put(self.begin,raw)

class HuntingReader(unittest.TestCase):
    def test_minimal_exact_current_reward_scope_and_strings(self):
        f=Fake();f.normal(reader.REWARD_IDS);r=reader.read_hunting_reward_items(f.rd,0x400000)
        self.assertEqual(r['missing'],[]);self.assertEqual(len(r['rows']),7);self.assertEqual(r['rows'][0]['explain'],'狩猎来源')
        self.assertLess(r['bytes_read'],96*1024*1024)
    def test_optional_capture_scope_and_no_implicit_skill_calls(self):
        f=Fake();ids=reader.REWARD_IDS+reader.CAPTURE_IDS;f.normal(ids)
        r=reader.read_hunting_reward_items(f.rd,0x400000,include_capture=True)
        self.assertEqual(len(r['rows']),18);self.assertEqual(r['missing'],[]);self.assertIsNone(r['skills'])
    def test_original_trap_vector_offsets_and_sso(self):
        f=Fake();f.trap();r=reader.read_hunting_trap_table(f.rd,0x400000)
        self.assertEqual(r['stride'],64);row=r['rows'][0]
        self.assertEqual((row['dwAnimalTrapID'],row['szGeneralDesc'],row['nEffectTimeSec'],row['nCaptureRate1'],row['nCaptureLvUpperLimit']),(30102001,'初级兽夹',300,70,31))
        from identity_hunting_capture_catalog import verified_trap_definitions
        definitions=verified_trap_definitions(r);self.assertTrue(definitions['definitions'][30102001]['native_verified'])
        row['nEffectRange']+=1
        with self.assertRaises(ValueError):verified_trap_definitions(r)
    def test_reject_bounds_budget_and_owner_changes(self):
        f=Fake();f.trap()
        with self.assertRaises(ValueError):reader.read_hunting_trap_table(f.rd,0x400000,byte_limit=20)
        f.u64(f.table+0x80,f.begin+63)
        with self.assertRaises(ValueError):reader.read_hunting_trap_table(f.rd,0x400000)
        f=Fake();f.normal(reader.REWARD_IDS);calls=0
        def rd(p,n):
            nonlocal calls
            if p==f.global_world:
                calls+=1
                if calls==2:return struct.pack('<Q',f.world+0x10000)
            return f.rd(p,n)
        with self.assertRaises(ValueError):reader.read_hunting_reward_items(rd,0x400000)

if __name__=='__main__':unittest.main()
