"""Original native instruction facts;no live UI/keyboard success is asserted."""
from pathlib import Path
import hashlib,json,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n

def instruction(at):return next(n.MD.disasm(n.rd(at,15),at,count=1))

class NativeCategoryUITests(unittest.TestCase):
    def test_saved_original_guard_bytes(self):
        d=json.loads((CORE/'static/combat/native_buff_category_proof.json').read_bytes())
        self.assertEqual(d['saved_text_sha256'],hashlib.sha256(n.DUMP).hexdigest())
        for r in d['guards']:
            raw=n.rd(int(r['va'],16),r['size']);self.assertEqual(raw.hex(),r['bytes']);self.assertEqual(hashlib.sha256(raw).hexdigest(),r['sha256'])
    def test_ordinary_non_client_skill_still_reaches_expression_check(self):
        flag=instruction(0x1A7869B);branch=instruction(0x1A7869F)
        self.assertEqual(flag.mnemonic,'cmp');self.assertEqual(flag.op_str,'byte ptr [rdi + 0x3c], 0')
        self.assertEqual(branch.mnemonic,'je');self.assertEqual(branch.operands[0].imm,0x1A79200)
        calls={0x1A79A2E:0x1A7DE30,0x1A7DF0B:0x1B1DDC0,0x1B1DF48:0x1B1E320}
        for at,target in calls.items():
            ins=instruction(at);self.assertEqual(ins.mnemonic,'call');self.assertEqual(ins.operands[0].imm,target)
        load=instruction(0x1B1DEFA);self.assertEqual(load.op_str,'rdi, qword ptr [rsi + 0x118]')
        # A failed expression check returns zero instead of the resolved skill.
        self.assertEqual(instruction(0x1A7DF21).mnemonic,'je')
        self.assertEqual(instruction(0x1A7DF47).op_str,'eax, eax')
    def test_native_predicate_uses_actor_records_and_real_template_category_array(self):
        self.assertEqual(instruction(0x1B1EB69).op_str,'rdi, qword ptr [rax + 0x3b8]')
        self.assertEqual(instruction(0x1B1EE5C).op_str,'rdi, 0xb0')
        self.assertEqual(instruction(0x1B1EC11).operands[0].imm,0x48C2C00)
        self.assertEqual(instruction(0x1B1EC48).operands[0].imm,0x2CBA120)
        self.assertEqual(instruction(0x2CBA14F).op_str,'rbp, [rcx + 0x90]')
    def test_saved_prefix_proves_76_uncaptured_extra_vectors_not_empty_categories(self):
        d=json.loads((CORE/'static/combat/shared_buff_resources.json').read_bytes());nonempty=[]
        for row in d['definitions'].values():
            b,e,c=struct.unpack_from('<QQQ',bytes.fromhex(row['raw_hex']),0x90)
            if e>b:nonempty.append(row['id'])
        self.assertEqual(76,len(nonempty));self.assertIn(121180,nonempty)
        r=d['definitions']['121180'];b,e,c=struct.unpack_from('<QQQ',bytes.fromhex(r['raw_hex']),0x90)
        self.assertEqual([0]*4,r['categories']);self.assertEqual(2,(e-b)//4)
        # These old prefixes retain pointers,not the pointed-to int values.
        self.assertNotIn('extra_categories',r)

if __name__=='__main__':unittest.main()
