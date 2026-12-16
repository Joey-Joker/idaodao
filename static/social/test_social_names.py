"""角色资料查询边界、本地真实数据与历史客户端decoder互操作。"""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, OUTPUT
from native_role_store import save_roles
from native_social import role_fields
from native_social_names import NativeSocialNames
import social_actor_protocol as protocol


def request(actors, actor=17, callback=struct.pack('<ii', 4, 12345)):
    body = struct.pack('>i', len(actors)) + b''.join(struct.pack('>Q', value) for value in actors)
    body += struct.pack('>i', len(callback)) + callback
    return struct.pack('>II8xQI', 28 + len(body), protocol.QUERY_REQ, actor, protocol.QUERY_REQ) + body


class SocialNamesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.roles = [dict(actor_id=17 + i, name=name, model=(struct.pack('>I', i) + bytes(260)).hex(),
                           career=5 + i, level=150 - i, map_id=10001, map_x=0, map_y=0, create_time=1)
                      for i, name in enumerate(('当前角色', '同帮角色'))]
        save_roles(self.root / 'offline_roles.json', self.roles)
        self.events = []
        self.service = NativeSocialNames(17, self.roles[0], self.root,
                                        lambda event, **fields: self.events.append((event, fields)))

    def test_original_request_decoder_and_callback_byte_order(self):
        for actors in ([], [17], list(range(1, 33))):
            packet = request(actors)
            body = packet[28:]
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3c71f60), (0, len(body)))
            self.assertEqual(cpu.read(OUTPUT, 4), len(actors))
            self.assertEqual(cpu.read(OUTPUT + 0x104, 4), 8)
            self.assertEqual(cpu.bytes(OUTPUT + 0x108, 8), struct.pack('<ii', 4, 12345))
            self.assertEqual(protocol.decode_request(packet, 17)['actors'], tuple(actors))

    def test_real_roles_and_chinese_names_decode_without_unknown_ids(self):
        self.roles[0]['name'] = '会话内姓名'
        saved = (self.root / 'offline_roles.json').read_bytes()
        packets = self.service.handle_request(protocol.QUERY_REQ, request([18, 999, 17]))
        self.assertEqual(len(packets), 1)
        body = packets[0][12:]
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x3c72260), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT, 4), 2)
        for index, role in enumerate((self.roles[1], self.roles[0])):
            start = OUTPUT + 4 + 0x238 * index
            self.assertEqual(cpu.read(start + 4, 8), role['actor_id'])
            self.assertEqual(cpu.bytes(start + 0xc, 32).split(b'\0')[0].decode(), role['name'])
            self.assertEqual(cpu.read(start + 0x2c, 4), role['career'])
            self.assertEqual(cpu.read(start + 0x34, 4), role['level'])
            self.assertEqual(cpu.read(start + 0x38, 4), int.from_bytes(bytes.fromhex(role['model'])[:4], 'big'))
            self.assertEqual(cpu.read(start + 0x3c, 4), role['map_id'])
        self.assertEqual(cpu.read(OUTPUT + 0x4704, 4), 8)
        self.assertEqual(cpu.bytes(OUTPUT + 0x4708, 8), struct.pack('<ii', 4, 12345))
        self.assertEqual((self.root / 'offline_roles.json').read_bytes(), saved)

    def test_rank_list_callback_returns_local_actor_details(self):
        callback = struct.pack('<ii', 0x10, 0)
        roles = [self.roles[0], self.roles[1]]
        roles.extend(dict(actor_id=19 + index, name=f'批量角色{index + 3}',
                          model=(struct.pack('>I', index + 2) + bytes(260)).hex(),
                          career=7 + index, level=147 - index, map_id=10001,
                          map_x=0, map_y=0, create_time=1)
                     for index in range(3))
        save_roles(self.root / 'offline_roles.json', roles)
        actors = [role['actor_id'] for role in reversed(roles)]
        packets = self.service.handle_request(protocol.QUERY_REQ, request(actors, callback=callback))
        self.assertEqual(len(packets), 1)
        body = packets[0][12:]
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x3c72260), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT, 4), len(actors))
        for index, actor in enumerate(actors):
            role = next(role for role in roles if role['actor_id'] == actor)
            record = OUTPUT + 4 + 0x238 * index
            self.assertEqual(cpu.read(record + 4, 8), actor)
            self.assertEqual(cpu.bytes(record + 0xc, 32).split(b'\0')[0], role['name'].encode())
            self.assertEqual(cpu.read(record + 0x2c, 4), role['career'])
            self.assertEqual(cpu.read(record + 0x34, 4), role['level'])
        self.assertEqual(body[-12:], struct.pack('>i', 8) + callback)

    def test_social_fields_and_empty_result_decode(self):
        role = dict(self.roles[0], **role_fields(self.root, self.roles[0]))
        role.update(family_id=123456789, family_name='测试帮派'.encode(), family_word='刀'.encode(),
                    family_logo=3, alliance_id=5)
        callback = struct.pack('<ii', 4, 12345)
        packet = protocol.build_result([role], callback)
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3c72260), (0, len(packet) - 12))
        start = OUTPUT + 4
        self.assertEqual(cpu.read(start + 0xea, 1), 5)
        self.assertEqual(cpu.bytes(start + 0xeb, 32).split(b'\0')[0], role['family_name'])
        self.assertEqual(cpu.read(start + 0x112, 4), 3)
        self.assertEqual(cpu.read(start + 0x173, 8), role['family_id'])
        packet = self.service.handle_request(protocol.QUERY_REQ, request([999]))[0]
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3c72260), (0, 16))
        self.assertEqual(cpu.read(OUTPUT, 4), 0)

    def test_request_identity_count_callback_and_envelope_boundaries(self):
        valid = request([17])
        malformed = [valid[:-1], valid + b'\0', request([17], actor=18), request(list(range(33))),
                     request([17], callback=struct.pack('<ii', 5, 0)), request([17], callback=bytes(33))]
        for offset in (0, 4, 24, 28):
            packet = bytearray(valid)
            struct.pack_into('>I', packet, offset, 0xffffffff)
            malformed.append(packet)
        for packet in malformed:
            self.assertEqual(self.service.handle_request(protocol.QUERY_REQ, packet), [])
        self.assertIsNone(self.service.handle_request(0x123, valid))


if __name__ == '__main__':
    unittest.main()
