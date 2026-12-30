"""Local progressive stone gifts through a real session and cold login."""
from copy import deepcopy
import unittest

from analysis.codex_takeover.static import test_career_session_integration as flow
from static import test_native_gifts as gift_wire
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles
from offline_gift_probability import COUNTER_KEYS


class StoneSessionTests(unittest.TestCase):
    def test_twenty_openings_replay_and_cold_login_for_three_sources(self):
        base = flow.CareerSessionTests()
        base.setUp()
        self.addCleanup(base.tearDown)
        role = dict(base.session.roles.roles[0], career=5, level=160)
        save_roles(base.root / 'offline_roles.json', [role])
        session = base.fresh()
        base.login(session)
        base.select(session, role)
        self.addCleanup(session.close)
        mall = session.active[2]
        store = mall.store
        store.wall_clock = lambda: 1795857600
        store.mono_clock = session.gifts.clock = lambda: 100.
        session.gifts.randbelow = lambda n: n - 1
        sources = ((19231, 19301), (19232, 19302), (19724, 19303))
        proposed = deepcopy(store.state)
        for source, _ in sources:
            offer = Offer('test.stone.' + str(source), source, 20, 'points', 0, 0)
            store._offer(offer)
            store._deliver(proposed, offer, 1)
        store._commit(proposed)
        mall._restore()
        wallets = dict(store.state.wallets)
        for index, (source, reward) in enumerate(sources):
            with self.subTest(source=source):
                previous = deepcopy(store.state.gift_pity)
                for opening in range(1, 21):
                    box, = [item for item in store.state.items if item.template_id == source]
                    raw = gift_wire.request(tick=28000 + index * 20 + opening,
                                            slot=box.position, actor=role['actor_id'])
                    self.assertEqual(gift_wire.error(session.handle_request(0x3e80, raw)), 0)
                    expected = [opening, 0] if opening < 20 else [0, 1]
                    self.assertEqual(store.state.gift_pity, dict(previous, **{COUNTER_KEYS[source]: expected}))
                    received = [item for item in store.state.items if item.template_id == reward]
                    self.assertEqual(sum(item.count for item in received), opening if opening < 20 else 24)
                    self.assertTrue(all(isinstance(item, NormalItem) and item.flags == 0 for item in received))
                self.assertFalse(any(item.template_id == source for item in store.state.items))
                saved = store.path.read_bytes()
                session.gifts.randbelow = lambda n: self.fail('exact replay drew again')
                self.assertEqual(gift_wire.error(session.handle_request(0x3e80, raw)), 0)
                self.assertEqual(store.path.read_bytes(), saved)
                session.gifts.randbelow = lambda n: n - 1
        self.assertEqual(store.state.wallets, wallets)
        expected = deepcopy(store.state)
        session.close()
        cold = base.fresh()
        base.login(cold)
        base.select(cold, role)
        self.addCleanup(cold.close)
        restored = cold.active[2].store.state
        self.assertEqual(restored.gift_pity, expected.gift_pity)
        self.assertEqual(restored.wallets, expected.wallets)
        self.assertEqual(restored.receipts, expected.receipts)
        self.assertEqual(sorted(restored.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))
