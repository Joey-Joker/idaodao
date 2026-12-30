"""仅核对两种S7抽取券：原商品/SSR证据和真实临时CareerSession消费。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP
from native_gifts import runtime_catalog as gift_catalog
from native_items import NormalItem
from static.test_native_mall import request as buy_request

CASES = ((3000728, 10973, 36, 71, 72, 'points', 0),
         (3000774, 11043, 37, 73, 74, 'bound_points', 1))
OBSERVATIONS = {}


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def counts(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags & 1] += item.count if type(item) is NormalItem else 1
    return result


def use_request(actor, position, batch, callback):
    body = struct.pack('>BBHBIHHHi', 3, 2, position, 0, 0, batch, 0, 0, callback)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, callback, actor, 0x3e80) + body


class FittingS7PackFollowupTests(unittest.TestCase):
    def test_original_catalogs_define_two_draw_tickets_and_no_extra_pack_open(self):
        pending = json.loads((ROOT / 'static/mall/current_item_use_pending_six_agents_20261125.json').read_bytes())
        cited = pending['fitting_s7_pack_usage_verification']
        self.assertEqual(cited['verified_item_ids'], [3000728, 3000774])
        self.assertEqual(hashlib.sha256((ROOT / cited['path']).read_bytes()).hexdigest(), cited['sha256'])
        self.assertTrue({3000728, 3000774}.isdisjoint(row['id'] for row in pending['items']))
        runtime = json.loads((ROOT / 'static/fitting_lottery/runtime_catalog.json').read_bytes())
        original = json.loads((ROOT / 'static/fitting_lottery/static_catalog.json').read_bytes())
        evidence_root = ROOT / 'static/fitting_lottery'
        self.assertEqual(hashlib.sha256((evidence_root / runtime['source_capture']).read_bytes()).hexdigest(),
                         runtime['source_capture_sha256'])
        for source in original['sources']:
            self.assertEqual(hashlib.sha256((evidence_root / source['file']).read_bytes()).hexdigest(), source['sha256'])
        products = {row['id']: row for row in json.loads((ROOT / 'static/mall/catalog.json').read_bytes())['products']}
        gifts = gift_catalog()
        for tid, pid, pool, single, ten, _, currency_id in CASES:
            with self.subTest(item=tid):
                product = products[pid]
                self.assertEqual((product['price'], product['currency_id'], product['bound']), (980, currency_id, 1))
                self.assertEqual(product['items'], [{'template_id': tid, 'count': 1},
                                                    {'template_id': 1001913, 'count': 1}])
                captured = runtime['goods'][str(pid)]
                self.assertEqual((captured['item_ids'], captured['item_counts'], captured['price'],
                                  captured['price_type'], captured['bound']),
                                 ([tid, 1001913], [1, 1], 980, currency_id, True))
                self.assertNotIn(str(tid), gifts['items'])
                self.assertNotIn(str(tid), gifts['unsupported'])
                for cfg_id, amount in ((single, 1), (ten, 10)):
                    expected = {'nId': cfg_id, 'nPoolId': pool, 'nItemId': tid,
                                'nItemNum': amount, 'nOutputNum': amount, 'nItemShopId': pid}
                    self.assertEqual({key: runtime['configs'][str(cfg_id)][key] for key in expected}, expected)
                    self.assertEqual({key: int(original['configs'][str(cfg_id)][key]) for key in expected}, expected)
        OBSERVATIONS['evidence'] = {'pending_reference_already_verified': True,
            'original_xml_and_runtime_costs_agree': True, 'both_crystals_are_not_gift_consumers': True}

    def test_full_career_checkout_single_ten_and_actual_silver_bundle_open_then_cold_login(self):
        from static import test_career_session_integration as integration

        case = integration.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        session = case.session
        self.addCleanup(session.close)
        role = session.roles.roles[0]
        case.select(session, role)
        mall, service = session.active[2], session.fitting_lottery
        store, actor = mall.store, mall.store.actor
        self.assertTrue(store.path.is_relative_to(case.root))
        start, start_wallets = counts(store.state), dict(store.state.wallets)
        report = []
        for tid, pid, pool, single, ten, currency, currency_id in CASES:
            before, wallets = counts(store.state), dict(store.state.wallets)
            paid = session.handle_request(0x3a6b, buy_request([(pid, 11, 10780, currency_id)], tick=pid, actor=actor))
            result = next(packet for packet in paid if opcode(packet) == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0, case.events[-1:])
            self.assertEqual(counts(store.state)[tid, 1], before[tid, 1] + 11)
            self.assertEqual(counts(store.state)[1001913, 1], before[1001913, 1] + 11)
            self.assertEqual(store.state.wallets, dict(wallets, **{currency: wallets[currency] - 10780}))
            # 仅验证强制3E80不会把券当礼包消耗；不据此推断原客户端双击行为。
            ticket = next(item for item in store.state.items if item.template_id == tid)
            saved, state, bag = store.path.read_bytes(), deepcopy(store.state), dict(mall.items.bag.items)
            forced = session.handle_request(0x3e80, use_request(actor, ticket.position, 1, pool + 5000))
            self.assertEqual((store.path.read_bytes(), store.state, mall.items.bag.items), (saved, state, bag))
            if forced is not None:
                self.assertNotIn(0x3e84, [opcode(packet) for packet in forced])
                self.assertNotIn(DRAW_RSP, [opcode(packet) for packet in forced])
            pool_before = store.state.fitting_lottery['pools'].get(str(pool), {}).get('count', 0)
            steps = []
            for cfg_id, amount in ((single, 1), (ten, 10)):
                old = counts(store.state)
                raw = (struct.pack('>IIIIQI', 40, DRAW_REQ, 0, cfg_id, actor, DRAW_REQ)
                       + struct.pack('>iii', pool, cfg_id, 0))
                replies = session.handle_request(DRAW_REQ, raw)
                draw = next(packet for packet in replies if opcode(packet) == DRAW_RSP)
                self.assertEqual(struct.unpack_from('>5i', draw, 12), (0, pool, cfg_id, 0, amount))
                expected = Counter(old)
                expected[tid, 1] -= amount
                for index in range(amount):
                    reward, _, _, _, _, _, kind = struct.unpack_from('>7i', draw, 32 + 36 * index)
                    self.assertEqual(kind, 0)
                    guid = struct.unpack_from('>Q', draw, 60 + 36 * index)[0]
                    rule = service.catalog['rewards'][str(reward)]
                    reward_tid = rule['nRewardParam1Array'][0]
                    reward_count = rule['nRewardParam2Array'][0]
                    reward_bound = rule['nRewardParam3Array'][0]
                    expected[reward_tid, reward_bound] += reward_count
                    self.assertTrue(any(item.guid == guid and item.template_id == reward_tid
                                        and item.flags & 1 == reward_bound for item in store.state.items))
                self.assertEqual(+counts(store.state), +expected)
                steps.append({'config': cfg_id, 'item_debits': amount, 'native_result_outputs': amount,
                              'reward_counts_binding_and_guids_match_original_reward_rows': True})
            self.assertEqual(store.state.fitting_lottery['pools'][str(pool)]['count'], pool_before + 11)
            self.assertEqual(counts(store.state)[tid, 1], before[tid, 1])
            report.append({'item': tid, 'product': pid, 'price': 980, 'quantity': 11, 'paid': 10780,
                'currency': currency, 'forced_use_returned_none': forced is None,
                'forced_use_opcodes': None if forced is None else [hex(opcode(packet)) for packet in forced],
                'forced_use_preserves_file_state_live_bag': True, 'draw_steps': steps})
        silver_before = store.state.wallets['bound_silver']
        bundle = next(item for item in store.state.items if item.template_id == 1001913 and item.count >= 22)
        opened = session.handle_request(0x3e80, use_request(actor, bundle.position, 22, 1001913))
        result = next(packet for packet in opened if opcode(packet) == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], 0)
        self.assertEqual(store.state.wallets['bound_silver'], silver_before + 2200000)
        self.assertEqual(counts(store.state)[1001913, 1], start[1001913, 1])
        self.assertEqual(store.state.wallets['points'], start_wallets['points'] - 10780)
        self.assertEqual(store.state.wallets['bound_points'], start_wallets['bound_points'] - 10780)
        progress, inventory, wallets = deepcopy(store.state.fitting_lottery), counts(store.state), dict(store.state.wallets)
        session.close()
        cold = case.fresh()
        self.addCleanup(cold.close)
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual((restored.fitting_lottery, counts(restored), restored.wallets), (progress, inventory, wallets))
        OBSERVATIONS['current_flow'] = {'full_career_session': True, 'role_files_system_temp_only': True,
            'default_random_sampler_unchanged': True, 'products': report, 'silver_bundles_opened': 22,
            'bound_silver_delta': 2200000, 'full_cold_login_restores_inventory_wallets_and_progress': True}


if __name__ == '__main__':
    unittest.main()
