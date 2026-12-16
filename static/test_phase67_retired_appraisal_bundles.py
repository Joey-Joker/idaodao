"""鉴赏之心四源：原请求开盒、退役补偿、领取、使用与临时角色冷登录。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import family_drunk_mail_protocol as mail
from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture
from static import test_phase57_craft_bundles as craft_fixture
from static import test_phase63_affix_bundles as session_fixture
from static.test_phase49_original_fixed_bindings import request, result
from static.test_native_select_gifts import request as use_request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase67_retired_appraisal_bundles_baseline_20261201.json'
RETIRED, PILL = 450041001, 18020005


def totals(state):
    counts = Counter()
    for item in state.items:
        counts[item.template_id] += item.count
    return counts


class RetiredAppraisalRules(unittest.TestCase):
    test_each_open_save_failure_rolls_back_and_retries = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_source_wallet_exact_caps_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase67_retired_rules_')
        self.addCleanup(temp.cleanup)
        self.root, self.wall, self.mono, self.events = Path(temp.name), [1796011200.], [100.], []

    def connect(self, *args, **kwargs):
        mall, gifts, role = gender_fixture.GenderGiftCompletionTests.connect(self, *args, **kwargs)
        gifts.clock = lambda: self.mono[0]
        mall.store.mono_clock = lambda: self.mono[0]
        return mall, gifts, role

    def test_original_levels_batches_merged_slots_and_exact_cooldowns(self):
        for box in self.baseline['candidate_ids']:
            rule = self.rules['items'][str(box)]
            for label, level, batch in [('level', rule['min_level'] - 1, 1), ('batch', 150, rule['batch_max'] + 1)]:
                mall, gifts, _ = self.connect(box, label=f'{box}-{label}', level=level)
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80, request(batch=batch))), 0)
                self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (before, saved))
            amounts = Counter()
            for grant in rule['grants']:
                amounts[grant['template_id']] += grant['count']
            slots = sum((count + self.mall_catalog.policies[tid].stack_limit - 1) // self.mall_catalog.policies[tid].stack_limit for tid, count in amounts.items())
            for available in sorted({max(0, slots - 2), slots - 1}):
                mall, gifts, _ = self.connect(box, label=f'{box}-bag-{available}', free=[p for p in range(32) if p != 7][:available])
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                error = result(gifts.handle_request(0x3E80, request()))
                if available + 1 >= slots:
                    self.assertEqual(error, 0)
                else:
                    self.assertLess(error, 0)
                    self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (before, saved))
            self.mono[0] = 100.
            mall, gifts, _ = self.connect(box, label=f'{box}-cooldown')
            draft = deepcopy(mall.store.state)
            draft.items.append(NormalItem(box, draft.next_guid, 1, 8, flags=1))
            draft.next_guid += 1
            mall.store._commit(draft)
            mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80, request())), 0)
            self.mono[0] = 100. + rule['cooldown_ms'] / 1000 - .001
            saved = mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80, request(tick=2, slot=8))), 0)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.mono[0] += .001
            self.assertEqual(result(gifts.handle_request(0x3E80, request(tick=2, slot=8))), 0)

    def test_four_original_rules_nine_rows_and_all_3600_previous_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 9)
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in expected.items() if k != 'wallets'})
            self.assertNotIn(key, self.rules['unsupported'])
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(sum(g['count'] for g in self.rules['items']['1002144']['grants'] if g['template_id'] == RETIRED), 32950)

    def test_twenty_opening_binding_default_single_max_cases_merge_repeated_rows_and_cold_replay(self):
        cases = 0
        for key, rule in self.baseline['expected_rules'].items():
            for flags in (0, 1):
                for batch in ([0, 1, rule['batch_max']] if rule['batch_max'] > 1 else [0, 1]):
                    with self.subTest(box=key, flags=flags, batch=batch):
                        quantity = batch or 1
                        label = f'{key}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=label, count=quantity)
                        gifts.clock = lambda: self.mono[0]
                        before = deepcopy(mall.store.state)
                        raw = request(batch=batch)
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0, self.events[-1:])
                        expected = Counter()
                        for grant in rule['grants']:
                            expected[grant['template_id']] += grant['count'] * quantity
                        self.assertEqual(totals(mall.store.state), expected)
                        self.assertTrue(all(i.flags == 1 and (i.expire_time, i.expire_duration) == (0, 0) for i in mall.store.state.items))
                        wallets = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            wallets[grant['currency']] = wallets.get(grant['currency'], 0) + grant['count'] * quantity
                        self.assertEqual(mall.store.state.wallets, wallets)
                        for name, value in vars(before).items():
                            if name not in {'items', 'wallets', 'next_guid', 'receipts', 'gift_ready_at'}:
                                self.assertEqual(getattr(mall.store.state, name), value, name)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(int(key), flags=flags, label=label, count=quantity)
                        self.assertEqual(cold.store.state, mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, 20)

    def test_strict_scripts_and_every_source_direct_reward_lifetime_stay_guarded(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'), dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.subTest(box=box, change=change), self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for key in self.baseline['original_rows']:
            if int(key) == PILL:
                continue
            source = key if int(key) in self.baseline['candidate_ids'] else next(
                box for box, row in self.baseline['expected_rules'].items() if int(key) in {g['template_id'] for g in row['grants']})
            changed = deepcopy(self.policies)
            changed[key]['expire_type'] = 1
            document = deepcopy(self.rules)
            del document['items'][source]
            raw = json.dumps(changed).encode()
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            self.assertNotIn(source, document['items'], (key, source))
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class RetiredAppraisalSessions(unittest.TestCase):
    packet = session_fixture.AffixBundleSessions.packet
    ack = session_fixture.AffixBundleSessions.ack
    cold = session_fixture.AffixBundleSessions.cold
    craft_request = craft_fixture.CraftBundleSessionTests.craft_request

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def enter(self, fixture):
        session, mall = fixture.enter()
        session.cultivation.clock = lambda: fixture.wall[0]
        return session, mall

    def make_fixture(self):
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=1000000000, bound_silver=0, xiuwei=0)
        mall.store._commit(base)
        mall._restore()
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags=1, batch=1):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=batch or 1, bound=flags), f'{box * 10000 + flags * 1000 + batch:032x}')
        fixture.mono[0] += 1
        item = next(i for i in mall.store.state.items if i.template_id == box)
        fixture.tick += 1
        raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch, indices=(), amounts=())
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        expected = Counter()
        for grant in self.baseline['expected_rules'][str(box)]['grants']:
            expected[grant['template_id']] += grant['count'] * (batch or 1)
        self.assertEqual(totals(mall.store.state), totals(base) + expected)
        return raw

    def unchanged(self, mall, before, saved):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def except_fields(self, mall, before, fields):
        for key, value in vars(before).items():
            if key not in fields:
                self.assertEqual(getattr(mall.store.state, key), value, key)

    def rows(self, fixture, session, mall):
        import meridian_item_compensation as compensation
        rows = list(compensation.incoming(mall.store.state.meridian_compensation_mail, fixture.actor))
        for index, row in enumerate(rows):
            digest = sha256(f'meridian-item-compensation:{fixture.actor}:{index}'.encode('ascii')).digest()
            self.assertEqual(row['id'], (1 << 48) | int.from_bytes(digest[:6], 'big'))
            self.assertEqual((row['mail_template'], row['attachments'], row['attachment_flags']),
                             (10006, ((PILL, row['count']),), {PILL: 1}))
        return rows

    def mail_request(self, fixture, mid, row=None, mode=None, slot=None):
        body = bytes(20) if row is None else struct.pack('>iQQ', 1, 0, row['id'])
        if mode is not None:
            body += struct.pack('>i', mode)
        if slot is not None:
            body += struct.pack('>i', slot)
        return self.packet(fixture, mid, body)

    def recover(self, fixture, session, mall, raw=None):
        before = deepcopy(mall.store.state)
        total = totals(before)[RETIRED]
        expected = deepcopy(before)
        expected.items = [i for i in expected.items if i.template_id != RETIRED]
        expected.meridian_compensation_mail.extend(
            dict(item=RETIRED, count=min(50000, total - start), sent=int(fixture.wall[0]), read_at=0, claimed=False)
            for start in range(0, total, 50000))
        replies = session.handle_request(mail.LIST_REQ, raw or self.mail_request(fixture, mail.LIST_REQ))
        self.ack(replies, mail.LIST_RSP)
        self.assertEqual(mall.store.state, expected)
        rows = self.rows(fixture, session, mall)
        self.assertEqual(sum(r['count'] for r in rows), total)
        return rows

    def claim(self, fixture, session, mall, row, raw=None):
        before = deepcopy(mall.store.state)
        raw = raw or self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
        replies = session.handle_request(mail.CLAIM_REQ, raw)
        self.assertIn(mail.claim_result(row['id']), replies, fixture.case.events[-2:])
        expected = deepcopy(before)
        expected.meridian_compensation_mail[row['meridian_compensation_batch']].update(claimed=True, read_at=int(fixture.wall[0]))
        remaining = row['count']
        limit = mall.catalog.policies[PILL].stack_limit
        for index, item in enumerate(expected.items):
            if item.template_id == PILL:
                add = min(limit - item.count, remaining)
                expected.items[index] = replace(item, count=item.count + add)
                remaining -= add
        positions = {i.position for i in expected.items}
        while remaining:
            position = next(p for p in range(expected.bag_slots) if p not in positions)
            amount = min(limit, remaining)
            expected.items.append(NormalItem(PILL, expected.next_guid, amount, position, flags=1))
            expected.next_guid += 1
            remaining -= amount
            positions.add(position)
        self.assertEqual(mall.store.state, expected)
        saved = mall.store.path.read_bytes()
        self.assertEqual(session.handle_request(mail.CLAIM_REQ, raw), [mail.claim_result(row['id'])])
        self.unchanged(mall, expected, saved)

    def use_pills(self, fixture, session, mall):
        before_total = totals(mall.store.state)[PILL]
        wallet = mall.store.state.wallets['xiuwei']
        while totals(mall.store.state)[PILL]:
            before = deepcopy(mall.store.state)
            item = next(i for i in before.items if i.template_id == PILL)
            count = min(9999, item.count)
            fixture.mono[0] += 1
            fixture.tick += 1
            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=count, indices=(), amounts=())
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
            expected_items = [replace(i, count=i.count - count) if i.guid == item.guid else i for i in before.items if i.guid != item.guid or i.count > count]
            self.assertEqual(sorted(mall.store.state.items, key=lambda i: i.position), sorted(expected_items, key=lambda i: i.position))
            expected_wallets = before.wallets | {'xiuwei': before.wallets['xiuwei'] + count * 5000}
            self.assertEqual(mall.store.state.wallets, expected_wallets)
            self.except_fields(mall, before, {'items', 'wallets', 'receipts', 'gift_ready_at'})
            saved = mall.store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.wallets['xiuwei'], wallet + before_total * 5000)

    def consume_other_rewards(self, fixture, session, mall, box, *, choice=0):
        from gm_core import execute
        if box == 1002144:
            item = next(i for i in mall.store.state.items if i.template_id == 450013001)
            fixture.mono[0] += 1
            fixture.tick += 1
            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, indices=(choice,), amounts=(1,))
            before = totals(mall.store.state)
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            target = self.baseline['select_rule']['choices'][choice]['grants'][0]['template_id']
            before[450013001] -= 1
            before[target] += 1
            self.assertEqual(totals(mall.store.state), +before)
            # 原进阶包只给构思；构念5个是明确的制作前置夹具。
            execute(mall, dict(action='grant', template_id=450011002, count=5, bound=1), f'{670000 + choice:032x}')
        if box in (1002143, 1002144):
            consumer = self.baseline['consumer_recipe']
            before = deepcopy(mall.store.state)
            raw = self.craft_request(fixture, mall, 30001, consumer['materials'])
            with patch.object(session.identity.rng, 'randrange', return_value=0) as draw:
                replies = session.handle_request(0x45CF, raw)
            self.assertEqual(struct.unpack_from('>i', self.ack(replies, 0x45D0), 16)[0], 0, fixture.case.events[-2:])
            draw.assert_called_once_with(6000)
            expected = totals(before)
            expected.subtract({m['template_id']: m['amount'] for m in consumer['materials']})
            product = consumer['products'][0]
            expected[product['template_id']] += product['amount']
            self.assertEqual(totals(mall.store.state), +expected)
            self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] - int(consumer['recipe']['raw']['nMoneyCost']))

    def test_twenty_career_flows_all_sources_bindings_default_single_max_mail_claim_use_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        cases, largest = 0, 0
        for box in self.baseline['candidate_ids']:
            rule = self.baseline['expected_rules'][str(box)]
            for flags in (0, 1):
                for batch in ([0, 1, rule['batch_max']] if rule['batch_max'] > 1 else [0, 1]):
                    with self.subTest(box=box, flags=flags, batch=batch):
                        self.open_source(fixture, session, mall, base, box, flags, batch)
                        session, mall = self.cold(fixture, session, mall)
                        rows = self.recover(fixture, session, mall)
                        largest = max(largest, len(rows))
                        session, mall = self.cold(fixture, session, mall)
                        self.assertEqual(self.rows(fixture, session, mall), rows)
                        for row in rows:
                            self.claim(fixture, session, mall, row)
                        session, mall = self.cold(fixture, session, mall)
                        self.use_pills(fixture, session, mall)
                        self.consume_other_rewards(fixture, session, mall, box, choice=flags)
                        session, mall = self.cold(fixture, session, mall)
                        saved, before = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                        for row in rows:
                            raw = self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
                            self.assertEqual(session.handle_request(mail.CLAIM_REQ, raw), [mail.claim_result(row['id'])])
                        self.unchanged(mall, before, saved)
                        cases += 1
        self.assertEqual((cases, largest), (20, 6))
        session.close()

    def test_each_source_recovery_and_claim_write_failures_same_bytes_retry_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.open_source(fixture, session, mall, base, box)
                raw = self.mail_request(fixture, mail.LIST_REQ)
                saved, before = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase67 isolated recovery failure')):
                    self.assertIn(mail.mail_list([], error=-1), session.handle_request(mail.LIST_REQ, raw))
                self.unchanged(mall, before, saved)
                row, = self.recover(fixture, session, mall, raw)
                saved, before = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                raw = self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase67 isolated claim failure')):
                    self.assertIn(mail.claim_result(row['id'], -1), session.handle_request(mail.CLAIM_REQ, raw))
                self.unchanged(mall, before, saved)
                session, mall = self.cold(fixture, session, mall)
                self.claim(fixture, session, mall, row, raw)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_wrong_modes_slots_missing_mail_and_malformed_packets_preserve_unclaimed_reward(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 2220408)
        row, = self.recover(fixture, session, mall)
        saved, before = mall.store.path.read_bytes(), deepcopy(mall.store.state)
        for changed, mode, slot in ((row, mail.CLAIM_MONEY, None), (row, mail.CLAIM_ITEM, 1), (dict(row, id=row['id'] + 1), mail.CLAIM_ITEMS, None)):
            raw = self.mail_request(fixture, mail.CLAIM_REQ, changed, mode, slot)
            self.assertIn(mail.claim_result(changed['id'], -1), session.handle_request(mail.CLAIM_REQ, raw))
            self.unchanged(mall, before, saved)
        raw = self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
        wrong_actor = bytearray(raw)
        struct.pack_into('>Q', wrong_actor, 16, fixture.actor + 1)
        for invalid in (raw[:-1], raw + b'\0', bytes(wrong_actor)):
            self.assertEqual(session.handle_request(mail.CLAIM_REQ, invalid), [])
            self.unchanged(mall, before, saved)
        session, mall = self.cold(fixture, session, mall)
        self.claim(fixture, session, mall, row)
        session.close()

    def test_full_bag_keeps_mail_then_one_freed_slot_allows_claim(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 2220408)
        row, = self.recover(fixture, session, mall)
        draft = deepcopy(mall.store.state)
        occupied = {i.position for i in draft.items}
        for position in range(draft.bag_slots):
            if position not in occupied:
                draft.items.append(NormalItem(2002018, draft.next_guid, 9999, position, flags=1))
                draft.next_guid += 1
        mall.store._commit(draft)
        mall._restore()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        raw = self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
        self.assertIn(mail.claim_result(row['id'], -1), session.handle_request(mail.CLAIM_REQ, raw))
        self.unchanged(mall, before, saved)
        draft = deepcopy(before)
        draft.items.pop()
        mall.store._commit(draft)
        mall._restore()
        self.claim(fixture, session, mall, row, raw)
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_real_compensation_pills_exact_xiuwei_cap_and_one_over_are_atomic(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 2220408)
        row, = self.recover(fixture, session, mall)
        self.claim(fixture, session, mall, row)
        with_pills = deepcopy(mall.store.state)
        for extra in (0, 1):
            draft = deepcopy(with_pills)
            draft.wallets['xiuwei'] = 30000000000 - 1000000 + extra
            mall.store._commit(draft)
            mall._restore()
            item = next(i for i in draft.items if i.template_id == PILL)
            fixture.mono[0] += 1
            fixture.tick += 1
            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=200, indices=(), amounts=())
            saved, before = mall.store.path.read_bytes(), deepcopy(mall.store.state)
            error = result(session.handle_request(0x3E80, raw))
            if extra:
                self.assertLess(error, 0)
                self.unchanged(mall, before, saved)
            else:
                self.assertEqual(error, 0)
                self.assertEqual(mall.store.state.wallets['xiuwei'], 30000000000)
                self.assertEqual(mall.store.state.items, [i for i in before.items if i.template_id != PILL])
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_six_original_select_choices_use_actual_advanced_gift_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 1002144)
        self.recover(fixture, session, mall)
        opened = deepcopy(mall.store.state)
        for index in range(6):
            mall.store._commit(deepcopy(opened))
            mall._restore()
            self.consume_other_rewards(fixture, session, mall, 1002144, choice=index)
            session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()
