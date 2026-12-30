import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
import native_ranking_appearance as appearance
from native_ranking_queries import build_period
from role_appearance_protocol import EMPTY_AVATAR, encode_avatar
from emulate_empty_actor import CPU, OUTPUT


def saved_role():
    doc = json.loads((ROOT / 'offline_roles.json').read_text(encoding='utf-8'))
    role = doc['roles'][0]
    role = dict(role, name=role['name'].encode('utf-8'))
    return role


class RankingAppearanceTests(unittest.TestCase):
    def assert_native_actor(self, instance, role, avatar, social):
        packet = build_period(158, 1, [instance], 123456)
        cpu = CPU(packet[8:])
        self.assertEqual(cpu.run(0x3C0C020), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT + 4, 4), 158)
        self.assertEqual(cpu.read(OUTPUT + 8, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 12, 4), 1)
        actor = OUTPUT + 16
        self.assertEqual(cpu.read(actor, 8), role['actor_id'])
        self.assertEqual(cpu.bytes(actor + 8, len(role['name']) + 1), role['name'] + b'\0')
        self.assertEqual(cpu.read(actor + 0x28, 4), 2801)
        appearance_start = actor + 0x2c
        self.assertEqual(cpu.read(appearance_start + 0x938, 4), role['career'])
        for index, expected in enumerate(avatar['equipment']):
            offset = 0x5b8 + index * 4 if index < 44 else 0x900 + (index - 44) * 4
            self.assertEqual(cpu.read(appearance_start + offset, 4), expected)
        self.assertEqual(cpu.read(actor + 0x98c, 1), social['alliance_id'])
        self.assertEqual(cpu.read(actor + 0x98d, 1), 0)
        clan = social['family_name']
        self.assertEqual(cpu.bytes(actor + 0x98e, len(clan) + 1), clan + b'\0')
        sister = actor + 0x9ae
        self.assertEqual(cpu.read(sister, 4), 0)
        self.assertEqual(cpu.read(sister + 200, 4), 0)
        self.assertEqual(cpu.read(sister + 204, 1), 0)
        self.assertEqual(cpu.read(sister + 205, 1), 0)
        self.assertEqual(cpu.read(sister + 206, 1), 0)
        self.assertEqual(cpu.read(sister + 207, 1), 0)
        model = bytes.fromhex(role['model'])
        self.assertEqual(cpu.read(actor + 0xD0E, 4), int.from_bytes(model[:4], 'big'))
        self.assertEqual(cpu.read(actor + 0xD12, 4), int.from_bytes(model[4:8], 'big'))

    def test_encodes_saved_role_model_avatar_social_fields_and_empty_sister_contract(self):
        role = saved_role()
        equipment = tuple(1000 + index for index in range(51))
        avatar_wire = encode_avatar(equipment, ext_count=7)
        from role_appearance_protocol import decode_avatar
        avatar = decode_avatar(avatar_wire)
        social = {'alliance_id': 5, 'family_name': '本地帮派'.encode('utf-8')}
        session = Mock()
        session.role_appearance.return_value = avatar_wire
        session.role_social_fields.return_value = social

        instance = appearance.encode_role(session, role)

        session.role_appearance.assert_called_once_with(role)
        session.role_social_fields.assert_called_once_with(role)
        model = bytes.fromhex(role['model'])
        self.assertIn(model, instance)
        self.assertIn(avatar_wire, instance)
        sister_model = model[:136] + bytes(4) + model[-124:]
        self.assertTrue(instance.endswith(bytes(210) + sister_model))
        self.assert_native_actor(instance, role, avatar, social)

    def test_missing_saved_avatar_uses_native_role_protocol_empty_avatar(self):
        role = saved_role()
        session = Mock()
        session.role_appearance.return_value = None
        social = {'alliance_id': 0, 'family_name': b''}
        session.role_social_fields.return_value = social

        instance = appearance.encode_role(session, role)

        self.assertIn(EMPTY_AVATAR, instance)
        self.assert_native_actor(instance, role, __import__(
            'role_appearance_protocol').decode_avatar(EMPTY_AVATAR), social)

    def test_sister_default_matches_existing_empty_optional_role_profile(self):
        role = saved_role()
        model = bytes.fromhex(role['model'])
        sibling = appearance._sister_appearance(model)
        self.assertEqual(len(sibling), 474)
        self.assertEqual(sibling[:210], bytes(210))
        self.assertEqual(sibling[210:346], model[:136])
        self.assertEqual(sibling[346:350], bytes(4))
        self.assertEqual(sibling[350:], model[-124:])


if __name__ == '__main__':
    unittest.main()
