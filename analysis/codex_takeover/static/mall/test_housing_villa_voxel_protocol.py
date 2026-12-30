"""7216原通知编解码和原格子应用窗口；尚不开放未接完的三维事务。"""
import struct
import unittest

import housing_villa_voxel_protocol as wire
from static.mall import test_housing_villa_public_water as fixtures
from static.mall.emulate_empty_actor import CPU,OUTPUT,STREAM
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_nonwater_voxel_20261202 import cube_apply_probe,reset_probe,dirty_filter_probe
from static.mall.test_housing_placement_protocol import native_decode


LAND=0x7300000000000001


class VillaVoxelProtocolTests(unittest.TestCase):
    def test_two_cubes_and_border_mapping_keep_original_13_and_21_byte_rows(self):
        cubes=((LAND,3,4,14,2,0),(LAND+2,46,0,0,1,2))
        borders=((-8,0x7D00000000000001,1,LAND),)
        packet=wire.sync(cubes,borders)
        self.assertEqual(struct.unpack_from('>III',packet),(len(packet),0x7216,0x7216))
        self.assertEqual(len(packet)-12,8+2*13+21)
        self.assertEqual(wire.decode_sync(packet[12:]),(cubes,borders))
        cpu=CPU(packet[12:]);cpu.reg.update(rdx=wire.SYNC,r8=STREAM)
        self.assertEqual(cpu.run(0x3BBA900),(0,len(packet)-12))
        self.assertEqual(struct.unpack('<Q5B',cpu.bytes(OUTPUT+4,13)),cubes[0])
        self.assertEqual(struct.unpack('<iQBQ',cpu.bytes(OUTPUT+0x32D0,21)),borders[0])

    def test_native_dispatcher_helper_does_not_report_zero_consumption_for_7216(self):
        self.assertEqual(native_decode(wire.SYNC,wire.sync(())[12:]),(0,8))

    def test_original_thousand_cube_capacity_and_1001_rejection(self):
        rows=((LAND,46,46,14,2,0),)*1000
        packet=wire.sync(rows)
        self.assertEqual(native_decode(wire.SYNC,packet[12:]),(0,len(packet)-12))
        self.assertEqual(wire.decode_sync(packet[12:]),(rows,()))
        with self.assertRaises(ValueError):wire.sync(rows+rows[:1])
        body=struct.pack('>i',1001)+wire.CUBE.pack(*rows[0])*1001+bytes(4)
        self.assertNotEqual(native_decode(wire.SYNC,body)[0],0)
        with self.assertRaises(ValueError):wire.decode_sync(body)

    def test_original_thousand_border_capacity_and_1001_rejection(self):
        rows=((-2**31,2**64-1,2,LAND),)*1000
        packet=wire.sync((),rows)
        self.assertEqual(native_decode(wire.SYNC,packet[12:]),(0,len(packet)-12))
        self.assertEqual(wire.decode_sync(packet[12:]),((),rows))
        with self.assertRaises(ValueError):wire.sync((),rows+rows[:1])
        body=struct.pack('>ii',0,1001)+wire.BORDER.pack(*rows[0])*1001
        self.assertNotEqual(native_decode(wire.SYNC,body)[0],0)
        with self.assertRaises(ValueError):wire.decode_sync(body)

    def test_signed_negative_counts_rejected_by_both_decoders(self):
        for body in (struct.pack('>i',-1),struct.pack('>ii',0,-1)):
            with self.subTest(body=body.hex()):
                with self.assertRaises(ValueError):wire.decode_sync(body)
                self.assertNotEqual(native_decode(wire.SYNC,body)[0],0)

    def test_wire_bytes_and_signed_mapping_index_are_not_semantic_policy(self):
        cubes=((0,0,255,1,254,255),(2**64-1,255,0,254,255,0))
        borders=((-2**31,2**64-1,255,0),(2**31-1,0,0,2**64-1))
        packet=wire.sync(cubes,borders)
        self.assertEqual(wire.decode_sync(packet[12:]),(cubes,borders))
        self.assertEqual(native_decode(wire.SYNC,packet[12:]),(0,len(packet)-12))

    def test_every_truncation_rejected_and_trailing_data_not_silently_accepted_locally(self):
        packet=wire.sync(((LAND,1,2,3,2,0),),((5,7,2,LAND),));body=packet[12:]
        for size in range(len(body)):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):wire.decode_sync(body[:size])
                self.assertNotEqual(native_decode(wire.SYNC,body[:size])[0],0)
        with self.assertRaises(ValueError):wire.decode_sync(body+b'\0')

    def test_native_border_only_message_is_ignored_by_handler_early_guard(self):
        packet=wire.sync((),((5,7,2,LAND),))
        cpu=CPU(packet[12:]);cpu.reg.update(rdx=wire.SYNC,r8=STREAM)
        self.assertEqual(cpu.run(0x3BBA900),(0,len(packet)-12))
        cpu.reg.update(rcx=OUTPUT-4,rsp=0x3000080000)
        reached=run_window(cpu,0x2E28180,{0x2E281A0,0x2E2847D})
        self.assertEqual(reached,0x2E2847D)

    def test_actual_native_set_operation_uses_xyz_depth_and_retains_distinct_layers(self):
        rows=tuple((LAND,3,4,z,2,0) for z in (0,1,14))
        probe=cube_apply_probe(rows)
        self.assertEqual(probe['voxel_bits'],[(z*47+4)*47+3 for z in (0,1,14)])
        self.assertEqual(probe['dirty_indices'],probe['voxel_bits'])
        self.assertEqual(probe['pool_styles'],[])

    def test_nonzero_z_erase_preserves_water_style_and_other_voxel_layer(self):
        probe=cube_apply_probe(((LAND,3,4,0,1,2),(LAND,3,4,1,2,0),(LAND,3,4,14,2,0),
                                (LAND,3,4,1,0,0)))
        self.assertEqual(probe['voxel_bits'],[(14*47+4)*47+3])
        self.assertEqual(probe['pool_styles'],[[3,4,2]])

    def test_base_layer_erase_clears_water_and_voxel_but_not_upper_layer(self):
        probe=cube_apply_probe(((LAND,3,4,0,1,1),(LAND,3,4,0,2,0),(LAND,3,4,1,2,0),
                                (LAND,3,4,0,0,0)))
        self.assertEqual(probe['pool_styles'],[])
        self.assertEqual(probe['voxel_bits'],[(1*47+4)*47+3])

    def test_water_operation_is_a_plane_style_write_even_with_wire_z(self):
        probe=cube_apply_probe(((LAND,3,4,14,1,2),))
        self.assertEqual(probe['pool_styles'],[[3,4,2]])
        self.assertEqual(probe['voxel_bits'],[])

    def test_missing_voxel_lookup_leaves_state_and_dirty_indices_unchanged(self):
        probe=cube_apply_probe(((LAND+1,3,4,14,2,0),))
        self.assertEqual((probe['voxel_bits'],probe['pool_styles'],probe['dirty_indices']),([],[],[]))
        self.assertEqual(probe['lookups'],[LAND+1])

    def test_unknown_operation_does_not_modify_native_voxel_state(self):
        probe=cube_apply_probe(((LAND,3,4,14,255,0),))
        self.assertEqual((probe['voxel_bits'],probe['pool_styles'],probe['dirty_indices']),([],[],[]))

    def test_original_full_water_snapshot_reset_erases_entire_3d_bitmap(self):
        self.assertEqual(reset_probe()['cleared_bytes'],4142)

    def test_native_dirty_grouping_does_not_treat_upper_layer_bits_as_proven_geometry(self):
        for z in (0,1,14):
            self.assertEqual(dirty_filter_probe(3,4,z)['geometry_group_branch'],z==0)

    def test_incoming_rejects_out_of_range_layers_and_nonplanar_water(self):
        fixture=fixtures.VillaPublicWaterTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        before=fixture.snapshot()
        for mode,z in ((2,15),(1,1),(0,15)):
            packet=fixture.frame([(fixture.public,((3,0,z,1),),mode,0)])
            fixture.submit(packet,error=-1)
            self.assertEqual(fixture.snapshot(),before)


if __name__=='__main__':unittest.main()
