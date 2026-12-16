"""金色天/地琅纹原六分支、真实镶嵌及持久化；只使用临时档。"""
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
sys.path[:0] = [str(ROOT), str(ROOT / "static")]

import gift_cached_random_rules as cached
from gift_catalog import load_catalog
import native_langwen
import native_longzhu
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore, VERSION
from cultivation_state import migrate_progress
from static import test_native_gifts as wire
from static import test_phase32_cached_session as sessions

SOURCE = 2220162
REWARDS = (432130101, 432230301, 432230401, 432130301, 432130401, 432230101)
BASELINE = ROOT.parent / "mall_purchase_repair_nine_agents_20261127/phase42_baseline_20261130.json"


def request(mid, tick, body, actor=wire.ACTOR):
    return struct.pack(">IIQQI", 28 + len(body), mid, tick, actor, mid) + body


def operation(tick, kind, socket, template, costs=(), actor=wire.ACTOR):
    body = struct.pack(">iiiiiii", 1, kind, *socket, template, 0, len(costs))
    body += b"".join(struct.pack(">iiB", *cost) for cost in costs)
    return request(0x4358, tick, body, actor)


def ack(test, packets, mid, expected=0):
    result, = [packet for packet in packets if wire.op(packet) == mid]
    test.assertEqual(int.from_bytes(result[12:16], "big", signed=True), expected)


class GoldLangwenBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.runtime = MallCatalog(), load_catalog()
        cls.original = json.loads(BASELINE.read_bytes())
        cls.rule = cls.runtime["items"][str(SOURCE)]

    def setUp(self):
        temporary = TemporaryDirectory(prefix="phase42-gold-langwen-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog, self.case.gifts = self.catalog, self.runtime
        self.role = dict(wire.ROLE, level=160)
        self.enterContext(patch("native_mall.PurchaseStore",
            partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def engine(self, mall):
        return Cultivation(mall, self.role, "phase42",
            lambda event, **details: self.case.events.append((event, details)),
            adapters={"longzhu": native_longzhu.adapter(self.role)}, clock=lambda: 1800000000.)

    def prepare(self, label, count=1, flags=1, fillers=()):
        self.case.root = self.root / label
        self.case.root.mkdir()
        mall = self.case.attach([*fillers, NormalItem(SOURCE, 5, count, 7, flags=flags)])
        mall.store._commit(deepcopy(mall.store.state))
        return mall, self.case.handler_for(mall, self.role), self.engine(mall)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def open(self, mall, gifts, index, tick):
        self.case.now[0] += .25
        source, = [item for item in mall.store.state.items if item.template_id == SOURCE]
        raw = wire.request(tick=tick, slot=source.position, batch=1)
        with patch.object(gifts, "randbelow", return_value=index) as draw:
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0, self.case.events)
        draw.assert_called_once_with(6)
        return raw

    def replay(self, mall, gifts, engine, opened, actions):
        before = self.snapshot(mall)
        with patch.object(gifts, "randbelow", side_effect=AssertionError("重放不得重新开包")), patch.object(
                engine.adapters["longzhu"], "quote", side_effect=AssertionError("重放不得重复计划")), patch.object(
                mall.store, "_commit", side_effect=AssertionError("重放不得重新落盘")):
            for raw in opened:
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0)
            for mid, raw in actions:
                ack(self, engine.handle_request(mid, raw), mid + 1)
        self.assertEqual(self.snapshot(mall), before)

    def cold(self, mall, opened, actions):
        before = self.snapshot(mall)
        loaded = self.case.attach()
        expected = replace(before[0],
            items=sorted(before[0].items, key=lambda item: item.guid),
            cultivation=migrate_progress(before[0].cultivation, VERSION))
        self.assertEqual(replace(loaded.store.state,
            items=sorted(loaded.store.state.items, key=lambda item: item.guid)), expected)
        self.assertEqual(loaded.store.path.read_bytes(), before[2])
        self.replay(loaded, self.case.handler_for(loaded, self.role), self.engine(loaded), opened, actions)

    def test_original_six_equal_branches_and_resources_are_exact(self):
        self.assertEqual(self.rule, self.original["expected_rule"])
        self.assertEqual((self.rule["min_level"], self.rule["binding"], self.rule["batch_max"],
                          self.rule["cooldown_ms"], self.rule["script"]),
                         (1, 2, 1, 200, "LuaActorUseRandomBox(30256)"))
        for index, template in enumerate(REWARDS):
            draw = Mock(return_value=index)
            planned, outcomes = cached.draw_cached(self.rule, draw)
            self.assertEqual(planned, [(dict(template_id=template, count=1, bound=True, binding=0), 1)])
            self.assertEqual(outcomes, [dict(pool_id=30256, parcel_index=0, group_index=0, item_index=index)])
            draw.assert_called_once_with(6)
        for name, digest in self.original["resource_sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)

    def test_registration_keeps_exact_source_limits_and_bound_reward_guard(self):
        path = ROOT / "static/gifts/item_gift_rows.json"
        rows = json.loads(path.read_bytes())
        read_bytes = Path.read_bytes
        for field, value in (("other_effect", "LuaActorUseRandomBox(30256);"),
                             ("min_level", 0), ("cooldown", 0), ("batch_max", 2)):
            changed = deepcopy(rows)
            changed["items"][str(SOURCE)][field] = value
            def read(target):
                return json.dumps(changed).encode() if target == path else read_bytes(target)
            with self.subTest(field=field), patch.object(Path, "read_bytes", read):
                with self.assertRaisesRegex(ValueError, "Original client box use limits changed: 2220162"):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))
        compile_cached = cached.compile_cached
        def unbound(row, *args, **kwargs):
            rule = compile_cached(row, *args, **kwargs)
            if row["id"] == SOURCE:
                rule["cached_pools"][0]["groups"][0]["choices"][0]["grants"][0]["bound"] = False
            return rule
        with patch.object(cached, "compile_cached", unbound):
            with self.assertRaisesRegex(ValueError, "Original client box rewards changed: 2220162"):
                cached.apply_cached_rules(dict(items={}, unsupported={}))

    def test_all_six_rewards_bind_for_both_source_flags_and_hot_cold_replay(self):
        for flags in (0, 1):
            mall, gifts, engine = self.prepare(f"all-{flags}", count=6, flags=flags)
            opened = [self.open(mall, gifts, index, index + 1) for index in range(6)]
            self.assertEqual(Counter(item.template_id for item in mall.store.state.items), Counter(REWARDS))
            self.assertTrue(all(item.count == 1 and item.flags == 1 for item in mall.store.state.items))
            self.assertEqual(len(mall.store.state.receipts), 6)
            self.replay(mall, gifts, engine, opened, [])
            self.cold(mall, opened, [])

    def test_level_batch_and_exact_200ms_boundary(self):
        mall, gifts, _ = self.prepare("limits", count=3)
        gifts.role = dict(self.role, level=0)
        before = self.snapshot(mall)
        with patch.object(gifts, "randbelow", side_effect=AssertionError("拒绝不得随机")):
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
        self.assertEqual(self.snapshot(mall), before)
        gifts.role = dict(self.role, level=1)
        self.open(mall, gifts, 0, 1)
        before = self.snapshot(mall)
        ready = mall.store.state.gift_ready_at[SOURCE]
        with patch.object(gifts, "randbelow", side_effect=AssertionError("拒绝不得随机")):
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=2))), -120008)
            self.case.now[0] = ready - .000001
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=1))), -120008)
        self.assertEqual(self.snapshot(mall), before)
        self.case.now[0] = ready
        with patch.object(gifts, "randbelow", return_value=5):
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=1))), 0)

    def test_full_bag_rollback_and_last_source_releases_reward_slot(self):
        fillers = [NormalItem(2002018, 100 + i, 9999, i) for i in range(32) if i != 7]
        mall, gifts, _ = self.prepare("full", count=2, fillers=fillers)
        before = self.snapshot(mall)
        with patch.object(gifts, "randbelow", return_value=0):
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
        self.assertEqual(self.snapshot(mall), before)
        mall, gifts, _ = self.prepare("released", fillers=fillers)
        self.open(mall, gifts, 5, 1)
        rune, = [item for item in mall.store.state.items if item.template_id == REWARDS[5]]
        self.assertEqual((rune.count, rune.flags, len(mall.store.state.items)), (1, 1, 32))

    def test_open_write_failure_discards_award_and_same_packet_can_redraw(self):
        mall, gifts, engine = self.prepare("open-failure")
        raw = wire.request(batch=1)
        before = self.snapshot(mall)
        with patch.object(gifts, "randbelow", return_value=0), patch(
                "native_purchase_store._replace_purchase_bytes", side_effect=OSError("phase42 disk full")) as write:
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), -120008)
            write.assert_called_once()
        self.assertEqual(self.snapshot(mall), before)
        self.assertIsNone(gifts.replay_request(raw))
        self.assertEqual(self.open(mall, gifts, 5, 1), raw)
        rune, = mall.store.state.items
        self.assertEqual((rune.template_id, rune.count, rune.flags), (REWARDS[5], 1, 1))
        self.replay(mall, gifts, engine, [raw], [])

    def test_all_six_mount_unmount_managed_remount_and_cold_replay(self):
        for index, consumer in enumerate(self.original["consumers"]):
            mall, gifts, engine = self.prepare(f"consume-{index}", flags=index % 2)
            initial = deepcopy(mall.store.state)
            opened = self.open(mall, gifts, index, 1)
            rune, = mall.store.state.items
            template, socket = consumer["template_id"], consumer["compatible_socket"]
            self.assertEqual(rune.template_id, template)
            unlocked = request(0x4356, 10, struct.pack(">ii", *socket))
            mounted = operation(11, 0, socket, template, [(rune.position, 1, 1)])
            removed = operation(12, 1, socket, template)
            remounted = operation(13, 0, socket, template, [(template, 1, 0)])
            actions = [(0x4356, unlocked), (0x4358, mounted), (0x4358, removed), (0x4358, remounted)]
            ack(self, engine.handle_request(0x4356, unlocked), 0x4357)
            ack(self, engine.handle_request(0x4358, mounted), 0x4359)
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(native_langwen.base_attribute_ids(mall.store.state.cultivation["longzhu"]),
                             [int(consumer["item"]["nAttribId"])])
            ack(self, engine.handle_request(0x4358, removed), 0x4359)
            self.assertEqual(mall.store.state.cultivation["longzhu"]["langwen"]["bag"], [[template, 1]])
            ack(self, engine.handle_request(0x4358, remounted), 0x4359)
            self.assertEqual(mall.store.state.cultivation["longzhu"]["langwen"]["bag"], [])
            self.assertEqual(mall.store.state.cultivation["longzhu"]["slots"][socket[0]]["langwen"],
                             [[socket[1], template]])
            self.assertEqual(mall.store.state.wallets, initial.wallets)
            self.assertEqual({k: v for k, v in mall.store.state.cultivation.items() if k != "longzhu"},
                             {k: v for k, v in initial.cultivation.items() if k != "longzhu"})
            self.replay(mall, gifts, engine, [opened], actions)
            self.cold(mall, [opened], actions)

    def test_mount_write_failure_retains_awarded_rune_and_retry_commits_once(self):
        mall, gifts, engine = self.prepare("mount-failure")
        self.open(mall, gifts, 0, 1)
        rune, = mall.store.state.items
        socket = self.original["consumers"][0]["compatible_socket"]
        ack(self, engine.handle_request(0x4356, request(0x4356, 10, struct.pack(">ii", *socket))), 0x4357)
        raw = operation(11, 0, socket, rune.template_id, [(rune.position, 1, 1)])
        before = self.snapshot(mall)
        with patch("native_purchase_store._replace_purchase_bytes", side_effect=OSError("phase42 mount disk full")) as write:
            ack(self, engine.handle_request(0x4358, raw), 0x4359, -120008)
            write.assert_called_once()
        self.assertEqual(self.snapshot(mall), before)
        ack(self, engine.handle_request(0x4358, raw), 0x4359)
        self.assertEqual(mall.store.state.items, [])
        self.replay(mall, gifts, engine, [], [(0x4358, raw)])


class GoldLangwenSessionTests(unittest.TestCase):
    setUp = sessions.CachedGiftSessionTests.setUp
    assert_use_success = sessions.CachedGiftSessionTests.assert_use_success

    def test_owned_box_six_branches_real_mount_unmount_hot_replay_cold_login(self):
        original = json.loads(BASELINE.read_bytes())
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer("fixture.phase42.owned", SOURCE, 1, "points", 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 6)
        self.store._commit(proposed)
        self.mall._restore()
        for index, consumer in enumerate(original["consumers"]):
            self.clock[0] += 1
            source, = [item for item in self.store.state.items if item.template_id == SOURCE]
            self.tick += 1
            opened = wire.request(tick=self.tick, slot=source.position, actor=self.role["actor_id"])
            with patch.object(self.session.gifts, "randbelow", return_value=index) as draw:
                self.assert_use_success(self.session.handle_request(0x3e80, opened))
            draw.assert_called_once_with(6)
            template, socket = consumer["template_id"], consumer["compatible_socket"]
            rune, = [item for item in self.store.state.items if item.template_id == template]
            self.assertEqual((rune.count, rune.flags), (1, 1))
            self.tick += 1
            unlocked = request(0x4356, self.tick, struct.pack(">ii", *socket), self.role["actor_id"])
            ack(self, self.session.handle_request(0x4356, unlocked), 0x4357)
            self.tick += 1
            mounted = operation(self.tick, 0, socket, template, [(rune.position, 1, 1)], self.role["actor_id"])
            ack(self, self.session.handle_request(0x4358, mounted), 0x4359)
            self.assertEqual(native_langwen.base_attribute_ids(self.store.state.cultivation["longzhu"]),
                             [int(consumer["item"]["nAttribId"])])
            self.tick += 1
            removed = operation(self.tick, 1, socket, template, actor=self.role["actor_id"])
            ack(self, self.session.handle_request(0x4358, removed), 0x4359)
            saved = self.store.path.read_bytes()
            with patch.object(self.store, "_commit", side_effect=AssertionError("已开孔重放不得落盘")):
                ack(self, self.session.handle_request(0x4356, unlocked), 0x4357)
            with patch.object(self.session.gifts, "randbelow", side_effect=AssertionError("重放不得抽奖")), patch.object(
                    self.session.cultivation.adapters["longzhu"], "quote",
                    side_effect=AssertionError("重放不得重新镶嵌")):
                self.assert_use_success(self.session.handle_request(0x3e80, opened))
                for mid, raw in [(0x4358, mounted), (0x4358, removed)]:
                    ack(self, self.session.handle_request(mid, raw), mid + 1)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(dict(self.store.state.cultivation["longzhu"]["langwen"]["bag"]), dict.fromkeys(REWARDS, 1))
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
