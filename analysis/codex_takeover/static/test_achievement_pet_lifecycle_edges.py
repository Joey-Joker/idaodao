"""宠物在续命事务内首次跨阶段的临时存档回归。"""
import sys
from copy import deepcopy
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions, pet_life_stages
from achievement_state import ensure
from identity_hunting_pet_catalog import row
from identity_pet_item_protocol import reply
from identity_pet_management_protocol import (delete_reply, ERROR_INVALID_REQUEST, ERROR_NOT_EXIST)
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from static.identity import test_native_identity_pets as pets_fixture
from static.identity.test_native_identity_contracts import ACTOR, request


class PetLifecycleEdgesTests(unittest.TestCase):
    def test_first_old_age_during_extension_survives_failure_retry_and_cold_load(self):
        for initialized in (False, True):
            with self.subTest(initialized_achievements=initialized):
                case = pets_fixture.Pets()
                case.setUp()
                self.addCleanup(case.doCleanups)
                store = case.f.store
                case.f.clock.now = 1700000100.
                pet, _ = case.adopt()
                key = str(pet['rid'])
                resource = row(pet['type_id'])['original']
                old_age = int(resource['iLifeTime']) * int(resource['iAdultPercent']) // 100
                state = deepcopy(store.state)
                owned = state.identity['activities']['pets']['owned'][key]
                owned.update(birth_time=int(case.f.clock()) - old_age + 30,
                             frozen_time=int(case.f.clock()), status_mask=0)
                state.items.append(NormalItem(30105003, 73333331, 2, 3, flags=1))
                store._commit(state)
                case.skill(pet['rid'])
                self.assertTrue(case.rt.state['following'])

                # 合法旧档分别缺少整个成就段、或已有无关进度，均未记录老年。
                legacy = deepcopy(store.state)
                legacy.achievements = {}
                if initialized:
                    ensure(legacy)['counters']['273'] = 7
                case.f.path.write_bytes(store._serialize(legacy))
                cold = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                                     wall_clock=case.f.clock)
                store.state = cold.state
                store.persisted_sha256 = cold.persisted_sha256
                self.assertEqual(pet_life_stages(store.state.identity), {1})
                case.f.clock.now += 30
                advanced = case.rt._identity(case.rt._advance()[1])
                self.assertEqual(pet_life_stages(advanced), {2})

                raw = request(0x48db, bytes([11]) + struct.pack('>Qi', pet['rid'], 30105003), 990)
                before, saved = deepcopy(store.state), case.f.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('extension edge disk')):
                    self.assertEqual(case.rt.handle_request(0x48db, raw),
                                     [reply(11, pet['rid'], error=-120008)])
                self.assertEqual(store.state, before)
                self.assertEqual(case.f.path.read_bytes(), saved)
                failed = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                                       wall_clock=case.f.clock)
                self.assertEqual(pet_life_stages(failed.state.identity), {1})
                self.assertEqual(Conditions(failed.state, case.f.c.role).value(
                    catalog()['requirements']['784']), 0)

                self.assertIn(reply(11, pet['rid']), case.rt.handle_request(0x48db, raw))
                owned = case.rt.state['owned'][key]
                self.assertEqual(owned['birth_time'],
                                 before.identity['activities']['pets']['owned'][key]['birth_time'] + 2592000)
                self.assertEqual(next(item.count for item in store.state.items
                                      if item.template_id == 30105003), 1)
                self.assertNotIn(2, pet_life_stages(store.state.identity))
                saved = case.f.path.read_bytes()
                self.assertIn(reply(11, pet['rid']), case.rt.handle_request(0x48db, raw))
                self.assertEqual(case.f.path.read_bytes(), saved)
                cold = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                                     wall_clock=case.f.clock)
                values = []
                for state in (store.state, cold.state):
                    conditions = Conditions(state, case.f.c.role)
                    self.assertEqual(conditions.value(catalog()['requirements']['785']), 0)
                    if initialized:
                        self.assertEqual(state.achievements['counters']['273'], 7)
                    values.append(conditions.value(catalog()['requirements']['784']))
                self.assertEqual(values, [1, 1],
                                 '续命前本次真实跟随结算已达到老年，应与续命事务一同保留')

    def test_first_death_before_burial_survives_failure_retry_and_cold_load(self):
        case = pets_fixture.Pets()
        case.setUp()
        self.addCleanup(case.doCleanups)
        store = case.f.store
        case.f.clock.now = 1700000100.
        pet, _ = case.adopt()
        key = str(pet['rid'])
        lifetime = int(row(pet['type_id'])['original']['iLifeTime'])
        state = deepcopy(store.state)
        owned = state.identity['activities']['pets']['owned'][key]
        owned.update(birth_time=int(case.f.clock()) - lifetime + 30,
                     frozen_time=int(case.f.clock()), status_mask=0)
        store._commit(state)
        case.skill(pet['rid'])
        self.assertTrue(case.rt.state['following'])
        self.assertEqual(pet_life_stages(store.state.identity), {2})
        self.assertNotIn('785', store.state.achievements['counters'])
        case.f.clock.now += 30
        advanced = case.rt._identity(case.rt._advance()[1])
        self.assertEqual(pet_life_stages(advanced), {3})

        raw = request(0x48db, bytes([2]) + struct.pack('>Q', pet['rid']), 991)
        before, saved = deepcopy(store.state), case.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('burial edge disk')):
            self.assertEqual(case.rt.handle_request(0x48db, raw),
                             [delete_reply(pet['rid'], error=ERROR_INVALID_REQUEST)])
        self.assertEqual(store.state, before)
        self.assertEqual(case.f.path.read_bytes(), saved)
        self.assertIn(key, case.rt.state['owned'])
        self.assertTrue(case.rt.state['following'])

        self.assertIn(delete_reply(pet['rid']), case.rt.handle_request(0x48db, raw))
        self.assertNotIn(key, case.rt.state['owned'])
        self.assertFalse(case.rt.state['following'])
        saved = case.f.path.read_bytes()
        self.assertIn(delete_reply(pet['rid'], error=ERROR_NOT_EXIST),
                      case.rt.handle_request(0x48db, raw))
        self.assertEqual(case.f.path.read_bytes(), saved)
        cold = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                             wall_clock=case.f.clock)
        self.assertFalse(cold.state.identity['activities']['pets']['owned'])
        self.assertEqual([Conditions(state, case.f.c.role).value(catalog()['requirements']['785'])
                          for state in (store.state, cold.state)], [1, 1],
                         '当前场景跟随到寿命终点后立即埋葬，应与删除事务一同保留死亡阶段')

    def test_unverified_follow_time_release_does_not_record_death(self):
        for scope in ('over_120_seconds', 'other_scene'):
            with self.subTest(scope=scope):
                case = pets_fixture.Pets()
                case.setUp()
                self.addCleanup(case.doCleanups)
                store = case.f.store
                case.f.clock.now = 1700000100.
                pet, _ = case.adopt()
                key = str(pet['rid'])
                lifetime = int(row(pet['type_id'])['original']['iLifeTime'])
                state = deepcopy(store.state)
                state.identity['activities']['pets']['owned'][key].update(
                    birth_time=int(case.f.clock()) - lifetime + 30,
                    frozen_time=int(case.f.clock()), status_mask=0)
                store._commit(state)
                case.skill(pet['rid'])
                self.assertTrue(case.rt.state['following'])
                case.f.clock.now += 121 if scope == 'over_120_seconds' else 30
                if scope == 'other_scene':
                    case.f.c.npcs.scene = 'pet-lifecycle-other-scene'
                owned = case.rt.state['owned'][key]
                self.assertGreaterEqual(int(case.f.clock()) - owned['birth_time'], lifetime)
                self.assertEqual(pet_life_stages(store.state.identity), {2})

                raw = request(0x48db, bytes([2]) + struct.pack('>Q', pet['rid']), 992)
                self.assertIn(delete_reply(pet['rid']), case.rt.handle_request(0x48db, raw))
                self.assertFalse(case.rt.state['owned'])
                self.assertFalse(case.rt.state['following'])
                saved = case.f.path.read_bytes()
                case.rt.handle_request(0x48db, raw)
                self.assertEqual(case.f.path.read_bytes(), saved)
                cold = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                                     wall_clock=case.f.clock)
                for state in (store.state, cold.state):
                    conditions = Conditions(state, case.f.c.role)
                    self.assertEqual(conditions.value(catalog()['requirements']['784']), 1)
                    self.assertEqual(conditions.value(catalog()['requirements']['785']), 0)

    def test_deleting_other_pet_does_not_advance_current_follow(self):
        case = pets_fixture.Pets()
        case.setUp()
        self.addCleanup(case.doCleanups)
        store = case.f.store
        case.f.clock.now = 1700000100.
        pet, _ = case.adopt()
        key = str(pet['rid'])
        lifetime = int(row(pet['type_id'])['original']['iLifeTime'])
        state = deepcopy(store.state)
        pets = state.identity['activities']['pets']
        pets['owned'][key].update(birth_time=int(case.f.clock()) - lifetime + 30,
                                  frozen_time=int(case.f.clock()), status_mask=0)
        other = pets_fixture.adoption_record(row(30101002), 3, 'lifecycle-other-pet',
                                             int(case.f.clock()))
        other_key = str(other['rid'])
        pets['owned'][other_key] = other
        pets['origins'][other_key] = dict(fixture=True)
        store._commit(state)
        case.skill(pet['rid'])
        before = deepcopy(case.rt.state)
        self.assertEqual(before['following']['rid'], pet['rid'])
        case.f.clock.now += 60

        raw = request(0x48db, bytes([2]) + struct.pack('>Q', other['rid']), 993)
        packets = case.rt.handle_request(0x48db, raw)
        self.assertEqual([packet for packet in packets
                          if int.from_bytes(packet[4:8], 'big') == 0x48dc],
                         [delete_reply(other['rid'])])
        self.assertNotIn(other_key, case.rt.state['owned'])
        self.assertEqual(case.rt.state['following'], before['following'])
        self.assertEqual(case.rt.state['owned'][key], before['owned'][key])
        cold = PurchaseStore(case.f.path, ACTOR, case.f.policies,
                             wall_clock=case.f.clock)
        self.assertEqual(cold.state.identity['activities']['pets']['following'], before['following'])
        self.assertEqual(cold.state.identity['activities']['pets']['owned'][key], before['owned'][key])
        self.assertEqual(Conditions(cold.state, case.f.c.role).value(
            catalog()['requirements']['785']), 0)

        # 正常跟随轮询才结算已到期的宠物，证明删除另一只时并未提前推进。
        case.rt.poll_replies()
        self.assertFalse(case.rt.state['following'])
        self.assertEqual(Conditions(store.state, case.f.c.role).value(
            catalog()['requirements']['785']), 1)


if __name__ == '__main__':
    unittest.main()
