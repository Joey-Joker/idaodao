"""Production mount-status codec/original CPU and isolated durable route tests."""
from pathlib import Path
import copy
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/mall')]
from emulate_empty_actor import CPU, OUTPUT
import current_listen_static as native
from native_buff_protocol import build_buff_add, build_buff_remove
from native_shared_buff_resources import definition
from static.protocol.buff_codec_oracle import decode_remove
from native_mount_status import source_status_parameters
from native_items import response

ACTOR = 281475032260659


class CandidateTests(unittest.TestCase):
    def test_default_zero_parameter_bytes_identical(self):
        # Historical zero-param record, independent of the extended builder.
        record=struct.pack('>IQIBIHBB',11017,ACTOR,0x45530019,0,86400000,1,0,0)
        packet=build_buff_add(ACTOR,11017,ACTOR,0x45530019,86400000)
        self.assertEqual(packet,response(0x161,struct.pack('>Qi',ACTOR,1)+record))
        self.assertEqual(len(packet),49)
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3BF05B0),(0,37))
        self.assertEqual(cpu.read(OUTPUT+12+0x17,1),0)

    def test_real_source_status23_and_original_161_cpu_decoder(self):
        statuses = source_status_parameters(11017, definition(11017))
        self.assertEqual(statuses, ((23, 1),))
        packet = build_buff_add(ACTOR, 11017, ACTOR, 0x45530019, 86400000, statuses=statuses)
        self.assertEqual(len(packet), 53)
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3BF05B0), (0, 41))
        record = OUTPUT + 12
        self.assertEqual(cpu.read(record, 4), 11017)
        self.assertEqual(cpu.read(record + 0xC, 4), 0x45530019)
        self.assertEqual(cpu.read(record + 0x17, 1), 1)  # bParamNum
        self.assertEqual(cpu.read(record + 0x18, 1), 1)  # union selector stStatus
        self.assertEqual(cpu.read(record + 0x19, 1), 23)  # bStatus
        self.assertEqual(cpu.read(record + 0x1A, 2), 1)  # wLayer, nativeLE
        self.assertEqual(cpu.read(record + 0x9A, 1), 0)  # bIsDisable
        self.assertEqual(decode_remove(build_buff_remove(ACTOR, 11017, 0x45530019))['records'],
                         [dict(buff_id=11017, instance=0x45530019)])

    def test_no_other_buff_projection_or_conditional_gate_bypass(self):
        self.assertEqual(source_status_parameters(11028, definition(11028)), ())
        row = copy.deepcopy(definition(11017))
        for frame in row['functions']['PersistFunc']['frames']:
            frame['conditions'] = [dict(operation_name='SomeUnmetOriginalCondition')]
        with self.assertRaises(ValueError): source_status_parameters(11017, row)
        with self.assertRaises(ValueError): source_status_parameters(11017, {})
        row=copy.deepcopy(definition(11017));row['functions']['PersistFunc']['frames'][0]['operations'][0]['arguments'][1]['value']='2'
        with self.assertRaises(ValueError):source_status_parameters(11017,row)

    def test_codec_bounds_duplicate_parameters_and_strict_integer_types(self):
        for statuses in (((23, 0),), ((256, 1),), ((23, 65536),), ((23, True),),
                         ((23, 1), (23, 1)), [(n, 1) for n in range(6)]):
            with self.assertRaises(ValueError):
                build_buff_add(ACTOR, 11017, ACTOR, 17, 1, statuses=statuses)

    def test_original_status_positive_and_del_negative_consumers_and_ride_dispatch(self):
        self.assertEqual(native.rd(0x1A0F43B, 2), bytes.fromhex('3c01'))
        self.assertEqual(native.rd(0x1A0F44E, 4), bytes.fromhex('440fb6f8'))
        self.assertEqual(native.rd(0x1A0F456, 4), bytes.fromhex('440fb7c1'))
        self.assertEqual(native.rd(0x1A1020E, 3), bytes.fromhex('41f7d8'))
        # Original switch status23 -> ride-change block1A10731.
        ordinal = native.rd(0x1A10B04 + 23 - 12, 1)[0]
        target = native.IB + struct.unpack('<i', native.rd(0x1A10AE0 + ordinal * 4, 4))[0]
        self.assertEqual(target, 0x1A10731)
        self.assertEqual(native.rd(0x1A1078F, 7), bytes.fromhex('c6811915000001'))
        self.assertEqual(native.rd(0x1A1079F, 7), bytes.fromhex('c6801a15000001'))
        self.assertEqual(native.rd(0x1A1878A, 6), bytes.fromhex('ff9030030000'))


class DurableMountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.learning.test_common_skills import CommonTests
        CommonTests.setUpClass.__func__(cls)

    def case(self,*,equipped=True):
        from static.learning.test_common_skills import CommonTests
        return CommonTests.case(self,extra={'equipment':{'kinds':('SurfaceMount',)if equipped else(),
            'categories':{'SurfaceMount':()}if equipped else{}}})

    def assert_ride_parameter(self,packets,instance):
        buffs=[p for p in packets if int.from_bytes(p[4:8],'big')==0x161]
        self.assertEqual(len(buffs),1)
        cpu=CPU(buffs[0][12:]);self.assertEqual(cpu.run(0x3BF05B0),(0,41))
        self.assertEqual(cpu.read(OUTPUT+12,4),11017)
        self.assertEqual(cpu.read(OUTPUT+24,4),instance)
        self.assertEqual(cpu.read(OUTPUT+12+0x17,1),1)
        self.assertEqual(cpu.read(OUTPUT+12+0x19,1),23)
        self.assertEqual(cpu.read(OUTPUT+12+0x1A,2),1)

    def test_normal_mount_only_default_after1200ms_then_same_instance_del(self):
        c=self.case();e=c.skills.entry_skills;hp=c.store.state.powers[0];boss=c.r.boss['hp']
        root=c.route(1108001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in root))
        self.assertEqual(e.pending['plan']['stages'][0]['delay'],1200)
        chant=c.r.accepted(c.skills.poll_replies());self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in chant))
        c.clock.advance(1.19);self.assertEqual(c.r.accepted(c.skills.poll_replies()),[])
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        c.clock.advance(.02);done=c.r.accepted(c.skills.poll_replies())
        instance=e.state['buffs'][str(e.actor)]['11017']['serial'];self.assert_ride_parameter(done,instance)
        c.drain();c.clock.advance(1);c.route(1108001,3)
        down=c.r.accepted(c.skills.poll_replies())
        deleted=[decode_remove(p)['records']for p in down if int.from_bytes(p[4:8],'big')==0x162]
        self.assertEqual(deleted,[[dict(buff_id=11017,instance=instance)]])
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        self.assertEqual(c.store.state.powers[0],hp);self.assertEqual(c.r.boss['hp'],boss)

    def test_cancel_and_missing_mount_never_publish_status_or_grant_hidden_skill(self):
        c=self.case(equipped=False);e=c.skills.entry_skills;disk=c.store.path.read_bytes()
        out=c.route(1108001,2);self.assertFalse(e.last_result['accepted'])
        self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in out))
        c=self.case();e=c.skills.entry_skills;c.route(1108001,2)
        default=e.pending['plan']['stages'][0]['default'];c.r.accepted(c.skills.poll_replies());e.cancel('test_cancel')
        c.clock.advance(1.3);out=c.r.accepted(c.skills.poll_replies())+c.r.accepted([default])
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in out))

    def test_failed_writer_never_installs_status_retry_publishes_once(self):
        c=self.case();e=c.skills.entry_skills;c.route(1108001,2);c.r.accepted(c.skills.poll_replies())
        c.clock.advance(1.21);default=c.skills.poll_replies()
        before=copy.deepcopy(e.state);disk=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers)
        with patch.object(c.store,'_commit',side_effect=OSError('mount status phase write failure')):
            with self.assertRaises(OSError):c.r.accepted(default)
        self.assertEqual(e.state,before);self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertEqual(c.store.state.powers,powers)
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        done=c.r.accepted(default);instance=e.state['buffs'][str(e.actor)]['11017']['serial']
        self.assert_ride_parameter(done,instance);self.assertEqual(c.r.accepted(default),[])


if __name__ == '__main__': unittest.main()
