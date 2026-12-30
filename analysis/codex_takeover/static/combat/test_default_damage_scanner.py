"""CPU-only scanner controls: synthetic instructions, never target execution."""
import unittest
import audit_default_damage_consumers as a

class PointerControls(unittest.TestCase):
    def scan(self,code):
        return a.pointer_candidates(list(a.n.MD.disasm(bytes.fromhex(code),0x1000)),0xfff)
    def test_lookup_return_field(self):
        hits,_=self.scan('488bd8 f30f104368 c3')
        self.assertEqual([x['skill_offset'] for x in hits],['0x68'])
        self.assertTrue(hits[0]['damage_field'])
    def test_spill_and_reload(self):
        hits,_=self.scan('4889442420 33c0 488b5c2420 f30f104b6c c3')
        self.assertEqual([x['skill_offset'] for x in hits],['0x6c'])
    def test_unknown_struct_not_skill(self):
        hits,_=self.scan('488b03 f30f104068 c3')
        self.assertFalse(any(x['damage_field'] for x in hits))
    def test_volatile_clobber_at_call(self):
        hits,_=self.scan('e800000000 f30f104068 c3')
        self.assertFalse(hits)
    def test_nonvolatile_and_argument_escape(self):
        hits,escapes=self.scan('488bd8 488bc8 e800000000 f30f104368 c3')
        self.assertEqual(escapes[0]['pointer_arguments'],{'rcx':0})
        self.assertEqual(hits[0]['skill_offset'],'0x68')

if __name__=='__main__':unittest.main()
