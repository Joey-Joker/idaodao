"""真实 Owner 的普通回执结束边界；只用轻量 Registry/Entry/Store/socket 夹具。"""
import copy
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]
import test_fashion_youyu_cast as fixture
from fashion_youyu_cast import Owner
from fashion_youyu_effects import SOLO, material, validate_owner
from native_item_effects import ItemEffects, build_power_sync
from native_local_server import wire
from native_power4 import Power4Ticker, original_spec


class OrdinaryPublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.YouyuCastTests.setUpClass()

    def setUp(self):
        self.f = fixture.YouyuCastTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.owner = self.f.a
        self.manager = self.f.casts
        self.token = self.owner.lease.token
        for owner in (self.f.a, self.f.b):
            self.assertIs(type(owner.tx), Owner)

            def context(owner=owner):
                return dict(self.f.context(owner),
                            powers=dict(owner.speed_owner.store.state.powers),
                            original_native_is_air=False)

            owner.call(lambda owner=owner, context=context:
                       setattr(owner.tx.tx, 'context', context))
            self.assertTrue(owner.call(owner.tx.publish_current))

    def power4(self):
        owner = self.owner
        store = owner.speed_owner.store
        maximum, restore = original_spec(owner.e.profile)
        self.assertGreater(restore, 0)

        def configure():
            owner.e.effect = ItemEffects(owner.actor, powers=store.state.powers,
                                         clock=lambda: self.f.now)
            return Power4Ticker(store, owner.e.effect, lambda: owner.e.profile,
                                lambda: dict(actor=owner.actor, map_id=owner.current.scope[1],
                                             scene=owner.current.scope[2], instance=0),
                                clock=lambda: self.f.now)

        ticker = owner.call(configure)
        self.assertEqual(store.state.powers[4], (0, maximum))
        self.assertTrue(owner.call(owner.tx.publish_current))
        before = self.manager.snapshots[self.token]
        self.assertEqual(owner.call(ticker.poll), [])
        self.f.now += 1
        return ticker, before, (min(maximum, restore), maximum)

    def solo_replies(self, owner):
        e = owner.e
        context = dict(owner.tx.tx.context(), literal_book_root=SOLO)
        state = e.fresh_state(context['scope'])
        row = dict(copy.deepcopy(material()['raw_skills'][str(SOLO)]),
                   literal_book_source=True)
        packets = []
        e.check(row, state, context)
        e.operations(row, 'LogicFunc', state, context, packets)
        e.state = state
        e.scope = context['scope']
        return packets

    def send(self, packet):
        owner = self.owner
        owner.call(lambda: owner.server.sendall(wire(packet)))
        self.assertEqual(owner.receive(), bytes(packet))
        owner.call(lambda: owner.tx.response_sent(owner.server, packet))

    def drain(self, factory):
        owner = self.owner
        replies = owner.tx.ordinary_replies(factory)
        packets = []
        while True:
            packet = owner.call(lambda: next(replies, None))
            if packet is None:
                return packets
            packets.append(packet)
            self.send(packet)

    def assert_pending(self, before):
        with self.f.registry.lock:
            self.assertIs(self.manager.snapshots[self.token], before)
            self.assertIn(self.token, self.manager.transactions.reply_busy)
        self.assertFalse(self.owner.call(lambda: self.owner.tx.can_dispatch))

    def test_completed_power4_tick_republishes_latest_snapshot(self):
        owner = self.owner
        ticker, before, expected = self.power4()
        packets = self.drain(ticker.poll)
        self.assertEqual(packets, [build_power_sync(owner.actor, {4: expected})])
        self.assertEqual(owner.speed_owner.store.state.powers[4], expected)
        self.assertEqual(owner.e.effect.powers[4], expected)
        receipt = owner.speed_owner.store._resource_tick_receipts[-1]
        self.assertIs(receipt.producer, ticker)
        self.assertEqual((receipt.before.powers[4], receipt.after.powers[4]),
                         (before.context['powers'][4], expected))
        self.assertNotIn(self.token, self.manager.transactions.reply_busy)
        latest = self.manager.snapshots[self.token]
        self.assertEqual(latest.context['powers'][4], expected,
                         'Ordinary completion exposed an idle lease with stale Power4')
        self.assertIsNot(latest, before)
        self.assertEqual(dict(self.f.service._view(owner.lease).powers)[4], expected)
        self.assertEqual(before.context['powers'][4], (0, expected[1]))
        self.assertTrue(owner.call(lambda: validate_owner(latest, owner.e, owner.tx.tx.context())))

    def test_completed_entry_update_republishes_latest_snapshot(self):
        owner = self.owner
        before = self.manager.snapshots[self.token]
        packets = self.drain(lambda: self.solo_replies(owner))
        self.assertTrue(packets)
        buff = owner.e.state['buffs'][str(owner.actor)]['401273']
        self.assertEqual(buff['source'], owner.actor)
        self.assertNotEqual(owner.e.state, before.before)
        self.assertNotIn(self.token, self.manager.transactions.reply_busy)
        latest = self.manager.snapshots[self.token]
        self.assertEqual(latest.before, owner.e.state,
                         'Ordinary completion exposed an idle lease with stale Entry state')
        self.assertEqual(latest.serial, owner.e.serial)
        self.assertIsNot(latest, before)
        self.assertIn(401273, {row.id for row in self.f.service._view(owner.lease).buffs})
        self.assertTrue(owner.call(lambda: validate_owner(latest, owner.e, owner.tx.tx.context())))

    def test_partial_batch_keeps_original_snapshot_and_lease_busy(self):
        owner = self.owner
        ticker, before, expected = self.power4()

        def ordinary():
            yield from ticker.poll()
            yield from self.solo_replies(owner)

        replies = owner.tx.ordinary_replies(ordinary)
        first = owner.call(lambda: next(replies))
        self.assertEqual(first, build_power_sync(owner.actor, {4: expected}))
        self.assert_pending(before)
        self.send(first)
        self.assert_pending(before)
        second = owner.call(lambda: next(replies))
        self.assertEqual(int.from_bytes(second[4:8], 'big'), 0x161)
        self.assertIn('401273', owner.e.state['buffs'][str(owner.actor)])
        self.assertNotEqual(owner.e.state, before.before)
        self.assertEqual(before.context['powers'][4], (0, expected[1]))
        self.assert_pending(before)

    def test_unsent_reply_prevents_completion_publication_and_busy_release(self):
        owner = self.owner
        ticker, before, expected = self.power4()
        replies = owner.tx.ordinary_replies(ticker.poll)
        packet = owner.call(lambda: next(replies))
        self.assertEqual(owner.speed_owner.store.state.powers[4], expected)
        self.assertEqual(owner.call(lambda: list(replies)), [])
        self.assert_pending(before)
        # 实际写完 socket 也不能代替 response_sent 的所属回执。
        owner.call(lambda: owner.server.sendall(wire(packet)))
        self.assertEqual(owner.receive(), packet)
        self.assertEqual(owner.call(lambda: list(owner.tx.ordinary_replies(ticker.poll))), [])
        self.assert_pending(before)
        owner.call(lambda: owner.tx.response_sent(owner.server, packet))
        # 回执已交付，但普通迭代器尚未耗尽，仍不能变成可预留 lease。
        self.assert_pending(before)
        self.assertEqual(before.context['powers'][4], (0, expected[1]))

    def test_closed_owner_does_not_republish_at_ordinary_completion(self):
        owner = self.owner

        def ordinary():
            yield from self.solo_replies(owner)
            owner.tx.close('ordinary generator closed owner')

        self.assertTrue(self.drain(ordinary))
        self.assertTrue(owner.tx.closed)
        self.assertNotIn(self.token, self.manager.snapshots)
        self.assertNotIn(self.token, self.manager.transactions.reply_busy)
        self.assertNotIn(self.token, self.f.service.views)
        state = copy.deepcopy(owner.e.state)
        self.assertEqual(owner.call(lambda: list(owner.tx.ordinary_replies(
            lambda: self.solo_replies(owner)))), [])
        self.assertNotIn(self.token, self.manager.snapshots)
        self.assertEqual(owner.e.state, state)

    def test_transaction_blocked_owners_do_not_publish_or_run_ordinary_work(self):
        self.f.cast()
        for owner in (self.f.a, self.f.b):
            with self.subTest(actor=owner.actor):
                token = owner.lease.token
                before = self.manager.snapshots[token]
                state = owner.e.state
                serial = owner.e.serial
                self.assertIn(token, self.manager.transactions.reserved)
                self.assertTrue(owner.call(lambda: owner.tx.blocked))
                self.assertEqual(owner.call(lambda: list(owner.tx.ordinary_replies(
                    lambda: self.solo_replies(owner)))), [])
                self.assertIs(self.manager.snapshots[token], before)
                self.assertIs(owner.e.state, state)
                self.assertEqual(owner.e.serial, serial)
                self.assertNotIn(token, self.manager.transactions.reply_busy)


if __name__ == '__main__':
    unittest.main()
