"""角色列表的成员身份来自投影，保留原模型和原生字段布局。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]
from build_create_role_probe import Reader, records_from_file
from native_role_protocol import read_actor_info, build_actor_info, build_login_response, decode_login_response
from emulate_empty_actor import CPU


class RoleSocialFieldsTests(unittest.TestCase):
    def test_original_actor_codec_roundtrip_with_family_and_alliance(self):
        packet = next(p for mid, direction, p in records_from_file(ROOT / 'player_speed_candidate.dat')
                      if mid == 0x303 and not direction)
        reader = Reader(packet[16:-8])
        base = read_actor_info(reader)
        reader.end()
        for fields in ({'alliance_id': 5}, {'family_id': base['actor_id'] + (1 << 48),
                      'family_name': '九华同盟'.encode(), 'family_leader_name': base['name'], 'alliance_id': 6}):
            with self.subTest(fields=fields):
                role = dict(base, **fields)
                encoded = build_actor_info(role)
                decoded = Reader(encoded)
                self.assertEqual(read_actor_info(decoded), role)
                decoded.end()
                self.assertEqual(CPU(encoded).run(0x3962570), (0, len(encoded)))
                self.assertEqual(decode_login_response(build_login_response(1, [role], 1794800000))['roles'], [role])


if __name__ == '__main__':
    unittest.main()
