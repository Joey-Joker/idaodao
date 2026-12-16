"""Original x64 CPU interpreter only: XP bit4 and integer cache semantics."""
from pathlib import Path
import json,struct,sys,unittest
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path[:0]=[str(CORE),str(HERE.parent/'mall')]
from emulate_empty_actor import CPU,OUTPUT
from native_item_effects import build_power_sync

class GaibangXpPowerTests(unittest.TestCase):
    def test_original_index4_callback_preserves_raw_integer_xp_units(self):
        for amount in (0,499,500,1000):
            cpu=CPU(b'');cache=OUTPUT+0x1000;pair=OUTPUT+0x2000
            cpu.reg.update(rdx=cache,r8=pair,r9=pair+4);cpu.write(pair,amount,4);cpu.write(pair+4,1000,4)
            cpu.run(0x1D81620)
            self.assertEqual(cpu.read(cache+0x120,4)^0xA59CF5B6,amount)
            self.assertEqual(cpu.read(cache+0x124,4)^0xA59CF5B6,1000)
            self.assertEqual(cpu.read(cache+8,4),2)
    def test_original_da3_decoder_consumes_only_selected_bit4_xp_pair(self):
        packet=build_power_sync(281475032260659,{4:(500,1000)})
        self.assertEqual(struct.unpack_from('>I',packet,23)[0],1<<4)
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ADE570),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+16,4),500);self.assertEqual(cpu.read(OUTPUT+20,4),1000)
    def test_exact_source_links_number_units_and_no_cost_direction_claim(self):
        data=json.loads((HERE/'gaibang_xp_power_evidence.json').read_text(encoding='utf8'))
        self.assertEqual(data['power']['index'],4);self.assertEqual(data['scene_enter']['fight_index'],64)
        self.assertEqual(data['attr_source']['definition']['m_fPrecision'],'1')
        self.assertEqual(data['match_res']['callback'],'0x1b1f090')
        self.assertIn('UNRECOVERED',data['cost_direction']);self.assertFalse(data['current_client_context_operation_registry']['cost_registered'])

if __name__=='__main__':unittest.main()
