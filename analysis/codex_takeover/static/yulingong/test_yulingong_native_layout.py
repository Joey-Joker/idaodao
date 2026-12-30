"""已证实的羽林宫 node/recon 线长及地图尾印记局部回归。

证据：tmp/ylg_scripts/ylg_wire_nested.txt:171-237（0x0390d040），
同文件:2-78（0x03b893e0）；ylg_wire_encoders.txt:99-126（0x03b8a000）；
ylg_nested_types.txt:254-304 及 ylg_nested_more.txt:123-134 提供字段标签。

完整 camp 线码已由 camp_raw_disassembly_20261126.txt 核实并接入生产；
独立字段向量见 test_yulingong_camp_layout.py。
本文件不覆盖状态业务赋值，状态语义由 test_yulingong_node_semantics 单独验收。
生产 iChallenge_cnt 仍待替换旧 camp_pos 映射；无词缀品质由独立测试验收。
通过本文件只证明上述局部约束，不能说明整个 native map 或状态同步正确。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_protocol as wire


class Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def integer(self):
        end = self.offset + 4
        if end > len(self.data):
            raise ValueError('int32 截断')
        value = int.from_bytes(self.data[self.offset:end], 'big', signed=True)
        self.offset = end
        return value

    def count(self, maximum):
        value = self.integer()
        if not 0 <= value <= maximum:
            raise ValueError('数组计数越界')
        return value

    def finish(self):
        if self.offset != len(self.data):
            raise ValueError('结构末尾存在额外字节')


def read_node(reader):
    status, challenge_cnt, quality = (reader.integer() for _ in range(3))
    count = reader.count(40)
    affixes = tuple(reader.integer() for _ in range(count))
    return dict(iStatus=status, iChallenge_cnt=challenge_cnt, iQuality=quality,
                iAffix_num=count, affix_arr=affixes,
                iFinal_affix_highest_score=reader.integer(),
                iFinal_boss_affix_value=reader.integer())


def decode_node(data):
    reader = Reader(data)
    result = read_node(reader)
    reader.finish()
    return result


def decode_recon(data):
    if len(data) < 12 or struct.unpack_from('>III', data) != (
            len(data), 0x4398, 0x4398):
        raise ValueError('侦察响应包头错误')
    reader = Reader(data[12:])
    outer = tuple(reader.integer() for _ in range(4))
    node = read_node(reader)
    reader.finish()
    return outer, node


def decode_map_imprints(data):
    # 仅解析已独立定位的地图尾部，不猜测 camp 结构或通过它定位尾部。
    reader = Reader(data)
    count = reader.count(9)
    imprints = tuple((reader.integer(), reader.integer()) for _ in range(count))
    reader.finish()
    return imprints


# 独立向量仅验证字段位置与有符号 int32；这些数字不是业务状态枚举。
NODE_HEAD = bytes.fromhex('01020304 fffffff9 11223344')
NODE_TAIL = bytes.fromhex('10203040 fffffffd')
AFFIX_VALUES = (-2**31,) + tuple(range(1, 40))


def node_vector(count):
    return (NODE_HEAD + count.to_bytes(4, 'big', signed=True)
            + b''.join(value.to_bytes(4, 'big', signed=True)
                       for value in AFFIX_VALUES[:count]) + NODE_TAIL)


class YulingongNativeLayoutTests(unittest.TestCase):
    def test_node_vectors_use_counted_affixes_and_distinct_signed_fields(self):
        for count in (0, 1, 40):
            with self.subTest(count=count):
                data = node_vector(count)
                self.assertEqual(len(data), 24 + 4 * count)
                self.assertEqual(decode_node(data), dict(
                    iStatus=0x01020304, iChallenge_cnt=-7, iQuality=0x11223344,
                    iAffix_num=count, affix_arr=AFFIX_VALUES[:count],
                    iFinal_affix_highest_score=0x10203040,
                    iFinal_boss_affix_value=-3))
                self.assertEqual(data[16 + 4 * count:], NODE_TAIL)

    def test_adjacent_nodes_start_immediately_after_variable_tail(self):
        reader = Reader(node_vector(1) + node_vector(0) + node_vector(40))
        for count, end in ((1, 28), (0, 52), (40, 236)):
            with self.subTest(count=count):
                node = read_node(reader)
                self.assertEqual(node['iAffix_num'], count)
                self.assertEqual(node['iFinal_boss_affix_value'], -3)
                self.assertEqual(reader.offset, end)
        reader.finish()

    def test_node_affix_count_rejects_negative_and_above_forty(self):
        for count in (-1, 41):
            data = NODE_HEAD + count.to_bytes(4, 'big', signed=True) + bytes(172)
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, '计数越界'):
                decode_node(data)

    def test_node_decoder_rejects_truncation_and_fixed_forty_padding(self):
        for count in (0, 1, 40):
            data = node_vector(count)
            for length in range(len(data)):
                with self.subTest(count=count, length=length), self.assertRaises(ValueError):
                    decode_node(data[:length])
            with self.subTest(count=count, extra=True), self.assertRaises(ValueError):
                decode_node(data + bytes(4))
        for count in (0, 1):
            data = node_vector(count)
            padded = data[:-8] + bytes(4 * (40 - count)) + data[-8:]
            with self.subTest(count=count, old_padding=True), self.assertRaisesRegex(
                    ValueError, '额外字节'):
                decode_node(padded)

    def test_recon_reference_vectors_are_exactly_fifty_two_plus_four_n(self):
        outer = bytes.fromhex('00000066 00000006 00000005 00000000')
        for count in (0, 1, 40):
            body = outer + node_vector(count)
            data = struct.pack('>III', 12 + len(body), 0x4398, 0x4398) + body
            with self.subTest(count=count):
                decoded_outer, node = decode_recon(data)
                self.assertEqual(len(data), 52 + 4 * count)
                self.assertEqual(decoded_outer, (102, 6, 5, 0))
                self.assertEqual(node['affix_arr'], AFFIX_VALUES[:count])
                self.assertEqual(node['iFinal_affix_highest_score'], 0x10203040)

    def test_recon_decoder_rejects_old_padded_node_with_valid_header(self):
        node = node_vector(0)
        body = struct.pack('>4i', 102, 6, 5, 0) + node[:-8] + bytes(160) + node[-8:]
        data = struct.pack('>III', 12 + len(body), 0x4398, 0x4398) + body
        with self.assertRaisesRegex(ValueError, '额外字节'):
            decode_recon(data)

    def test_production_node_lengths_and_affixes_follow_native_count(self):
        for count in (0, 1, 40):
            with self.subTest(count=count):
                data = wire._node(3502, 6, 5, AFFIX_VALUES[:count])
                self.assertEqual(len(data), 24 + 4 * count)
                node = decode_node(data)
                self.assertEqual(node['iAffix_num'], count)
                self.assertEqual(node['affix_arr'], AFFIX_VALUES[:count])
                # 此处仅验收原始向量；次数和品质的业务来源仍待修复。

    def test_production_node_rejects_forty_one_affixes(self):
        with self.assertRaises(ValueError):
            wire._node(3502, 6, 5, tuple(range(41)))

    def test_production_recon_zero_affixes_is_exactly_fifty_two_bytes(self):
        # 生产 recon 接口尚不接收 affixes；N=1/40 只由独立向量和 _node 覆盖。
        for cleared in ([], [3502]):
            with self.subTest(cleared=cleared):
                data = wire.recon(102, 6, 5, 3502, cleared)
                self.assertEqual(len(data), 52)
                outer, node = decode_recon(data)
                self.assertEqual(outer, (102, 5, 4, 0))
                self.assertEqual(node['iAffix_num'], 0)
                self.assertEqual(node['affix_arr'], ())

    def test_map_tail_reference_is_counted_id_quality_pairs(self):
        data = bytes.fromhex('00000002 01020304 fffffff9 11223344 7fffffff')
        self.assertEqual(decode_map_imprints(data),
                         ((0x01020304, -7), (0x11223344, 2**31 - 1)))
        self.assertEqual(decode_map_imprints(bytes(4)), ())
        for malformed in (data[:-1], data + bytes(4),
                          bytes.fromhex('ffffffff'), bytes.fromhex('0000000a')):
            with self.subTest(data=malformed), self.assertRaises(ValueError):
                decode_map_imprints(malformed)

    def test_production_map_tail_does_not_inject_cleared_coordinates(self):
        slots = [0] * 30
        slots[0], slots[-1] = 343, 3502
        baseline = wire._map_info(102, slots, set())
        self.assertEqual(decode_map_imprints(baseline[-4:]), ())
        for cleared in ({343}, {3502}, {343, 3502}):
            with self.subTest(cleared=cleared):
                data = wire._map_info(102, slots, cleared)
                # 当前接口没有印记输入。通关集合不能让 map 尾部增长为坐标数组。
                # 不按旧 camp_pos/node_num 格式走完整图，也不断言整个 map 不变。
                self.assertEqual(len(data), len(baseline))
                self.assertEqual(decode_map_imprints(data[-4:]), ())


if __name__ == '__main__':
    unittest.main()
