"""Actual original hash-clear instructions against synthetic heap storage."""
import struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
import emulate_empty_actor as em
from skill_protocol import SkillEntry,build_learn_all,decode_learn_all
from career_profiles import load_profiles
from native_fusion import options,compose_profile

class FusionLearnCacheTests(unittest.TestCase):
    def test_original_187_clear_releases_all_old_nodes_and_zeros_buckets(self):
        allocator=em.OUTPUT+0x50000;vtable=allocator+0x100;release=0x800000
        class HeapCPU(em.CPU):
            def bytes(self,address,size):
                if address==0x67ed1b0 and size==8:return struct.pack('<Q',allocator)
                return super().bytes(address,size)
        cpu=HeapCPU(b'');header=em.OUTPUT+0x10000;buckets=header+0x100;nodes=[header+0x200+i*0x40 for i in range(3)]
        cpu.reg['rcx']=header;cpu.write(header+8,buckets,8);cpu.write(header+0x10,2,4);cpu.write(header+0x14,3,4)
        cpu.write(buckets,nodes[0],8);cpu.write(buckets+8,nodes[2],8);cpu.write(nodes[0]+0x10,nodes[1],8)
        cpu.write(allocator,vtable,8);cpu.write(vtable+0x18,release,8)
        original=em.instruction
        def ins(va):
            return next(em.m.MD.disasm(b'\xc3',va,count=1))if va==release else original(va)
        with patch.object(em,'instruction',ins):cpu.run(0x6f33e0)
        self.assertEqual(cpu.read(header+0x14,4),0);self.assertEqual(cpu.read(buckets,16),0)
        self.assertEqual(sum(int(call[1],16)==release for call in cpu.calls),3)
    def test_full187_after_merge_omits_sources_and_after_split_omits_fusion(self):
        for career,p in load_profiles(200).items():
            r=options(career)[0];q=compose_profile(p,dict(version=1,selected_serial=r['serial'],backup=[]))
            packet=build_learn_all(0x10000034fa033,[SkillEntry(s,1,s)for s in q['skills']]);_,entries=decode_learn_all(packet)
            self.assertIn(r['target'],{x.group_id for x in entries});self.assertTrue(set(r['source_skills']).isdisjoint(x.group_id for x in entries))
            split=compose_profile(q,dict(version=1,selected_serial=0,backup=[]))
            self.assertNotIn(r['target'],split['skills']);self.assertTrue(set(r['source_skills'])<=set(split['skills']))

if __name__=='__main__':unittest.main()
