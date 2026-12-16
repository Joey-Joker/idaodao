"""Original decoder + consumer instruction checks; no live/native execution."""
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path[:0] = [str(HERE), str(CORE), str(CORE / 'static'), str(CORE / 'static/mall')]
import current_listen_static as native
import soar_descend_model_20261103 as model
from common_motion_protocol import build_soar_event, build_descend_event
from emulate_empty_actor import CPU, OUTPUT, STREAM
from capstone.x86 import X86_OP_MEM


class SoarDescendTests(unittest.TestCase):
    def test_original_decoders_all_fields_distinct_signed_and_truncated(self):
        events = [build_soar_event(height=250, distance=-317, soar_time=911,
                                  slide_velocity=-401, slide_velocity_max=17001,
                                  slide_gravity=2003, slide_speed_factor=.375),
                  build_descend_event(gravity=2000, speed_factor=.75, velocity=-400,
                                      velocity_max=10000, start_time=817)]
        for event in events:
            cpu = CPU(event[1:]); cpu.reg.update(rdx=event[0], r8=STREAM)
            self.assertEqual(cpu.run(0x3BEE3E0), (0, len(event)-1))
            # Every endian-converted field, including named-but-unused ones,
            # is checked against the original decoder's actual output memory.
            for i in range((len(event)-1)//4):
                self.assertEqual(cpu.read(OUTPUT+4*i, 4),
                                 int.from_bytes(event[1+4*i:5+4*i], 'big'))
            for length in range(len(event)-1):
                cpu = CPU(event[1:1+length]); cpu.reg.update(rdx=event[0], r8=STREAM)
                self.assertNotEqual(cpu.run(0x3BEE3E0)[0], 0)

    def test_complete_direct_arms_read_only_proved_payload_offsets(self):
        def reads(start, size):
            out = set()
            for ins in native.MD.disasm(native.rd(start, size), start):
                for op in ins.operands:
                    if op.type == X86_OP_MEM and ins.reg_name(op.mem.base) == 'r15':
                        out.add(op.mem.disp)
            return out
        self.assertEqual(reads(0x2CC456A, 0x14B), {0})
        self.assertEqual(reads(0x2CC46B5, 0x180), {0, 4, 8, 12})
        # Same callback for main-player secondary vtable: onSkillSoar only flow.
        self.assertEqual(struct.unpack('<Q', native.rd(0x54AE7B8+0x88, 8))[0], 0x1A32960)
        self.assertEqual(struct.unpack('<Q', native.rd(0x54AE7B8+0x1C0, 8))[0], 0x1A29C30)
        self.assertEqual(struct.unpack('<Q', native.rd(0x56C8E80+0x240, 8))[0], 0x2F583F0)

    def test_neutral45_fields_do_not_supply_original_forward_goal(self):
        base = (1000, 2000, 3000)
        a = model.effect45_goal(base, (250, 0, 0, 0, 0, 0, 1))
        b = model.effect45_goal(base, (250, 200, 999, 400, 10000, 2000, .25))
        self.assertEqual(a, b)
        self.assertEqual(a['goal'], (1000, 2000, 3250))
        predicted = model.local_soar_goal(base, (1, 0), 650, 200, 250, False, 1)
        self.assertEqual(predicted['goal'], (1200, 2000, 3250))
        self.assertEqual(predicted['controller_horizontal_speed'], 650)
        self.assertIsNone(predicted['duration'])
        slow = model.local_soar_goal(base, (1, 0), 325, 200, 250, False, .5)
        self.assertEqual(slow['goal'][0], 1100)
        self.assertEqual(slow['controller_horizontal_speed'], 162.5)

    def test46_physical_scaling_speed_factor_and_unused_start_time(self):
        a = model.effect46_pending((2000, 1, 400, 10000, 0), False, 650)
        b = model.effect46_pending((2000, 1, 400, 10000, 9999), False, 650)
        self.assertEqual(a, b)
        self.assertEqual((a['gravity'], a['vertical_velocity'], a['terminal_velocity']),
                         (-4000, -800, -20000))
        self.assertEqual(a['horizontal_speed'], 650)
        compressed = model.effect46_pending((2000, .5, 400, 10000, 0), True, 650)
        self.assertEqual((compressed['gravity'], compressed['vertical_velocity']), (-2000, -400))
        self.assertEqual(compressed['horizontal_speed'], 325)
        # Never interpret this pure parameter projection as bypassing native guards.
        self.assertTrue(compressed['activation_guards_required'])

    def test_terminal_clamp_matches_original_instruction_semantics(self):
        seq = [(i.mnemonic, i.op_str) for i in native.MD.disasm(native.rd(0x2F557D1, 0x38), 0x2F557D1)]
        self.assertIn(('mulss', 'xmm0, dword ptr [rbx + 0x264]'), seq)
        self.assertIn(('addss', 'xmm0, dword ptr [rbx + 0x19c]'), seq)
        self.assertIn(('comiss', 'xmm1, xmm0'), seq)
        self.assertEqual(model.descend_velocity_step(-800, -4000, -20000, .25), (-1800, -4000))
        self.assertEqual(model.descend_velocity_step(-19900, -4000, -20000, .1), (-20000, 0))
        self.assertEqual(model.descend_velocity_step(-20000, 0, -20000, 1), (-20000, 0))
        with self.assertRaises(ValueError): model.descend_velocity_step(0, -1, -2, -.1)


if __name__ == '__main__':
    unittest.main()
