"""三种原鲜花礼包到临时双角色、原奖励和六小时装扮的完整链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import patch

from actor_activity_state import day_start
from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from gm_core import execute
from money_protocol import build_money_sync
import native_bliss_flower as fragrance
import native_flower_gifts as flowers
import native_inventory_store
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore, read_purchase_save
from native_role_store import save_roles
from original_bag_layout import allocation_slots
from static import test_career_session_integration as career
from static import test_phase58_growth_bundles as growth
from static.mall import test_flower_gifts as fixture
from static.mall.emulate_empty_actor import CPU
from static.mall.test_rally_session import packet, request as native_request
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals
from weekly_calendar_state import week_start

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase81_flower_bundles_baseline_20261201.json'


class FlowerBundleRules(unittest.TestCase):
    setUp = growth.GrowthBundleTests.setUp
    connect = growth.GrowthBundleTests.connect
    test_three_source_save_failures_same_byte_retry = growth.GrowthBundleTests.test_all_92_failed_saves_roll_back_then_same_request_retries
    test_source_original30_level_single_batch_slots_and200ms = growth.GrowthBundleTests.test_all_original_level_batch_bag_slot_and_cooldown_boundaries
    test_ten_two_currency_exact_capacity_and_one_over = growth.GrowthBundleTests.test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_three_exact_rules_six_original_items_two_xml_rows_and3653_old_hashes(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3691, 2721))
        self.assertEqual(len(self.baseline['original_rows']), 6)
        additions = set(map(str, self.baseline['candidate_ids'])) | {'20261094',
            '1001847','1801034','1801043','2490269','2490658','2490659','2491135','2491181','2491407','2491408',
            '2491409','3000353','20271056','20271057','20271058','20271059','40103322','40103333','40103334',
            '1001118','1001376','1001408','1001409','1001415','1001837','1001838','1001839','1001840','1001848',
            '1801435','2400221','2490982','3000137','3000344'}
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), additions)
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - additions)
        for key, row in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], {k: v for k, v in row.items() if k != 'wallets'})
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(flowers.rules(), {int(k): v for k, v in self.baseline['original_flowers'].items()})
        fragrance_rule = dict(self.baseline['original_fragrance_rule'])
        for key in ('blockers', 'timed_appearance'):
            fragrance_rule[key] = tuple(fragrance_rule[key])
        self.assertEqual(self.rules['items']['40103049'], fragrance_rule)
        self.assertEqual(set(self.baseline['original_flower_xml']['rows']), {'40103033', '40103050'})

    def test_twelve_bindings_default_single_exact_wallet_wire_and_complete_cold(self):
        for box in self.baseline['candidate_ids']:
            row = self.baseline['expected_rules'][str(box)]
            for flags in (0, 1):
                for batch in (0, 1):
                    label = f'{box}-{flags}-{batch}'
                    mall, gifts, _ = self.connect(box, flags=flags, label=label)
                    mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                        weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)], accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                    before, wire = deepcopy(mall.store.state), bytearray(mall.money())
                    raw = request(slot=7, actor=mall.actor, batch=batch, indices=(), amounts=())
                    self.assertEqual(result(replies := gifts.handle_request(0x3e80, raw)), 0)
                    self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] for g in row['grants']}))
                    self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                    wallets = dict(before.wallets)
                    for grant in row['wallet_grants']:
                        currency = grant['currency']; wallets[currency] = wallets.get(currency, 0) + grant['count']
                        struct.pack_into('>Q', wire, 20 + 8 * {'bound_silver': 1, 'bound_points': 2}[currency], wallets[currency])
                    self.assertEqual(mall.store.state.wallets, wallets)
                    self.assertEqual([p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6cd], [bytes(wire)])
                    self.assertIn(build_used(box, 1, 1), replies)
                    for field, value in vars(before).items():
                        if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                            self.assertEqual(getattr(mall.store.state, field), value, field)
                    after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertEqual(result(gifts.handle_request(0x3e80, raw)), 0)
                    self.assertEqual((mall.store.state, mall.store.path.read_bytes()), (after, saved))
                    cold, handler, _ = self.connect(box, flags=flags, label=label)
                    self.assertEqual(cold.store.state, after)
                    self.assertEqual(result(handler.handle_request(0x3e80, raw)), 0)
                    self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_strict_scripts_six_lifetime_edges_and_unrelated_unknowns_remain_guarded(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for tid in self.baseline['candidate_ids']:
            row = self.rows[str(tid)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'),
                    dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read, checks = Path.read_bytes, 0
        for tid in self.baseline['source_reward_lifetime_ids']:
            for source, row in self.baseline['expected_rules'].items():
                if int(source) != tid and not any(g['template_id'] == tid for g in row['grants']):
                    continue
                policies, document = deepcopy(self.policies), deepcopy(self.rules)
                policies[str(tid)]['expire_type'] = 1
                raw = json.dumps(policies).encode(); del document['items'][source]
                with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                    apply_simple_rules(document)
                self.assertNotIn(source, document['items']); checks += 1
        self.assertEqual(checks, 6)
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class FlowerBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def setUp(self):
        from native_identity import Identity
        self.g = fixture.FlowerGiftTests(); self.g.now = 1795053600
        self.mono, self.tick = 100., 8100
        g = self.g
        store_factory = lambda *a, **kw: PurchaseStore(*a, **(kw | dict(wall_clock=lambda: g.now, mono_clock=lambda: self.mono)))
        identity_factory = lambda *a, **kw: Identity(*a, **(kw | dict(clock=lambda: g.now)))
        for guard in (patch('native_mall.PurchaseStore', side_effect=store_factory), patch('native_identity.Identity', side_effect=identity_factory)):
            guard.start(); self.addCleanup(guard.stop)
        self.addCleanup(g.doCleanups); g.setUp()
        g.now = day_start(g.now) + 3600
        self.bases = []
        for session, store in zip(g.sessions, (g.source, g.dest), strict=True):
            session.gifts.clock = lambda: self.mono
            draft = deepcopy(store.state)
            draft.items = [i for i in draft.items if i.template_id not in (40103033, 40103050, 40103049)]
            draft.wallets.update(silver=0, bound_silver=0, bound_points=0)
            store._commit(draft); session.active[2]._restore()
            self.bases.append(deepcopy(store.state))

    def reset(self):
        for session, store, base in zip(self.g.sessions, (self.g.source, self.g.dest), self.bases, strict=True):
            draft = deepcopy(base); draft._social_revision = store.state._social_revision
            store._commit(draft); session.active[2]._restore(); session.flower_gifts.reward_count = draft.social['flowers'].get('rewards', 0); session.timed_appearance.sync()

    def advance(self, seconds):
        self.mono += seconds
        self.g.now += seconds

    def unchanged(self, before, disk):
        self.assertEqual([s.state for s in (self.g.source, self.g.dest)], before)
        self.assertEqual([s.path.read_bytes() for s in (self.g.source, self.g.dest)], disk)

    def raw_use(self, actor, item, batch=1):
        self.tick += 1
        return request(actor=actor, slot=item.position, tick=self.tick, batch=batch, indices=(), amounts=())

    def open_source(self, box, flags=1, *, second=False):
        self.reset(); g = self.g; mall = g.left.active[2]
        execute(mall, dict(action='grant', template_id=box, count=2 if second else 1, bound=flags), f'{box*10+flags:032x}')
        sources = [i for i in g.source.state.items if i.template_id == box]
        if second and len(sources) == 1:
            draft = deepcopy(g.source.state); first, = sources; draft.items.remove(first)
            guid = g.source.allocate_guid(draft, g.source.inventory_guids(draft) | {first.guid})
            occupied = {i.position for i in draft.items} | {first.position}
            sources = [replace(first, count=1), replace(first, guid=guid, count=1, position=next(n for n in range(32) if n not in occupied))]
            draft.items.extend(sources); g.source._commit(draft); mall._restore()
        item = sources[-1]
        before = deepcopy(g.source.state); raw = self.raw_use(g.src, item, 0 if second else 1)
        self.advance(1)
        self.assertEqual(result(replies := g.left.handle_request(0x3e80, raw)), 0)
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(totals(g.source.state), totals(before) - Counter({box: 1}) + Counter({x['template_id']: x['count'] for x in rule['grants']}))
        self.assertIn(build_used(box, 1, 1), replies)
        wallet = dict(before.wallets)
        for grant in rule['wallet_grants']:
            wallet[grant['currency']] += grant['count']
        self.assertEqual(g.source.state.wallets, wallet)
        after, disk = deepcopy(g.source.state), g.source.path.read_bytes()
        self.assertEqual(result(g.left.handle_request(0x3e80, raw)), 0)
        self.assertEqual((g.source.state, g.source.path.read_bytes()), (after, disk))
        if second:
            self.assertIn(sources[0], g.source.state.items)
        return rule['grants'][0]['template_id'], rule['grants'][0]['count']

    def send_raw(self, rows, *, mode=1, target=None):
        self.tick += 1
        return self.g.send(rows, tick=self.tick, mode=mode, recipient=target)

    def expected_delivery(self, rows, raw):
        from achievement_events import record, record_changes
        g = self.g; left, right = deepcopy(g.source.state), deepcopy(g.dest.state)
        values = self.baseline['original_flowers']
        popularity = sum(values[str(t)]['iValue'] * n for t, n in rows)
        affinity = sum(values[str(t)]['iFriendValue'] * n for t, n in rows)
        experience = sum(values[str(t)]['iTongXinExp'] * n for t, n in rows)
        for tid, quantity in rows:
            candidates = sorted([i for i in left.items if i.template_id == tid], key=lambda i: (not bool(i.flags & 1), i.position))
            remaining = quantity
            for item in candidates:
                take = min(remaining, item.count); left.items.remove(item); remaining -= take
                if item.count > take:
                    left.items.append(replace(item, count=item.count-take))
                if not remaining:
                    break
            self.assertEqual(remaining, 0)
        record(left, 75); record(right, 76)
        for side, other, direction in ((left, g.dst, 'sent'), (right, g.src, 'received')):
            flow = side.social['flowers']
            if not flow:
                flow.update(sent=[0]*5, received=[0]*5, affinity={}, tongxin={}, receipts=[], rewards=0, notice_until=0)
            if direction == 'received':
                flow['received_gifts'] = max(flow.get('received_gifts', 0), side.achievements.get('counters', {}).get('364', 0))
            old = flow[direction]; week, day = week_start(g.now), day_start(g.now)
            flow[direction] = [old[0]+popularity, (old[1] if old[2] == week else 0)+popularity, week, (old[3] if old[4] == day else 0)+popularity, day]
            key = f'{other:016x}'; flow['affinity'][key] = flow['affinity'].get(key, 0)+affinity
            if key in side.social['personal_friends']:
                side.social['personal_friends'][key] += affinity
            if left.social['tongxin'] is not None and right.social['tongxin'] is not None:
                bond = f"{left.social['tongxin']['id']:016x}"
                flow['tongxin'][bond] = flow['tongxin'].get(bond, 0)+experience
        for tid, quantity in rows:
            row = values[str(tid)]
            for reward, count in zip(row['iRewardItemIdArray'], row['iItemCountArray'], strict=True):
                g.dest._deliver(right, Offer(f'flower.{reward}', reward, count, 'points', 0, 1), quantity)
                right.social['flowers']['rewards'] += count * quantity
            if row['iBuffId']:
                right.social['flowers']['notice_until'] = g.now + row['iBuffSec']
        left.social['flowers']['receipts'].append(sha256(g.left.active[2].nonce.encode() + raw).hexdigest())
        record_changes(g.source.state, left, g.source); record_changes(g.dest.state, right, g.dest)
        return [left, right]

    def deliver(self, rows, *, raw=None, mode=1):
        g = self.g; raw = raw or self.send_raw(rows, mode=mode)
        expected = self.expected_delivery(rows, raw)
        profiles = [deepcopy(s.profile) for s in g.sessions]
        self.assertEqual(g.result(g.left.handle_request(flowers.SEND, raw)), (mode, 0, g.dst))
        self.assertEqual([s.state for s in (g.source, g.dest)], expected)
        self.assertEqual([s.profile for s in g.sessions], profiles)
        self.assertEqual(g.source.state.wallets, expected[0].wallets)
        before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
        self.assertEqual(g.result(g.left.handle_request(flowers.SEND, raw)), (mode, 0, g.dst))
        self.unchanged(before, disk)
        return raw

    def consume_fragrance(self, *, failure=False):
        g = self.g; item = next(i for i in g.dest.state.items if i.template_id == fragrance.FRAGRANCE_ITEM)
        self.advance(4)
        raw = self.raw_use(g.dst, item, 0)
        before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
        expected = deepcopy(before[1]); expected.items.remove(item)
        if item.count > 1:
            expected.items.append(replace(item, count=item.count-1))
        expected.firework_ashes = {k: v for k, v in expected.firework_ashes.items() if v > g.now}
        expected.firework_ashes[fragrance.FRAGRANCE] = g.now + 21600
        offer = Offer('use.40103049.1.0', 40103049, 1, 'points', 0, 1)
        expected.receipts[f'gift.{g.right.gifts.nonce}.{sha256(raw).hexdigest()}'] = dict(lines=[dict(asdict(offer), quantity=1)])
        expected.gift_ready_at = {k: v for k, v in expected.gift_ready_at.items() if v > self.mono}
        expected.gift_ready_at[40103049] = self.mono + 3
        if failure:
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('phase81 fragrance failure')) as failed:
                self.assertLess(result(g.right.handle_request(0x3e80, raw)), 0)
            failed.assert_called_once(); self.unchanged(before, disk)
            self.assertNotIn(fragrance.FRAGRANCE, g.right.timed_appearance.published)
        self.assertEqual(result(replies := g.right.handle_request(0x3e80, raw)), 0)
        self.assertIn(build_used(40103049, 1, 1), replies)
        self.assertEqual(g.dest.state, expected)
        self.assertEqual(g.source.state, before[0])
        self.assertIn(fragrance.FRAGRANCE, g.right.timed_appearance.published)
        current, saved = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
        self.assertEqual(result(g.right.handle_request(0x3e80, raw)), 0); self.unchanged(current, saved)
        return raw

    def cold_pair(self, *, changing_levels=False):
        from native_raid_team import Registry
        g = self.g
        expected, profiles = [deepcopy(s.state) for s in (g.source, g.dest)], [deepcopy(s.profile) for s in g.sessions]
        for state in expected:
            state.items.sort(key=lambda i: i.position)
            state.gift_ready_at = {k: v for k, v in state.gift_ready_at.items() if v > self.mono}
        old_nonces = [s.session_nonce for s in g.sessions]
        for s in g.sessions:
            s.close()
        registry = Registry(wall_clock=lambda: g.now); sessions = []
        helper = career.CareerSessionTests()
        helper.uid = career.decode_create_request(career.captured(0x2f8, 1))['uid']
        for role in (g.sender, g.recipient):
            server, client = socket.socketpair(); self.addCleanup(server.close); self.addCleanup(client.close)
            session = career.create_career_handlers(career.CANDIDATE, lambda *a, **kw: None, team_registry=registry)[0]
            self.addCleanup(session.close); session.bind_connection(server); helper.login(session); helper.select(session, role)
            session.gifts.clock = lambda: self.mono
            session.handle_request(0xd47, native_request(0xd47, role['actor_id'], struct.pack('>III', role['map_id'], 0, 0)))
            sessions.append(session)
        g.sessions = sessions; g.left, g.right = sessions
        g.source, g.dest = [s.active[2].store for s in sessions]
        if not changing_levels:
            self.assertEqual([s.state for s in (g.source, g.dest)], expected)
            self.assertEqual([s.profile for s in sessions], profiles)
        self.assertTrue(all(s.session_nonce != old for s, old in zip(sessions, old_nonces, strict=True)))

    def test_six_source_flags_all_actual_flowers_rewards_use_and_complete_cold_pair(self):
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    tid, count = self.open_source(box, flags)
                    self.deliver([(tid, count)], mode=flags)
                    self.assertEqual(totals(self.g.source.state), totals(self.bases[0]))
                    row = self.baseline['original_flowers'][str(tid)]
                    self.assertEqual(self.g.source.state.social['flowers']['sent'][0], row['iValue'] * count)
                    self.assertEqual(self.g.dest.state.social['flowers']['received'][0], row['iValue'] * count)
                    self.assertEqual(totals(self.g.dest.state)[40103049], count if tid == 40103050 else 0)
                    if tid == 40103050:
                        # Use the real receiver reward before a recipient inventory poll.
                        self.consume_fragrance()
                        self.cold_pair()
                        if count == 2:
                            item = next(i for i in self.g.dest.state.items if i.template_id == 40103049)
                            before, disk = [deepcopy(s.state) for s in (self.g.source, self.g.dest)], [s.path.read_bytes() for s in (self.g.source, self.g.dest)]
                            self.assertLess(result(self.g.right.handle_request(0x3e80, self.raw_use(self.g.dst, item))), 0)
                            self.unchanged(before, disk)
                            self.advance(21600)
                            self.g.right.timed_appearance.sync()
                            self.assertNotIn(fragrance.FRAGRANCE, self.g.right.timed_appearance.published)
                            self.consume_fragrance()
                        self.assertEqual(totals(self.g.dest.state)[40103049], 0)
                    self.cold_pair()

    def test_actual_source_sender60_reject_61_accept_receiver1_and_no_social_prerequisite(self):
        g = self.g; g.sender['level'] = 60; g.recipient['level'] = 1
        save_roles(g.root / 'offline_roles.json', [g.sender, g.recipient]); self.cold_pair(changing_levels=True)
        tid, count = self.open_source(40103332)
        raw = self.send_raw([(tid, count)])
        before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
        self.assertLess(g.result(g.left.handle_request(flowers.SEND, raw))[1], 0); self.unchanged(before, disk)
        g.sender['level'] = 61; save_roles(g.root / 'offline_roles.json', [g.sender, g.recipient]); self.cold_pair(changing_levels=True)
        for session, store in zip(g.sessions, (g.source, g.dest), strict=True):
            draft = deepcopy(store.state); draft.social['personal_friends'] = {}; draft.social['tongxin'] = None
            store._commit(draft); session.active[2]._restore()
        self.deliver([(tid, count)], raw=raw)
        self.assertEqual(g.dest.state.social['flowers']['tongxin'], {})
        self.consume_fragrance(); self.cold_pair()

    def test_source_selected_second_guid_actual_split_bound_first_and_full_sender_bag(self):
        for box in self.baseline['candidate_ids']:
            tid, count = self.open_source(box, second=True); g = self.g
            draft = deepcopy(g.source.state)
            # These two unbound flowers are explicitly preexisting inventory, not source rewards.
            g.source._deliver(draft, Offer('phase81.preexisting.unbound', tid, 2, 'points', 0, 0), 1)
            if count == 2:
                bound, = [i for i in draft.items if i.template_id == tid and i.flags & 1]
                draft.items.remove(bound); first = replace(bound, count=1)
                guid = g.source.allocate_guid(draft, g.source.inventory_guids(draft) | {bound.guid})
                occupied = {i.position for i in draft.items} | {bound.position}
                second = replace(bound, guid=guid, count=1, position=next(n for n in range(32) if n not in occupied))
                draft.items.extend([first, second])
            for position in range(32):
                if position not in {i.position for i in draft.items}:
                    guid = g.source.allocate_guid(draft, g.source.inventory_guids(draft))
                    draft.items.append(NormalItem(150241, guid, 1, position, flags=1))
            g.source._commit(draft); g.left.active[2]._restore()
            unbound, = [i for i in draft.items if i.template_id == tid and not i.flags & 1]
            self.assertEqual(len(draft.items), 32)
            self.deliver([(tid, count)])
            self.assertIn(unbound, g.source.state.items)
            self.assertEqual(totals(g.source.state)[box], 1)
            self.assertFalse(any(i.template_id == tid and i.flags & 1 for i in g.source.state.items))
        self.cold_pair()

    def test_actual_two_flowers_full_recipient_bag_exact_space_and_three_journal_boundaries(self):
        for failure in ('journal', 'sender', 'receiver'):
            tid, count = self.open_source(40103332); g = self.g
            empty = deepcopy(g.dest.state); full = deepcopy(empty)
            sample = NormalItem(40103049, 1, 1, 0, flags=1)
            for position in allocation_slots(sample, full.bag_slots):
                if position not in {i.position for i in full.items}:
                    guid = g.dest.allocate_guid(full, g.dest.inventory_guids(full))
                    full.items.append(NormalItem(40103033, guid, 1, position, flags=1))
            g.dest._commit(full); raw = self.send_raw([(tid, count)])
            before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
            self.assertLess(g.result(g.left.handle_request(flowers.SEND, raw))[1], 0); self.unchanged(before, disk)
            slots = (count + g.dest.policies[40103049].stack_limit - 1) // g.dest.policies[40103049].stack_limit
            full = deepcopy(full); full.items = full.items[:-slots]; g.dest._commit(full)
            before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
            expected = self.expected_delivery([(tid, count)], raw)
            original = native_inventory_store.atomic_replace
            journal = g.root / 'offline_family_leadership.pending.json'
            target = journal if failure == 'journal' else g.source.path if failure == 'sender' else g.dest.path
            def fail(source, dest):
                if Path(dest) == target:
                    raise OSError('phase81 isolated ' + failure)
                return original(source, dest)
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail):
                replies = g.left.handle_request(flowers.SEND, raw)
            if failure == 'journal':
                self.assertLess(g.result(replies)[1], 0); self.unchanged(before, disk); self.assertFalse(journal.exists())
            else:
                self.assertEqual(g.result(replies), (1, 0, g.dst)); self.assertTrue(journal.exists())
                self.assertEqual([s.state for s in (g.source, g.dest)], expected)
                read_purchase_save(g.dest.path); self.assertFalse(journal.exists())
            self.deliver([(tid, count)], raw=raw) if failure == 'journal' else self.assertEqual(g.result(g.left.handle_request(flowers.SEND, raw)), (1, 0, g.dst))
            self.assertEqual([s.state for s in (g.source, g.dest)], expected)
            self.assertEqual(totals(g.dest.state)[40103049], 2)
            self.assertEqual(g.source.state.achievements['counters']['396'], 1)
            self.assertEqual(g.dest.state.achievements['counters']['364'], 1)
        self.cold_pair()

    def test_actual_source_invalid_targets_counts_modes_and_envelopes_preserve_both_roles(self):
        tid, count = self.open_source(40103332); g = self.g
        before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
        rows = [[(tid, 0)], [(tid, count+1)], [(tid, 1), (tid, 1)], [(150241, 1)]]
        for row in rows:
            self.assertLess(g.result(g.left.handle_request(flowers.SEND, self.send_raw(row)))[1], 0); self.unchanged(before, disk)
        for target in (g.src, g.dst+1, 0):
            self.assertLess(g.result(g.left.handle_request(flowers.SEND, self.send_raw([(tid, 1)], target=target)))[1], 0); self.unchanged(before, disk)
        g.left.scene_ready = False
        self.assertLess(g.result(g.left.handle_request(flowers.SEND, self.send_raw([(tid, 1)])))[1], 0); self.unchanged(before, disk)
        g.left.scene_ready = True
        raw = self.send_raw([(tid, 1)])
        for malformed in (raw[:-1], raw+b'x', self.send_raw([], mode=1), self.send_raw([(tid, 1)], mode=2),
                raw[:16] + g.dst.to_bytes(8, 'big') + raw[24:]):
            self.assertEqual(g.left.handle_request(flowers.SEND, malformed), []); self.unchanged(before, disk)

    def test_actual_recipient_fragrance_save_failure_blocker_exact_six_hour_expiry_and_cold(self):
        tid, count = self.open_source(40103332); g = self.g
        self.deliver([(tid, count)]); self.consume_fragrance(failure=True)
        deadline = g.now+21600; self.cold_pair()
        self.assertEqual(g.dest.state.firework_ashes[fragrance.FRAGRANCE], deadline)
        item = next(i for i in g.dest.state.items if i.template_id == 40103049)
        for when in (deadline-1, deadline):
            self.advance(when-g.now)
            packets = g.right.timed_appearance.sync()
            if when < deadline:
                self.assertIn(fragrance.FRAGRANCE, g.right.timed_appearance.published)
                before, disk = [deepcopy(s.state) for s in (g.source, g.dest)], [s.path.read_bytes() for s in (g.source, g.dest)]
                self.assertLess(result(g.right.handle_request(0x3e80, self.raw_use(g.dst, item))), 0); self.unchanged(before, disk)
            else:
                self.assertNotIn(fragrance.FRAGRANCE, g.right.timed_appearance.published)
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x162 for p in packets))
        self.consume_fragrance(); self.assertEqual(totals(g.dest.state)[40103049], 0); self.cold_pair()


if __name__ == '__main__':
    unittest.main()
