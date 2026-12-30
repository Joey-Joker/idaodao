"""混沌随机盒三条原包装链及琅纹消费；所有状态只落系统临时档。"""
from collections import Counter
from copy import deepcopy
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
sys.path[:0] = [str(ROOT), str(ROOT / "static")]

import gift_cached_random_rules as cached
from gift_catalog import compile_row, load_catalog
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
import native_langwen
import native_longzhu
from static import test_native_gifts as wire
from static import test_phase32_cached_session as sessions
from static import test_phase42_gold_langwen_box as basic

SOURCE = 2220163
CHAINS = ((1001655, 1001632, 432330101), (1001656, 1001634, 432330201),
          (1001657, 1001636, 432330301))
BASELINE = ROOT.parent / "mall_purchase_repair_nine_agents_20261127/phase43_baseline_20261130.json"


class ChaosLangwenBoxTests(unittest.TestCase):
    snapshot = basic.GoldLangwenBoxTests.snapshot
    replay = basic.GoldLangwenBoxTests.replay
    cold = basic.GoldLangwenBoxTests.cold

    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.runtime = MallCatalog(), load_catalog()
        cls.original = json.loads(BASELINE.read_bytes())
        cls.rule = cls.runtime["items"][str(SOURCE)]

    def setUp(self):
        temporary = TemporaryDirectory(prefix="phase43-chaos-langwen-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog, self.case.gifts = self.catalog, self.runtime
        self.role = dict(wire.ROLE, level=160)
        self.enterContext(patch("native_mall.PurchaseStore",
            partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def engine(self, mall):
        return Cultivation(mall, self.role, "phase43",
            lambda event, **details: self.case.events.append((event, details)),
            adapters={"longzhu": native_longzhu.adapter(self.role)}, clock=lambda: 1800000000.)

    def prepare(self, label, count=1, flags=1, fillers=(), template=SOURCE):
        self.case.root = self.root / label
        self.case.root.mkdir()
        mall = self.case.attach([*fillers, NormalItem(template, 5, count, 7, flags=flags)])
        mall.store._commit(deepcopy(mall.store.state))
        return mall, self.case.handler_for(mall, self.role), self.engine(mall)

    def use(self, mall, gifts, template, tick, index=None):
        self.case.now[0] += .25
        source, = [item for item in mall.store.state.items if item.template_id == template]
        raw = wire.request(tick=tick, slot=source.position, batch=1)
        draw = Mock(return_value=index) if index is not None else Mock(
            side_effect=AssertionError("固定包装不得抽奖"))
        with patch.object(gifts, "randbelow", draw):
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0, self.case.events)
        if index is None:
            draw.assert_not_called()
        else:
            draw.assert_called_once_with(3)
        return raw

    def chain(self, mall, gifts, index, tick):
        first, second, final = CHAINS[index]
        opened = [self.use(mall, gifts, SOURCE, tick, index),
                  self.use(mall, gifts, first, tick + 1),
                  self.use(mall, gifts, second, tick + 2)]
        reward, = [item for item in mall.store.state.items if item.template_id == final]
        self.assertEqual((reward.count, reward.flags), (1, 1))
        return opened

    def test_original_three_tickets_six_existing_wrappers_and_extra_contract(self):
        self.assertEqual(self.rule, self.original["expected_rule"])
        for index, (first, second, final) in enumerate(CHAINS):
            draw = Mock(return_value=index)
            planned, outcomes = cached.draw_cached(self.rule, draw)
            self.assertEqual(planned, [(dict(template_id=first, count=1, bound=True, binding=2), 1)])
            self.assertEqual(outcomes, [dict(pool_id=30255, parcel_index=0, group_index=0, item_index=index)])
            draw.assert_called_once_with(3)
            for template in (first, second):
                self.assertEqual(self.runtime["items"][str(template)], self.original["wrapper_rules"][str(template)])
        items = json.loads((ROOT / "static/mall/item_catalog.json").read_bytes())["items"]
        policies = json.loads(cached.CLIENT_POLICY_SOURCE.read_bytes())
        bindings = {int(key): value["binding"] for key, value in policies.items()}
        for chain in self.original["chains"]:
            wrapper = chain["chain"][1]
            row = wrapper["row"]
            self.assertEqual((row["extra_type"], row["extra_param"]), (1, chain["final_id"]))
            self.assertEqual(compile_row(row, items, bindings), wrapper["current_supported"])
            for change in ({"extra_type": 2}, {"extra_param": chain["final_id"] + 1}):
                with self.assertRaisesRegex(ValueError, "unsupported_extra_effect"):
                    compile_row(dict(row, **change), items, bindings)
        for name, digest in self.original["resource_sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)

    def test_registration_keeps_exact_limits_weight_and_bound_guard(self):
        path = ROOT / "static/gifts/item_gift_rows.json"
        rows, read_bytes = json.loads(path.read_bytes()), Path.read_bytes
        for field, value in (("other_effect", "LuaActorUseRandomBox(30255);"),
                             ("min_level", 0), ("cooldown", 0), ("batch_max", 2)):
            changed = deepcopy(rows)
            changed["items"][str(SOURCE)][field] = value
            def read(target):
                return json.dumps(changed).encode() if target == path else read_bytes(target)
            with self.subTest(field=field), patch.object(Path, "read_bytes", read):
                with self.assertRaisesRegex(ValueError, "Original client box use limits changed: 2220163"):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))
        compile_cached = cached.compile_cached
        for field, value in (("weight", 2), ("bound", False)):
            def changed_rule(row, *args, **kwargs):
                rule = compile_cached(row, *args, **kwargs)
                if row["id"] == SOURCE:
                    choice = rule["cached_pools"][0]["groups"][0]["choices"][0]
                    (choice if field == "weight" else choice["grants"][0])[field] = value
                return rule
            with patch.object(cached, "compile_cached", changed_rule):
                with self.assertRaisesRegex(ValueError, "Original client box rewards changed: 2220163"):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))

    def test_three_complete_chains_both_flags_and_hot_cold_replay(self):
        for flags in (0, 1):
            mall, gifts, engine = self.prepare(f"all-{flags}", count=3, flags=flags)
            opened = []
            for index in range(3):
                opened.extend(self.chain(mall, gifts, index, 10 * index + 1))
            self.assertEqual(Counter(item.template_id for item in mall.store.state.items),
                             Counter(chain[2] for chain in CHAINS))
            self.assertEqual(len(mall.store.state.receipts), 9)
            self.replay(mall, gifts, engine, opened, [])
            self.cold(mall, opened, [])

    def test_all_three_real_mount_unmount_remount_and_cold_replay(self):
        for index, consumer in enumerate(self.original["chains"]):
            mall, gifts, engine = self.prepare(f"consume-{index}")
            original = deepcopy(mall.store.state)
            opened = self.chain(mall, gifts, index, 1)
            rune, = mall.store.state.items
            template, socket = consumer["final_id"], consumer["compatible_socket"]
            unlocked = basic.request(0x4356, 10, struct.pack(">ii", *socket))
            mounted = basic.operation(11, 0, socket, template, [(rune.position, 1, 1)])
            removed = basic.operation(12, 1, socket, template)
            remounted = basic.operation(13, 0, socket, template, [(template, 1, 0)])
            actions = [(0x4356, unlocked), (0x4358, mounted), (0x4358, removed), (0x4358, remounted)]
            basic.ack(self, engine.handle_request(0x4356, unlocked), 0x4357)
            basic.ack(self, engine.handle_request(0x4358, mounted), 0x4359)
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(native_langwen.base_attribute_ids(mall.store.state.cultivation["longzhu"]),
                             [int(consumer["item"]["nAttribId"])])
            basic.ack(self, engine.handle_request(0x4358, removed), 0x4359)
            self.assertEqual(mall.store.state.cultivation["longzhu"]["langwen"]["bag"], [[template, 1]])
            basic.ack(self, engine.handle_request(0x4358, remounted), 0x4359)
            self.assertEqual(mall.store.state.cultivation["longzhu"]["langwen"]["bag"], [])
            self.assertEqual(mall.store.state.wallets, original.wallets)
            self.replay(mall, gifts, engine, opened, actions)
            self.cold(mall, opened, actions)

    def test_every_source_keeps_level_batch_and_exact_cooldown(self):
        for template in (SOURCE, *(part for chain in CHAINS for part in chain[:2])):
            mall, gifts, _ = self.prepare(f"limits-{template}", count=3, template=template)
            gifts.role = dict(self.role, level=0)
            before = self.snapshot(mall)
            with patch.object(gifts, "randbelow", side_effect=AssertionError("拒绝不得抽奖")):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            gifts.role = dict(self.role, level=1)
            self.use(mall, gifts, template, 1, 0 if template == SOURCE else None)
            before = self.snapshot(mall)
            ready = mall.store.state.gift_ready_at[template]
            with patch.object(gifts, "randbelow", side_effect=AssertionError("拒绝不得抽奖")):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=2))), -120008)
                self.case.now[0] = ready - .000001
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            self.case.now[0] = ready
            with patch.object(gifts, "randbelow", return_value=0):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=1))), 0)

    def test_full_bag_rejects_then_each_chain_reuses_last_source_slot(self):
        fillers = [NormalItem(2002018, 100 + index, 9999, index) for index in range(32) if index != 7]
        for index, chain in enumerate(CHAINS):
            mall, gifts, _ = self.prepare(f"full-{index}", count=2, fillers=fillers)
            before = self.snapshot(mall)
            with patch.object(gifts, "randbelow", return_value=index):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            mall, gifts, _ = self.prepare(f"released-{index}", fillers=fillers)
            self.chain(mall, gifts, index, 1)
            rune, = [item for item in mall.store.state.items if item.template_id == chain[2]]
            self.assertEqual((rune.count, rune.flags, len(mall.store.state.items)), (1, 1, 32))

    def test_each_chain_stage_write_failure_rolls_back_then_same_packet_retries_once(self):
        for index, chain in enumerate(CHAINS):
            mall, gifts, engine = self.prepare(f"save-failure-{index}")
            opened = []
            for stage, template in enumerate((SOURCE, *chain[:2])):
                raw = wire.request(tick=stage + 1, slot=next(
                    item.position for item in mall.store.state.items if item.template_id == template), batch=1)
                before = self.snapshot(mall)
                with patch.object(gifts, "randbelow", return_value=0), patch(
                        "native_purchase_store._replace_purchase_bytes", side_effect=OSError("phase43 disk full")) as write:
                    self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), -120008)
                    write.assert_called_once()
                self.assertEqual(self.snapshot(mall), before)
                self.assertIsNone(gifts.replay_request(raw))
                opened.append(self.use(mall, gifts, template, stage + 1, index if stage == 0 else None))
                self.assertEqual(opened[-1], raw)
                self.replay(mall, gifts, engine, [raw], [])
            self.assertEqual([(item.template_id, item.count, item.flags) for item in mall.store.state.items],
                             [(chain[2], 1, 1)])
            self.cold(mall, opened, [])


class ChaosLangwenSessionTests(unittest.TestCase):
    setUp = sessions.CachedGiftSessionTests.setUp
    assert_use_success = sessions.CachedGiftSessionTests.assert_use_success

    def test_owned_box_three_packaging_chains_mount_unmount_replay_and_cold_login(self):
        baseline = json.loads(BASELINE.read_bytes())
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer("fixture.phase43.owned", SOURCE, 1, "points", 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 3)
        self.store._commit(proposed)
        self.mall._restore()
        for index, consumer in enumerate(baseline["chains"]):
            opened = []
            for template in (SOURCE, *CHAINS[index][:2]):
                self.clock[0] += 1
                item, = [item for item in self.store.state.items if item.template_id == template]
                self.tick += 1
                raw = wire.request(tick=self.tick, slot=item.position, actor=self.role["actor_id"], batch=1)
                draw = Mock(return_value=index) if template == SOURCE else Mock(
                    side_effect=AssertionError("固定包装不得抽奖"))
                with patch.object(self.session.gifts, "randbelow", draw):
                    self.assert_use_success(self.session.handle_request(0x3e80, raw))
                if template == SOURCE:
                    draw.assert_called_once_with(3)
                else:
                    draw.assert_not_called()
                opened.append(raw)
            template, socket = consumer["final_id"], consumer["compatible_socket"]
            rune, = [item for item in self.store.state.items if item.template_id == template]
            self.assertEqual((rune.count, rune.flags), (1, 1))
            self.tick += 1
            unlocked = basic.request(0x4356, self.tick, struct.pack(">ii", *socket), self.role["actor_id"])
            basic.ack(self, self.session.handle_request(0x4356, unlocked), 0x4357)
            self.tick += 1
            mounted = basic.operation(self.tick, 0, socket, template, [(rune.position, 1, 1)], self.role["actor_id"])
            basic.ack(self, self.session.handle_request(0x4358, mounted), 0x4359)
            self.assertEqual(native_langwen.base_attribute_ids(self.store.state.cultivation["longzhu"]),
                             [int(consumer["item"]["nAttribId"])])
            self.tick += 1
            removed = basic.operation(self.tick, 1, socket, template, actor=self.role["actor_id"])
            basic.ack(self, self.session.handle_request(0x4358, removed), 0x4359)
            saved = self.store.path.read_bytes()
            with patch.object(self.store, "_commit", side_effect=AssertionError("重复开孔不得写盘")):
                basic.ack(self, self.session.handle_request(0x4356, unlocked), 0x4357)
            with patch.object(self.session.gifts, "randbelow", side_effect=AssertionError("重放不得随机")), patch.object(
                    self.session.cultivation.adapters["longzhu"], "quote",
                    side_effect=AssertionError("重放不得重新计划")):
                for raw in opened:
                    self.assert_use_success(self.session.handle_request(0x3e80, raw))
                for raw in (mounted, removed):
                    basic.ack(self, self.session.handle_request(0x4358, raw), 0x4359)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(dict(self.store.state.cultivation["longzhu"]["langwen"]["bag"]),
                         {chain[2]: 1 for chain in CHAINS})
        expected = deepcopy(self.store.state)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall, self.store = self.session.active[2], self.session.active[2].store
        self.assertEqual(self.store.state.cultivation["longzhu"], expected.cultivation["longzhu"])
        self.assertEqual(self.store.state.items, expected.items)
        self.assertEqual(self.store.state.receipts, expected.receipts)
        self.assertEqual(self.store.state.cultivation_history, expected.cultivation_history)


if __name__ == "__main__":
    unittest.main()
