"""真实 Coordinator / SoloTeam 退出路径；只使用临时角色存档。"""
import copy
import struct
import unittest
import uuid

from static.test_all_dungeon_session_integration import AllDungeonSessionIntegrationTests
from native_solo_team import SoloTeam
from build_scene_probe import decode_scene


class SoloInstanceExitTests(unittest.TestCase):
    def setUp(self):
        self.f = AllDungeonSessionIntegrationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.c = self.f.c
        self.assertIs(type(self.c.team), SoloTeam)
        self.team = self.c.team

    def assert_return(self, origin, packets):
        scene = decode_scene(next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3fd))
        self.assertEqual((scene['map_id'], scene['instance']), (origin['map_id'], 0))
        self.f.loaded(origin['map_id'])
        self.assertIsNone(self.c.instances.context)
        self.assertIsNone(self.c.dungeon.boss)
        self.assertIsNone(self.c.active[2].store.state.travel['pending'])
        self.assertEqual(self.c.travel.location, origin)
        self.assertIs(self.c.team, self.team)

    def check_exit(self, map_id, message_id=None):
        initial = copy.deepcopy(self.c.active[2].store.state)
        origin = copy.deepcopy(self.c.travel.location)
        self.f.enter_check(map_id, self.c.instances.enter_offline(map_id, uuid.uuid4().hex))
        if message_id is None:
            packets = self.c.instances.leave_offline(uuid.uuid4().hex)
        else:
            body = {0x4e2f: struct.pack('>i', 0), 0x5079: b'\xa5',
                    0xcab: struct.pack('>iii', 0, origin['map_id'], 0)}[message_id]
            packets = self.c.handle_request(message_id, self.f.req(message_id, body))
        self.assert_return(origin, packets)
        after = self.c.active[2].store.state
        self.assertEqual((after.items, after.wallets, after.cultivation),
                         (initial.items, initial.wallets, initial.cultivation))
        self.assertEqual(after.travel.get('entries', {}), {})

    def test_langke_ordinary_offline_exit(self):
        self.check_exit(11617)

    def test_langke_challenge_offline_exit(self):
        self.check_exit(11618)

    def test_original_return_4e2f(self):
        self.check_exit(10940, 0x4e2f)

    def test_original_exit_confirmation_5079(self):
        self.check_exit(10940, 0x5079)

    def test_original_waypoint_return_cab(self):
        self.check_exit(10940, 0xcab)


if __name__ == '__main__':
    unittest.main()
