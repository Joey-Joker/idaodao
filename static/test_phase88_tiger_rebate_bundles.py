"""金虎和第六日返利礼：原子盒、原24小时门槛及真实奖励消费者。"""
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock, patch

from gift_catalog import load_catalog
from gm_core import execute
from native_mall_catalog import MallCatalog
from native_items import NormalItem
from static import test_phase87_essence_bundles as prior
from static import test_phase85_growth_reward_bundles as growth
from static import test_phase75_partner_supply_bundles as partners
from static import test_phase77_snow_bundle as purple
from static import test_phase76_exchange_supply_bundles as runes
from static import test_phase63_affix_bundles as affix
from static import test_phase67_retired_appraisal_bundles as compensation
from static import test_phase57_craft_bundles as crafting
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import family_drunk_mail_protocol as mail

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase88_tiger_rebate_bundles_baseline_20261202.json'
DAY = 86400


class TigerRebateRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_exact_two_additions_and_all3718_old_rules = prior.EssenceBundleRules.test_all_original_rules_and_3707_existing_rules
    test_all_flags_default_single_money_wire_and_cold = prior.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_both_source_save_failures_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_wallet_exact_capacity_and_one_over = prior.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_original_levels_batch_bag_and_exact24hour_cooldown = prior.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_scripts_and_all_original_lifetimes = prior.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']


class TigerRebateSessions(unittest.TestCase):
    enter = partners.PartnerSupplySessions.enter
    packet = prior.EssenceBundleSessions.packet
    unchanged = prior.EssenceBundleSessions.unchanged
    material = growth.GrowthRewardSessions.material
    code = partners.PartnerSupplySessions.code
    original_decode = partners.PartnerSupplySessions.original_decode
    breakthrough = purple.SnowBundleSessions.breakthrough
    transact = runes.ExchangeSupplySessions.transact
    rune = runes.ExchangeSupplySessions.rune
    ack = affix.AffixBundleSessions.ack
    affix_plan = affix.AffixBundleSessions.affix_plan
    assert_plan = affix.AffixBundleSessions.assert_plan
    mail_request = compensation.RetiredAppraisalSessions.mail_request
    rows = compensation.RetiredAppraisalSessions.rows
    recover = compensation.RetiredAppraisalSessions.recover
    claim = compensation.RetiredAppraisalSessions.claim
    use_pills = compensation.RetiredAppraisalSessions.use_pills
    except_fields = compensation.RetiredAppraisalSessions.except_fields
    craft_request = crafting.CraftBundleSessionTests.craft_request

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def cold(self, fixture, session, mall):
        from vitality_state import advance
        from identity_vitality_policy import player_schedule
        from achievement_state import record_login
        expected = deepcopy(mall.store.state)
        record_login(expected, fixture.wall[0])
        expected.identity['vitality'] = advance(expected.identity['vitality'], int(fixture.wall[0]),
            player_schedule(expected, session.identity._base_schedule))
        expected.items.sort(key=lambda i:i.position)
        expected.equipped.sort(key=lambda i:i.position)
        expected.gift_ready_at = {tid:end for tid,end in expected.gift_ready_at.items() if end > fixture.mono[0]}
        nonce = session.cultivation.nonce
        session.close(); session, mall = self.enter(fixture)
        self.assertNotEqual(session.cultivation.nonce, nonce)
        self.assertEqual(mall.store.state, expected)
        return session, mall

    def make_fixture(self, *, owned=True):
        import native_partner_catalog as catalog
        import partner_protocol as wire
        fixture, session, mall, _ = growth.GrowthRewardSessions.make_fixture(self)
        # 词缀卡、构念、神魄和已激活百晓生之卷是明确前置，不算外层礼包奖励。
        for tid, count in ((500010070, 1), (450011002, 5)):
            execute(mall, dict(action='grant', template_id=tid, count=count, bound=1), f'{880000+tid:032x}')
        draft = deepcopy(mall.store.state)
        draft.wallets['shenbing_soul'] = 10000
        draft.shenbing['rows'][1] = dict(level=0, zhiliao={}, zhuhun=0)
        _, draft.powers = session.prepare_identity_profile(draft)
        mall.store._commit(draft); mall._restore()
        if owned:
            row = catalog.partners()[1]
            execute(mall, dict(action='grant', template_id=int(row['frag_id']), count=int(row['frag_count']), bound=1), '88'*16)
            raw = self.packet(fixture, wire.UNLOCK_REQ, struct.pack('>i', 1))
            self.assertEqual(self.code(session.handle_request(wire.UNLOCK_REQ, raw), wire.UNLOCK_REQ), 0)
            raw = self.packet(fixture, wire.FORMATION_REQ, struct.pack('>7i', 1, 0, 0, 0, 0, 0, 0))
            self.assertEqual(self.code(session.handle_request(wire.FORMATION_REQ, raw), wire.FORMATION_REQ), 0)
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags=1, count=1):
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=count, bound=flags), f'{box*100+flags*10+count:032x}')
        fixture.mono[0] += 1
        return fixture.use(session, mall, box)

    def use_item(self, fixture, session, mall, tid, *, batch=1, choice=None, failure=False, item=None):
        item = item or next(i for i in mall.store.state.items if i.template_id == tid)
        fixture.tick += 1; fixture.mono[0] += 1
        raw = request(tick=fixture.tick, slot=item.position, actor=fixture.actor, batch=batch,
            indices=() if choice is None else (choice,), amounts=() if choice is None else (batch,))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 child save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.assertTrue(failed.called); self.unchanged(mall, before, saved)
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
        self.assertEqual(prior.totals(mall.store.state.items)[tid], prior.totals(before.items)[tid]-batch)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
        self.unchanged(mall, after, saved)
        return raw

    def shenbing(self, fixture, session, mall, command, *, failure=False):
        from achievement_events import record_changes
        from native_shenbing_catalog import REQUEST_MIDS
        from shenbing_state import result_from_packet
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        plan = session.shenbing.catalog.quote(fixture.role, before.shenbing, command, fixture.wall[0])
        mid = REQUEST_MIDS[command['action']]
        raw = self.packet(fixture, mid, struct.pack('>i', command['value']))
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 shenbing save')) as failed:
                with self.assertRaises(OSError):
                    session.handle_request(mid, raw)
            self.assertTrue(failed.called); self.unchanged(mall, before, saved)
        expected = deepcopy(before)
        for grant in plan['materials']:
            remaining = grant['count']
            for item in sorted((i for i in before.items if i.template_id == grant['template_id']), key=lambda i:(not bool(i.flags & 1), i.position)):
                take = min(remaining, item.count); expected.items.remove(item)
                if take < item.count:
                    expected.items.append(replace(item, count=item.count-take))
                remaining -= take
                if not remaining:
                    break
            self.assertEqual(remaining, 0)
        total = plan['costs']['silver_total']; bound = min(total, expected.wallets['bound_silver'])
        expected.wallets['bound_silver'] -= bound; expected.wallets['silver'] -= total-bound
        expected.wallets['shenbing_soul'] -= plan['costs']['shenbing_soul']
        expected.shenbing = plan['target']
        ack = session.shenbing._response(command, plan['response'])
        token = 'shenbing:'+sha256(session.shenbing.nonce.encode()+bytes([0])+raw).hexdigest()
        expected.shenbing_history[token] = dict(command=command, result=result_from_packet(command, ack))
        record_changes(before, expected, mall.store)
        profile, expected.powers = session.prepare_identity_profile(expected)
        replies = session.handle_request(mid, raw)
        self.assertIn(ack, replies, fixture.case.events[-2:]); self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        saved = mall.store.path.read_bytes()
        self.assertIn(ack, session.handle_request(mid, raw)); self.unchanged(mall, expected, saved)

    def refine(self, fixture, session, mall, *, failure=False):
        import native_affix_refine
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        item = next(i for i in before.items if i.template_id == 500010070)
        command = dict(action='refine', bag=2, position=item.position)
        plan, draws = self.affix_plan(fixture, before, command)
        self.assertEqual(plan['affix_material_cost'], [dict(template_id=150242, count=1)])
        raw = self.packet(fixture, 0x4342, struct.pack('>BH', 2, item.position))
        if failure:
            rng = Mock(); rng.randrange.return_value = 0
            with patch('native_affix_refine.random.Random', return_value=rng):
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 refine save')) as failed:
                    replies = session.handle_request(0x4342, raw)
            self.assertTrue(failed.called); self.assertNotIn(plan['response'], replies); self.unchanged(mall, before, saved)
        rng = Mock(); rng.randrange.return_value = 0
        with patch('native_affix_refine.random.Random', return_value=rng):
            replies = session.handle_request(0x4342, raw)
        self.assertIn(plan['response'], replies); self.assertEqual(rng.randrange.call_args_list, draws)
        self.assert_plan(session, mall, before, command, raw, plan)
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_affix_refine.random.Random', side_effect=AssertionError('洗练重放不得重抽')):
            session.handle_request(0x4342, raw)
        self.unchanged(mall, after, saved)
        pending = next(i for i in after.items if i.subtype == 15)
        self.assertEqual(pending.affix_card['cost_tid'], 150242)
        command = dict(action='confirm_refine', bag=2, position=pending.position, replace=True)
        plan, draws = self.affix_plan(fixture, after, command); self.assertEqual(draws, [])
        raw = self.packet(fixture, 0x4344, struct.pack('>BHB', 2, pending.position, 1))
        replies = session.handle_request(0x4344, raw)
        self.assertIn(plan['response'], replies); self.assert_plan(session, mall, after, command, raw, plan)

    def test_tiger_both_flags_all_original_child_and_material_consumers_then_cold(self):
        import partner_protocol as wire
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 2490981, flags)
            source_wallet = dict(mall.store.state.wallets)
            if flags:
                raw = self.packet(fixture, wire.BREAK_REQ, struct.pack('>iB', 1, 1))
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 partner save')) as failed:
                    self.assertLess(self.code(session.handle_request(wire.BREAK_REQ, raw), wire.BREAK_REQ), 0)
                self.assertTrue(failed.called); self.unchanged(mall, before, saved)
                self.breakthrough(fixture, session, mall, raw=raw)
            else:
                self.breakthrough(fixture, session, mall)
            self.assertEqual(prior.totals(mall.store.state.items)[3330210], 14)
            self.assertEqual(mall.store.state.wallets, source_wallet)
            item = next(i for i in mall.store.state.items if i.template_id == 10701030)
            self.material(fixture, session, mall, item, 'jinggong', 1, failure=bool(flags))
            for _ in range(8):
                self.use_item(fixture, session, mall, 2220196)
            self.assertEqual(prior.totals(mall.store.state.items)[450041001], 800)
            raw = self.mail_request(fixture, mail.LIST_REQ)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            if flags:
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 recovery save')):
                    self.assertIn(mail.mail_list([], error=-1), session.handle_request(mail.LIST_REQ, raw))
                self.unchanged(mall, before, saved)
            row, = self.recover(fixture, session, mall, raw)
            if flags:
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                claim_raw = self.mail_request(fixture, mail.CLAIM_REQ, row, mail.CLAIM_ITEMS)
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 claim save')):
                    self.assertIn(mail.claim_result(row['id'], -1), session.handle_request(mail.CLAIM_REQ, claim_raw))
                self.unchanged(mall, before, saved)
                self.claim(fixture, session, mall, row, claim_raw)
            else:
                self.claim(fixture, session, mall, row)
            self.use_pills(fixture, session, mall)
            self.assertEqual(mall.store.state.wallets['xiuwei'], 4000000)
            self.use_item(fixture, session, mall, 1801307, failure=bool(flags))
            self.assertEqual(prior.totals(mall.store.state.items)[150242], 10)
            self.refine(fixture, session, mall, failure=bool(flags))
            self.assertEqual(prior.totals(mall.store.state.items)[150242], 9)
            self.use_item(fixture, session, mall, 1001853, failure=bool(flags))
            self.shenbing(fixture, session, mall, dict(action='activate_shenbing', value=18), failure=bool(flags))
            self.assertIn(18, mall.store.state.shenbing['rows'])
            profile = deepcopy(session.profile)
            for choice, batch in ((0, 4), (1, 5), (2, 6)):
                self.use_item(fixture, session, mall, 1801195, choice=choice, batch=batch, failure=bool(flags))
                tid = (432330101,432330201,432330301)[choice]
                item = next(i for i in mall.store.state.items if i.template_id == tid)
                self.rune(fixture, session, mall, item, failure=bool(flags))
                self.rune(fixture, session, mall, item, kind=1)
                for field in ('primary_cache', 'primary', 'fight'):
                    self.assertEqual(session.profile[field], profile[field])
            self.assertEqual(prior.totals(mall.store.state.items)[1801195], 0)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_rebate_ten_daily_parent_child_openings_craft_and_shenbing_from_actual_rewards(self):
        from identity_craft_catalog import catalog
        fixture, session, mall, base = self.make_fixture()
        for flags in (0, 1):
            self.open_source(fixture, session, mall, base, 3000341, flags, 10)
            for day in range(10):
                if day:
                    fixture.wall[0] += DAY; fixture.mono[0] += DAY
                    fixture.use(session, mall, 3000341)
                fixture.wall[0] += DAY; fixture.mono[0] += DAY
                fixture.use(session, mall, 3000342)
                self.assertEqual(prior.totals(mall.store.state.items)[1082001], day+1)
                self.assertEqual(prior.totals(mall.store.state.items)[450011001], day+1)
                self.assertEqual(mall.store.state.wallets['bound_silver'], 1300000*(day+1))
                if day == 4:
                    session, mall = self.cold(fixture, session, mall)
            self.assertEqual(prior.totals(mall.store.state.items)[3000341], 0)
            c = catalog(); materials = c.material_requirements(30001)
            self.assertEqual(materials, [dict(template_id=450011001, amount=5), dict(template_id=450011002, amount=5)])
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.craft_request(fixture, mall, 30001, materials)
            if flags:
                with patch.object(session.identity.rng, 'randrange', return_value=0):
                    with patch('native_purchase_store.os.replace', side_effect=OSError('phase88 craft save')):
                        with self.assertRaises(OSError):
                            session.handle_request(0x45CF, raw)
                self.unchanged(mall, before, saved)
            with patch.object(session.identity.rng, 'randrange', return_value=0) as draw:
                replies = session.handle_request(0x45CF, raw)
            self.assertEqual(struct.unpack_from('>i', self.ack(replies, 0x45D0), 16)[0], 0)
            draw.assert_called_once_with(6000)
            expected = prior.totals(before.items); expected.subtract({m['template_id']:m['amount'] for m in materials})
            product = c.products(30001)[0]; expected[product['template_id']] += product['amount']
            self.assertEqual(prior.totals(mall.store.state.items), +expected)
            self.assertEqual(mall.store.state.wallets, dict(before.wallets, silver=before.wallets['silver']-int(c.raw_recipe(30001)['nMoneyCost'])))
            after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch.object(session.identity.rng, 'randrange', side_effect=AssertionError('制作重放不得重抽')):
                session.handle_request(0x45CF, raw)
            self.unchanged(mall, after, saved)
            self.shenbing(fixture, session, mall, dict(action='activate_zhiliao', value=101), failure=bool(flags))
            self.assertEqual(prior.totals(mall.store.state.items)[1082001], 0)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_parent_and_child_original24hour_gate_survives_cold_exact_boundary(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 3000341, count=3)
        fixture.wall[0] += DAY; fixture.mono[0] += DAY
        fixture.use(session, mall, 3000341)
        session, mall = self.cold(fixture, session, mall)
        fixture.wall[0] += DAY-.001; fixture.mono[0] += DAY-.001
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        raws = []
        for tid in (3000341, 3000342):
            item = next(i for i in before.items if i.template_id == tid)
            fixture.tick += 1
            raw = request(tick=fixture.tick, actor=fixture.actor, slot=item.position, indices=(), amounts=())
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved); raws.append(raw)
        fixture.wall[0] += .001; fixture.mono[0] += .001
        self.assertEqual(result(session.handle_request(0x3E80, raws[0])), 0)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80, raws[1])), 0)
        self.unchanged(mall, before, saved)
        fixture.wall[0] += DAY; fixture.mono[0] += DAY
        self.assertEqual(result(session.handle_request(0x3E80, raws[1])), 0)
        self.assertEqual(prior.totals(mall.store.state.items)[1082001], 1)
        self.assertEqual(prior.totals(mall.store.state.items)[450011001], 3)
        session, mall = self.cold(fixture, session, mall); session.close()

    def test_actual_tiger_common_material_cannot_unlock_and_invalid_selects_are_atomic(self):
        import partner_protocol as wire
        fixture, session, mall, base = self.make_fixture(owned=False)
        self.open_source(fixture, session, mall, base, 2490981)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        raw = self.packet(fixture, wire.UNLOCK_REQ, struct.pack('>i', 1))
        self.assertLess(self.code(session.handle_request(wire.UNLOCK_REQ, raw), wire.UNLOCK_REQ), 0)
        self.unchanged(mall, before, saved)
        item = next(i for i in before.items if i.template_id == 1801195)
        for batch, index in ((16, 0), (1, 3), (1000, 1)):
            fixture.tick += 1
            raw = request(tick=fixture.tick, actor=fixture.actor, slot=item.position, batch=batch, indices=(index,), amounts=(batch,))
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.unchanged(mall, before, saved)
        session, mall = self.cold(fixture, session, mall); session.close()
