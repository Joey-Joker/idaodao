"""须弥旧档妆台成就进度的隔离回归。"""

from copy import deepcopy
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import initial as initial_achievements
from housing_placement_protocol import EntityCreate, SUMERU_RECYCLE, pack_create_entity
from housing_sumeru_placement import edit_room, resources, room_surface
from native_achievements import Achievements, initial_packets
from native_purchase_store import PurchaseStore


class DresserAchievementProgressTests(unittest.TestCase):
    def test_legacy_placed_dresser_syncs_claims_and_survives_layout_clear(self):
        actor = 73
        role = dict(career=5, level=150)
        requirement = catalog()['requirements']['1684']
        achievement = catalog()['definitions']['21201']
        template = 2214
        rid = 0x7200000000040001

        with TemporaryDirectory() as root:
            store = PurchaseStore(Path(root) / 'role.json', actor, {})
            room, placeables = resources()
            self.assertEqual(
                placeables[template]['original_attributes']['enumSecondType'],
                'E_Furniture_Interact',
            )
            entity = EntityCreate(
                rid,
                template,
                room_surface(actor).rid,
                tuple(room['placement_center']),
                (0.0, 0.0, 0.0, 1.0),
                0,
                10,
                0,
                0,
                0,
                bytes(4),
            )

            draft = deepcopy(store.state)
            draft.furniture[template] = 0
            draft.sumeru_furniture = dict(
                entities=[pack_create_entity(entity).hex()],
                receipts={},
            )
            draft.achievements = initial_achievements()
            counters = draft.achievements['counters']
            for requirement_id, target in achievement['terms']:
                if requirement_id != 1684:
                    counters[str(requirement_id)] = target
            store._commit(draft)

            conditions = Conditions(store.state, role)
            self.assertNotIn('1684', store.state.achievements['counters'])
            self.assertEqual(conditions.value(requirement), 1)
            self.assertEqual(conditions.values()[1684], 1)
            self.assertTrue(conditions.eligible(achievement, 0))
            initial = next(
                packet for packet in initial_packets(store.state, role, now=0)
                if int.from_bytes(packet[4:8], 'big') == 0x1D6B
            )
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
                initial_values[requirement_id] = int.from_bytes(
                    initial[offset + 8:offset + 8 + width], 'big')
                offset += 8 + width
            self.assertEqual(initial_values[1684], 1)

            live_store = SimpleNamespace(actor=actor, state=store.state, wall_clock=lambda: 0)
            coordinator = SimpleNamespace(
                scene_ready=True,
                cultivation=SimpleNamespace(_condition_state_sent=True),
                active=[None, None, SimpleNamespace(store=live_store)],
                role=role,
                profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
                social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
                fitting_lottery=SimpleNamespace(
                    shop=SimpleNamespace(completed_achievements=lambda: {})),
            )
            service = Achievements(coordinator, lambda *args, **kwargs: None)
            service.current_game_hour = lambda: None
            packets = service.sync(force=True)
            values = [packet for packet in packets
                      if int.from_bytes(packet[4:8], 'big') == 0x1D6C
                      and int.from_bytes(packet[12:16], 'big') == 1684]
            ready = [packet for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == 0x1D79]
            self.assertEqual(len(values), 1)
            self.assertEqual(int.from_bytes(values[0][20:24], 'big'), 1)
            self.assertTrue(any(
                1684 in {
                    int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                    for index in range(int.from_bytes(packet[12:16], 'big', signed=True))
                }
                for packet in ready
            ))

            class Housing:
                def __init__(self):
                    self.mall = SimpleNamespace(actor=actor, store=store)
                    self.store = store
                    self.nonce = 'legacy-dresser-achievement'
                    self.interaction = SimpleNamespace(protected_entity=0)

                def _owned_room_is_loaded(self):
                    return True

            body = struct.pack('>iQi', 1, rid, 0)
            inner = struct.pack(
                '>IIQQI', 28 + len(body), SUMERU_RECYCLE, 1, actor, SUMERU_RECYCLE,
            ) + body
            packets = edit_room(Housing(), SUMERU_RECYCLE, inner)

            self.assertEqual(struct.unpack_from('>i', packets[0], 12), (0,))
            self.assertEqual(store.state.sumeru_furniture['entities'], [])
            self.assertEqual(store.state.achievements['counters']['1684'], 1)
            after_recycle = Conditions(store.state, role)
            self.assertEqual(after_recycle.value(requirement), 1)
            self.assertEqual(after_recycle.values()[1684], 1)
            self.assertTrue(after_recycle.eligible(achievement, 0))

            cold = PurchaseStore(store.path, actor, {})
            self.assertEqual(cold.state.sumeru_furniture['entities'], [])
            self.assertEqual(cold.state.achievements['counters']['1684'], 1)
            self.assertEqual(Conditions(cold.state, role).value(requirement), 1)


if __name__ == '__main__':
    unittest.main()
