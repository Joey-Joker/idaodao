"""Execute original combat decoders in bounded offline CPU interpreter."""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT
from combat_codec import build_unit_dead,append_hit_feedback,append_hp_damage_feedback
from native_item_effects import build_power_sync
from skill_protocol import build_cast_visual_probe

PLAYER=0x10000034fa033;NPC=0x2000000000123

class CombatCodecTests(unittest.TestCase):
    def test_dead_original_decoder_and_all_short_negatives(self):
        packet=build_unit_dead(NPC,timestamp=123456)
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x38f5fd0),(0,12))
        self.assertEqual(cpu.read(OUTPUT,4),123456);self.assertEqual(cpu.read(OUTPUT+4,8),NPC)
        for n in range(12):
            self.assertNotEqual(CPU(packet[12:12+n]).run(0x38f5fd0)[0],0)
    def test_hp_zero_is_real_absolute_power_sync_not_visual_only(self):
        packet=build_power_sync(NPC,{0:(0,250)})
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ade570),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT,8),NPC)
        # Native astAttr offset follows RID,count,reason,type. Union26 stores
        # mask at0 and count at4 before current/max pairs.
        self.assertEqual(cpu.read(OUTPUT+8,1),1)
        self.assertEqual(cpu.read(OUTPUT+10,1),26)
        self.assertEqual(cpu.read(OUTPUT+11,4),1)
        self.assertEqual(cpu.read(OUTPUT+15,1),1)
        self.assertEqual(cpu.read(OUTPUT+16,4),0)
        self.assertEqual(cpu.read(OUTPUT+20,4),250)
    def test_hit_event_original_whole15f_decoder(self):
        for direction in (None,1.25):
            p=build_cast_visual_probe(1234,PLAYER,87,routine=1,caster_direction=direction)
            p=append_hit_feedback(p,[(NPC,0,0)])
            cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(p)-12))
            i=int(direction is not None);offset=0x21a+i*0x111
            self.assertEqual(cpu.read(OUTPUT+0x219,1),1+i)
            self.assertEqual(cpu.read(OUTPUT+offset,1),10)
            self.assertEqual(cpu.read(OUTPUT+offset+1,8),NPC)
            self.assertEqual(cpu.read(OUTPUT+offset+9,4),0)
            self.assertEqual(cpu.read(OUTPUT+offset+13,4),0)
    def test_reject_bad_identity_and_unknown_event_shape(self):
        for rid in (0,10,True,0x4000000000001):
            with self.assertRaises(ValueError):build_unit_dead(rid,timestamp=1)
        p=build_cast_visual_probe(1234,PLAYER,1,routine=1)
        with self.assertRaises(ValueError):append_hit_feedback(p,[])
        with self.assertRaises(ValueError):append_hit_feedback(p,[(NPC,False,0)])
        with self.assertRaises(ValueError):append_hit_feedback(p+b'\0',[(NPC,0,0)])
    def test_damage_feedback_reserves_zero_cooperator_and_copies_absolute_hp(self):
        p=build_cast_visual_probe(1234,PLAYER,87,routine=1,caster_direction=1.25)
        p=append_hp_damage_feedback(p,[(NPC,123,127,1)])
        cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT+0x14,1),1)
        self.assertEqual(cpu.read(OUTPUT+0x15,8),NPC)
        self.assertEqual(cpu.read(OUTPUT+0x219,1),2)
        off=0x21a+0x111
        self.assertEqual(cpu.read(OUTPUT+off,1),37)
        self.assertEqual(cpu.read(OUTPUT+off+1,1),2) # not cooperator1
        self.assertEqual(cpu.read(OUTPUT+off+2,1),1) # one power entry
        self.assertEqual(cpu.read(OUTPUT+off+3,1),0) # HP
        self.assertEqual(cpu.read(OUTPUT+off+4,4),123)
        self.assertEqual(cpu.read(OUTPUT+off+16,1),1)
        self.assertEqual(cpu.read(OUTPUT+off+17,4),127)

if __name__=='__main__':unittest.main()
