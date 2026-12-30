"""奇珍累计奖励的原表、真实领取/开包、冷重载与事务失败边界。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP, REWARD_REQ, REWARD_RSP
from native_fitting_lottery import SEASONS
from native_items import NormalItem
from native_purchase_store import Offer, PurchaseStore
from static import test_career_session_integration as roles
from static.test_native_gifts import error as use_error, request as use_request

SOURCE = ROOT / 'static/mall/qizhen_token_original_draw_20261119.json'
THRESHOLDS = (150, 400, 1000, 1600, 2500, 4000)
GIFTS = tuple(range(2491460, 2491466))


def request(mid, actor, values, sequence=1):
    body = struct.pack('>' + 'i' * len(values), *values)
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


class QizhenMilestoneSourceTests(unittest.TestCase):
    def test_retained_rules_match_original_archive_and_do_not_supply_draw_weights(self):
        from static.fitting_lottery.recover_market_draw_tables import decode, SOURCE as archive

        document = json.loads(SOURCE.read_bytes())
        tables = {}
        with archive.open('rb') as stream:
            for kind, folder, name, fields, count, encrypted in (
                ('lucky_draw', 'SSR', 'LuckyDrawTable', 'lucky', 37, True),
                ('configs', 'SSR', 'SSRCfgTable', 'cfg', 74, False),
                ('groups', 'SSR', 'SSRGroupTable', 'group', 1062, False),
                ('rewards', 'Condition', 'ConditionRewardTable', 'condition', 1089, True),
            ):
                proof = document['normative_sources'][kind]
                from static.mall.decode_common_reward_ptt_20261112 import path_hash
                index = {path_hash(proof['internal_path']): proof['archive_offset']}
                tables[kind], actual = decode(stream, index, folder, name,
                    ROOT / 'static/fitting_lottery' / (fields + '_row_fields.json'), count, encrypted)
                self.assertEqual(actual, proof)
        for key, row in document['activities']['15'].items():
            self.assertEqual(tables['lucky_draw']['15'][key], row, key)
        self.assertEqual(tables['lucky_draw']['15']['nMilestoneCountArray'], list(THRESHOLDS))
        for config in ('29', '30'):
            self.assertEqual(tables['configs'][config], document['configs'][config])
        for reward, template in zip(range(526, 532), GIFTS):
            row = tables['rewards'][str(reward)]
            self.assertEqual(row, document['rewards'][str(reward)])
            self.assertEqual((row['nConditionArray'], row['eRewardTypeArray'],
                              row['nRewardParam1Array'], row['nRewardParam2Array'],
                              row['nRewardParam3Array']), ([0], [0], [template], [1], [0]))
        groups = tables['configs']['29']['nOutputGroupArray']
        self.assertEqual(len(groups), 18)
        self.assertEqual({tables['groups'][str(group)]['nWeight'] for group in groups}, {0})
        paint = json.loads((ROOT / 'static/mall/paint_lottery_original_activity14_20261120.json').read_bytes())
        for config in ('27', '28'):
            self.assertEqual(tables['configs'][config], paint['configs'][config])
        self.assertEqual((tables['configs']['28']['nItemNum'],
                          tables['configs']['28']['nOutputNum']), (5, 5))
        self.assertEqual(len(paint['groups']), 143)
        for group, row in paint['groups'].items():
            self.assertEqual(tables['groups'][group], row)
            self.assertEqual(row['nWeight'], 0)
        for reward, row in paint['rewards'].items():
            self.assertEqual(tables['rewards'][reward], row)


class QizhenMilestoneConsumerTests(unittest.TestCase):
    def setUp(self):
        self.case = roles.CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.session = self.case.session
        self.role = self.session.roles.roles[0]
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.assertTrue(self.store.path.is_relative_to(self.case.root))
        self.addCleanup(self.close)

    def close(self):
        self.session.close()

    def seed(self, count, claimed=0):
        draft = deepcopy(self.store.state)
        draft.fitting_lottery['pools']['15'] = dict(
            count=count, guarantee=[0] * 5, groups={}, special=0, extra=0)
        if claimed:
            draft.fitting_lottery['claimed']['15'] = claimed
        self.store._commit(draft)
        self.mall._restore()

    def amount(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def call(self, sequence=1, *, activity=15):
        raw = request(REWARD_REQ, self.mall.actor, (activity,), sequence)
        replies = self.session.handle_request(REWARD_REQ, raw)
        reply, = [packet for packet in replies if roles.op(packet) == REWARD_RSP]
        self.assertEqual(len(reply), 24)
        return replies, struct.unpack_from('>iii', reply, 12)

    def unchanged(self):
        return (deepcopy(self.store.state), self.store.path.read_bytes(),
                dict(self.mall.items.bag.items),
                (self.case.root / 'offline_roles.json').read_bytes())

    def assert_replay(self, replies, original):
        self.assertEqual([p for p in replies if roles.op(p) in (0x3a68, 0x6cd)],
                         [self.mall.account(), self.mall.money()])
        self.assertEqual([p for p in original if roles.op(p) in (0x3a68, 0x6cd)],
                         [self.mall.account(), self.mall.money()])
        self.assertEqual([p for p in replies if roles.op(p) not in (0x3a68, 0x6cd)],
                         [p for p in original if roles.op(p) not in (0x3a68, 0x6cd)])

    def cold(self):
        self.session.close()
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store

    def test_actual_route_claims_six_rewards_and_opens_them_to_original_materials(self):
        self.seed(4000)
        original_wallets = deepcopy(self.store.state.wallets)
        original_pool = deepcopy(self.store.state.fitting_lottery['pools']['15'])
        with patch.object(self.session.fitting_lottery, 'randbelow', side_effect=AssertionError('no draw')):
            replies, result = self.call()
        self.assertEqual(result, (0, 15, 4000))
        self.assertEqual([self.amount(template) for template in GIFTS], [1] * 6)
        self.assertEqual([item.flags for item in self.store.state.items if item.template_id in GIFTS], [0] * 6)
        saved = self.unchanged()
        self.assert_replay(self.call()[0], replies)
        self.assertEqual(self.unchanged(), saved)
        now = [100.]
        self.session.gifts.clock = lambda: now[0]
        for sequence, template in enumerate(GIFTS, 20):
            item, = [row for row in self.store.state.items if row.template_id == template]
            raw = use_request(sequence, item.position, self.mall.actor)
            self.assertEqual(use_error(self.session.handle_request(0x3e80, raw)), 0)
            now[0] += 1
        self.assertEqual([self.amount(template) for template in GIFTS], [0] * 6)
        self.assertEqual([self.amount(template) for template in (2491456, 1801598, 2491457)], [50, 20, 2])
        self.assertEqual(self.store.state.wallets, original_wallets)
        self.assertEqual(self.store.state.fitting_lottery['pools']['15'], original_pool)
        self.cold()
        self.assertEqual([self.amount(template) for template in (2491456, 1801598, 2491457)], [50, 20, 2])
        saved = self.unchanged()
        self.assertEqual(self.call(100)[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)

    def test_threshold_and_previous_claim_boundaries_only_award_newly_reached_stages(self):
        self.seed(149)
        saved = self.unchanged()
        self.assertEqual(self.call()[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.seed(150)
        self.assertEqual(self.call(2)[1], (0, 15, 150))
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 0, 0, 0, 0, 0])
        self.seed(2499, 150)
        self.assertEqual(self.call(3)[1], (0, 15, 1600))
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 1, 1, 1, 0, 0])
        self.seed(2500, 1600)
        self.assertEqual(self.call(4)[1], (0, 15, 2500))
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 1, 1, 1, 1, 0])
        self.assertEqual(self.store.state.fitting_lottery['pools']['15']['count'], 2500)

    def test_identical_packet_across_nonce_change_and_cold_login_cannot_duplicate_claim(self):
        self.seed(150)
        original_nonce = self.session.fitting_lottery.nonce
        raw = request(REWARD_REQ, self.mall.actor, (15,), 81)
        self.assertEqual(self.call(81)[1], (0, 15, 150))
        history = deepcopy(self.store.state.fitting_lottery['history'])
        self.cold()
        self.assertNotEqual(self.session.fitting_lottery.nonce, original_nonce)
        self.assertEqual(request(REWARD_REQ, self.mall.actor, (15,), 81), raw)
        saved = self.unchanged()
        self.assertEqual(self.call(81)[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual(self.store.state.fitting_lottery['history'], history)
        self.assertEqual(self.store.state.fitting_lottery['claimed']['15'], 150)
        self.assertEqual(self.store.state.fitting_lottery['pools']['15']['count'], 150)
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 0, 0, 0, 0, 0])
        # 测试夹具推进到下一档，不代表生产抽取已产生次数。
        self.seed(400, 150)
        replies, result = self.call(82)
        self.assertEqual(result, (0, 15, 400))
        saved = self.unchanged()
        self.assert_replay(self.call(82)[0], replies)
        self.assertEqual(self.unchanged(), saved)
        second_nonce = self.session.fitting_lottery.nonce
        self.cold()
        self.assertNotEqual(self.session.fitting_lottery.nonce, second_nonce)
        saved = self.unchanged()
        self.assertEqual(self.call(82)[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 1, 0, 0, 0, 0])
        self.assertEqual(self.store.state.fitting_lottery['claimed']['15'], 400)
        self.assertEqual(self.store.state.fitting_lottery['pools']['15']['count'], 400)

    def test_all_fourteen_season_claims_stay_isolated_from_qizhen_across_cold_login(self):
        self.seed(400)
        draft = deepcopy(self.store.state)
        cases = []
        catalog = self.session.fitting_lottery.catalog
        for season in SEASONS:
            for activity in season:
                row = catalog['lucky_draw'][str(activity)]
                pool = catalog['configs'][str(row['nOneSSRId'])]['nPoolId']
                threshold = row['nMilestoneCountArray'][0]
                draft.fitting_lottery['pools'][str(pool)] = dict(
                    count=threshold, guarantee=[0] * 5, groups={}, special=0, extra=0)
                cases.append((activity, threshold))
        self.store._commit(draft)
        self.mall._restore()
        pools = deepcopy(self.store.state.fitting_lottery['pools'])
        wallets = deepcopy(self.store.state.wallets)
        initial_tickets = [self.amount(template) for template in (3000728, 3000774)]
        claimed = {}
        for activity, threshold in cases:
            with self.subTest(activity=activity):
                self.assertEqual(self.call(55, activity=activity)[1], (0, activity, threshold))
                claimed[str(activity)] = threshold
                self.assertEqual(self.store.state.fitting_lottery['claimed'], claimed)
                saved = self.unchanged()
                self.assertEqual(self.call(55, activity=activity)[1], (0, activity, threshold))
                self.assertEqual(self.unchanged(), saved)
                self.assertEqual(self.store.state.fitting_lottery['pools'], pools)
                self.assertEqual([self.amount(template) for template in GIFTS], [0] * 6)
        self.assertEqual([self.amount(template) - before for template, before in
                          zip((3000728, 3000774), initial_tickets)], [350, 35])
        self.assertEqual(self.call(55)[1], (0, 15, 400))
        claimed['15'] = 400
        self.assertEqual(self.store.state.fitting_lottery['claimed'], claimed)
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 1, 0, 0, 0, 0])
        nonce = self.session.fitting_lottery.nonce
        self.cold()
        self.assertNotEqual(self.session.fitting_lottery.nonce, nonce)
        saved = self.unchanged()
        for activity, _ in [*cases, (15, 400)]:
            with self.subTest(cold_activity=activity):
                self.assertEqual(self.call(55, activity=activity)[1], (-120008, activity, 0))
                self.assertEqual(self.unchanged(), saved)
        self.assertEqual(self.store.state.fitting_lottery['claimed'], claimed)
        self.assertEqual(self.store.state.fitting_lottery['pools'], pools)
        self.assertEqual(self.store.state.wallets, wallets)

    def test_failed_atomic_write_can_retry_same_packet_without_losing_rewards(self):
        self.seed(400)
        saved = self.unchanged()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated milestone write')):
            self.assertEqual(self.call()[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual(self.call()[1], (0, 15, 400))
        self.assertEqual([self.amount(template) for template in GIFTS], [1, 1, 0, 0, 0, 0])

    def test_partial_bag_capacity_does_not_commit_any_reward_or_claim(self):
        self.seed(400)
        draft = deepcopy(self.store.state)
        draft.items = [NormalItem(2002018, 10000 + slot, 9999, slot, flags=1) for slot in range(31)]
        self.store._commit(draft)
        self.mall._restore()
        saved = self.unchanged()
        self.assertEqual(self.call()[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual([self.amount(template) for template in GIFTS], [0] * 6)

    def test_stale_session_cannot_overwrite_an_external_claim(self):
        self.seed(400)
        external = PurchaseStore(self.store.path, self.store.actor, self.store.policies)
        draft = deepcopy(external.state)
        draft.fitting_lottery['claimed']['15'] = 400
        external._commit(draft)
        saved = self.unchanged()
        self.assertEqual(self.call()[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual(PurchaseStore(self.store.path, self.store.actor, self.store.policies)
                         .state.fitting_lottery['claimed']['15'], 400)

    def test_unearned_claim_and_mismatched_draw_configs_do_not_create_progress(self):
        draft = deepcopy(self.store.state)
        for template in (3000392, 3000511):
            self.store._deliver(draft, Offer('fixture.pending-ticket', template, 20, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.mall._restore()
        saved = self.unchanged()
        self.assertEqual(self.call()[1], (-120008, 15, 0))
        for sequence, values in enumerate(((15, 27, 0), (15, 28, 0), (14, 29, 0), (14, 30, 0)), 2):
            raw = request(DRAW_REQ, self.mall.actor, values, sequence)
            replies = self.session.handle_request(DRAW_REQ, raw)
            packet, = [reply for reply in replies if roles.op(reply) == DRAW_RSP]
            self.assertEqual(struct.unpack_from('>5i', packet, 12), (-120008, *values, 0))
        self.assertEqual(self.unchanged(), saved)

    def test_real_season_draw_never_supplies_qizhen_count(self):
        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('fixture.season-ticket', 3000728, 1, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.mall._restore()
        tickets = self.amount(3000728)
        raw = request(DRAW_REQ, self.mall.actor, (36, 71, 0), 90)
        with patch.object(self.session.fitting_lottery, 'randbelow', return_value=1):
            replies = self.session.handle_request(DRAW_REQ, raw)
        packet, = [reply for reply in replies if roles.op(reply) == DRAW_RSP]
        self.assertEqual(struct.unpack_from('>5i', packet, 12), (0, 36, 71, 0, 1))
        self.assertEqual(self.amount(3000728), tickets - 1)
        self.assertEqual(self.store.state.fitting_lottery['pools']['36']['count'], 1)
        self.assertNotIn('15', self.store.state.fitting_lottery['pools'])
        self.assertNotIn('15', self.store.state.fitting_lottery['claimed'])
        saved = self.unchanged()
        self.assertEqual(self.call(91)[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.cold()
        self.assertEqual(self.store.state.fitting_lottery['pools']['36']['count'], 1)
        self.assertNotIn('15', self.store.state.fitting_lottery['pools'])
        saved = self.unchanged()
        self.assertEqual(self.call(91)[1], (-120008, 15, 0))
        self.assertEqual(self.unchanged(), saved)
        self.assertEqual([self.amount(template) for template in GIFTS], [0] * 6)


if __name__ == '__main__':
    unittest.main(verbosity=2)
