"""商城心法书、普通残页与洞见实例边界；全部使用临时角色存档。"""
import copy
from dataclasses import asdict
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_items import Inventory, NormalItem
from native_item_effects import ItemEffects
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseError
import native_canpian
import xinfa_exchange
import xinfa_fragment_item as fragment
from xinfa_items import book_rules, quote_learn_item

ACTOR = 281475032260659


def use(slot=0, flow=1, *, action=3, container=2, batch=0, reward=0,
        target_type=0, target=None, slots=(), amounts=()):
    if target is None:
        target = bytes({0: 4, 1: 8}[target_type])
    body = struct.pack('>BBHB', action, container, slot, target_type) + target
    body += struct.pack('>HHH', batch, reward, len(slots))
    body += struct.pack('>' + str(len(slots)) + 'H', *slots)
    body += struct.pack('>' + str(len(amounts)) + 'H', *amounts) + struct.pack('>i', 7)
    return struct.pack('>IIQQI', 28 + len(body), 0x3e80, flow, ACTOR, 0x3e80) + body


def result(replies):
    packet = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x3e81)
    return struct.unpack_from('>i', packet, 13)[0]


class XinfaRulesTests(unittest.TestCase):
    def test_all_42_books_collect_once_at_original_level(self):
        for tid, rule in book_rules().items():
            with self.subTest(template=tid):
                progress = {'page_names': ['心法一']}
                before = copy.deepcopy(progress)
                plan = quote_learn_item({'level': rule['min_level']}, progress, tid)
                self.assertEqual(progress, before)
                self.assertEqual(plan['materials'], [{'template_id': tid, 'count': 1}])
                self.assertEqual(plan['grants'], [])
                self.assertEqual(plan['progress']['bag']['0'], dict(
                    id=rule['xinfa_id'], exp=0, level=0, cycle=0, primary=[0]*8))
                with self.assertRaises(ValueError):
                    quote_learn_item({'level': rule['min_level']-1}, progress, tid)
                with self.assertRaises(ValueError):
                    quote_learn_item({'level': rule['min_level']}, plan['progress'], tid)
        self.assertEqual(len(book_rules()), 42)

    def test_full_100_slot_book_bag_rejects_without_mutating(self):
        progress = {'bag': {str(i): {'id': -i-1} for i in range(100)}}
        before = copy.deepcopy(progress)
        with self.assertRaisesRegex(ValueError, '背包已满'):
            quote_learn_item({'level': 130}, progress, 6304)
        self.assertEqual(progress, before)
        del progress['bag']['37']
        plan = quote_learn_item({'level': 130}, progress, 6304)
        self.assertEqual(plan['progress']['bag']['37']['id'], 501)

    def test_normal_fragments_are_not_learnable_books(self):
        with self.assertRaisesRegex(ValueError, '未核验'):
            quote_learn_item({'level': 130}, {}, 16304)

    def test_fragment_rejects_exact_level_threshold(self):
        row = dict(fragment.initial(450021001), exp=300000)
        with self.assertRaises(ValueError):
            fragment.validate_item(450021001, row)

    def test_fragment_rejects_nonzero_exp_at_max(self):
        primes = [r for r in fragment._catalog()['prime'].values()
                  if int(r['nItemID']) == 450021001]
        prime = max(primes, key=lambda r: int(r['nLevel']))
        row = dict(exp=1, prime_attr_id=int(prime['nAttrID']), sub_attr_ids=[], teji_attr_ids=[])
        with self.assertRaises(ValueError):
            fragment.validate_item(450021001, row)

    def test_all_original_template_level_exp_boundaries(self):
        catalog = native_canpian._catalog()
        for tid in fragment._catalog()['first']:
            quality = 'ITEM_QUALITY_' + str(native_canpian._quality({'template_id': tid}, catalog))
            primes = [r for r in catalog['prime'].values() if int(r['nItemID']) == tid]
            maximum = max(int(r['nLevel']) for r in primes)
            for prime in primes:
                level = int(prime['nLevel'])
                bound = int(catalog['levels'][(quality, level)]['nExpLimit']) if level < maximum else 1
                with self.subTest(template=tid, level=level):
                    row = dict(exp=bound-1, prime_attr_id=int(prime['nAttrID']),
                               sub_attr_ids=[], teji_attr_ids=[])
                    self.assertEqual(fragment.validate_item(tid, row), row)
                    row['exp'] = bound
                    with self.assertRaises(ValueError):
                        fragment.validate_item(tid, row)

    def test_invalid_fragment_cannot_inflate_recycle_rewards(self):
        item = NormalItem(450021001, 700, 1, 0, subtype=13,
                          xinfa_fragment=dict(fragment.initial(450021001), exp=2**31-1))
        role = dict(inventory=[asdict(item)], xinfa_fragments=[])
        before = copy.deepcopy(role)
        with self.assertRaises(ValueError):
            native_canpian.quote(role, {}, dict(mid=0x436c, positions=[
                dict(container=2, position=0)]), 1000)
        self.assertEqual(role, before)


class XinfaTemporaryStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='mall_xinfa_five_agents_')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'temporary_role.json'
        self.events = []
        self.open()
        self.seed([NormalItem(6304, 700, 1, 0, flags=1), NormalItem(6304, 701, 1, 1)])

    def open(self, nonce='xinfa-five-agents'):
        effects = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, save_path=self.path, bag=Inventory([], (), effects),
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, nonce, lambda *a, **kw: None, catalog=self.catalog)
        self.engine = Cultivation(self.mall, dict(actor_id=ACTOR, career=5, level=130), nonce,
            lambda *a, **kw: self.events.append((a, kw)), adapters=adapters())

    def seed(self, items, *, xinfa=None):
        draft = copy.deepcopy(self.mall.store.state)
        draft.items = items
        if xinfa is not None:
            draft.cultivation['xinfa'] = xinfa
        self.mall.store._commit(draft)
        self.mall._restore()

    def test_clicked_book_retry_reload_and_duplicate_never_consume_other_stack(self):
        request = use()
        self.assertEqual(result(self.engine.handle_request(0x3e80, request)), 0)
        self.assertEqual([i.guid for i in self.mall.store.state.items], [701])
        saved = self.mall.store.path.read_bytes()
        self.assertEqual(result(self.engine.handle_request(0x3e80, request)), 0)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        expected = copy.deepcopy(self.mall.store.state.cultivation['xinfa'])
        self.open()
        self.assertEqual(self.mall.store.state.cultivation['xinfa'], expected)
        self.assertEqual(result(self.engine.handle_request(0x3e80, request)), 0)
        self.assertNotEqual(result(self.engine.handle_request(0x3e80, use(1, 2))), 0)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.open('fresh-login')
        self.assertNotEqual(result(self.engine.handle_request(0x3e80, use(1, 3))), 0)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_book_bad_counts_targets_rewards_and_selection_never_write(self):
        saved = self.mall.store.path.read_bytes()
        old = self.mall.store.state
        cases = [dict(batch=2), dict(batch=65535), dict(reward=1), dict(target_type=1),
                 dict(target=b'\0\0\0\1'), dict(slots=(0,), amounts=(1,)),
                 dict(action=7), dict(action=8)]
        for flow, changes in enumerate(cases, 10):
            with self.subTest(changes=changes):
                replies = self.engine.handle_request(0x3e80, use(flow=flow, **changes))
                self.assertNotEqual(result(replies), 0)
                self.assertIs(self.mall.store.state, old)
                self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_book_write_failure_rolls_back_and_same_request_retries_once(self):
        saved = self.mall.store.path.read_bytes()
        old = self.mall.store.state
        with patch('native_purchase_store.os.replace', side_effect=OSError('temporary xinfa disk failure')):
            replies = self.engine.handle_request(0x3e80, use())
        self.assertNotEqual(result(replies), 0)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (0x459a, 0x3e84) for p in replies))
        self.assertIs(self.mall.store.state, old)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(result(self.engine.handle_request(0x3e80, use())), 0)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 1)

    def test_invalid_fragment_never_enters_persistent_inventory(self):
        saved = self.mall.store.path.read_bytes()
        old = self.mall.store.state
        item = NormalItem(450021001, 800, 1, 0, subtype=13,
                          xinfa_fragment=dict(fragment.initial(450021001), exp=2**31-1))
        draft = copy.deepcopy(old)
        draft.items = [item]
        with self.assertRaises(PurchaseError):
            self.mall.store._commit(draft)
        self.assertIs(self.mall.store.state, old)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_valid_fragment_import_upgrade_recycle_retry_and_reload(self):
        item = NormalItem(450021001, 800, 1, 0, flags=1, subtype=13,
                          xinfa_fragment=fragment.initial(450021001))
        self.seed([item])
        draft = copy.deepcopy(self.mall.store.state)
        draft.wallets.update(xiuwei=100, bound_silver=20)
        self.mall.store._commit(draft)
        execute = lambda command, raw: self.engine.execute('xinfa', command, raw, native_canpian.quote)
        execute(dict(mid=0x4360, bag_pos=0), b'fragment-import')
        execute(dict(mid=0x4366, cont_pos=0, xiuwei=100), b'fragment-upgrade')
        self.assertEqual(self.mall.store.state.xinfa_fragments[0].xinfa_fragment['exp'], 100)
        self.assertEqual(self.mall.store.state.wallets['xiuwei'], 0)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'], 0)
        command = dict(mid=0x436c, positions=[dict(container=9, position=0)])
        execute(command, b'fragment-recycle')
        self.assertEqual([(i.template_id, i.count, i.flags) for i in self.mall.store.state.items],
                         [(18020010, 10, 1)])
        self.assertEqual(self.mall.store.state.xinfa_fragments, [])
        saved = self.mall.store.path.read_bytes()
        execute(command, b'fragment-recycle')
        expected = copy.deepcopy(self.mall.store.state)
        self.open()
        self.engine.execute('xinfa', command, b'fragment-recycle', None)
        self.assertEqual(self.mall.store.state, expected)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_fragment_wrong_target_and_failed_recycle_preserve_item_and_wallet(self):
        item = NormalItem(450021001, 800, 1, 0, flags=1, subtype=13,
                          xinfa_fragment=fragment.initial(450021001))
        self.seed([item])
        old = self.mall.store.state
        saved = self.mall.store.path.read_bytes()
        with self.assertRaises(ValueError):
            self.engine.execute('xinfa', dict(mid=0x4360, bag_pos=1), b'wrong-slot', native_canpian.quote)
        with patch('native_purchase_store.os.replace', side_effect=OSError('temporary recycle disk failure')):
            with self.assertRaises(OSError):
                self.engine.execute('xinfa', dict(mid=0x436c, positions=[dict(container=2, position=0)]),
                                    b'failed-recycle', native_canpian.quote)
        self.assertIs(self.mall.store.state, old)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_normal_fragment_uses_original_potential_exchange_not_right_click(self):
        self.seed([NormalItem(16304, 800, 2, 0, flags=1)], xinfa=dict(
            bag={'0': dict(id=501, exp=0, level=0, cycle=0, primary=[0]*8)}))
        saved = self.mall.store.path.read_bytes()
        self.assertIsNone(self.engine.handle_request(0x3e80, use()))
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        command = dict(mid=0x459f, position=0, item_id=16304,
                       items=[dict(position=0, count=2)], sheet_id=0, sheets=[], materials=[])
        self.engine.execute('xinfa', command, b'normal-fragment-exchange', xinfa_exchange.quote)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 10)
        self.assertEqual(self.mall.store.state.items, [])
        saved = self.mall.store.path.read_bytes()
        self.engine.execute('xinfa', command, b'normal-fragment-exchange', None)
        self.open()
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 10)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_normal_fragment_write_failure_rolls_back_and_retries_once(self):
        self.seed([NormalItem(16304, 800, 2, 0)], xinfa=dict(
            bag={'0': dict(id=501, exp=0, level=0, cycle=0, primary=[0]*8)}))
        command = dict(mid=0x459f, position=0, item_id=16304,
                       items=[dict(position=0, count=2)], sheet_id=0, sheets=[], materials=[])
        saved = self.mall.store.path.read_bytes()
        old = self.mall.store.state
        with patch('native_purchase_store.os.replace', side_effect=OSError('temporary exchange disk failure')):
            with self.assertRaises(OSError):
                self.engine.execute('xinfa', command, b'exchange-retry', xinfa_exchange.quote)
        self.assertIs(self.mall.store.state, old)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.engine.execute('xinfa', command, b'exchange-retry', xinfa_exchange.quote)
        self.engine.execute('xinfa', command, b'exchange-retry', None)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 10)
        self.assertEqual(self.mall.store.state.items, [])

    def test_normal_fragment_count_target_and_overflow_reject_without_consumption(self):
        progress = dict(bag={'0': dict(id=501, exp=0, level=0, cycle=0, primary=[0]*8)})
        self.seed([NormalItem(16304, 800, 2, 0)], xinfa=progress)
        old = self.mall.store.state
        saved = self.mall.store.path.read_bytes()
        base = dict(mid=0x459f, position=0, item_id=16304, items=[dict(position=0, count=1)],
                    sheet_id=0, sheets=[], materials=[])
        cases = [dict(items=[dict(position=0, count=n)]) for n in (0, -1, 3, 65536)]
        cases += [dict(position=1), dict(item_id=16301),
                  dict(items=[dict(position=0, count=1)]*2)]
        for number, changes in enumerate(cases):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.engine.execute('xinfa', dict(base, **changes),
                                    ('bad-exchange-'+str(number)).encode(), xinfa_exchange.quote)
            self.assertIs(self.mall.store.state, old)
            self.assertEqual(self.mall.store.path.read_bytes(), saved)
        progress['bag']['0']['peiyang_value'] = 2**31-1
        role = dict(inventory=[asdict(i) for i in old.items])
        with self.assertRaisesRegex(ValueError, '潜修值超出'):
            xinfa_exchange.quote(role, progress, base, 1000)


if __name__ == '__main__':
    unittest.main()
