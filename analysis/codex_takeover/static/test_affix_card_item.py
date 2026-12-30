"""原候选词缀物品载荷、临时存档及背包身份保持；不生成随机结果。"""
from dataclasses import asdict, replace
from pathlib import Path
import copy, hashlib, json, struct, sys, unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_affix_assembly as fixtures
import test_inventory_discard as drops
from affix_card_item import validate_item
from native_items import NormalItem, item_wire, normal_extension_key
from native_purchase_store import PurchaseError, PurchaseStore, VERSION
from native_bag_sort import quote as sort_quote

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = dict(reward_tid=500010030, cost_tid=150241)


class AffixCardItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.AffixTests.setUpClass()

    def setUp(self):
        self.case = fixtures.AffixTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def pending(self, count=1):
        mall, _ = self.case.attach(500010020, count)
        state = copy.deepcopy(mall.store.state)
        source = next(i for i in state.items if i.template_id == 500010020)
        pending = replace(source, subtype=15, affix_card=dict(PAYLOAD))
        state.items[state.items.index(source)] = pending
        mall.store._commit(state)
        mall._restore()
        return mall, pending

    def test_original_selector15_writes_two_i32_after_complete_24_byte_normal_base(self):
        plain = NormalItem(500010020, 5, 1, 7, flags=1)
        pending = replace(plain, subtype=15, affix_card=dict(PAYLOAD))
        a, b = item_wire(plain), item_wire(pending)
        self.assertEqual(len(a), 63)
        self.assertEqual(len(b), 71)
        self.assertEqual(b[:41], a[:41])
        self.assertEqual(b[41], 15)
        self.assertEqual(b[42:63], a[42:63])
        self.assertEqual(b[63:].hex(), '1dcd8c2e00024ae1')
        # Native pretty392A690 names the first word reward, the second cost.
        self.assertEqual(int.from_bytes(b[63:67], 'big'), PAYLOAD['reward_tid'])
        self.assertEqual(int.from_bytes(b[67:71], 'big'), 150241)

    def test_all_2150_original_ordinary_templates_accept_only_their_explicit_payload(self):
        source = json.loads((ROOT/'static/affix/2830d32db78b4424b14c180a16ee95bb_refine_item_rules.json').read_bytes())
        self.assertEqual(len(source['items']), 2150)
        for key in source['items']:
            with self.subTest(template=key):
                item = NormalItem(int(key), 5, 2, 7, subtype=15, affix_card=dict(PAYLOAD))
                self.assertEqual(item_wire(item)[63:].hex(), '1dcd8c2e00024ae1')

    def test_candidate_and_cost_survive_cold_load_without_changing_wallet_or_stack(self):
        mall, pending = self.pending(count=2)
        before = copy.deepcopy(mall.store.state)
        loaded, _ = self.case.attach(500010020, 2)
        self.assertEqual(loaded.store.state, before)
        self.assertIn(pending, loaded.store.state.items)
        self.assertEqual(json.loads(mall.store.path.read_bytes())['version'], VERSION)
        self.assertGreaterEqual(VERSION, 37)

    def test_old_schema_is_read_only_and_rejects_even_null_new_extension_fields(self):
        mall, _ = self.case.attach(500010020, 2)
        original = json.loads(mall.store.path.read_bytes())
        original['version'] = 36
        raw = json.dumps(original, ensure_ascii=False).encode('utf-8')
        mall.store.path.write_bytes(raw)
        self.case.attach(500010020, 2)
        self.assertEqual(mall.store.path.read_bytes(), raw)
        original['items'][0]['affix_card'] = None
        mall.store.path.write_text(json.dumps(original), encoding='utf-8')
        with self.assertRaisesRegex(PurchaseError, 'schema37'):
            self.case.attach(500010020, 2)

    def test_invalid_fields_fail_before_save_and_do_not_change_live_state(self):
        mall, pending = self.pending()
        raw = mall.store.path.read_bytes()
        before = copy.deepcopy(mall.store.state)
        invalid = [None, {}, dict(PAYLOAD, extra=1), dict(reward_tid=True, cost_tid=150241),
                   dict(reward_tid=-1, cost_tid=150241), dict(reward_tid=2**31, cost_tid=150241),
                   dict(reward_tid=1, cost_tid=150241), dict(reward_tid=500010030, cost_tid=1)]
        for value in invalid:
            state = copy.deepcopy(before)
            source = next(i for i in state.items if i.guid == pending.guid)
            state.items[state.items.index(source)] = replace(source, affix_card=value)
            with self.subTest(value=value), self.assertRaises(PurchaseError):
                mall.store._commit(state)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), raw)
        for template in (150241, 530000001):
            with self.subTest(template=template), self.assertRaises(ValueError):
                validate_item(template, PAYLOAD)
        with self.assertRaises(ValueError):
            item_wire(replace(pending, subtype=0))

    def test_sort_move_retains_candidate_and_merge_refuses_extended_stacks(self):
        mall, item = self.pending(count=2)
        role = dict(inventory=[asdict(i) for i in mall.store.state.items], bag_slots=32,
                    stack_limits={500010020: 9999})
        command = dict(action=5, operation='sort', container=2, merges=[],
                       swaps=[dict(source_slot=item.position, destination_slot=20)], callback=77)
        plan = sort_quote(role, {}, command, 0)
        self.assertNotIn('error', plan)
        moved = next(i for i in plan['bag_replacement'] if i.guid == item.guid)
        self.assertEqual(moved, replace(item, position=20))
        other = replace(item, guid=item.guid+100, position=21, affix_card=dict(reward_tid=500010010, cost_tid=150242))
        self.assertNotEqual(normal_extension_key(item), normal_extension_key(other))
        role['inventory'] = [asdict(item), asdict(other)]
        command.update(swaps=[], merges=[dict(source_slot=item.position, destination_slot=21, count=1)])
        self.assertIn('error', sort_quote(role, {}, command, 0))

    def test_discard_refuses_pending_candidate_without_deleting_or_spending(self):
        from native_inventory_discard import Discard
        mall, pending = self.pending()
        before = copy.deepcopy(mall.store.state)
        raw = mall.store.path.read_bytes()
        owner = Discard(mall, 'pending-test', lambda *a, **kw: None, rules={pending.template_id: True})
        packet = drops.request(position=pending.position, actor=mall.actor)
        self.assertLess(drops.error(owner.handle_request(0x3e80, packet)), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), raw)

    def test_native_drag_moves_and_swaps_but_never_splits_or_merges_candidates(self):
        from types import SimpleNamespace
        from native_inventory_transfer import BagTransfers
        a = NormalItem(500010020, 5, 2, 7, subtype=15, affix_card=dict(PAYLOAD))
        b = replace(a, guid=6, position=8, affix_card=dict(reward_tid=500010010, cost_tid=150242))
        bag = SimpleNamespace(items={(2, 7): a, (2, 8): b})
        owner = BagTransfers(bag, bag_slots=32, stack_limits={500010020: 9999})
        def send(source, target, count, tick):
            body = struct.pack('>BBHBHHi', 1, 2, source, 2, target, count, 77)
            packet = fixtures.request(0x3e80, body, tick=tick)
            return struct.unpack_from('>i', owner.handle_request(0x3e80, packet)[-1], 13)[0]
        before = copy.deepcopy(bag.items)
        self.assertEqual(send(7, 7, 1, 0), 0)
        self.assertEqual(bag.items, before)
        self.assertLess(send(7, 20, 1, 1), 0)
        self.assertEqual(bag.items, before)
        self.assertEqual(send(7, 8, 2, 2), 0)
        self.assertEqual(bag.items, {(2, 7): replace(b, position=7), (2, 8): replace(a, position=8)})
        self.assertEqual(send(8, 20, 2, 3), 0)
        self.assertEqual(bag.items[(2, 20)], replace(a, position=20))

    def test_real_104_slot_role_copy_adds_pending_item_and_preserves_all_existing_fields(self):
        source = ROOT/'role_inventory_281475032260659.mall.json'
        raw = source.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        mall, _ = self.case.attach(500010020, 1, name='full-role')
        mall.store.path.write_bytes(raw)
        # Opening the old real-role copy only performs in-memory migration.
        store = PurchaseStore(mall.store.path, mall.actor, mall.store.policies)
        before = copy.deepcopy(store.state)
        self.assertEqual((before.bag_slots, len(before.installed_bags)), (104, 4))
        state = copy.deepcopy(before)
        used = {i.position for i in state.items if i.container == 2}
        slot = next(i for i in range(104) if i not in used)
        guid = state.next_guid
        state.next_guid += 1
        state.items.append(NormalItem(500010020, guid, 1, slot, flags=1, subtype=15, affix_card=dict(PAYLOAD)))
        state.items.sort(key=lambda item: item.position)
        store._commit(state)
        loaded = PurchaseStore(store.path, mall.actor, store.policies).state
        self.assertEqual(loaded, state)
        for field, value in asdict(before).items():
            if field not in ('items', 'next_guid'):
                self.assertEqual(asdict(loaded)[field], value, field)
        self.assertEqual([i for i in loaded.items if i.guid != guid], before.items)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), sha)
