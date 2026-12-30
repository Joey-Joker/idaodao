"""锻造原始字段与长度检查；camp线码已由独立原字节核实。
节点状态、次数、品质的业务来源另行验收。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_catalog as catalog
import yulingong_protocol as wire

# 已有镜像的 image_base 是 0x400000；标签文件偏移 = 标签地址 - image_base。
# ylg_nested_types.txt:165-249 / 0x03910e80：字段标签和共用 count 上限。
# ylg_wire_nested.txt:79-170 / 0x03910a60：实际线宽、先 attr 后 rate、无内存填充。
# ylg_handler_decomp.txt:1460-1478 / 0x03b8ed60：0x43e3 只包含 stForge_data。
# 标签地址依次为 57b00b8,57b0ad0,57b25e8,57b2658,57b2670,57b2680,
# 57b2690,57b2610,57b2620；iLevel/iTotal_score 与物品临时结果分别解码。
FORGE_NTF = 0x43E3


def decode_forge_data(body):
    if len(body) < 26:
        raise ValueError('stForge_data 固定字段不足26字节')
    count = body[25]
    if count > 4:
        raise ValueError('stForge_data 属性数组超过4项')
    if len(body) != 26 + 8 * count:
        raise ValueError('stForge_data 数组长度与共用计数不符')

    def signed(offset):
        return int.from_bytes(body[offset:offset + 4], 'big', signed=True)

    return dict(iLevel=signed(0), iTotal_score=signed(4), bForge_type=body[8],
                ullForging_item=int.from_bytes(body[9:17], 'big'),
                iTarget_attr=signed(17), iResult_value=signed(21), bLevel_cnt=count,
                level_attr=tuple(signed(26 + index * 4) for index in range(count)),
                level_rate=tuple(signed(26 + count * 4 + index * 4) for index in range(count)))


def decode_forge_notification(packet):
    if len(packet) < 12:
        raise ValueError('锻造通知包头不足12字节')
    if struct.unpack_from('>III', packet) != (len(packet), FORGE_NTF, FORGE_NTF):
        raise ValueError('锻造通知长度或消息号不符')
    return decode_forge_data(packet[12:])


def query_forge_offset(packet):
    if len(packet) < 12 or struct.unpack_from('>III', packet) != (
            len(packet), wire.QUERY_REPLY, wire.QUERY_REPLY):
        raise ValueError('羽林宫查询响应包头错误')
    offset = 12

    def take(count):
        nonlocal offset
        values = struct.unpack_from('>' + str(count) + 'i', packet, offset)
        offset += count * 4
        return values

    available, _ = take(2)
    take(available)
    _, camps = take(2)
    # 原camp只有node_count；节点后含两印记标量、数组及固定三候选。
    for _ in range(camps):
        nodes, = take(1)
        for _ in range(nodes):
            # 前三项按原始向量跳过，状态/次数/品质的业务来源尚未修复。
            fields = take(4)
            affix_count = fields[3]
            if not 0 <= affix_count <= 40:
                raise ValueError('stNode 词缀计数超出0..40')
            take(affix_count + 2)
        _, camp_imprint_count = take(2)
        if not 0 <= camp_imprint_count <= 9:
            raise ValueError('stCamp 印记计数超出0..9')
        take(camp_imprint_count * 2)
        take(7)
    imprint_count, = take(1)
    take(imprint_count * 2)
    take(4)
    return offset


# 独立字节向量：GUID 高位为1；有符号属性、非布尔 Forge_type 和两组不同数组。
FOUR_ATTRS = bytes.fromhex(
    '01020304 11223344 a5 fedcba9876543210 fffffff9 ffffcfc7 04 '
    '01020304 11121314 21222324 80000000 '
    '51525354 61626364 71727374 7fffffff')


class YulingongForgeProtocolTests(unittest.TestCase):
    def test_named_fields_have_distinct_offsets_widths_and_signedness(self):
        data = decode_forge_data(FOUR_ATTRS)
        self.assertEqual(len(FOUR_ATTRS), 58)
        self.assertEqual(data, dict(
            iLevel=0x01020304, iTotal_score=0x11223344, bForge_type=0xA5,
            ullForging_item=0xFEDCBA9876543210, iTarget_attr=-7, iResult_value=-12345,
            bLevel_cnt=4, level_attr=(0x01020304, 0x11121314, 0x21222324, -2**31),
            level_rate=(0x51525354, 0x61626364, 0x71727374, 2**31 - 1)))

    def test_zero_to_four_entries_use_one_count_and_two_contiguous_arrays(self):
        for count in range(5):
            body = (FOUR_ATTRS[:25] + bytes((count,))
                    + FOUR_ATTRS[26:26 + count * 4] + FOUR_ATTRS[42:42 + count * 4])
            with self.subTest(count=count):
                data = decode_forge_data(body)
                self.assertEqual(len(body), 26 + count * 8)
                self.assertEqual(data['bLevel_cnt'], count)
                self.assertEqual(data['level_attr'], decode_forge_data(FOUR_ATTRS)['level_attr'][:count])
                self.assertEqual(data['level_rate'], decode_forge_data(FOUR_ATTRS)['level_rate'][:count])

    def test_level_and_total_score_are_separate_from_temporary_item_fields(self):
        body = bytes.fromhex('00000003 000004d2 00 0000000000000000 00000000 00000000 00')
        data = decode_forge_data(body)
        self.assertEqual((data['iLevel'], data['iTotal_score']), (3, 1234))
        self.assertEqual((data['bForge_type'], data['ullForging_item'], data['iTarget_attr'],
                          data['iResult_value'], data['bLevel_cnt']), (0, 0, 0, 0, 0))
        self.assertEqual((data['level_attr'], data['level_rate']), ((), ()))

    def test_unsigned_item_guid_keeps_all_sixty_four_bits(self):
        for guid in (0, 1, 2**63, 2**64 - 1):
            body = FOUR_ATTRS[:9] + guid.to_bytes(8, 'big') + FOUR_ATTRS[17:]
            with self.subTest(guid=guid):
                self.assertEqual(decode_forge_data(body)['ullForging_item'], guid)

    def test_array_count_above_four_is_rejected_even_with_matching_bytes(self):
        for count in (5, 255):
            body = FOUR_ATTRS[:25] + bytes((count,)) + bytes(count * 8)
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, '超过4项'):
                decode_forge_data(body)

    def test_every_truncated_prefix_and_extra_padding_is_rejected(self):
        for length in range(len(FOUR_ATTRS)):
            with self.subTest(length=length), self.assertRaises(ValueError):
                decode_forge_data(FOUR_ATTRS[:length])
        for padding in (bytes(1), bytes(16), bytes(32)):
            with self.subTest(padding=len(padding)), self.assertRaises(ValueError):
                decode_forge_data(FOUR_ATTRS + padding)

    def test_one_entry_does_not_contain_fixed_array_padding_or_second_count(self):
        body = FOUR_ATTRS[:25] + bytes((1,)) + FOUR_ATTRS[26:30] + FOUR_ATTRS[42:46]
        self.assertEqual(len(body), 34)
        self.assertEqual(decode_forge_data(body)['level_rate'], (0x51525354,))
        padded_memory = FOUR_ATTRS[:25] + bytes((1,)) + FOUR_ATTRS[26:]
        separate_counts = body[:30] + bytes((1,)) + body[30:]
        for malformed in (padded_memory, separate_counts):
            with self.subTest(length=len(malformed)), self.assertRaises(ValueError):
                decode_forge_data(malformed)

    def test_notification_has_only_forge_payload_and_lengths_thirty_eight_to_seventy(self):
        for count in range(5):
            body = (FOUR_ATTRS[:25] + bytes((count,))
                    + FOUR_ATTRS[26:26 + count * 4] + FOUR_ATTRS[42:42 + count * 4])
            packet = wire.packet(FORGE_NTF, body)
            with self.subTest(count=count):
                self.assertEqual(len(packet), 38 + count * 8)
                self.assertEqual(struct.unpack_from('>III', packet),
                                 (38 + count * 8, 0x43E3, 0x43E3))
                self.assertEqual(decode_forge_notification(packet), decode_forge_data(body))

    def test_notification_rejects_wrong_header_lengths_selectors_and_extra_fields(self):
        packet = wire.packet(FORGE_NTF, FOUR_ATTRS)
        for offset, value in ((0, len(packet) - 1), (4, wire.QUERY_REPLY), (8, FORGE_NTF + 1)):
            changed = bytearray(packet)
            struct.pack_into('>I', changed, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                decode_forge_notification(bytes(changed))
        for malformed in (packet[:11], packet[:-1], packet + bytes(1),
                          wire.packet(FORGE_NTF, bytes(4) + FOUR_ATTRS)):
            with self.subTest(length=len(malformed)), self.assertRaises(ValueError):
                decode_forge_notification(malformed)

    def test_forge_notification_is_not_a_client_request(self):
        self.assertNotIn(FORGE_NTF, wire.REQUESTS)
        with self.assertRaises(ValueError):
            wire.decode(bytes(28 + 26), FORGE_NTF, 1)

    def test_local_queries_end_with_one_complete_compact_forge_record(self):
        for route, slots in catalog.resources()['level_nodes'].items():
            ordinal = catalog.route_level(int(route))
            masters = [catalog.master_node_ids(level) for level in range(1, 12)]
            for highest, cleared in ((0, []), (ordinal, [node for node in slots if node])):
                with self.subTest(route=route, cleared=bool(cleared)):
                    available = min(11, highest + 1)
                    packet = wire.query(int(route), available, cleared, 100, slots, masters,
                                        forge_level=7, forge_score=1234)
                    self.assertEqual(struct.unpack_from('>2i', packet, 12), (available, highest))
                    offset = query_forge_offset(packet)
                    # 当前节点无词缀、地图印记cnt=0；多写clear坐标会改变此偏移。
                    self.assertEqual(offset, 288 + 4 * available
                                     + 24 * (sum(bool(node) for node in slots) + 4))
                    self.assertEqual(struct.unpack_from('>i', packet, offset - 20), (0,))
                    body = packet[offset:]
                    data = decode_forge_data(body)
                    self.assertEqual(len(body), 26 + 8 * data['bLevel_cnt'])
                    self.assertEqual(data, dict(
                        iLevel=7, iTotal_score=1234, bForge_type=0, ullForging_item=0,
                        iTarget_attr=0, iResult_value=0, bLevel_cnt=0,
                        level_attr=(), level_rate=()))

    def test_production_notification_preserves_level_score_and_empty_item_state(self):
        self.assertEqual(wire.FORGE_DATA, FORGE_NTF)
        for level, score in ((0, 0), (3, 1234), (0x01020304, 0x11223344),
                             (-2**31, -1), (2**31 - 1, 2**31 - 1)):
            with self.subTest(level=level, score=score):
                packet = wire.forge_data(level, score)
                self.assertEqual(len(packet), 38)
                self.assertEqual(packet[12:16], level.to_bytes(4, 'big', signed=True))
                self.assertEqual(packet[16:20], score.to_bytes(4, 'big', signed=True))
                self.assertEqual(packet[20:], bytes(18))
                self.assertEqual(decode_forge_notification(packet), dict(
                    iLevel=level, iTotal_score=score, bForge_type=0, ullForging_item=0,
                    iTarget_attr=0, iResult_value=0, bLevel_cnt=0,
                    level_attr=(), level_rate=()))

    def test_query_and_notification_encode_identical_empty_forge_state(self):
        for route in (1, 102, 110):
            slots = catalog.resources()['level_nodes'][str(route)]
            masters = [catalog.master_node_ids(level) for level in range(1, 12)]
            for values in ({}, dict(forge_level=3, forge_score=1234)):
                packet = wire.query(route, 1, [], 100, slots, masters, **values)
                notification = wire.forge_data(values.get('forge_level', 0),
                                               values.get('forge_score', 0))
                with self.subTest(route=route, values=values):
                    body = packet[query_forge_offset(packet):]
                    self.assertEqual(body, notification[12:])
                    self.assertEqual(decode_forge_data(body),
                                     decode_forge_notification(notification))

    def test_query_forge_offset_reads_available_count_when_highest_differs(self):
        map_body = struct.pack('>2i', 102, 6)
        map_body += bytes(40 * 6)
        map_body += struct.pack('>5i', 0, 0x01020304, -2, 12345, 0)
        for available, highest in ((1, 0), (3, 2), (11, 10), (11, 11)):
            flags = ((0,) * (highest - 1) + (1,) if highest else ())
            flags += (0,) * (available - len(flags))
            body = struct.pack('>2i', available, highest)
            body += struct.pack('>' + str(available) + 'i', *flags)
            packet = wire.packet(wire.QUERY_REPLY, body + map_body + FOUR_ATTRS)
            with self.subTest(available=available, highest=highest):
                offset = query_forge_offset(packet)
                self.assertEqual(offset, 20 + 4 * available + len(map_body))
                self.assertEqual(packet[offset:], FOUR_ATTRS)
                self.assertEqual(decode_forge_data(packet[offset:]), decode_forge_data(FOUR_ATTRS))

    def test_query_forge_offset_skips_variable_raw_nodes_and_nonzero_tails(self):
        # 纯字节向量采用原camp线码；前三项只验宽度及顺序。
        vectors = [(-7, 0x01020304, 12345, count, *range(1, count + 1), -2, 0x11223344)
                   for count in (0, 1, 40)]
        map_body = struct.pack('>3i', 102, 6, len(vectors))
        map_body += b''.join(struct.pack('>' + str(len(fields)) + 'i', *fields)
                             for fields in vectors)
        map_body += bytes(36) + bytes(40 * 5)
        map_body += struct.pack('>5i', 0, 0x01020304, -2, 12345, 0)
        body = struct.pack('>3i', 1, 0, 0) + map_body
        packet = wire.packet(wire.QUERY_REPLY, body + FOUR_ATTRS)
        offset = query_forge_offset(packet)
        self.assertEqual(offset, 292 + sum(24 + 4 * fields[3] for fields in vectors))
        self.assertEqual(packet[offset:], FOUR_ATTRS)
        self.assertEqual(decode_forge_data(packet[offset:]), decode_forge_data(FOUR_ATTRS))

    def test_query_decoder_locates_nonzero_forge_after_variable_map_sections(self):
        for route in (1, 102, 110):
            slots = catalog.resources()['level_nodes'][str(route)]
            ordinal = catalog.route_level(route)
            masters = [catalog.master_node_ids(level) for level in range(1, 12)]
            cleared = [node for node in slots if node]
            packet = wire.query(route, min(11, ordinal + 1), cleared, 100, slots, masters)
            offset = query_forge_offset(packet)
            fixture_body = packet[12:offset] + FOUR_ATTRS
            fixture = wire.packet(wire.QUERY_REPLY, fixture_body)
            with self.subTest(route=route):
                self.assertEqual(query_forge_offset(fixture), offset)
                self.assertEqual(decode_forge_data(fixture[offset:]), decode_forge_data(FOUR_ATTRS))


if __name__ == '__main__':
    unittest.main()
