"""Synthetic CPU-only controls for the missing cache-success CFG edge."""
import unittest
from cfg_skill_provenance import n,analyze

class CFGControls(unittest.TestCase):
    def run_code(self,code,**kwargs):return analyze(list(n.MD.disasm(bytes.fromhex(code),0x1000)),0x1000,**kwargs)
    def damage(self,result):return [f['skill_offset'] for f in result['fields'] if f['damage_field']]
    def test_cache_success_jumps_over_fallback_call(self):
        r=self.run_code('4885c0 7505 e800000000 488bd8 f30f104368 c3')
        self.assertEqual(self.damage(r),['0x68'])
    def test_direct_jmp_skips_alias_destroy(self):
        self.assertEqual(self.damage(self.run_code('eb02 33c0 f30f104068 c3')),['0x68'])
    def test_stack_spill_across_branch(self):
        r=self.run_code('4883ec20 4889442410 33c0 eb00 488b5c2410 f30f104b70 4883c420 c3')
        self.assertEqual(self.damage(r),['0x70'])
    def test_unrelated_pointer_load_kills_alias(self):
        self.assertFalse(self.damage(self.run_code('488b03 f30f104068 c3')))
    def test_stack_argument_without_fabricated_rax(self):
        r=self.run_code('488b442428 f30f104060 c3',initial={},initial_slots={('rsp',40):frozenset({0})})
        self.assertEqual(self.damage(r),['0x60'])
        self.assertFalse(self.damage(self.run_code('f30f104060 c3',initial={})))
    def test_explicit_indirect_cfg_edges(self):
        r=self.run_code('ffe2 f30f104064 c3 f30f10406c c3',switch_edges={0x1000:(0x1002,0x1008)})
        self.assertEqual(set(self.damage(r)),{'0x64','0x6c'})
        self.assertEqual(r['resolved_indirect_jumps'],['0x1000'])
    def test_loop_converges(self):
        r=self.run_code('488bd8 31c9 83c101 83f903 7cf8 f30f104b6c c3')
        self.assertEqual(self.damage(r),['0x6c']);self.assertLess(r['steps'],30)
    def test_field_store_is_distinct_from_read(self):
        r=self.run_code('c7406401000000 c3')
        self.assertEqual(r['fields'][0]['access'],2)

if __name__=='__main__':unittest.main()
