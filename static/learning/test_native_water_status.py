from pathlib import Path
import hashlib,json,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE/'static'),str(CORE/'static/mall')]
import current_listen_static as n
import emulate_empty_actor as em

class NativeWaterTests(unittest.TestCase):
    def test_original_null_status_map_returns_false_without_insertion(self):
        cpu=em.CPU(b'');cpu.reg.update(rcx=em.OUTPUT,rdx=24);cpu.write(em.OUTPUT+0x15A8,0,8)
        cpu.run(0x1A44360);self.assertFalse(cpu.get('al'));self.assertEqual(cpu.calls,[])
    def test_original_status_registration_enum24_and_predicate_getter(self):
        self.assertEqual(n.string(0x54C3FF8),'StatusWater')
        ins=next(n.MD.disasm(n.rd(0x1B1DACB,6),0x1B1DACB));self.assertEqual(ins.op_str,'dword ptr [rax], 0x18')
        call=next(n.MD.disasm(n.rd(0x1B204AC,5),0x1B204AC));self.assertEqual(call.operands[0].imm,0x1A44360)
    def test_original_getter_existing_node_counter_not_bitmask(self):
        for count,expected in((0,False),(1,True),(2,True),(-1,False)):
            cpu=em.CPU(b'');actor=em.OUTPUT;tree=actor+0x10000;node=actor+0x20000
            cpu.reg.update(rcx=actor,rdx=24);cpu.write(actor+0x15A8,tree,8);cpu.write(tree+0x18,node,8)
            cpu.write(node+0x20,24,4);cpu.write(node+0x24,count,4)
            cpu.run(0x1A44360);self.assertEqual(bool(cpu.get('al')),expected);self.assertEqual(cpu.calls,[])
    def test_raw_code_guards_and_native_mutation_boundary(self):
        p=CORE/'static/learning/native_water_status_proof.json';d=json.loads(p.read_bytes());self.assertFalse(d['bit_mask'])
        for r in d['guards']:
            raw=n.rd(int(r['va'],16),r['size']);self.assertEqual(raw.hex(),r['bytes']);self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
        insert=next(n.MD.disasm(n.rd(0x1A443C3,5),0x1A443C3));self.assertEqual(insert.operands[0].imm,0x16405C0)
    def test_complete_mainplayer_root_not_secondary_interface(self):
        def op(va,size):return next(n.MD.disasm(n.rd(va,size),va)).op_str
        self.assertEqual(op(0x265DA22,7),'rdi, qword ptr [rbx + 0x130]')
        self.assertEqual(op(0x265DA32,4),'rcx, [rdi + 0x20]')
        self.assertEqual(op(0x265DA48,3),'rsi, rdi')
        self.assertEqual(op(0x1B203DA,3),'rbx, rax')
        self.assertEqual(op(0x1B204A9,3),'rcx, rbx')
        import re
        js=(CORE/'static/learning/status_water_reader.js').read_text()
        for va,raw in re.findall(r"\[(0x[0-9a-f]+),'([0-9a-f]{32})'\]",js):
            self.assertEqual(n.rd(int(va,16),16).hex(),raw)

if __name__=='__main__':unittest.main()
