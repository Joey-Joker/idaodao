"""用合成的本地档期核对 0x811C 的变长线缆和原解码器的定长对象。"""
from copy import deepcopy
import struct
import unittest

from native_qinglong_milestones import MAX_TIME, catalog, local_context, validate_state
from qinglong_status_wire import status_result
from static.mall.emulate_empty_actor import CPU, OUTPUT


NOW = 1796668800
SELECTED = [365, 351, 335, 323, 366, 352, 336, 324, 367, 353, 337, 325]
PAST = [
    [368, 365, 367, 353, 352, 351, 335, 336, 337, 323, 324, 325],
    [328, 327, 326, 340, 339, 338, 356, 355, 354, 371, 370, 369],
    [351, 352, 354, 367, 366, 365, 325, 324, 323, 337, 336, 335],
]

# 第四池抽中三行，第二池零命中。351 在三个池的兑换状态不同。
WIRE = bytes.fromhex("""
    000001c9 0000811c 0000811c
    00000000 00000007 00000000 00000186 00000000 00000003 00000004 00000004
    00000001 00000001 00000002 00000000 00000003 00000002 00000004 00000001
    00000000 00000004 01 00000005
    000002bd 00000002 000002be 00000000 000002bf 00000002
    000002c2 00000002 000002c3 00000000
    00000000 0000000c
    0000016d0101 0000015f0100 0000014f0000 000001430000
    0000016e0000 000001600000 000001500000 000001440000
    0000016f0000 000001610000 000001510100 000001450000
    00000002 00000003
    0000000c
    000001700000 0000016d0101 0000016f0000 000001610000
    000001600000 0000015f0100 0000014f0000 000001500000
    000001510000 000001430000 000001440000 000001450000
    0000000c
    000001480000 000001470000 000001460000 000001540000
    000001530000 000001520000 000001640000 000001630000
    000001620000 000001730000 000001720000 000001710000
    0000000c
    0000015f0101 000001600000 000001620000 0000016f0000
    0000016e0000 0000016d0000 000001450000 000001440000
    000001430000 000001510000 000001500000 0000014f0000
    00000007 00000001 7fffffff
""")


class QinglongStatusWireTests(unittest.TestCase):
    def decode(self, packet):
        self.assertIsInstance(packet, bytes)
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), 0x811C, 0x811C))
        cpu = CPU(packet[8:])
        self.assertEqual(cpu.run(0x3CC80F0), (0, len(packet) - 8))
        self.assertEqual(cpu.calls[0][1], '0x3cc64e0')
        self.assertEqual(cpu.read(OUTPUT, 4), 0x811C)
        return cpu.bytes(OUTPUT + 4, 0x81D)

    def test_wire_and_native_object(self):
        ctx = local_context(7, NOW)
        ctx.update(pool=4, selected=SELECTED.copy(), past_selections=deepcopy(PAST), progress=390, bonus_count=2,
                   claimed=[18040706, 18040701, 18040703], cards={'1': 1, '2': 0, '3': 2, '4': 1},
                   draws={'1': {'365': True, '351': False}, '3': {'351': True},
                          '4': {'351': False, '365': True, '337': False}})
        original = deepcopy(validate_state(ctx))
        packet = status_result(ctx, NOW)
        self.assertEqual(ctx, original)
        self.assertEqual(packet, WIRE)
        # 偏移相对原 reader 的 incoming，不含分派字。空槽和掩码区保持零。
        expected = bytearray(0x81D)
        struct.pack_into('<8i', expected, 0, 0, 7, 0, 390, 0, 3, 4, 4)
        struct.pack_into('<8i', expected, 0x20, 1, 1, 2, 0, 3, 2, 4, 1)
        struct.pack_into('<iiBi', expected, 0x40, 0, 4, 1, 5)
        struct.pack_into('<10i', expected, 0x4D, 701, 2, 702, 0, 703, 2, 706, 2, 707, 0)
        struct.pack_into('<i', expected, 0x5B1, 12)
        for i, row in enumerate(SELECTED):
            struct.pack_into('<iBB', expected, 0x5B5 + 6*i, row, i in (0, 1, 10), i == 0)
        struct.pack_into('<ii', expected, 0x615, 2, 3)
        for page, rows in enumerate(PAST):
            base = 0x61D + page*100
            struct.pack_into('<i', expected, base, 12)
            for i, row in enumerate(rows):
                hit = (page, i) in ((0, 1), (0, 5), (2, 0))
                exchanged = (page, i) in ((0, 1), (2, 0))
                struct.pack_into('<iBB', expected, base + 4 + 6*i, row, hit, exchanged)
        struct.pack_into('<iii', expected, 0x811, 7, 1, 0x7FFFFFFF)
        self.assertEqual(self.decode(packet), expected)

    def test_before_first_selection_without_history(self):
        ctx = local_context(7, NOW)
        self.assertNotIn('past_selections', ctx)
        packet = status_result(ctx, NOW)
        self.assertEqual(len(packet), 157)
        data = self.decode(packet)
        self.assertEqual(struct.unpack_from('<ii', data, 0x14), (0, 0))
        self.assertEqual(struct.unpack_from('<i', data, 0x44), (1,))
        self.assertEqual(data[0x5B1:0x811], bytes(0x811 - 0x5B1))

    def test_all_33_milestones_before_and_after_claim(self):
        total = 0
        for cfg in range(1, 8):
            ctx = local_context(cfg, NOW)
            sources = [tid for tid, row in catalog().items() if row['cfg'] == cfg]
            keys = sources if cfg < 7 else [701, 702, 703, 706, 707]
            total += len(keys)
            for flag in (0, 2):
                with self.subTest(cfg=cfg, flag=flag):
                    ctx.update(progress=1200, claimed=sources if flag else [])
                    packet = status_result(validate_state(ctx), NOW)
                    self.assertEqual(len(packet), 12 + 73 + 4*8 + len(keys)*8)
                    data = self.decode(packet)
                    self.assertEqual(struct.unpack_from('<4i', data, 0), (0, cfg, 0, 1200))
                    self.assertEqual(struct.unpack_from('<i', data, 0x49), (len(keys),))
                    rows = struct.iter_unpack('<ii', data[0x4D:0x4D + 8*len(keys)])
                    self.assertEqual(list(rows), [(key, flag) for key in keys])
                    self.assertEqual(struct.unpack_from('<iii', data, 0x811), (cfg, 1, 0x7FFFFFFF))
                    self.assertEqual(ctx['ends'], MAX_TIME)
        self.assertEqual(total, 33)

    def test_sixth_pool_before_selection_through_last_hit(self):
        ctx = local_context(7, NOW)
        won = {str(row): False for row in SELECTED}
        ctx.update(pool=6, draws={str(i): won for i in range(1, 6)},
                   past_selections=[SELECTED[i:] + SELECTED[:i] for i in range(5)])
        for selected, hits, bonus, turn in (([], {}, 0, 0), (SELECTED, {}, 0, 1), (SELECTED, won, 4, 13)):
            with self.subTest(turn=turn):
                ctx.update(selected=selected, bonus_count=bonus)
                ctx['draws']['6'] = hits
                data = self.decode(status_result(validate_state(ctx), NOW))
                self.assertEqual(struct.unpack_from('<ii', data, 0x14), (5, turn))
                self.assertEqual(struct.unpack_from('<i', data, 0x5B1), (len(selected),))
                self.assertEqual(struct.unpack_from('<ii', data, 0x615), (bonus, 5))
                for page in range(5):
                    self.assertEqual(struct.unpack_from('<iiBB', data, 0x61D + page*100), (12, SELECTED[page], 1, 0))

    def test_original_period_keeps_its_boundaries(self):
        ctx = local_context(7, NOW)
        ctx.update(period='finite', starts=NOW, ends=NOW + 60)
        for offset, active in ((-1, 0), (0, 7), (59, 7), (60, 0)):
            data = self.decode(status_result(ctx, NOW + offset))
            self.assertEqual(struct.unpack_from('<iii', data, 0x811), (active, NOW, NOW + 60))
        ctx.update(starts=1, ends=MAX_TIME)
        with self.assertRaises(ValueError):
            status_result(ctx, NOW)

    def test_native_rejects_bad_counts_and_truncation(self):
        # 从 iRet 起算，依次是卡、进度、祝福、当前池、历史页数和首个历史池。
        for offset, limit in ((28, 4), (73, 12), (117, 160), (121, 16), (201, 5), (205, 16)):
            for count, error in ((-1, 0xFFFFFFFA), (limit + 1, 0xFFFFFFF9)):
                with self.subTest(offset=offset, count=count):
                    bad = bytearray(WIRE[8:])
                    struct.pack_into('>i', bad, 4 + offset, count)
                    self.assertEqual(CPU(bad).run(0x3CC80F0), (error, offset + 8))
        self.assertEqual(CPU(WIRE[8:-1]).run(0x3CC80F0), (0xFFFFFFFE, len(WIRE) - 12))
