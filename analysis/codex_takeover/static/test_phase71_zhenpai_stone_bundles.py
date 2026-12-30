"""三种陨焰之石礼包及原镇派首阶，全部角色档位于系统Temp。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules
from native_mall_catalog import MallCatalog
from money_protocol import build_money_sync
from static import test_phase58_growth_bundles as growth
from static import test_phase68_jingwei_bundles as sessions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase71_zhenpai_stone_bundles_baseline_20261201.json'
STONE = 180932


class StoneBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_three_source_write_failures_same_request_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_source_level_batch_full_bag_and_exact_cooldown = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()

    def test_three_rules_four_decoded_rows_and_every_old_rule_hash(self):
        self.assertEqual(len(self.baseline['original_rows']), 4)
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3621, 2791))
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']),
                         set(map(str, self.baseline['candidate_ids'])))
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids'])
                         - set(map(str, self.baseline['candidate_ids'])))
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(self.baseline['matching_mall_products'], [])
        self.assertEqual(self.baseline['first_upgrade']['materials'], [dict(template_id=STONE, count=20)])
        self.assertEqual(self.baseline['first_upgrade']['money'], 111000000)

    def test_twelve_binding_default_single_flows_and_money_metadata(self):
        from achievement_state import ensure
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        label = f'{box}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(box, flags=flags, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                            accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                        before, wire = deepcopy(mall.store.state), bytearray(mall.money())
                        raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                        self.assertEqual(result(packets := gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(totals(mall.store.state), Counter({STONE: 1}))
                        stone, = mall.store.state.items
                        self.assertEqual((stone.flags, stone.expire_time, stone.expire_duration), (1, 0, 0))
                        expected = deepcopy(before)
                        expected.wallets['silver'] = expected.wallets.get('silver', 0) + 90000000
                        ensure(expected)['counters']['3'] = before.achievements.get('counters', {}).get('3', 0) + 90000000
                        self.assertEqual(mall.store.state.wallets, expected.wallets)
                        self.assertEqual(mall.store.state.achievements, expected.achievements)
                        struct.pack_into('>Q', wire, 20, expected.wallets['silver'])
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)])
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'achievements', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        saved, after = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.state, after)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(box, flags=flags, label=label)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_all_three_silver_exact_capacity_and_one_over_are_atomic(self):
        maximum = self.baseline['silver_limits']['150']
        for box in self.baseline['candidate_ids']:
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    mall, gifts, _ = self.connect(box, label=f'{box}-silver-{extra}')
                    state = deepcopy(mall.store.state)
                    state.wallets['silver'] = maximum - 90000000 + extra
                    mall.store._commit(state)
                    mall._restore()
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    replies = gifts.handle_request(0x3E80, request(slot=7, actor=mall.actor, indices=(), amounts=()))
                    if extra:
                        self.assertLess(result(replies), 0)
                        self.assertEqual(mall.store.state, before)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    else:
                        self.assertEqual(result(replies), 0)
                        self.assertEqual(mall.store.state.wallets['silver'], maximum)
                        self.assertEqual(totals(mall.store.state)[STONE], 1)

    def test_each_source_and_reward_lifetime_tamper_rejected(self):
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        policies, read = json.loads(path.read_bytes()), Path.read_bytes
        for box in self.baseline['candidate_ids']:
            for key in (str(box), str(STONE)):
                with self.subTest(box=box, key=key):
                    changed = deepcopy(policies)
                    changed[key]['expire_type'] = 1
                    document = deepcopy(self.rules)
                    del document['items'][str(box)]
                    raw = json.dumps(changed).encode()
                    with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                        apply_simple_rules(document)
                    self.assertNotIn(str(box), document['items'])


class StoneBundleSessions(unittest.TestCase):
    packet = sessions.JingweiBundleSessions.packet
    cold = sessions.JingweiBundleSessions.cold
    enter = sessions.JingweiBundleSessions.enter
    unchanged = sessions.JingweiBundleSessions.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def ack(self, packets):
        reply, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x45EC]
        return struct.unpack_from('>i', reply, 12)[0]

    def open_one(self, fixture, session, mall, box, batch):
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        fixture.tick += 1
        raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        before = deepcopy(mall.store.state)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(totals(mall.store.state), totals(before) - Counter({box: 1}) + Counter({STONE: 1}))
        self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] + 90000000)
        self.assertEqual(mall.store.state.wallets['bound_silver'], before.wallets['bound_silver'])
        achievements = deepcopy(before.achievements)
        achievements['counters']['3'] = before.achievements['counters'].get('3', 0) + 90000000
        self.assertEqual(mall.store.state.achievements, achievements)
        self.assertTrue(all(i.flags == 1 and i.expire_time == i.expire_duration == 0
                            for i in mall.store.state.items if i.template_id == STONE))
        saved, after = mall.store.path.read_bytes(), deepcopy(mall.store.state)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)

    def test_six_twenty_box_native_upgrades_rollback_retry_and_cold_state(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        import zhenpai_protocol as protocol
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=0, bound_silver=0)
        self.assertEqual(totals(base)[STONE], 0)
        self.assertEqual(base.cultivation['zhenpai'], {})
        self.assertEqual(fixture.role['career'], 5)
        cases = 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    mall.store._commit(deepcopy(base))
                    mall._restore()
                    execute(mall, dict(action='grant', template_id=box, count=20, bound=flags), f'{box * 10 + flags:032x}')
                    for index in range(19):
                        self.open_one(fixture, session, mall, box, index % 2)
                    self.assertEqual(totals(mall.store.state)[STONE], 19)
                    raw = self.packet(fixture, 0x45EB, struct.pack('>i', 0))
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertLess(self.ack(session.handle_request(0x45EB, raw)), 0)
                    self.unchanged(mall, before, saved)
                    self.open_one(fixture, session, mall, box, 1)
                    self.assertEqual(totals(mall.store.state)[STONE], 20)
                    self.assertEqual(mall.store.state.wallets['silver'], 1800000000)
                    session, mall = self.cold(fixture, session, mall)
                    raw = self.packet(fixture, 0x45EB, struct.pack('>i', 0))
                    before = deepcopy(mall.store.state)
                    poor = deepcopy(before)
                    poor.wallets['silver'] = 110999999
                    mall.store._commit(poor)
                    mall._restore()
                    saved = mall.store.path.read_bytes()
                    self.assertLess(self.ack(session.handle_request(0x45EB, raw)), 0)
                    self.unchanged(mall, poor, saved)
                    mall.store._commit(before)
                    mall._restore()
                    saved = mall.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase71 isolated zhenpai write failure')):
                        self.assertLess(self.ack(session.handle_request(0x45EB, raw)), 0)
                    self.unchanged(mall, before, saved)
                    replies = session.handle_request(0x45EB, raw)
                    self.assertEqual(self.ack(replies), 0, fixture.case.events[-2:])
                    expected = deepcopy(before)
                    expected.items = [i for i in expected.items if i.template_id != STONE]
                    expected.wallets['silver'] -= 111000000
                    expected.cultivation['zhenpai'] = dict(slots={'0': dict(group=70500, level=1, cuixing=False)})
                    expected.fashion_owned[4517] = 0
                    expected.achievements['counters']['256'] = before.achievements['counters'].get('256', 0) + 111000000
                    token = 'cv_' + sha256(session.cultivation.nonce.encode() + b'\0zhenpai\0' + raw).hexdigest()
                    expected.cultivation_history[token] = dict(system='zhenpai', command=dict(action='upgrade', position=0),
                        response=[protocol.operation('upgrade', 0).hex()])
                    self.assertEqual(mall.store.state.achievements, expected.achievements)
                    self.assertEqual(mall.store.state, expected)
                    self.assertEqual(totals(mall.store.state), totals(before) - Counter({STONE: 20}))
                    self.assertIn(protocol.operation('upgrade', 0), replies)
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(self.ack(session.handle_request(0x45EB, raw)), 0)
                    self.unchanged(mall, expected, saved)
                    session, mall = self.cold(fixture, session, mall)
                    cases += 1
        self.assertEqual(cases, 6)
        session.close()


if __name__ == '__main__':
    unittest.main()
