import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from identity_contract_protocol import arrest_scalar
from native_achievements import Achievements, initial_packets
from native_identity_contracts import initial_state
from native_purchase_store import State


class ArrestAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.achievements['counters'] = {'819': 2}
        contracts = initial_state()
        contracts['arrest']['completed'] = {'contract-1': 1000, 'contract-2': 1000, 'contract-4': 1000}
        self.state.identity['activities']['contracts'] = contracts
        receipts = (
            ('arrest_finish', 'contract-1', arrest_scalar(0x516c, 0)),
            ('arrest_finish', 'contract-1', arrest_scalar(0x516c, 0)),
            ('arrest_finish', 'contract-2', arrest_scalar(0x516c, -1)),
            ('arrest_finish', 'contract-3', arrest_scalar(0x516c, 0)),
            ('arrest_start', 'contract-4', arrest_scalar(0x516c, 0)),
        )
        for index, (operation, contract_id, packet) in enumerate(receipts, 1):
            token = 'id_' + f'{index:064x}'
            self.state.identity['history'][token] = dict(
                operation=operation,
                command=dict(id=contract_id),
                response=[packet.hex()])

    def test_only_durably_completed_success_receipts_restore_progress(self):
        requirements = catalog()['requirements']
        conditions = Conditions(self.state, dict(career=5, level=130))

        self.assertEqual(conditions.value(requirements['819']), 2)
        self.assertIsNone(conditions.value(requirements['4032']))
        self.assertIsNone(conditions.value(requirements['6697']))
        self.assertEqual(conditions.value(requirements['21041']), 1)
        self.assertEqual(self.state.achievements['counters'], {'819': 2})

    def test_restored_arrest_progress_is_sent_and_refreshed(self):
        self.state.achievements['counters'].pop('819')
        initial = next(packet for packet in initial_packets(
            self.state, dict(career=5, level=130), now=1000)
                        if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        completed_count = int.from_bytes(initial[20:24], 'big')
        offset = 24 + completed_count * 8
        level_count = int.from_bytes(initial[offset:offset + 4], 'big', signed=True)
        offset += 4 + level_count * 12
        requirement_count = int.from_bytes(initial[offset:offset + 4], 'big')
        offset += 4
        initial_values = {}
        for _ in range(requirement_count):
            requirement_id = int.from_bytes(initial[offset:offset + 4], 'big')
            wide = int.from_bytes(initial[offset + 4:offset + 8], 'big')
            width = 8 if wide else 4
            initial_values[requirement_id] = int.from_bytes(initial[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width

        self.assertEqual(initial_values[819], 1)
        self.assertEqual(initial_values[21041], 1)
        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 1000)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=dict(career=5, level=130, model='00000000'),
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)

        values = {}
        refreshed = set()
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid == 0x1d6c:
                requirement_id = int.from_bytes(packet[12:16], 'big')
                width = 8 if int.from_bytes(packet[16:20], 'big') else 4
                values[requirement_id] = int.from_bytes(packet[20:20 + width], 'big')
            elif mid == 0x1d79:
                count = int.from_bytes(packet[12:16], 'big', signed=True)
                refreshed.update(int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                                 for index in range(count))

        self.assertEqual(values[819], 1)
        self.assertEqual(values[21041], 1)
        self.assertTrue({4032, 6697}.isdisjoint(values))
        self.assertTrue({819, 21041}.issubset(refreshed))


if __name__ == '__main__':
    unittest.main()
