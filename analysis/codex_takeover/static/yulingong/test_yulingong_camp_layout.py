"""历史镜像原生 camp 字段/长度契约，不指定任何业务空态默认。

证据：camp_raw_disassembly_20261126.txt，0x0390d640 编码、0x0390d7b0 读取。
独立原始向量先验收 decoder；生产一致性检查只调用五参数 _camp。
_map_info 已切换；修复前失败基线由 native_camp_failure_baseline_20261126.log 保留。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_protocol as wire


def decode_camp(body):
    offset = 0

    def take(count, field):
        nonlocal offset
        size = count * 4
        if offset + size > len(body):
            raise ValueError(f'{field} truncated at byte {offset}: need {size} bytes')
        values = struct.unpack_from('>' + str(count) + 'i', body, offset)
        offset += size
        return values

    node_count, = take(1, 'iNode_num')
    if not 0 <= node_count <= 5:
        raise ValueError('iNode_num outside 0..5')
    nodes = []
    for _ in range(node_count):
        # 槽名有原始证据；值不解释成身份、坐标或猜测的 status 枚举。
        status, challenge_count, quality, affix_count = take(4, 'stNode header')
        if not 0 <= affix_count <= 40:
            raise ValueError('iAffix_num outside 0..40')
        affixes = take(affix_count, 'affix_arr')
        highest_score, boss_affix_value = take(2, 'stNode final fields')
        nodes.append(dict(iStatus=status, iChallenge_cnt=challenge_count,
                          iQuality=quality, iAffix_num=affix_count, affix_arr=affixes,
                          iFinal_affix_highest_score=highest_score,
                          iFinal_boss_affix_value=boss_affix_value))
    imprint_num, imprint_count = take(2, 'iImprint_num/iImprint_cnt')
    if not 0 <= imprint_count <= 9:
        raise ValueError('iImprint_cnt outside 0..9')
    imprints = tuple(take(2, 'astImprint_arr') for _ in range(imprint_count))
    selected, = take(1, 'iTmp_imprint_selected')
    candidates = tuple(take(2, 'astTmp_imprint_arr') for _ in range(3))
    if offset != len(body):
        raise ValueError(f'camp trailing bytes at byte {offset}: {len(body) - offset}')
    return dict(iNode_num=node_count, astNode_arr=tuple(nodes),
                iImprint_num=imprint_num, iImprint_cnt=imprint_count,
                astImprint_arr=imprints, iTmp_imprint_selected=selected,
                astTmp_imprint_arr=candidates)


# 所有值均为结构测试样本，不声明它们是有效业务状态或未选择哨兵。
CANDIDATES = ((1, -1), (0x11223344, 0x55667788), (2**31 - 1, -2**31))
IMPRINTS = tuple((0x11110000 + index, -index - 1) for index in range(9))
EMPTY_VECTOR = bytes.fromhex(
    '00000000 fffffffd 00000000 80000000 '
    '00000001 ffffffff 11223344 55667788 7fffffff 80000000')
ONE_VECTOR = bytes.fromhex(
    '00000001 '
    '00000001 ffffffff 11223344 00000001 13572468 01020304 80000000 '
    'ffffffef 00000001 000004d2 ffffffff ffffffff '
    '00000001 ffffffff 11223344 55667788 7fffffff 80000000')
NODE_VECTORS = (
    bytes.fromhex('80000000 00000007 7fffffff 00000000 11223344 fffffffe'),
    bytes.fromhex('00000001 ffffffff 11223344 00000001 13572468 01020304 80000000'),
    struct.pack('>46i', -7, 2, 3, 40, *range(1000, 1040), -12345, 0x76543210),
)
NODE_EXPECTED = (
    dict(iStatus=-2**31, iChallenge_cnt=7, iQuality=2**31 - 1, iAffix_num=0,
         affix_arr=(), iFinal_affix_highest_score=0x11223344, iFinal_boss_affix_value=-2),
    dict(iStatus=1, iChallenge_cnt=-1, iQuality=0x11223344, iAffix_num=1,
         affix_arr=(0x13572468,), iFinal_affix_highest_score=0x01020304,
         iFinal_boss_affix_value=-2**31),
    dict(iStatus=-7, iChallenge_cnt=2, iQuality=3, iAffix_num=40,
         affix_arr=tuple(range(1000, 1040)), iFinal_affix_highest_score=-12345,
         iFinal_boss_affix_value=0x76543210),
)


def camp_vector(nodes, imprint_num, imprints, selected, candidates):
    # 纯fixture拼接，不使用生产的 _camp/_node/_ints。
    values = (imprint_num, len(imprints), *(value for pair in imprints for value in pair),
              selected, *(value for pair in candidates for value in pair))
    return (len(nodes).to_bytes(4, 'big', signed=True) + b''.join(nodes)
            + b''.join(value.to_bytes(4, 'big', signed=True) for value in values))


class NativeCampVectorTests(unittest.TestCase):
    def test_literal_empty_shape_is_forty_bytes_without_business_defaults(self):
        self.assertEqual(len(EMPTY_VECTOR), 40)
        self.assertEqual(decode_camp(EMPTY_VECTOR), dict(
            iNode_num=0, astNode_arr=(), iImprint_num=-3, iImprint_cnt=0,
            astImprint_arr=(), iTmp_imprint_selected=-2**31,
            astTmp_imprint_arr=CANDIDATES))

    def test_literal_one_node_and_one_imprint_have_distinct_field_offsets(self):
        self.assertEqual(len(ONE_VECTOR), 76)
        data = decode_camp(ONE_VECTOR)
        self.assertEqual(data, dict(
            iNode_num=1, astNode_arr=(NODE_EXPECTED[1],), iImprint_num=-17,
            iImprint_cnt=1, astImprint_arr=((1234, -1),), iTmp_imprint_selected=-1,
            astTmp_imprint_arr=CANDIDATES))
        self.assertEqual(ONE_VECTOR[32:40], bytes.fromhex('ffffffef 00000001'))
        self.assertEqual(ONE_VECTOR[48:52], bytes.fromhex('ffffffff'))

    def test_node_affix_and_imprint_count_matrix_preserves_exact_lengths(self):
        for node_count in (0, 1, 5):
            for node, expected in zip(NODE_VECTORS, NODE_EXPECTED):
                for imprint_count in (0, 1, 9):
                    with self.subTest(nodes=node_count, affixes=expected['iAffix_num'],
                                      imprints=imprint_count):
                        body = camp_vector((node,) * node_count, -17,
                                           IMPRINTS[:imprint_count], -1, CANDIDATES)
                        self.assertEqual(len(body), 40 + node_count * len(node) + 8 * imprint_count)
                        self.assertEqual(decode_camp(body), dict(
                            iNode_num=node_count, astNode_arr=(expected,) * node_count,
                            iImprint_num=-17, iImprint_cnt=imprint_count,
                            astImprint_arr=IMPRINTS[:imprint_count], iTmp_imprint_selected=-1,
                            astTmp_imprint_arr=CANDIDATES))

    def test_five_nodes_may_have_different_affix_lengths_and_nonzero_tails(self):
        indexes = (0, 1, 2, 0, 1)
        nodes = tuple(NODE_VECTORS[index] for index in indexes)
        body = camp_vector(nodes, 0x01020304, IMPRINTS, -12345, CANDIDATES)
        self.assertEqual(len(body), 40 + sum((24, 28, 184, 24, 28)) + 72)
        self.assertEqual(decode_camp(body)['astNode_arr'],
                         tuple(NODE_EXPECTED[index] for index in indexes))

    def test_imprint_num_remains_independent_of_imprint_count(self):
        for imprint_num in (-2**31, -1, 0, 1, 2**31 - 1):
            for imprint_count in (0, 1, 9):
                with self.subTest(num=imprint_num, count=imprint_count):
                    body = camp_vector((), imprint_num, IMPRINTS[:imprint_count],
                                       -12345, CANDIDATES)
                    data = decode_camp(body)
                    self.assertEqual((data['iImprint_num'], data['iImprint_cnt']),
                                     (imprint_num, imprint_count))
                    self.assertEqual(data['astImprint_arr'], IMPRINTS[:imprint_count])

    def test_selected_and_candidate_signed_sentinel_samples_are_not_normalized(self):
        candidates = ((-2**31, 2**31 - 1), (-1, 0), (0x01020304, -12345))
        for selected in (-2**31, -1, 0, 2, 2**31 - 1):
            with self.subTest(selected=selected):
                body = camp_vector((), -7, (), selected, candidates)
                data = decode_camp(body)
                self.assertEqual(data['iTmp_imprint_selected'], selected)
                self.assertEqual(data['astTmp_imprint_arr'], candidates)
                self.assertEqual(body[12:16], selected.to_bytes(4, 'big', signed=True))

    def test_temporary_array_has_exactly_three_pairs_with_no_count(self):
        self.assertEqual(EMPTY_VECTOR[16:24], bytes.fromhex('00000001 ffffffff'))
        for count in (0, 1, 2, 4, 9):
            body = camp_vector((), -3, (), -2**31, ((1, -1),) * count)
            with self.subTest(count=count), self.assertRaises(ValueError):
                decode_camp(body)

    def test_a_camp_position_prefix_is_not_a_native_field(self):
        for camp_pos in (0, 1, 6):
            body = camp_pos.to_bytes(4, 'big', signed=True) + EMPTY_VECTOR
            with self.subTest(camp_pos=camp_pos), self.assertRaises(ValueError):
                decode_camp(body)

    def test_an_inserted_temporary_count_is_rejected_as_extra_bytes(self):
        for count in (0, 1, 3, 9):
            body = EMPTY_VECTOR[:16] + struct.pack('>i', count) + EMPTY_VECTOR[16:]
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, 'trailing bytes'):
                decode_camp(body)

    def test_every_truncated_prefix_of_empty_single_and_maximum_vectors_is_rejected(self):
        maximum = camp_vector((NODE_VECTORS[2],) * 5, -7, IMPRINTS, -1, CANDIDATES)
        self.assertEqual(len(maximum), 1032)
        for body in (EMPTY_VECTOR, ONE_VECTOR, maximum):
            for length in range(len(body)):
                with self.subTest(vector=len(body), prefix=length), self.assertRaises(ValueError):
                    decode_camp(body[:length])

    def test_extra_bytes_and_whole_scalar_or_pair_fields_are_rejected(self):
        for padding in (bytes((1,)), bytes(4), bytes(8), bytes(24)):
            for body in (EMPTY_VECTOR, ONE_VECTOR):
                with self.subTest(vector=len(body), extra=len(padding)):
                    with self.assertRaisesRegex(ValueError, 'trailing bytes'):
                        decode_camp(body + padding)

    def test_node_count_outside_zero_to_five_is_rejected(self):
        for count in (-2**31, -1, 6, 2**31 - 1):
            body = struct.pack('>i', count) + EMPTY_VECTOR[4:]
            if count == 6:
                body = body[:4] + NODE_VECTORS[0] * 6 + body[4:]
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, 'iNode_num'):
                decode_camp(body)

    def test_affix_count_outside_zero_to_forty_is_rejected(self):
        for count in (-2**31, -1, 41, 2**31 - 1):
            node = struct.pack('>4i', -7, 2, 3, count)
            node += bytes(41 * 4 if count == 41 else 0) + struct.pack('>2i', 17, -19)
            body = camp_vector((node,), -7, (), -1, CANDIDATES)
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, 'iAffix_num'):
                decode_camp(body)

    def test_imprint_count_outside_zero_to_nine_is_rejected(self):
        for count in (-2**31, -1, 10, 2**31 - 1):
            body = EMPTY_VECTOR[:8] + struct.pack('>i', count)
            body += bytes(80 if count == 10 else 0) + EMPTY_VECTOR[12:]
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, 'iImprint_cnt'):
                decode_camp(body)

    def test_unused_forty_entry_node_storage_cannot_be_sent_as_wire_padding(self):
        for count in (0, 1):
            node = struct.pack('>4i', -7, 2, 3, count) + bytes(40 * 4)
            node += struct.pack('>2i', 0x11223344, -2)
            body = camp_vector((node,), -7, (), -1, CANDIDATES)
            with self.subTest(affixes=count), self.assertRaises(ValueError):
                decode_camp(body)


class ProductionCampConsistencyTests(unittest.TestCase):
    def test_camp_matches_the_two_literal_independent_vectors(self):
        self.assertEqual(wire._camp((), -3, (), -2**31, CANDIDATES), EMPTY_VECTOR)
        self.assertEqual(wire._camp((NODE_VECTORS[1],), -17, ((1234, -1),), -1,
                                    CANDIDATES), ONE_VECTOR)

    def test_camp_matches_independent_node_affix_and_imprint_count_matrix(self):
        for node_count in (0, 1, 5):
            for node, node_fields in zip(NODE_VECTORS, NODE_EXPECTED):
                for imprint_count in (0, 1, 9):
                    nodes, imprints = (node,) * node_count, IMPRINTS[:imprint_count]
                    with self.subTest(nodes=node_count, affixes=node_fields['iAffix_num'],
                                      imprints=imprint_count):
                        expected = camp_vector(nodes, -17, imprints, -1, CANDIDATES)
                        actual = wire._camp(nodes, -17, imprints, -1, CANDIDATES)
                        self.assertEqual(actual, expected)
                        self.assertEqual(decode_camp(actual), decode_camp(expected))

    def test_camp_preserves_signed_scalars_and_pair_values_without_defaulting(self):
        candidates = ((-1, -2**31), (0, 2**31 - 1), (0x01020304, -12345))
        for imprint_num, selected in ((-2**31, -1), (-1, -2**31), (0, 0),
                                      (2**31 - 1, 2**31 - 1)):
            with self.subTest(num=imprint_num, selected=selected):
                actual = wire._camp((), imprint_num, IMPRINTS, selected, candidates)
                self.assertEqual(actual, camp_vector((), imprint_num, IMPRINTS,
                                                     selected, candidates))
                data = decode_camp(actual)
                self.assertEqual((data['iImprint_num'], data['iTmp_imprint_selected']),
                                 (imprint_num, selected))
                self.assertEqual(data['astTmp_imprint_arr'], candidates)

    def test_camp_requires_all_five_arguments(self):
        arguments = ((), -3, (), -2**31, CANDIDATES)
        for count in range(5):
            with self.subTest(arguments=count), self.assertRaises(TypeError):
                wire._camp(*arguments[:count])

    def test_camp_rejects_more_than_five_nodes(self):
        with self.assertRaises(ValueError):
            wire._camp((NODE_VECTORS[0],) * 6, -7, (), -1, CANDIDATES)

    def test_camp_rejects_more_than_nine_imprints(self):
        with self.assertRaises(ValueError):
            wire._camp((), -7, ((1, -1),) * 10, -1, CANDIDATES)

    def test_camp_rejects_temporary_candidate_counts_other_than_three(self):
        for count in (0, 1, 2, 4, 9):
            with self.subTest(count=count), self.assertRaises(ValueError):
                wire._camp((), -7, (), -1, ((1, -1),) * count)


if __name__ == '__main__':
    unittest.main()
