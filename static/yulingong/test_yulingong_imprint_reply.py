"""印记拒绝包的独立原生 encoder 字节契约。

43B2/43B4：imprint_encoder_contract_20261128.txt，encoder
0x03B8BF80/0x03B8C430；失败仍有 count=0 / 内联两 DWORD。
43B6：tmp/ylg_scripts/ylg_network_codec.txt:182-184 绑定 0x038FF3C0；
ylg_wire_encoders.txt:79-98 固定编码三个 DWORD，无业务 iRet 分支。
以下期望包及有符号字节向量均独立写定，不读取镜像或调用生产编码器计算期望。
"""
import struct
import sys
import unittest
from itertools import product
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_protocol as wire


ACTOR = 0x10000034FA031
SIGNED_WORDS = (
    (-2147483648, bytes.fromhex('80000000')),
    (-7, bytes.fromhex('fffffff9')),
    (-1, bytes.fromhex('ffffffff')),
    (0, bytes.fromhex('00000000')),
    (1, bytes.fromhex('00000001')),
    (16909060, bytes.fromhex('01020304')),
    (2147483647, bytes.fromhex('7fffffff')),
)


class YulingongImprintReplyTests(unittest.TestCase):
    def assert_rejected(self, mid, fields, body, expected):
        self.assertEqual(wire.imprint_rejected(mid, fields), expected)
        raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, ACTOR, mid) + body
        self.assertEqual(wire.decode(raw, mid, ACTOR), fields)

    def test_43b2_failure_keeps_count_after_nonzero_ret(self):
        self.assert_rejected(
            0x43B1, dict(level=102, camp_pos=5),
            bytes.fromhex('00000066 00000005'),
            bytes.fromhex('0000001c 000043b2 000043b2 '
                          '00000066 00000005 ffffffff 00000000'))

    def test_43b4_failure_keeps_inline_imprint_after_nonzero_ret(self):
        self.assert_rejected(
            0x43B3, dict(level=102, camp_pos=5, index=2),
            bytes.fromhex('00000066 00000005 00000002'),
            bytes.fromhex('00000024 000043b4 000043b4 '
                          '00000066 00000005 00000002 ffffffff 00000000 00000000'))

    def test_43b6_failure_matches_complete_three_int_encoder(self):
        self.assert_rejected(
            0x43B5, dict(level=102, camp_pos=5),
            bytes.fromhex('00000066 00000005'),
            bytes.fromhex('00000018 000043b6 000043b6 '
                          '00000066 00000005 ffffffff'))

    def test_43b2_echoes_signed_level_and_camp_without_coordinate_conversion(self):
        header = bytes.fromhex('0000001c 000043b2 000043b2')
        tail = bytes.fromhex('ffffffff 00000000')
        for (level, level_bytes), (camp, camp_bytes) in product(SIGNED_WORDS, repeat=2):
            with self.subTest(level=level, camp=camp):
                body = level_bytes + camp_bytes
                self.assert_rejected(0x43B1, dict(level=level, camp_pos=camp),
                                     body, header + body + tail)

    def test_43b4_echoes_all_signed_level_camp_and_index_combinations(self):
        header = bytes.fromhex('00000024 000043b4 000043b4')
        tail = bytes.fromhex('ffffffff 00000000 00000000')
        for (level, level_bytes), (camp, camp_bytes), (index, index_bytes) in product(
                SIGNED_WORDS, repeat=3):
            with self.subTest(level=level, camp=camp, index=index):
                body = level_bytes + camp_bytes + index_bytes
                self.assert_rejected(0x43B3, dict(level=level, camp_pos=camp, index=index),
                                     body, header + body + tail)

    def test_43b6_echoes_signed_level_and_camp_without_coordinate_conversion(self):
        header = bytes.fromhex('00000018 000043b6 000043b6')
        tail = bytes.fromhex('ffffffff')
        for (level, level_bytes), (camp, camp_bytes) in product(SIGNED_WORDS, repeat=2):
            with self.subTest(level=level, camp=camp):
                body = level_bytes + camp_bytes
                self.assert_rejected(0x43B5, dict(level=level, camp_pos=camp),
                                     body, header + body + tail)


if __name__ == '__main__':
    unittest.main()
