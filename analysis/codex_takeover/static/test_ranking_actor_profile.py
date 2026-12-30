"""排行榜角色资料：用历史 DX12 解码指令核实编码，不转录 Python 编码器。

证据为 client_text_nr2.bin（SHA-256 见下方），由现有 bounded CPU
解释器读取；不启动客户端。原生字段见 social/briefcache_record_schema.md。
"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, NeedString, OUTPUT, m
import social_actor_protocol as protocol


ACTOR = 0x8877665544332211
DUMP_SHA256 = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'


def role(**changes):
    result = dict(actor_id=ACTOR, name='排行榜角色',
                  model=(struct.pack('>I', 1) + bytes(260)).hex(),
                  career=11, level=150, map_id=402001, alliance_id=6,
                  family_id=0x1122334455667788, family_name='江湖同心'.encode(),
                  family_word='天涯'.encode(), family_logo=1234567)
    result.update(changes)
    return result


def request(body, actor=ACTOR):
    return struct.pack('>II8xQI', 28 + len(body), 0x5368, actor, 0x5368) + body


def query(actors, callback):
    return (struct.pack('>i', len(actors))
            + b''.join(struct.pack('>Q', actor) for actor in actors)
            + struct.pack('>i', len(callback)) + callback)


class RankingActorProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(m.DUMP).hexdigest() != DUMP_SHA256:
            raise ValueError('角色资料 oracle 的历史 DX12 dump 身份不符')
        # 仅按实际解码指令报告的位置补必需的空 CString，不读取待测实现。
        wire = bytearray(1024)
        cls.string_offsets = []
        for _ in range(7):
            cpu = CPU(wire)
            try:
                status, consumed = cpu.run(0x3b115e0)
            except NeedString as error:
                offset = error.args[0]
                struct.pack_into('>I', wire, offset, 1)
                cls.string_offsets.append(offset)
                continue
            if status:
                raise ValueError(('原始最小记录解码失败', status, consumed))
            cls.empty_record = bytes(wire[:consumed])
            break
        else:
            raise ValueError('原始最小记录所需的 CString 数量发生变化')

    def assert_response(self, roles, callback):
        packet = protocol.build_result(roles, callback)
        self.assertEqual(struct.unpack_from('>III', packet),
                         (len(packet), 0x5369, 0x5369))
        cpu = CPU(packet[12:])
        native_bytes = cpu.bytes
        cpu.bytes = lambda address, size: b'' if size == 0 else native_bytes(address, size)
        self.assertEqual(cpu.run(0x3c72260), (0, len(packet) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), len(roles))
        for index, expected in enumerate(roles):
            base = OUTPUT + 4 + index * 0x238
            self.assertEqual(cpu.read(base, 4), 0)
            self.assertEqual(cpu.read(base + 4, 8), expected['actor_id'])
            for offset, value in ((0xc, expected['name'].encode()),
                                  (0x97, expected['name'].encode()),
                                  (0xeb, expected['family_name']),
                                  (0x10b, expected['family_word'])):
                self.assertEqual(cpu.bytes(base + offset, len(value) + 1), value + b'\0')
            for offset, value in ((0x2c, expected['career']), (0x34, expected['level']),
                                  (0x38, int(expected['model'][:8], 16)),
                                  (0x3c, expected['map_id']), (0x112, expected['family_logo'])):
                self.assertEqual(cpu.read(base + offset, 4), value)
            self.assertEqual(cpu.read(base + 0xea, 1), expected['alliance_id'])
            self.assertEqual(cpu.read(base + 0x173, 8), expected['family_id'])
            for offset in (0x30, 0x40, 0x44, 0x53, 0x116, 0x11a):
                self.assertEqual(cpu.read(base + offset, 4), 0)
            for offset in (0x11f, 0x13f):
                self.assertEqual(cpu.read(base + offset, 1), 0)
            self.assertEqual(cpu.read(base + 0x17b, 8), 0)
            self.assertEqual(cpu.bytes(base + 0x183, 0x8e), bytes(0x8e))
        self.assertEqual(cpu.read(OUTPUT + 0x4704, 4), len(callback))
        if callback:
            self.assertEqual(cpu.bytes(OUTPUT + 0x4708, len(callback)), callback)
        self.assertEqual(packet[-(4 + len(callback)):],
                         struct.pack('>i', len(callback)) + callback)
        return packet

    def test_minimal_record_matches_independent_297_byte_oracle(self):
        self.assertEqual(self.string_offsets, [12, 60, 117, 122, 140, 145])
        self.assertEqual(len(self.empty_record), 297)
        self.assertEqual(hashlib.sha256(self.empty_record).hexdigest(),
                         '9279c9b1e6fb66bbb3c668e0f989a588fa3a500f7571347f8cfcd0701575ef93')
        empty = role(actor_id=0, name='', model=bytes(264).hex(), career=0, level=0,
                     map_id=0, alliance_id=0, family_id=0, family_name=b'',
                     family_word=b'', family_logo=0)
        packet = self.assert_response([empty], struct.pack('<ii', 0x10, 0))
        self.assertEqual(packet[16:-12], self.empty_record)

    def test_empty_ranking_reply_preserves_callback(self):
        for callback in (b'', *(struct.pack('<ii', source, -123456789)
                                for source in (0x0d, 0x10))):
            with self.subTest(callback=callback.hex()):
                packet = self.assert_response([], callback)
                self.assertEqual(len(packet), 20 + len(callback))

    def test_chinese_names_and_social_strings_at_native_byte_limits(self):
        for name in ('榜', '天涯明月刀排行榜名甲', '天涯明月刀排行榜名甲Z'):
            with self.subTest(name=name, byte_length=len(name.encode())):
                self.assert_response([role(name=name, family_name='长风万里江湖一剑同心Z'.encode())],
                                     struct.pack('<ii', 0x0d, -1))
        self.assertEqual(len('天涯明月刀排行榜名甲Z'.encode()), 31)
        self.assertEqual(len('长风万里江湖一剑同心Z'.encode()), 31)

    def test_two_unequal_profiles_preserve_all_following_fields(self):
        first = role(actor_id=2**64 - 1, name='天涯明月刀排行榜名甲Z',
                     family_name='长风万里江湖一剑同心Z'.encode(), family_logo=2**31 - 1,
                     family_id=2**64 - 1)
        second = role(actor_id=1, name='乙', model=bytes(264).hex(), career=2, level=1,
                      map_id=10001, alliance_id=0, family_id=0, family_name=b'',
                      family_word=b'', family_logo=0)
        for roles in ([first, second], [second, first]):
            with self.subTest(first_actor=roles[0]['actor_id']):
                self.assert_response(roles, struct.pack('<ii', 0x10, -2147483648))

    def test_32_profiles_keep_last_record_and_callback_intact(self):
        roles = [role(actor_id=2**64 - 1 - index, name='榜' * (index % 10 + 1) + chr(65 + index),
                      model=(struct.pack('>I', index % 2) + bytes(260)).hex(),
                      career=index % 12, level=200 - index, map_id=10001 + index,
                      alliance_id=index % 7, family_id=2**64 - 1 - index,
                      family_name=('帮' * (index % 11)).encode(),
                      family_word=('刀' * (index % 3)).encode(), family_logo=index + 1)
                 for index in range(32)]
        self.assert_response(roles, struct.pack('<ii', 0x10, 0x12345678))

    def test_request_sources_counts_and_callback_match_native_decoder(self):
        callbacks = (b'', *(struct.pack('<ii', source, -123456789)
                            for source in (4, 0x0d, 0x10, 0x47)))
        for callback in callbacks:
            source = struct.unpack_from('<i', callback)[0] if callback else 0
            for actors in ((), (2**64 - 1,), (0, ACTOR), tuple(range(32))):
                with self.subTest(source=source, count=len(actors)):
                    body = query(actors, callback)
                    decoded = protocol.decode_request(request(body), ACTOR)
                    self.assertEqual(decoded, dict(actors=actors, callback=callback))
                    cpu = CPU(body)
                    native_bytes = cpu.bytes
                    cpu.bytes = lambda address, size: b'' if size == 0 else native_bytes(address, size)
                    self.assertEqual(cpu.run(0x3c71f60), (0, len(body)))
                    self.assertEqual(cpu.read(OUTPUT, 4), len(actors))
                    for index, actor in enumerate(actors):
                        self.assertEqual(cpu.read(OUTPUT + 4 + index * 8, 8), actor)
                    self.assertEqual(cpu.read(OUTPUT + 0x104, 4), len(callback))
                    if callback:
                        self.assertEqual(cpu.bytes(OUTPUT + 0x108, len(callback)), callback)

    def test_request_rejects_invalid_counts_and_incomplete_actor_ids(self):
        callback = struct.pack('<ii', 0x10, 0)
        bodies = [struct.pack('>ii', count, 0) for count in (-1, 33, 2**31 - 1)]
        bodies.extend((struct.pack('>i', 1),
                       struct.pack('>i', 2) + struct.pack('>Q', ACTOR) + bytes(7),
                       query((ACTOR,), callback)[:-1]))
        for body in bodies:
            with self.subTest(body=body.hex()), self.assertRaises(ValueError):
                protocol.decode_request(request(body), ACTOR)

    def test_request_rejects_callback_shape_source_and_byte_order_errors(self):
        bodies = [struct.pack('>ii', 0, size) + bytes(max(0, size))
                  for size in (-1, 4, 7, 9, 32, 33)]
        bodies.extend(query((), callback) for callback in
                      (struct.pack('<ii', 5, 0), struct.pack('<ii', -1, 0),
                       struct.pack('>ii', 0x0d, 0), struct.pack('>ii', 0x10, 0)))
        valid = query((), struct.pack('<ii', 0x10, 0))
        bodies.extend((valid[:-1], valid + b'\0'))
        for body in bodies:
            with self.subTest(body=body.hex()), self.assertRaises(ValueError):
                protocol.decode_request(request(body), ACTOR)

    def test_request_rejects_envelope_corruption_and_wrong_session_actor(self):
        valid = request(query((ACTOR,), struct.pack('<ii', 0x10, 0)))
        for length in range(len(valid)):
            with self.subTest(length=length), self.assertRaises(ValueError):
                protocol.decode_request(valid[:length], ACTOR)
        for offset in (0, 4, 24):
            packet = bytearray(valid)
            struct.pack_into('>I', packet, offset, 0xffffffff)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                protocol.decode_request(packet, ACTOR)
        with self.assertRaises(ValueError):
            protocol.decode_request(valid, ACTOR + 1)

    def test_native_oracle_rejects_overlong_strings_and_counts(self):
        callback = struct.pack('<ii', 0x10, 0)
        packet = self.assert_response([role(name='', family_name=b'', family_word=b'')], callback)
        for offset, capacity in ((12, 32), (60, 32), (117, 32), (122, 7), (140, 32), (145, 7)):
            wire = bytearray(packet[12:])
            struct.pack_into('>I', wire, 4 + offset, capacity + 1)
            with self.subTest(string_offset=offset):
                self.assertEqual(CPU(wire).run(0x3c72260)[0], 0xfffffffd)
        for count, status in ((-1, 0xfffffffa), (33, 0xfffffff9)):
            wire = struct.pack('>i', count) + packet[16:]
            with self.subTest(count=count):
                self.assertEqual(CPU(wire).run(0x3c72260)[0], status)
        wire = struct.pack('>ii', 0, 33) + bytes(33)
        self.assertEqual(CPU(wire).run(0x3c72260)[0], 0xfffffff9)


if __name__ == '__main__':
    unittest.main()
