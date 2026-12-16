"""祈年、红叶通过真实会话开盒和冷登录，状态仅写系统临时目录。"""
from copy import deepcopy
import unittest

from analysis.codex_takeover.static import test_career_session_integration as flow
from static import test_native_gifts as gift_wire
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles


class ProbabilityGiftSessionTests(unittest.TestCase):
    def test_qinian_999_voucher_redemption_and_redleaf_replay_cold_login(self):
        base = flow.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role = dict(base.session.roles.roles[0], career=5, level=160)
        save_roles(base.root / "offline_roles.json", [role])
        session = base.fresh()
        base.login(session)
        base.select(session, role)
        self.addCleanup(session.close)
        mall = session.active[2]
        store = mall.store
        store.wall_clock = lambda: 1795857600
        clock = [100.]
        store.mono_clock = session.gifts.clock = lambda: clock[0]
        proposed = deepcopy(store.state)
        for source, count in ((2491497, 999), (1300045, 2)):
            offer = Offer("test.phase29." + str(source), source, count, "points", 0, 1)
            store._offer(offer)
            store._deliver(proposed, offer, 1)
        store._commit(proposed)
        mall._restore()
        before_wallets = dict(store.state.wallets)
        before_pity = deepcopy(store.state.gift_pity)

        def open_source(source, tick, batch=1):
            box, = [item for item in store.state.items if item.template_id == source]
            raw = gift_wire.request(tick=tick, slot=box.position, actor=role["actor_id"], batch=batch)
            packets = session.handle_request(0x3e80, raw)
            self.assertEqual(gift_wire.error(packets), 0)
            self.assertTrue(all(int.from_bytes(packet[:4], "big") == len(packet) for packet in packets))
            saved = store.path.read_bytes()
            session.gifts.randbelow = lambda n: self.fail("exact replay drew again")
            self.assertEqual(gift_wire.error(session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(store.path.read_bytes(), saved)

        session.gifts.randbelow = lambda n: 0
        open_source(2491497, 29001, 999)
        received = [item for item in store.state.items if item.template_id == 2491498]
        self.assertEqual(sum(item.count for item in received), 1998)
        self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 1 for item in received))
        open_source(2491498, 29004, 999)
        clock[0] += 1
        open_source(2491498, 29005, 999)
        self.assertFalse(any(item.template_id == 2491498 for item in store.state.items))
        self.assertEqual(store.state.wallets["bound_points"],
                         before_wallets.get("bound_points", 0) + 1998 * 588)
        session.gifts.randbelow = lambda n: 0
        open_source(1300045, 29002)
        material, = [item for item in store.state.items if item.template_id == 1080901]
        self.assertEqual((material.count, material.flags), (1, 1))
        proposed = deepcopy(store.state)
        proposed.shenbing["rows"][9] = dict(level=16, zhuhun=0,
            zhiliao={901: dict(level=16, timestamp=0)})
        store._commit(proposed)
        mall._restore()
        clock[0] += 1
        session.gifts.randbelow = lambda n: 0
        open_source(1300045, 29003)
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 1080901), 1)
        self.assertEqual(store.state.wallets, dict(before_wallets,
            bound_points=before_wallets.get("bound_points", 0) + 1998 * 588,
            shenbing_soul=before_wallets.get("shenbing_soul", 0) + 25))
        self.assertEqual(store.state.gift_pity, before_pity)
        self.assertFalse(any(item.template_id in (2491497, 1300045) for item in store.state.items))
        expected = deepcopy(store.state)
        session.close()
        cold = base.fresh()
        base.login(cold)
        base.select(cold, role)
        self.addCleanup(cold.close)
        restored = cold.active[2].store.state
        self.assertEqual(restored.wallets, expected.wallets)
        self.assertEqual(restored.gift_pity, expected.gift_pity)
        self.assertEqual(restored.shenbing, expected.shenbing)
        self.assertEqual(restored.receipts, expected.receipts)
        self.assertEqual(sorted(restored.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))
