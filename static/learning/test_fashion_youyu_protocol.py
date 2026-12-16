"""在有界解释器里运行原x64 decoder，校验新wire而非只与自身roundtrip。"""
from pathlib import Path
import json,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/mall')]
import fashion_youyu_protocol as wire
from emulate_empty_actor import CPU,OUTPUT

A=(1<<48)|12345
B=(1<<48)|98765


def request(mid,body,actor=A):
    return struct.pack('>IIIIQI',28+len(body),mid,0,7,actor,mid)+body


class YouyuWireTests(unittest.TestCase):
    def original(self,start,body):
        cpu=CPU(body);code,used=cpu.run(start);self.assertEqual(code,0);self.assertEqual(used,len(body))
        return cpu.bytes(OUTPUT,len(body))

    def test_original20_byte_invitation_decoder_preserves_opaque_and_actual_player(self):
        for opcode in(wire.INVITE,wire.INVITED,wire.SPECIAL_INVITE):
            with self.subTest(opcode=opcode):
                body=wire.payload(opcode,0xfedcba9876543210,B,20201199)
                actual=self.original(0x3c8b4a0,body)
                self.assertEqual(struct.unpack('<QQI',actual),(0xfedcba9876543210,B,20201199))
                if opcode in wire.REQUESTS:
                    self.assertEqual(wire.decode_request(opcode,request(opcode,body),A),dict(opaque=0xfedcba9876543210,peer=B,skill=20201199))

    def test_original24_byte_answer_and_result_signed_error_fields(self):
        for opcode in(wire.ANSWER,wire.RESULT):
            for result in(0,1,-197003):
                with self.subTest(opcode=opcode,result=result):
                    body=wire.payload(opcode,0,B,20201199,result)
                    self.assertEqual(struct.unpack('<QQIi',self.original(0x3c8b660,body)),(0,B,20201199,result))
                    if opcode==wire.ANSWER:self.assertEqual(wire.decode_request(opcode,request(opcode,body),A)['result'],result)

    def test_original32_byte_special_result_keeps_distinct_peer_offset20(self):
        packet=wire.notification(wire.SPECIAL_RESULT,0x123456789abcdef0,B,20201199,-197003,extra_opaque=0x9988776655443322)
        self.assertEqual(struct.unpack('>III',packet[:12]),(44,wire.SPECIAL_RESULT,wire.SPECIAL_RESULT))
        self.assertEqual(struct.unpack('<QQIQi',self.original(0x3c8b940,packet[12:])),
            (0x123456789abcdef0,0x9988776655443322,20201199,B,-197003))

    def test_original_d41_decoder_zero_one_and_full100_array(self):
        for count in(0,1,100):
            with self.subTest(count=count):
                rows=[wire.FollowUnit(A+i,-1000+i,2000-i,1.25)for i in range(count)]
                packet=wire.follow_all(rows,knot_x=-1,knot_y=-1);body=packet[12:]
                self.assertEqual(len(body),12+20*count);actual=self.original(0x3ae7e10,body)
                self.assertEqual(struct.unpack_from('<iii',actual),(count,-1,-1))
                for index,row in enumerate(rows):
                    self.assertEqual(struct.unpack_from('<Qiif',actual,12+index*20),(row.actor,row.x,row.y,1.25))

    def test_original_d42_decoder_unaligned_one_byte_operation_and_signed_xy(self):
        for operation in(wire.ADD,wire.REMOVE):
            with self.subTest(operation=operation):
                packet=wire.follow_modify(A,B,operation,knot_x=-1,knot_y=17,x=-2147483648,y=2147483647,direction=-1.25)
                self.assertEqual(len(packet),49)
                self.assertEqual(struct.unpack('<QQiiBiif',self.original(0x3ae8190,packet[12:])),
                    (A,B,-1,17,operation,-2147483648,2147483647,-1.25))

    def test_native_array_rejection_matches_recovered_negative_and_limit_errors(self):
        for count,error in((-1,-6),(101,-7)):
            cpu=CPU(struct.pack('>iii',count,0,0));code,_=cpu.run(0x3ae7e10)
            self.assertEqual(code,error&0xffffffff)
        with self.assertRaises(ValueError):wire.follow_all([wire.FollowUnit(A,0,0,0.)]*101,knot_x=0,knot_y=0)

    def test_original_decoders_reject_truncation_before_complete_fixed_body(self):
        bodies=[(0x3c8b4a0,wire.payload(wire.INVITE,0,B,20201199)),
            (0x3c8b660,wire.payload(wire.ANSWER,0,B,20201199,0)),
            (0x3c8b940,wire.payload(wire.SPECIAL_RESULT,0,B,20201199,0,extra_opaque=0)),
            (0x3ae8190,wire.follow_modify(A,B,wire.ADD,knot_x=0,knot_y=0,x=0,y=0,direction=0.)[12:])]
        for start,body in bodies:
            for cut in(0,len(body)-1):
                with self.subTest(start=hex(start),cut=cut):
                    cpu=CPU(body[:cut]);code,_=cpu.run(start);self.assertEqual(code,0xfffffffe)

    def test_request_header_length_union_owner_and_player_class_boundaries(self):
        good=request(wire.INVITE,wire.payload(wire.INVITE,0,B,20201199))
        for malformed in(good[:-1],good+b'\0',good[:4]+(wire.ANSWER).to_bytes(4,'big')+good[8:],
            good[:16]+B.to_bytes(8,'big')+good[24:],good[:24]+(wire.ANSWER).to_bytes(4,'big')+good[28:]):
            with self.subTest(packet=malformed.hex()),self.assertRaises(ValueError):wire.decode_request(wire.INVITE,malformed,A)
        with self.assertRaises(ValueError):wire.payload(wire.INVITED,0,(2<<48)|123,20201199)

    def test_empty_snapshot_is_wire_noop_not_fabricated_clear_and_no_unknown_modify(self):
        packet=wire.follow_all([],knot_x=0,knot_y=0)
        self.assertEqual(len(packet),24);self.assertEqual(packet[12:],bytes(12))
        with self.assertRaises(ValueError):wire.follow_modify(A,B,0,knot_x=0,knot_y=0,x=0,y=0,direction=0.)
        with self.assertRaises(ValueError):wire.follow_all([wire.FollowUnit(A,0,0,float('nan'))],knot_x=0,knot_y=0)

    def test_original15f_has_real_selected_player_in_target_array_and_zero_cooperator(self):
        for routine in(1,0x101):
            for skill,target in((20201199,B),(20201200,None)):
                with self.subTest(skill=skill,routine=routine):
                    packet=wire.cast(skill,A,target,54321,routine=routine,direction=1.25)
                    cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(packet)-12))
                    self.assertEqual(cpu.read(OUTPUT,4),skill);self.assertEqual(cpu.read(OUTPUT+4,8),A)
                    self.assertEqual(cpu.read(OUTPUT+12,8),0)
                    self.assertEqual(cpu.read(OUTPUT+0x14,1),int(target is not None))
                    if target is not None:self.assertEqual(cpu.read(OUTPUT+0x15,8),B)
                    flow_at=33+(8 if target is not None else 0)
                    self.assertEqual(struct.unpack_from('>HH',packet,flow_at),(54321,routine))
                    event=OUTPUT+0x21a
                    self.assertEqual((cpu.read(event,1),cpu.read(event+1,1)),(36,0))
                    self.assertEqual(struct.unpack('<f',cpu.bytes(event+2,4))[0],1.25)

    def test_fixed_duet_cast_rejects_self_npc_unknown_skill_and_wrong_self_target(self):
        for skill,target in((20201199,A),(20201199,(2<<48)|7),(20201200,B),(20201198,None)):
            with self.subTest(skill=skill,target=target),self.assertRaises(ValueError):
                wire.cast(skill,A,target,1,routine=0x101,direction=1.)
        with self.assertRaises(ValueError):wire.cast(20201199,A,B,1,routine=0x21,direction=1.)

    def test_original15f_decodes_target_then_direction_and_behavior_override(self):
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe
        base=build_cast_visual_probe(20182663,A,71,routine=0x101,caster_direction=1.25,target=B)
        for behavior in (20182774,20182775,20182778):
            packet=with_behavior(base,behavior)
            cpu=CPU(packet[12:])
            self.assertEqual(cpu.run(0x3befef0),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT+0x14,1),1)
            self.assertEqual(cpu.read(OUTPUT+0x15,8),B)
            self.assertEqual(packet[45:46],b'\x03')
            self.assertEqual(packet[46:-8],base[46:-8]+struct.pack('>BiBB',59,behavior,58,0))
        with self.assertRaises(ValueError):
            altered=bytearray(base);altered[32]=2
            with_behavior(bytes(altered),20182774)

    def test_duet_root_and_child_carry_the_same_selected_player_and_flow(self):
        packets=(tuple((sid,1)for sid in wire.DUET_CHILDREN)+tuple((sid,0x101)for sid in sorted(wire.CHILD_SKILLS))
                 +tuple((sid,0x101)for sid in sorted(wire.DUET_ROOT_BEHAVIOR_OVERRIDES)))
        for sid,routine in packets:
            built=wire.cast(sid,A,B,71,routine=routine,direction=1.)
            cpu=CPU(built[12:])
            self.assertEqual(cpu.run(0x3befef0),(0,len(built)-12))
            self.assertEqual(cpu.read(OUTPUT,4),sid)
            self.assertEqual(cpu.read(OUTPUT+0x15,8),B)
            self.assertEqual(struct.unpack_from('>HH',built,41),(71,routine))
            if sid not in wire.DUET_ROOT_BEHAVIOR_OVERRIDES:
                with self.assertRaises(ValueError):
                    wire.cast(sid,A,B,71,routine=0x101 if routine==1 else 1,direction=1.)


if __name__=='__main__':unittest.main()
