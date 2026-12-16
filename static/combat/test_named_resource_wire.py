import sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall'),str(CORE/'static/combat')]
from native_named_resources import ALIASES,power_index,pair,project_updates
import emulate_empty_actor as em
import named_resource_wire_evidence as evidence

class NamedResourceTests(unittest.TestCase):
    def test_atom_initializers_and_callback_chain(self):
        doc=evidence.build()
        self.assertEqual({a:r['power_index']for a,r in doc['atoms'].items()},ALIASES)
        self.assertEqual([power_index(a)for a in('LI','JI','Yin','XiangQi')],[9,10,9,9])
    def test_original_native_callbacks_write_expected_cache_pair(self):
        for index,callback,offsets in((9,0x1d816c0,(0x144,0x154)),(10,0x1d816f0,(0x148,0x158))):
            cpu=em.CPU(b'');cache=em.OUTPUT+0x10000;cur=em.OUTPUT+0x20000;maximum=cur+4
            cpu.reg.update(rdx=cache,r8=cur,r9=maximum);cpu.write(cur,17,4);cpu.write(maximum,123,4)
            cpu.run(callback)
            self.assertEqual(cpu.read(cache+offsets[0],4)^0xa59cf5b6,17)
            self.assertEqual(cpu.read(cache+offsets[1],4)^0xa59cf5b6,123)
            self.assertEqual(cpu.read(cache+8,4),2)
    def test_negative_wire_max_does_not_replace_native_max(self):
        cpu=em.CPU(b'');cache=em.OUTPUT+0x10000;cur=em.OUTPUT+0x20000
        cpu.reg.update(rdx=cache,r8=cur,r9=cur+4);cpu.write(cur,0,4);cpu.write(cur+4,0xffffffff,4)
        cpu.write(cache+0x154,100^0xa59cf5b6,4);cpu.run(0x1d816c0)
        self.assertEqual(cpu.read(cache+0x144,4)^0xa59cf5b6,0)
        self.assertEqual(cpu.read(cache+0x154,4)^0xa59cf5b6,100)
    def test_pure_projection_uses_existing_max_and_rejects_alias_conflict(self):
        p={9:(12,150),10:(4,80)};self.assertEqual(project_updates({'LI':5,'Yin':5,'JI':8},p),{9:(5,150),10:(8,80)})
        with self.assertRaisesRegex(ValueError,'Conflicting'):project_updates({'LI':5,'Custom0':6},p)
        with self.assertRaises(ValueError):project_updates({'LI':151},p)
        with self.assertRaises(ValueError):pair('LI',{})
        with self.assertRaises(ValueError):power_index('Li')

if __name__=='__main__':unittest.main()
