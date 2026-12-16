"""真实 CareerSession 中等级配方的失败、制作、重放和重登；仅用临时角色。"""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
OBSERVED = {}


class VillaLevelCraftSessionTests(unittest.TestCase):
    def test_all_original_level_recipes_use_real_session_and_persist(self):
        from static import test_career_session_integration as roles
        from static.mall.test_housing_placement_protocol import native_decode, request
        from housing_furniture import level_recipes
        from native_purchase_store import Offer
        from native_role_store import save_roles

        fixture = roles.CareerSessionTests()
        fixture.setUp()
        try:
            role = dict(fixture.session.roles.roles[0], career=5, level=150)
            save_roles(fixture.root / 'offline_roles.json', [role])
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            mall = session.active[2]
            store = mall.store
            self.assertTrue(store.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            recipes = level_recipes()
            self.assertEqual(len(recipes), 175)
            materials = Counter()
            fee = 0
            for cost, supplies in recipes.values():
                fee += cost
                materials.update(dict(supplies))
            state = deepcopy(store.state)
            state.furniture = dict.fromkeys(recipes, 0)
            state.items = [item for item in state.items if item.template_id not in materials]
            for tid, amount in materials.items():
                store._deliver(state, Offer(f'isolated.level-craft.material.{tid}', tid, 1, 'points', 0), amount)
            state.wallets.update(silver=fee, bound_silver=777)
            store._commit(state)
            mall._restore()
            points = mall.consume()
            body = struct.pack('>I', len(recipes))
            body += b''.join(struct.pack('>I', tid) for tid in recipes)
            body += struct.pack(f'>{len(recipes)}IB', *[1]*len(recipes), 1)
            self.assertEqual(native_decode(0x7279, body), (0, len(body)))
            packet = request(0x7279, body, actor=role['actor_id'])

            def result(packets, error):
                reply, = [p for p in packets if roles.op(p) == 0x727A]
                self.assertEqual(struct.unpack_from('>i', reply, 12), (error,))
                self.assertEqual(native_decode(0x727A, reply[12:]), (0, len(reply)-12))
                for row in packets:
                    mid = roles.op(row)
                    if mid in (0x72C0, 0x72C1):
                        self.assertEqual(native_decode(mid, row[12:]), (0, len(row)-12))
                return reply

            before = store.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated session craft failure')):
                failed = session.handle_request(0x7279, packet)
            result(failed, -1)
            self.assertEqual(store.path.read_bytes(), before)
            replies = session.handle_request(0x7279, packet)
            reply = result(replies, 0)
            self.assertEqual(struct.unpack_from('>I', reply, 16), (175,))
            self.assertEqual(struct.unpack_from('>175I', reply, 20), tuple(recipes))
            self.assertEqual(struct.unpack_from('>175I', reply, 720), (1,) * 175)
            self.assertEqual(store.state.furniture, dict.fromkeys(recipes, 1))
            self.assertFalse(any(item.template_id in materials for item in store.state.items))
            self.assertEqual(store.state.wallets['silver'], 0)
            self.assertEqual(store.state.wallets['bound_silver'], 777)
            self.assertEqual(mall.consume(), points)
            craft_receipts = {key: value for key, value in store.state.receipts.items() if 'furniture_craft' in value}
            self.assertEqual(len(craft_receipts), 1)
            saved = store.path.read_bytes()
            result(session.handle_request(0x7279, packet), 0)
            self.assertEqual(store.path.read_bytes(), saved)

            reloaded = fixture.fresh()
            fixture.login(reloaded)
            fixture.select(reloaded, role)
            fresh = reloaded.active[2].store
            self.assertEqual(fresh.state.furniture, dict.fromkeys(recipes, 1))
            self.assertEqual(fresh.state.wallets['silver'], 0)
            self.assertEqual(fresh.state.wallets['bound_silver'], 777)
            self.assertEqual({k: v for k, v in fresh.state.receipts.items() if 'furniture_craft' in v}, craft_receipts)
            query = request(0x72BF, bytes(1), actor=role['actor_id'])
            full, = [p for p in reloaded.handle_request(0x72BF, query) if roles.op(p) == 0x72C0]
            self.assertEqual(native_decode(0x72C0, full[12:]), (0, len(full)-12))
            self.assertEqual(struct.unpack_from('>BI', full, 12), (0, 175))
            self.assertEqual({tid: (stock, placed) for tid, flag, stock, placed
                              in struct.iter_unpack('>HBII', full[17:])}, dict.fromkeys(recipes, (1, 0)))
            OBSERVED.update(temporary_store=str(store.path), original_recipes=175, fee=fee,
                            materials=dict(materials), failure_save_unchanged=True,
                            exact_replay_save_unchanged=True, reload_stock_verified=True,
                            original_decoders=['0x7279', '0x727A', '0x72C0', '0x72C1'],
                            binding='unbound-only leaves 777 bound_silver untouched',
                            source_of_unlocks='test fixture only; production does not grant them',
                            game_started=False, production_role_saves_modified=False)
        finally:
            fixture.tearDown()


if __name__ == '__main__':
    program = unittest.main(exit=False)
    print(json.dumps(OBSERVED, ensure_ascii=False))
    raise SystemExit(not program.result.wasSuccessful())
