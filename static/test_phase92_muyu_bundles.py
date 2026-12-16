"""九种功力礼包的原修为、部位成长、砭石和长天消费链；仅系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from gm_core import execute
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase87_essence_bundles as prior
from static import test_phase89_feedback_bundles as feedback
from static import test_phase70_xiuwei_bundles as xiuwei
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase92_muyu_bundles_baseline_20261202.json'
PAGES = {1400044,1400046,1400047}


class MuyuRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_all_flags_default_single_rewards_wire_and_cold = prior.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_every_source_io_rollback_and_same_request_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_wallet_caps_and_one_over = prior.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_original_levels_batch_bag_slots_and_cooldowns = prior.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_nine_additions_all3764_old_rules_and25_original_rows(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3773,2661))
        self.assertEqual(len(self.baseline['original_rows']),25)
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(self.baseline['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        for key,expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key],expected)
        for key,expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),expected,key)
        self.assertEqual(self.rules['items']['150019'],self.baseline['consumers']['existing_xiuwei_rule'])
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['candidate_ids'] for p in products for i in p['items']))

    def test_strict_scripts_and_every_source_reward_lifetime_guard(self):
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
        read = Path.read_bytes
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies);changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode();document = deepcopy(self.rules)
            for source in self.baseline['expected_rules']:
                del document['items'][source]
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
                apply_simple_rules(document)
            for source,rule in self.baseline['expected_rules'].items():
                affected = key==source or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'],not affected,(key,source))


class MuyuSessions(unittest.TestCase):
    make_fixture = prior.EssenceBundleSessions.make_fixture
    packet = prior.EssenceBundleSessions.packet
    cold = prior.EssenceBundleSessions.cold
    unchanged = prior.EssenceBundleSessions.unchanged
    material = prior.EssenceBundleSessions.material
    spend = feedback.FeedbackSessions.spend
    use_request = xiuwei.XiuweiBundleSessions.use_request

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def enter(self,fixture):
        from native_weekly_calendar import WeeklyCalendar
        from native_daily_calendar import DailyCalendar
        from native_force_calendar import ForceCalendar
        from native_actor_activity import ActorActivity
        from native_force_quick import ForceQuick
        with (patch('native_weekly_calendar.WeeklyCalendar',side_effect=lambda *a,**kw:WeeklyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
              patch('native_daily_calendar.DailyCalendar',side_effect=lambda *a,**kw:DailyCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
              patch('native_force_calendar.ForceCalendar',side_effect=lambda *a,**kw:ForceCalendar(*a,clock=lambda:fixture.wall[0],**kw)),
              patch('native_actor_activity.ActorActivity',side_effect=lambda *a,**kw:ActorActivity(*a,clock=lambda:fixture.wall[0],**kw)),
              patch('native_force_quick.ForceQuick',side_effect=lambda *a,**kw:ForceQuick(*a,clock=lambda:fixture.wall[0],**kw))):
            return prior.EssenceBundleSessions.enter(self,fixture)

    def source(self,fixture,session,mall,base,box,flags):
        mall.store._commit(deepcopy(base));mall._restore()
        count = 4 if box in PAGES else 1
        execute(mall,dict(action='grant',template_id=box,count=count,bound=flags),f'{box*100+flags:032x}')
        for _ in range(count):
            fixture.mono[0] += 1;fixture.use(session,mall,box)
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(prior.totals(mall.store.state.items),prior.totals(base.items)+Counter({g['template_id']:g['count']*count for g in rule['grants']}))
        self.assertEqual(mall.store.state.wallets['bound_silver'],base.wallets['bound_silver']+sum(w['count'] for w in rule['wallet_grants'])*count)

    def pills(self,fixture,session,mall,*,failure=False):
        item = next(i for i in mall.store.state.items if i.template_id==150019)
        count = item.count;fixture.mono[0] += 1
        raw = self.use_request(fixture,item,count)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before);expected.items.remove(item)
        expected.wallets['xiuwei'] += count*10000
        offer = Offer('use.150019.1.0',150019,1,'points',0,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=count)])
        expected.gift_ready_at = {tid:end for tid,end in before.gift_ready_at.items() if end>fixture.mono[0]}
        expected.gift_ready_at[150019] = fixture.mono[0]+0.05
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase92 pill save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(150019,count,1),replies)
        self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes();session.handle_request(0x3E80,raw);self.unchanged(mall,expected,saved)

    def gems(self,fixture,session,mall,tid,*,failure=False):
        import jingmai_gems as gems
        while (item:=next((i for i in mall.store.state.items if i.template_id==tid),None)) is not None:
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            target = before.cultivation['jingmai']['gems'][0]
            plan = gems.import_item_quote(dict(fixture.role,inventory=[asdict(i) for i in before.items]),before.cultivation['jingmai'],tid,flags=item.flags,guid=item.guid)
            fixture.mono[0] += 1;raw = self.use_request(fixture,item,1)
            if failure:
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase92 gem import save')) as failed:
                    self.assertLess(result(session.handle_request(0x3E80,raw)),0)
                self.assertTrue(failed.called);self.unchanged(mall,before,saved)
            self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state.cultivation['jingmai'],plan['progress'])
            self.assertEqual(prior.totals(mall.store.state.items)[tid],prior.totals(before.items)[tid]-1)
            donor, = [g for g in plan['progress']['gems'] if g['position'] not in {g['position'] for g in before.cultivation['jingmai']['gems']}]
            self.assertTrue(donor['bound'])
            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            session.handle_request(0x3E80,raw);self.unchanged(mall,after,saved)
            command = dict(action='gem_upgrade',position=target['position'],gems=[donor['position']],items=[])
            plan = gems.upgrade_quote(dict(fixture.role,inventory=[asdict(i) for i in after.items]),after.cultivation['jingmai'],command,fixture.wall[0])
            raw = self.packet(fixture,0x45A7,struct.pack('>4H',target['position'],1,donor['position'],0))
            if failure:
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase92 gem feed save')) as failed:
                    session.handle_request(0x45A7,raw)
                self.assertTrue(failed.called);self.unchanged(mall,after,saved)
            self.assertIn(plan['response'],session.handle_request(0x45A7,raw))
            self.assertEqual(mall.store.state.cultivation['jingmai'],plan['progress'])
            after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            session.handle_request(0x45A7,raw);self.unchanged(mall,after,saved)

    def book(self,fixture,session,mall,*,failure=False):
        from xinfa_items import quote_learn_item
        item = next(i for i in mall.store.state.items if i.template_id==6322)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        plan = quote_learn_item(fixture.role,before.cultivation['xinfa'],6322)
        fixture.mono[0] += 1;raw = self.use_request(fixture,item,1)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase92 learn save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state.cultivation['xinfa'],plan['progress'])
        self.assertEqual(prior.totals(mall.store.state.items)[6322],prior.totals(before.items)[6322]-1)
        self.assertEqual(mall.store.state.wallets,before.wallets)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x3E80,raw);self.unchanged(mall,after,saved)

    def pages(self,fixture,session,mall,*,failure=False):
        from static.test_native_market import error
        self.assertEqual(prior.totals(mall.store.state.items)[16322],20)
        session.handle_request(0x37DE,self.packet(fixture,0x37DE,struct.pack('>BQI',1,0,4069)))
        raw = self.packet(fixture,0x37DE,struct.pack('>BQIiI',2,0,4069,4373,1))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase92 page exchange save')) as failed:
                with self.assertRaises(OSError):session.handle_request(0x37DE,raw)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        self.assertEqual(error(session.handle_request(0x37DE,raw)),0)
        self.assertEqual(prior.totals(mall.store.state.items),prior.totals(before.items)-Counter({16322:20})+Counter({6322:1}))
        self.assertEqual(mall.store.state.wallets,before.wallets)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x37DE,raw);self.unchanged(mall,after,saved)
        self.book(fixture,session,mall,failure=failure)

    def chain(self,fixture,session,mall,box,*,failure=False):
        rule = self.baseline['expected_rules'][str(box)]
        self.pills(fixture,session,mall,failure=failure)
        self.spend(fixture,session,mall,failure=failure)
        material = next(g['template_id'] for g in rule['grants'] if g['template_id'] in (10701017,10701018))
        for action in ('jinggong','zhuomo'):
            item = next(i for i in mall.store.state.items if i.template_id==material)
            self.material(fixture,session,mall,item,action,1,failure=failure)
        for grant in rule['grants']:
            if str(grant['template_id']) in self.baseline['consumers']['original_gem_rows']:
                self.gems(fixture,session,mall,grant['template_id'],failure=failure)
        if box in PAGES:self.pages(fixture,session,mall,failure=failure)
        if box==1400045:self.book(fixture,session,mall,failure=failure)

    def test_all_nine_actual_sources_both_flags_every_consumer_and_full_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags)
                    session,mall = self.cold(fixture,session,mall)
                    self.chain(fixture,session,mall,box)
                    session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_every_source_consumer_io_rollback_same_request_retry_replay_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.source(fixture,session,mall,base,box,1)
                self.chain(fixture,session,mall,box,failure=True)
                session,mall = self.cold(fixture,session,mall)
        session.close()


if __name__=='__main__':unittest.main()
