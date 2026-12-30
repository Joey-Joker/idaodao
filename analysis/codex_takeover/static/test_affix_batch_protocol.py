"""批量词缀原生字段与两组并行数组。"""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import affix_protocol as p


class BatchProtocolTests(unittest.TestCase):
    guid=0x0102030405060708
    rows=[dict(attribute_id=1001,template_id=500010020),dict(attribute_id=1002,template_id=500010030)]
    def test_request_body_native_sender_23e9470_has_exact_fifteen_bytes(self):
        body=bytes.fromhex('02000701020304050607080000000a')
        self.assertEqual(p.decode_repeated_request(0x4377,body),dict(action='repeated_refine',bag=2,position=7,guid=self.guid,count=10))
        self.assertIn(0x4377,p.REQUESTS)
    def test_operation_native_sender_23e9510_has_exact_sixteen_bytes_and_preserves_index(self):
        for index in(0,9,-1):
            body=bytes.fromhex('0200070102030405060708')+struct.pack('>iB',index,1)
            self.assertEqual(p.decode_repeated_request(0x4379,body),dict(action='confirm_repeated',bag=2,position=7,guid=self.guid,index=index,replace=True))
        self.assertIn(0x4379,p.REQUESTS)
    def test_clear_operation_zero_index_false_is_not_interpreted_as_candidate_zero_selection(self):
        command=p.decode_repeated_request(0x4379,bytes.fromhex('02000701020304050607080000000000'))
        self.assertEqual((command['index'],command['replace']),(0,False))
    def test_request_lengths_counts_flag_and_wrong_message_rejected(self):
        draw=bytes.fromhex('02000701020304050607080000000a')
        for body in(draw[:-1],draw+b'\0',draw[:11]+struct.pack('>i',0),draw[:11]+struct.pack('>i',11),draw[:11]+struct.pack('>i',-1)):
            with self.subTest(body=body.hex()),self.assertRaises(ValueError):p.decode_repeated_request(0x4377,body)
        for body in(draw,draw+b'\2',draw+b'\1\0'):
            with self.assertRaises(ValueError):p.decode_repeated_request(0x4379,body)
        with self.assertRaises(ValueError):p.decode_repeated_request(0x4342,draw)
    def test_two_parallel_arrays_are_attributes_then_templates_not_interleaved_or_luck(self):
        expected=bytes.fromhex('00000002000003e9000003ea1dcd8c241dcd8c2e')
        self.assertEqual(p.repeated_rows_wire(self.rows),expected)
    def test_empty_and_full_ten_entries_use_exact_count_without_fixed_padding(self):
        self.assertEqual(p.repeated_rows_wire([]),b'\0'*4)
        rows=[dict(attribute_id=i+1,template_id=500010020+i)for i in range(10)]
        data=p.repeated_rows_wire(rows)
        self.assertEqual(len(data),84)
        self.assertEqual(struct.unpack('>21i',data),(10,*range(1,11),*range(500010020,500010030)))
    def test_invalid_result_count_and_identifier_never_pack(self):
        for rows in(self.rows*6,[dict(attribute_id=-1,template_id=1)],[dict(attribute_id=True,template_id=1)],[dict(attribute_id=1,template_id=2**31)]):
            with self.assertRaises(ValueError):p.repeated_rows_wire(rows)
    def test_draw_response_exact_order_and_luck_only_at_final_four_hundred_bytes(self):
        packet=p.repeated_refine_result(self.rows,self.guid,2,7,{'1:1':5})
        expected=bytes.fromhex('000001bf000043780000437800000000020007010203040506070800000002000003e9000003ea1dcd8c241dcd8c2e')
        self.assertEqual(packet[:-400],expected)
        values=struct.unpack('>100i',packet[-400:]);self.assertEqual(values[21],5);self.assertEqual(sum(values),5)
    def test_operation_response_has_target_guid_op_selected_attribute_template_then_remaining(self):
        packet=p.repeated_operation_result(self.rows,self.guid,2,7,True,1002,500010030)
        expected=bytes.fromhex('000000380000437a0000437a00000000020007010203040506070801000003ea1dcd8c2e00000002000003e9000003ea1dcd8c241dcd8c2e')
        self.assertEqual(packet,expected)
    def test_saved_response_has_results_before_guid_and_target_and_empty_is_legacy_exact(self):
        data=p.repeated_saved_result(self.rows,self.guid,2,7)
        self.assertEqual(data,bytes.fromhex('0000002b0000437c0000437c00000002000003e9000003ea1dcd8c241dcd8c2e0102030405060708020007'))
        self.assertEqual(p.empty_repeated_result(),bytes.fromhex('0000001b0000437c0000437c000000000000000000000000000000'))
    def test_failure_response_includes_no_fabricated_candidate_or_luck(self):
        data=p.repeated_refine_result([],0,2,7,{},error=-120008)
        self.assertEqual(len(data),431)
        self.assertEqual(struct.unpack_from('>i',data,12)[0],-120008)
        self.assertEqual(data[27:],b'\0'*404)


if __name__=='__main__':unittest.main()
