"""Independent original CPU45/15F validation, no native or game execution."""
from pathlib import Path
import math,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/mall'),str(Path(__file__).parent)]
import start_soar_candidate as candidate
from emulate_empty_actor import CPU,OUTPUT,STREAM


class StartSoarCandidateTests(unittest.TestCase):
    def test_fixed3_original_values_full15f_and_union_cpu(self):
        for sid,height in((1101091,250),(1101291,450),(1101391,560)):
            q=candidate.quote(sid,0x10000034fa033,23,.25);event=q['event'];packet=q['packet']
            cpu=CPU(event[1:]);cpu.reg.update(rdx=45,r8=STREAM)
            self.assertEqual(cpu.run(0x3BEE3E0),(0,28))
            self.assertEqual([cpu.read(OUTPUT+i*4,4)for i in range(6)],[height,0,0,0,0,0])
            self.assertEqual(cpu.read(OUTPUT+24,4),0x3f800000)
            c=CPU(packet[12:]);self.assertEqual(c.run(0x3BEFEF0),(0,len(packet)-12))
            self.assertEqual((c.read(OUTPUT,4),c.read(OUTPUT+4,8)),(sid,0x10000034fa033))
            self.assertEqual(packet[37],2);self.assertEqual(packet[38],36);self.assertEqual(packet[45],45)
            self.assertFalse(q['authorizes_cast']);self.assertFalse(q['physical_success_verified']);self.assertFalse(q['Air_verified'])
    def test_every_original_union_truncation_rejects_and_no_implicit_permission(self):
        q=candidate.quote(1101091,0x10000034fa033,1,0)
        for length in range(28):
            c=CPU(q['event'][1:1+length]);c.reg.update(rdx=45,r8=STREAM)
            self.assertNotEqual(c.run(0x3BEE3E0)[0],0)
        self.assertFalse(q['marker_production_verified']);self.assertEqual(set(q['wire']),{'height','distance','soar_time','slide_velocity','slide_velocity_max','slide_gravity','slide_speed_factor'})
    def test_unknown_ids_actors_flows_and_nonfinite_heading_fail(self):
        for sid,actor,flow,direction in((1105013,0x10000034fa033,1,0),(True,0x10000034fa033,1,0),
                (1101091,0x20000034fa033,1,0),(1101091,0x10000034fa033,65536,0),(1101091,0x10000034fa033,1,math.nan)):
            with self.assertRaises(ValueError):candidate.quote(sid,actor,flow,direction)


if __name__=='__main__':unittest.main()
