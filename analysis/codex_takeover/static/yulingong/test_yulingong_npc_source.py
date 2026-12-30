"""逐项核对原NPC BornEvent与实际出生Buff载荷。"""
import json
from pathlib import Path
import struct
import unittest

from native_dungeon_runtime import actor_id
from native_yulingong import npc_spawn_buffs


class WoodNpcSourceTests(unittest.TestCase):
    def test_birth_buffs_match_original_tree_baby_and_boss_event(self):
        contract = json.loads(Path(__file__).with_name('wood_skill_source_20261126')
                              .joinpath('wood_npc_contract.json').read_text('utf8'))
        for row in contract['rows']:
            template = row['template_id']
            if template not in (2692001, 2692002, 2692003):
                continue
            with self.subTest(template=template):
                actions = row['events']['BornEventFunc']['actions']
                expected = []
                for action in actions:
                    self.assertEqual(action['name'], 'AddBuff')
                    params = {p['mName']: p['mValue'] for p in action['params']}
                    self.assertEqual((params['enSource'], params['enTarget']),
                                     ('EventSource', 'EventSource'))
                    expected.append((int(params['sBuffID']), int(params['sPersistTime'])))
                actor = actor_id(123, 8)
                packets = npc_spawn_buffs(actor, dict(template_id=template, node_buffs=()))
                actual = []
                for packet in packets:
                    self.assertEqual(int.from_bytes(packet[12:20], 'big'), actor)
                    buff, source, serial, forever, duration, layers, parameters = struct.unpack_from(
                        '>IQIBIHB', packet, 24)
                    self.assertEqual((source, forever, layers, parameters),
                                     (actor, int(duration == 0), 1, 0))
                    actual.append((buff, duration))
                self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
