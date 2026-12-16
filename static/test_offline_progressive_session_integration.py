"""Three approved local-odds gifts through the real session and cold login."""
from copy import deepcopy
import struct
import unittest

from analysis.codex_takeover.static import test_career_session_integration as flow
from static import test_native_gifts as gift_wire, test_native_mall as mall_wire
from native_role_store import save_roles
from offline_gift_probability import COUNTER_KEYS


class ProgressiveSessionTests(unittest.TestCase):
    def test_buy_open_exact_replay_and_cold_login_for_three_sources(self):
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
        actor = role['actor_id']
        orders = ((9684, 2491252, 660, 1), (10631, 2491253, 980, 0), (9388, 1801419, 600, 0))
        for index, (sku, template, price, currency) in enumerate(orders):
            with self.subTest(product=sku):
                key = 'bound_points' if currency else 'points'
                balance = store.state.wallets[key]
                purchase = mall_wire.request([(sku, 1, price, currency)], tick=810 + index * 2, actor=actor)
                replies = session.handle_request(0x3a6b, purchase)
                result = next(p for p in replies if flow.op(p) == 0x3a6c)
                self.assertEqual(struct.unpack_from('>i', result, 12), (0,))
                self.assertEqual(store.state.wallets[key], balance - price)
                box, = [item for item in store.state.items if item.template_id == template]
                opening = gift_wire.request(tick=811 + index * 2, slot=box.position, actor=actor)
                self.assertEqual(gift_wire.error(session.handle_request(0x3e80, opening)), 0)
                self.assertFalse(any(item.template_id == template for item in store.state.items))
                self.assertEqual(store.state.gift_pity[COUNTER_KEYS[template]], [1, 0])
                self.assertTrue(any(event[0] == ('gift_opened',) and event[1]['template_id'] == template
                                    and event[1]['rewards'] for event in base.events))
                saved = store.path.read_bytes()
                session.gifts.randbelow = lambda n: self.fail('exact replay drew again')
                self.assertEqual(gift_wire.error(session.handle_request(0x3e80, opening)), 0)
                replies = session.handle_request(0x3a6b, purchase)
                self.assertEqual(struct.unpack_from('>i', next(p for p in replies if flow.op(p) == 0x3a6c), 12), (0,))
                self.assertEqual(store.path.read_bytes(), saved)
                session.gifts.randbelow = lambda n: n - 1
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

