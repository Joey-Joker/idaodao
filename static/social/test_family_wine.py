"""走普通角色会话的丹樨葡萄酿、原奖励及周次数。"""
from concurrent.futures import ThreadPoolExecutor
import copy
import struct
import sys
import unittest
from pathlib import Path
from threading import Event, get_ident
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/world_mobs')]
from calendar_statistic_protocol import FAMILY_WINE_COUNTERS
from family_protocol import ENTER_HOME_REQ
from family_wine_rewards import GIFT, LEGACY_WINE, SOUL_FIVE_ITEM, SOUL_ITEM, WINE
from native_purchase_store import Offer, PurchaseStore
from static.social.test_social_session import fixtures, request
from weekly_calendar_state import week_start


class FamilyWineTests(unittest.TestCase):
    def test_use_in_own_home_with_original_rewards_limit_expiry_and_retry(self):
        base = fixtures.WorldSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        deactivate = patch.object(base.terrain, 'deactivate', create=True)
        deactivate.start()
        self.addCleanup(deactivate.stop)
        role, _, _ = base.enter_world()
        coordinator, actor = base.session, role['actor_id']
        mall = coordinator.active[2]
        store = mall.store
        now = [int(store.wall_clock())]
        mono = [1000.0]
        store.wall_clock, store.mono_clock = lambda: now[0], lambda: mono[0]
        coordinator.gifts.clock = store.mono_clock
        coordinator.calendar.weekly.clock = store.wall_clock
        coordinator.calendar.daily.clock = store.wall_clock
        coordinator.social.join_alliance(actor, 5)
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.family', 2002063, 1, 'points', 0, 1), 1)
        store._deliver(state, Offer('test.wine', WINE, 22, 'points', 0, 1), 1)
        state.wallets['bound_silver'] = 150000
        store._commit(state)
        home = coordinator.social.create_family(actor, dict(name='葡萄酒测试', word='', logo=1, npc=0), request_key='a' * 64)['family']
        mall._restore()
        source = next(item for item in store.state.items if item.template_id == WINE)
        self.assertEqual(source.expire_time, week_start(now[0]) + 14 * 86400)

        def use_request(slot, sequence):
            body = struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, 1, 0, 0, 77)
            raw = bytearray(request(0x3e80, actor, body))
            struct.pack_into('>I', raw, 12, sequence)
            return bytes(raw)

        def use(slot, sequence):
            return coordinator.handle_request(0x3e80, use_request(slot, sequence))

        def result(packets):
            result_packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x3e81)
            return struct.unpack_from('>i', result_packet, 13)[0]

        before = store.path.read_bytes()
        self.assertNotEqual(result(use(source.position, 1)), 0)
        self.assertEqual(store.path.read_bytes(), before)
        coordinator.handle_request(ENTER_HOME_REQ, request(ENTER_HOME_REQ, actor, b'\0'))
        self.assertEqual(coordinator.instances.context['id'], home['id'])
        coordinator.handle_request(0xd47, request(0xd47, actor, struct.pack('>III', 250014, 0, 0)))
        coordinator.family_wine.randbelow = lambda bound: 0
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotEqual(result(use(source.position, 2)), 0)
        self.assertEqual(store.path.read_bytes(), before)
        social_lock = coordinator.social.lock
        owner = get_ident()
        retry_waiting = Event()

        class ObservedLock:
            def __enter__(self):
                if get_ident() != owner:
                    retry_waiting.set()
                return social_lock.__enter__()

            def __exit__(self, *exc):
                return social_lock.__exit__(*exc)

        with ThreadPoolExecutor(max_workers=1) as executor:
            with patch.object(coordinator.social, 'lock', ObservedLock()):
                with social_lock:
                    retry = executor.submit(coordinator.family_wine.handle_request, 0x3e80,
                                            use_request(source.position, 2))
                    self.assertTrue(retry_waiting.wait(timeout=5))
                    packets = use(source.position, 2)
                    saved = store.path.read_bytes()
                self.assertEqual(result(retry.result(timeout=10)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(result(packets), 0)
        self.assertIn(0x54da, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(store.state.wallets['xiuwei'], 380000)
        self.assertEqual(store.state.weekly_calendar['statistics'], {str(stat): 1 for stat in FAMILY_WINE_COUNTERS})
        stocks = {item.template_id: item.count for item in store.state.items}
        self.assertEqual([stocks[k] for k in (WINE, SOUL_ITEM, SOUL_FIVE_ITEM, GIFT)], [21, 14, 3, 3])
        before = store.path.read_bytes()
        self.assertEqual(result(use(source.position, 2)), 0)
        self.assertNotEqual(result(use(source.position, 3)), 0)
        self.assertEqual(store.path.read_bytes(), before)

        mono[0] += 1
        state = copy.deepcopy(store.state)
        state.identity['activities']['vitality_items']['counts']['29']['week_count'] = 20
        store._commit(state)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual(cold.state.identity['activities']['vitality_items']['counts']['29']['week_count'], 20)
        self.assertNotEqual(result(use(source.position, 4)), 0)
        now[0] = source.expire_time
        self.assertNotEqual(result(use(source.position, 5)), 0)
        state = copy.deepcopy(store.state)
        store._deliver(state, Offer('test.wine.newweek', WINE, 1, 'points', 0, 1), 1)
        state.shenbing['rows'][5] = dict(level=1, zhuhun=0, zhiliao={501: dict(level=16, timestamp=0)})
        store._commit(state)
        mall._restore()
        fresh = next(item for item in store.state.items if item.template_id == WINE and item.expire_time > now[0])
        self.assertEqual(result(use(fresh.position, 6)), 0)
        self.assertEqual(store.state.identity['activities']['vitality_items']['counts']['29']['week_count'], 1)
        self.assertEqual(store.state.wallets['shenbing_soul'], 15)

        reward = next(item for item in store.state.items if item.template_id == SOUL_ITEM)
        self.assertEqual(result(use(reward.position, 7)), 0, base.events[-6:])
        self.assertEqual(store.state.wallets['shenbing_soul'], 16)
        box = next(item for item in store.state.items if item.template_id == GIFT)
        self.assertEqual(result(use(box.position, 8)), 0)
        self.assertTrue(any(item.template_id == 150263 for item in store.state.items))

        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, Offer('test.old.wine', LEGACY_WINE, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        mall._restore()
        legacy = next(item for item in store.state.items if item.template_id == LEGACY_WINE)
        before_xiuwei = store.state.wallets['xiuwei']
        before_soul = sum(i.count for i in store.state.items if i.template_id == SOUL_ITEM)
        before_box = sum(i.count for i in store.state.items if i.template_id == GIFT)
        self.assertEqual(result(use(legacy.position, 9)), 0)
        self.assertEqual(store.state.wallets['xiuwei'], before_xiuwei + 30000)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == SOUL_ITEM), before_soul + 4)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == GIFT), before_box + 1)
        self.assertEqual(coordinator.social.wine_scores(home['id']), {actor: 10})
        self.assertEqual(result(use(legacy.position, 9)), 0)
        cold = PurchaseStore(store.path, actor, store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        self.assertEqual(cold.state.social['wine_scores'], {f"{home['id']:016x}": 10})

        from native_role_store import save_roles
        from native_world_npcs import npc_actor_id
        from role_appearance_store import store_path
        peer = dict(role, actor_id=actor + 1, name='醉侠积分队友')
        other = PurchaseStore(store_path(base.root, peer['actor_id']), peer['actor_id'], store.policies,
                              wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        other.state.social.update(alliance_id=5, family_id=home['id'], joined_at=int(now[0]))
        other.state.social['wine_scores'][f"{home['id']:016x}"] = 7
        other._commit(other.state)
        save_roles(base.root / 'offline_roles.json', [role, peer])
        self.assertEqual(coordinator.social.wine_scores(home['id']), {actor: 10, peer['actor_id']: 7})
        base.terrain.pos = (72796, 151533, 1000, 0)
        coordinator.poll_replies()
        query = coordinator.npcs.pending
        _, scene, points = next(row for row in base.terrain.calls if row[0] == query)
        base.terrain.results[query] = dict(scene=scene, points=[dict(**p, ok=True, physical_z=1000, wire_z=500, z_factor=2) for p in points])
        coordinator.poll_replies()
        npc = npc_actor_id(250014, 493)
        self.assertIn(npc, coordinator.npcs.visible)
        reply = coordinator.handle_request(0xcdc, request(0xcdc, actor, struct.pack('>Q', npc)))
        self.assertIn(0xce5, [int.from_bytes(p[4:8], 'big') for p in reply])
        score = '邹霆：你的醉侠积分为 10 点，本帮累计 17 点。'.encode('utf-8')
        self.assertTrue(any(score in p for p in reply))
