"""心助补给包原19分支与现有师妹消费链；全部使用临时档。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

import child_adoption
import child_care
import child_protocol as protocol
import gift_cached_random_rules as cached
from gift_catalog import load_catalog
from native_children import NativeChildren
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
from static import test_native_gifts as wire
from static import test_phase32_cached_session as sessions

SOURCE = 2490733
BASELINE = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase41_baseline_20261130.json'
WEIGHTS = (682, 800, 300, 300, 200, 200) + (350, 900) * 4 + (3,) * 5
LOWER = tuple(sum(WEIGHTS[:index]) for index in range(19))
BOOKS = {14: (1083301, 30101), 15: (1083302, 30201),
         17: (1083304, 30401), 18: (1083305, 30501)}


def child_request(mid, tick, *values):
    body = struct.pack('>' + 'i' * len(values), *values)
    return struct.pack('>IIQQI', 28 + len(body), mid, tick, wire.ACTOR, mid) + body


def ack(test, packets, mid, expected=0):
    response, = [packet for packet in packets if wire.op(packet) == mid]
    test.assertEqual(struct.unpack_from('>i', response, 13 if mid == 0x3e81 else 12)[0], expected)
    return response


class XinzhuSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.runtime = load_catalog()
        cls.rule = cls.runtime['items'][str(SOURCE)]
        cls.original = json.loads(BASELINE.read_bytes())
        cls.choices = cls.rule['cached_pools'][0]['groups'][0]['choices']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase41-xinzhu-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.wall = [1800000000.]
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog, self.case.gifts = self.catalog, self.runtime
        self.role = dict(wire.ROLE, level=160)
        self.enterContext(patch('native_mall.PurchaseStore',
            partial(PurchaseStore, wall_clock=lambda: self.wall[0])))

    def prepare(self, label, count=1, flags=1, child=False, fillers=()):
        self.case.root = self.root / label
        self.case.root.mkdir()
        mall = self.case.attach([*fillers, NormalItem(SOURCE, 5, count, 7, flags=flags)])
        proposed = deepcopy(mall.store.state)
        if child:
            owned = child_adoption.new_child(dict(name='心助师妹', nickname='师兄', trend=3, powers=[6, 9]),
                slot=1, rid=0x100000020041, now=int(self.wall[0]), career=5)
            owned['powers'][10] = [50, 400]
            proposed.children['children'] = [owned]
            child_care.settle(proposed.children, int(self.wall[0]))
        proposed.wallets.update(silver=1000000, qingmei_tokens=0)
        mall.store._commit(proposed)
        mall._restore()
        return mall, self.case.handler_for(mall, self.role), NativeChildren(
            mall, self.role, lambda event, **details: self.case.events.append((event, details)))

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def stock(self, mall, template):
        return sum(item.count for item in mall.store.state.items if item.template_id == template)

    def open(self, mall, gifts, index, tick):
        self.case.now[0] += .25
        owned, = [item for item in mall.store.state.items if item.template_id == SOURCE]
        raw = wire.request(tick=tick, slot=owned.position, batch=1)
        with patch.object(gifts, 'randbelow', return_value=LOWER[index]) as draw:
            ack(self, gifts.handle_request(0x3e80, raw), 0x3e81)
        draw.assert_called_once_with(7497)
        return raw

    def use(self, mall, gifts, template, tick, batch=1, status=0):
        item, = [item for item in mall.store.state.items if item.template_id == template]
        raw = wire.request(tick=tick, slot=item.position, batch=batch)
        ack(self, gifts.handle_request(0x3e80, raw), 0x3e81, status)
        return raw

    def replays(self, mall, gifts, children, uses, actions=()):
        before = self.snapshot(mall)
        with patch.object(mall.store, '_commit', side_effect=AssertionError('重放不得再次保存')), patch.object(
                gifts, 'randbelow', side_effect=AssertionError('重放不得再次开包')), patch(
                'native_children.randbelow', side_effect=AssertionError('重放不得重复抽取')):
            for raw in uses:
                ack(self, gifts.handle_request(0x3e80, raw), 0x3e81)
            for mid, raw, response in actions:
                ack(self, children.handle_request(mid, raw), response)
        self.assertEqual(self.snapshot(mall), before)

    def cold_replays(self, mall, uses, actions=()):
        expected = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        loaded = self.case.attach()
        normalize = lambda state: replace(state, items=sorted(state.items, key=lambda item: item.guid))
        self.assertEqual(normalize(loaded.store.state), normalize(expected))
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.replays(loaded, self.case.handler_for(loaded, self.role),
            NativeChildren(loaded, self.role, lambda *args, **kwargs: None), uses, actions)

    def test_exact_original_rule_all7497_tickets_and_resource_identity(self):
        self.assertEqual(self.rule, self.original['expected_rule'])
        self.assertEqual((self.rule['script'], self.rule['min_level'], self.rule['max_level'],
                          self.rule['batch_max'], self.rule['cooldown_ms'], self.rule['binding']),
                         ('LuaActorUseRandomBox(9928);', 1, 0, 1, 200, 2))
        self.assertEqual(tuple(choice['weight'] for choice in self.choices), WEIGHTS)
        before = deepcopy(self.rule)
        for index, choice in enumerate(self.choices):
            for ticket in range(LOWER[index], LOWER[index] + WEIGHTS[index]):
                planned, outcomes = cached.draw_cached(self.rule, lambda upper, value=ticket: value)
                self.assertEqual(planned, [(choice['grants'][0], 1)])
                self.assertEqual(outcomes, [dict(pool_id=9928, parcel_index=0, group_index=0, item_index=index)])
        self.assertEqual(self.rule, before)
        for name, digest in self.original['resource_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)

    def test_registration_requires_exact_semicolon_and_source_limits(self):
        path = ROOT / 'static/gifts/item_gift_rows.json'
        original_rows = json.loads(path.read_bytes())
        read_bytes = Path.read_bytes
        for field, value in (('other_effect', 'LuaActorUseRandomBox(9928)'),
                             ('min_level', 0), ('cooldown', 0), ('batch_max', 2)):
            changed = deepcopy(original_rows)
            changed['items'][str(SOURCE)][field] = value
            def read(target):
                return json.dumps(changed).encode() if target == path else read_bytes(target)
            with self.subTest(field=field), patch.object(Path, 'read_bytes', read):
                with self.assertRaisesRegex(ValueError, 'Original client box use limits changed: 2490733'):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))

    def test_all19_branches_both_source_flags_deliver_and_hot_cold_replay(self):
        expected = Counter()
        for choice in self.choices:
            grant, = choice['grants']
            expected[grant['template_id']] += grant['count']
        for flags in (0, 1):
            mall, gifts, children = self.prepare(f'branches-{flags}', count=19, flags=flags)
            uses = [self.open(mall, gifts, index, 100 + index) for index in range(19)]
            actual = Counter()
            for item in mall.store.state.items:
                actual[item.template_id] += item.count
                self.assertEqual(item.flags, 1)
            self.assertEqual(actual, expected)
            self.assertEqual(len(mall.store.state.receipts), 19)
            self.replays(mall, gifts, children, uses)
            self.cold_replays(mall, uses)

    def test_level_batch_and_exact200ms_boundary(self):
        mall, gifts, _ = self.prepare('limits', count=3)
        gifts.role = dict(self.role, level=0)
        before = self.snapshot(mall)
        ack(self, gifts.handle_request(0x3e80, wire.request(batch=1)), 0x3e81, -120008)
        self.assertEqual(self.snapshot(mall), before)
        gifts.role = dict(self.role, level=1)
        self.open(mall, gifts, 0, 1)
        before = self.snapshot(mall)
        ready = mall.store.state.gift_ready_at[SOURCE]
        with patch.object(gifts, 'randbelow', side_effect=AssertionError('前置拒绝不得随机')):
            ack(self, gifts.handle_request(0x3e80, wire.request(tick=2, batch=2)), 0x3e81, -120008)
            self.case.now[0] = ready - .000001
            ack(self, gifts.handle_request(0x3e80, wire.request(tick=2, batch=1)), 0x3e81, -120008)
        self.assertEqual(self.snapshot(mall), before)
        self.case.now[0] = ready
        with patch.object(gifts, 'randbelow', return_value=0):
            ack(self, gifts.handle_request(0x3e80, wire.request(tick=2, batch=1)), 0x3e81)

    def test_full_bag_rejects_and_last_source_releases_two_page_slot(self):
        fillers = [NormalItem(2002018, 100 + i, 9999, i) for i in range(32) if i != 7]
        mall, gifts, _ = self.prepare('full', count=2, fillers=fillers)
        before = self.snapshot(mall)
        with patch.object(gifts, 'randbelow', return_value=LOWER[6]):
            ack(self, gifts.handle_request(0x3e80, wire.request(batch=1)), 0x3e81, -120008)
        self.assertEqual(self.snapshot(mall), before)
        mall, gifts, _ = self.prepare('released', fillers=fillers)
        self.open(mall, gifts, 6, 1)
        page, = [item for item in mall.store.state.items if item.template_id == 1084301]
        self.assertEqual((page.count, page.flags, len(mall.store.state.items)), (2, 1, 32))

    def test_save_failure_discards_reward_then_identical_packet_can_redraw(self):
        mall, gifts, children = self.prepare('rollback')
        raw = wire.request(batch=1)
        before = self.snapshot(mall)
        with patch.object(gifts, 'randbelow', return_value=0), patch(
                'native_purchase_store._replace_purchase_bytes', side_effect=OSError('phase41 disk full')) as writer:
            ack(self, gifts.handle_request(0x3e80, raw), 0x3e81, -120008)
            writer.assert_called_once()
        self.assertEqual(self.snapshot(mall), before)
        self.assertIsNone(gifts.replay_request(raw))
        with patch.object(gifts, 'randbelow', return_value=7496) as draw:
            ack(self, gifts.handle_request(0x3e80, raw), 0x3e81)
        draw.assert_called_once_with(7497)
        reward, = mall.store.state.items
        self.assertEqual((reward.template_id, reward.count, reward.flags), (1083305, 1, 1))
        self.assertEqual(self.stock(mall, 2490736), 0)
        self.replays(mall, gifts, children, [raw])
        self.cold_replays(mall, [raw])

    def test_qingmei_child_box_level41_capacity_and_failed_commit_contracts(self):
        mall, gifts, children = self.prepare('qingmei', count=2)
        opened = self.open(mall, gifts, 0, 1)
        gifts.role = dict(self.role, level=40)
        before = self.snapshot(mall)
        self.use(mall, gifts, 2490736, 2, status=-120008)
        self.assertEqual(self.snapshot(mall), before)
        gifts.role = dict(self.role, level=41)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('phase41 token save failure')):
            failed = self.use(mall, gifts, 2490736, 2, status=-120008)
        self.assertEqual(self.snapshot(mall), before)
        used = self.use(mall, gifts, 2490736, 2)
        self.assertEqual(used, failed)
        self.assertEqual(mall.store.state.wallets['qingmei_tokens'], 100)
        self.replays(mall, gifts, children, [opened, used])
        self.cold_replays(mall, [opened, used])
        self.open(mall, gifts, 0, 3)
        proposed = deepcopy(mall.store.state)
        proposed.wallets['qingmei_tokens'] = 999901
        mall.store._commit(proposed)
        mall._restore()
        before = self.snapshot(mall)
        self.use(mall, gifts, 2490736, 4, status=-120008)
        self.assertEqual(self.snapshot(mall), before)

    def test_four_current_books_learn_and_duplicate_books_remain(self):
        for index, (book, skill) in BOOKS.items():
            mall, gifts, children = self.prepare(f'book-{book}', count=2, child=True)
            opened = self.open(mall, gifts, index, 1)
            used = self.use(mall, gifts, book, 2)
            self.assertIn([skill, 0, 0], mall.store.state.children['skills']['entries'])
            self.assertEqual(self.stock(mall, book), 0)
            self.replays(mall, gifts, children, [opened, used])
            self.cold_replays(mall, [opened, used])
            self.open(mall, gifts, index, 3)
            before = self.snapshot(mall)
            self.use(mall, gifts, book, 4, status=-120008)
            self.assertEqual(self.snapshot(mall), before)
            self.assertEqual(self.stock(mall, book), 1)

    def test_legacy_shang_book_keeps_existing_notice_and_is_never_consumed(self):
        mall, gifts, _ = self.prepare('legacy', child=True)
        self.open(mall, gifts, 16, 1)
        before = self.snapshot(mall)
        self.use(mall, gifts, 1083303, 2, status=-120008)
        self.assertEqual(self.snapshot(mall), before)
        self.assertEqual(self.stock(mall, 1083303), 1)
        self.assertFalse(any(entry[0] == 30301 for entry in mall.store.state.children['skills']['entries']))

    def test_eight_fragment_branches_convert_to_purple_essence_and_train_matching_skill(self):
        for offset, book_index in enumerate((14, 15, 17, 18)):
            book, skill = BOOKS[book_index]
            for fragment_index in (6 + offset * 2, 7 + offset * 2):
                mall, gifts, children = self.prepare(f'fragment-{fragment_index}', count=2, child=True)
                first = self.open(mall, gifts, book_index, 1)
                learned = self.use(mall, gifts, book, 2)
                second = self.open(mall, gifts, fragment_index, 3)
                grant, = self.choices[fragment_index]['grants']
                converted = self.use(mall, gifts, grant['template_id'], 4, batch=grant['count'])
                self.assertEqual(self.stock(mall, 1083002), grant['count'])
                wallet = mall.store.state.wallets['silver']
                raw = child_request(protocol.SKILL_UPGRADE_REQ, 5, skill, 1)
                with patch('native_children.randbelow', return_value=0) as draw:
                    ack(self, children.handle_request(protocol.SKILL_UPGRADE_REQ, raw), protocol.SKILL_UPGRADE_RSP)
                draw.assert_called_once_with(10000)
                self.assertEqual(self.stock(mall, 1083002), grant['count'] - 1)
                self.assertEqual(mall.store.state.wallets['silver'], wallet - 50000)
                self.assertIn([skill, 1, 0], mall.store.state.children['skills']['entries'])
                actions = [(protocol.SKILL_UPGRADE_REQ, raw, protocol.SKILL_UPGRADE_RSP)]
                self.replays(mall, gifts, children, [first, learned, second, converted], actions)
                self.cold_replays(mall, [first, learned, second, converted], actions)

    def test_tour_toy_and_pocket_money_are_given_once_with_native_weekly_state(self):
        for index, template, trust_gain, tour_gain in ((1, 1090111, 0, 1),
                                                     (4, 1090113, 10, 0), (5, 1090114, 20, 0)):
            mall, gifts, children = self.prepare(f'give-{template}', child=True)
            opened = self.open(mall, gifts, index, 1)
            owner = mall.store.state.children['children'][0]
            old_trust, old_tour = owner['powers'][10][0], owner['tour'][0]
            item, = [item for item in mall.store.state.items if item.template_id == template]
            raw = child_request(protocol.RAISE_REQ, 2, owner['index'], 2, item.position)
            ack(self, children.handle_request(protocol.RAISE_REQ, raw), protocol.RAISE_RSP)
            owner = mall.store.state.children['children'][0]
            self.assertEqual((owner['powers'][10][0], owner['tour'][0]),
                             (old_trust + trust_gain, old_tour + tour_gain))
            self.assertEqual(self.stock(mall, template), 0)
            actions = [(protocol.RAISE_REQ, raw, protocol.RAISE_RSP)]
            self.replays(mall, gifts, children, [opened], actions)
            self.cold_replays(mall, [opened], actions)

    def test_both_master_tickets_pay_for_real_lesson_schedule_and_replay(self):
        mall, gifts, children = self.prepare('masters', count=2, child=True)
        uses = [self.open(mall, gifts, 2, 1), self.open(mall, gifts, 3, 2)]
        owner = mall.store.state.children['children'][0]
        raw = child_request(protocol.LESSON_REQ, 3, owner['index'], 12, 11, 11, 2, 1, 1)
        with patch('native_children.randbelow', return_value=0):
            ack(self, children.handle_request(protocol.LESSON_REQ, raw), protocol.LESSON_RSP)
        self.assertEqual((self.stock(mall, 1090135), self.stock(mall, 1090136)), (0, 0))
        owner = mall.store.state.children['children'][0]
        self.assertEqual((owner['lesson']['cy_master'], owner['lesson']['wy_master']), (1, 1))
        self.assertEqual([row['id'] for row in owner['lesson']['cy']], [12, 11, 11])
        self.assertEqual([row['id'] for row in owner['lesson']['wy']], [2, 1, 1])
        actions = [(protocol.LESSON_REQ, raw, protocol.LESSON_RSP)]
        self.replays(mall, gifts, children, uses, actions)
        self.cold_replays(mall, uses, actions)


class XinzhuSessionTests(unittest.TestCase):
    setUp = sessions.CachedGiftSessionTests.setUp
    count = sessions.CachedGiftSessionTests.count
    assert_use_success = sessions.CachedGiftSessionTests.assert_use_success

    def test_real_session_all19_awards_conversion_learning_training_and_cold_login(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        source = Offer('fixture.phase41.owned', SOURCE, 1, 'points', 0, 1)
        self.store._offer(source)
        self.store._deliver(proposed, source, 19)
        proposed.children['children'] = [child_adoption.new_child(
            dict(name='心助师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020041, now=int(self.store.wall_clock()), career=5)]
        child_care.settle(proposed.children, int(self.store.wall_clock()))
        proposed.wallets.update(silver=1000000, qingmei_tokens=0)
        self.store._commit(proposed)
        self.mall._restore()
        uses = []
        for index in range(19):
            self.clock[0] += .25
            self.tick += 1
            owned, = [item for item in self.store.state.items if item.template_id == SOURCE]
            raw = wire.request(tick=self.tick, slot=owned.position, actor=self.role['actor_id'], batch=1)
            with patch.object(self.session.gifts, 'randbelow', return_value=LOWER[index]) as draw:
                self.assert_use_success(self.session.handle_request(0x3e80, raw))
            draw.assert_called_once_with(7497)
            uses.append(raw)
        self.assertEqual(self.count(SOURCE), 0)
        for template, batch in ((2490736, 1), (1083301, 1), (1084301, 3)):
            self.tick += 1
            item, = [item for item in self.store.state.items if item.template_id == template]
            raw = wire.request(tick=self.tick, slot=item.position, actor=self.role['actor_id'], batch=batch)
            self.assert_use_success(self.session.handle_request(0x3e80, raw))
            uses.append(raw)
        self.tick += 1
        body = struct.pack('>2i', 30101, 1)
        trained = struct.pack('>IIQQI', 28 + len(body), protocol.SKILL_UPGRADE_REQ,
                              self.tick, self.role['actor_id'], protocol.SKILL_UPGRADE_REQ) + body
        with patch('native_children.randbelow', return_value=0):
            ack(self, self.session.handle_request(protocol.SKILL_UPGRADE_REQ, trained), protocol.SKILL_UPGRADE_RSP)
        self.assertEqual((self.count(1083002), self.count(1083303)), (2, 1))
        self.assertEqual(self.store.state.wallets['qingmei_tokens'], 100)
        self.assertEqual(self.store.state.wallets['silver'], 950000)
        self.assertIn([30101, 1, 0], self.store.state.children['skills']['entries'])
        expected = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(self.session.gifts, 'randbelow', side_effect=AssertionError('旧包不得重抽')), patch(
                'native_children.randbelow', side_effect=AssertionError('旧包不得重新修炼')):
            for raw in uses:
                self.assert_use_success(self.session.handle_request(0x3e80, raw))
            ack(self, self.session.handle_request(protocol.SKILL_UPGRADE_REQ, trained), protocol.SKILL_UPGRADE_RSP)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        for field in ('wallets', 'receipts', 'children', 'cultivation_history'):
            self.assertEqual(getattr(self.store.state, field), getattr(expected, field))
        self.assertEqual(sorted(self.store.state.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))


if __name__ == '__main__':
    unittest.main()
