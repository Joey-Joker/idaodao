"""522 潜修 0x45A5：扣潜修值、0x459A 通知带新版 attr_positions、重登恢复。"""
import copy
import struct
import unittest

from emulate_empty_actor import CPU, OUTPUT
from native_role_store import save_roles


def result(packets, mid):
    packet = next(p for p in packets if p[4:8] == mid.to_bytes(4, 'big'))
    return struct.unpack_from('>i', packet, 12)[0]


class GroupedPotentialSessionTests(unittest.TestCase):
    def setUp(self):
        # Imported here so test discovery does not also collect the career harness tests.
        from test_career_session_integration import CareerSessionTests
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        self.case = case
        self.role = dict(case.session.roles.roles[0], career=5, level=130)
        save_roles(case.root / 'offline_roles.json', [self.role])
        self.actor = self.role['actor_id']
        self.session = case.fresh()
        case.login(self.session)
        case.select(self.session, self.role)
        mall = self.session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.cultivation['xinfa'] = {
            'bag': {'0': {'id': 522, 'level': 0, 'exp': 0, 'cycle': 0, 'peiyang_value': 5000,
                          'primary': [0] * 8, 'primary_levels': [0] * 8, 'primary_exp': [0] * 8,
                          'active': [], 'skills': []}},
            'pages': {'0': {'0': 0}}, 'page': 0, 'page_names': ['心法一'],
            'reset_cd': 0, 'reset_xiuwei': 0, 'hide': 0}
        mall.store._commit(state)
        mall._restore()
        self.mall = mall

    def call(self, mid, body, flow=1):
        raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, self.actor, mid) + body
        return self.session.handle_request(mid, raw)

    def test_potential_rank_persists_notifies_and_survives_relogin(self):
        packets = self.call(0x45a5, struct.pack('>HB', 0, 0))
        self.assertEqual(result(packets, 0x45a6), 0)
        notice = next(p for p in packets if p[4:8] == bytes.fromhex('0000459a'))
        cpu = CPU(notice[12:])
        self.assertEqual(cpu.run(0x398a5f0), (0, len(notice) - 12))
        self.assertEqual(cpu.read(OUTPUT, 2), 0)
        self.assertEqual(cpu.read(OUTPUT + 2 + 0x6e, 4), 5)
        self.assertEqual(cpu.read(OUTPUT + 2 + 0x72 + 4, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 2 + 0x2e, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 2 + 0x2a, 4), 4960)

        stored = self.mall.store.state.cultivation['xinfa']['bag']['0']
        self.assertEqual((stored['primary_levels'][0], stored['peiyang_value']), (1, 4960))

        snout = self.session.handle_request(0x45ab, struct.pack('>IIQQI', 32, 0x45ab, 2, self.actor, 0x45ab) + bytes(4))
        info = next(p for p in snout if p[4:8] == bytes.fromhex('000045ac'))
        cpu = CPU(info[12:])
        self.assertEqual(cpu.run(0x39897c0), (0, len(info) - 12))
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x2a8 + 0x6e, 4), 5)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x2a8 + 0x72 + 4, 4), 1)

        # 潜修值不足一阶(40)时拒绝且不改存档。
        state = copy.deepcopy(self.mall.store.state)
        state.cultivation['xinfa']['bag']['0']['peiyang_value'] = 39
        self.mall.store._commit(state)
        self.mall._restore()
        snapped = self.mall.store.path.read_bytes()
        self.assertNotEqual(result(self.call(0x45a5, struct.pack('>HB', 0, 1), flow=3), 0x45a6), 0)
        self.assertEqual(self.mall.store.path.read_bytes(), snapped)

        state = copy.deepcopy(self.mall.store.state)
        state.cultivation['xinfa']['bag']['0']['peiyang_value'] = 4960
        self.mall.store._commit(state)
        self.mall._restore()

        cold = self.case.fresh()
        self.case.login(cold)
        self.case.select(cold, self.role)
        reloaded = cold.active[2].store.state.cultivation['xinfa']['bag']['0']
        self.assertEqual((reloaded['primary_levels'][:4], reloaded['peiyang_value']), ([1, 0, 0, 0], 4960))


if __name__ == '__main__':
    unittest.main()
