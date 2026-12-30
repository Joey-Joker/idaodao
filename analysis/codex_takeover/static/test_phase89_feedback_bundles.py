"""三档天涯回馈礼、原抄本修为、砭石和叮铃铃的真实消费链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple, compile_xiuwei
from gm_core import execute
from native_items import EquipmentItem, NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase87_essence_bundles as prior
from static import test_phase70_xiuwei_bundles as xiuwei
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase89_feedback_bundles_baseline_20261202.json'
BOOK = 40102122


def use_book(case, mall, gifts, raw, item, now, amount, *, failure=False):
    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
    expected = deepcopy(before)
    expected.items.remove(item)
    if item.count > amount:
        expected.items.append(replace(item, count=item.count-amount))
    expected.wallets['xiuwei'] = before.wallets.get('xiuwei',0)+1000*amount
    source_bound = int(bool(item.flags & 1))
    token = 'gift.'+gifts.nonce+'.'+sha256(raw).hexdigest()
    offer = Offer(f'use.{BOOK}.{source_bound}.0', BOOK, 1, 'points', 0, source_bound)
    expected.receipts[token] = dict(lines=[dict(asdict(offer),quantity=amount)])
    expected.gift_ready_at = {k:end for k,end in before.gift_ready_at.items() if end > now}
    expected.gift_ready_at[BOOK] = now+.05
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase89 book save')) as failed:
            case.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        case.assertTrue(failed.called)
        case.assertEqual(mall.store.state,before); case.assertEqual(mall.store.path.read_bytes(),saved)
    replies = gifts.handle_request(0x3E80,raw)
    case.assertEqual(result(replies),0)
    case.assertEqual(mall.store.state,expected)
    case.assertIn(build_used(BOOK,amount,source_bound),replies)
    case.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big') == 0xD39],
        [expected.wallets['xiuwei']])
    saved = mall.store.path.read_bytes()
    case.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
    case.assertEqual(mall.store.state,expected); case.assertEqual(mall.store.path.read_bytes(),saved)


class FeedbackRules(unittest.TestCase):
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect
    test_both_flags_default_single_exact_aggregate_rewards_money_wire_replay_and_cold = prior.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_all_three_source_failed_saves_and_same_request_retry = prior.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_bound_silver_caps_exact_and_one_over = prior.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_original_source_levels_batch_aggregate_slots_and_cooldowns = prior.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_four_additions_original_five_rows_and_all3720_prior_rules(self):
        expected = dict(self.baseline['expected_rules'], **{str(BOOK):self.baseline['original_book_rule']})
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(expected))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3724,2690))
        for key,value in expected.items():
            self.assertEqual(self.rules['items'][key],value)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(self.baseline['original_rows']),5)
        book = self.rows[str(BOOK)]
        self.assertEqual((book['min_level'],book['batch_max'],book['cooldown']),(50,99,50))
        self.assertEqual(book['other_effect'],'LuaAddActorXiuwei(1000*GetItemBatchUseCount())')
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))
        self.assertEqual(self.baseline['original_fashion405']['allowed_set_slots'],[4,22])

    def test_strict_book_scripts_conditions_and_every_source_reward_lifetime(self):
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
        limits = json.loads((ROOT/'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json').read_bytes())['tables']['xiuwei_limits']
        row = self.rows[str(BOOK)]
        for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition=row['condition'].replace('1000','1001')),
                       dict(condition='return IsVIP()'),dict(cost_item=1),dict(extra_type=1),dict(other_batch_effect='UnknownCall()')):
            with self.assertRaises(ValueError):
                compile_xiuwei(dict(row,**change),self.mall_catalog.items,bindings,limits)
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        expected = dict(self.baseline['expected_rules'],**{str(BOOK):self.baseline['original_book_rule']})
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies); changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode(); document = deepcopy(self.rules)
            for source in expected:
                del document['items'][source]
            with patch.object(Path,'read_bytes',lambda p:raw if p == path else read(p)):
                apply_simple_rules(document)
            for source,rule in expected.items():
                affected = source == key or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'],not affected,(key,source))


class BookRules(unittest.TestCase):
    setUpClass = classmethod(FeedbackRules.setUpClass.__func__)
    setUp = prior.EssenceBundleRules.setUp
    connect = prior.EssenceBundleRules.connect

    def test_both_flags_default_single_three_max_full_bag_io_retry_wire_and_cold(self):
        for flags in (0,1):
            for batch in (0,1,3,99):
                with self.subTest(flags=flags,batch=batch):
                    label = f'book-{flags}-{batch}'
                    mall,gifts,_ = self.connect(BOOK,flags=flags,label=label,count=99,free=[])
                    mall.persist()
                    self.assertEqual(len(mall.store.state.items),32)
                    item = next(i for i in mall.store.state.items if i.template_id == BOOK)
                    raw = request(batch=batch,slot=item.position,actor=mall.actor,indices=(),amounts=())
                    use_book(self,mall,gifts,raw,item,self.mono[0],batch or 1,failure=True)
                    expected = deepcopy(mall.store.state); expected.items.sort(key=lambda i:i.position)
                    saved = mall.store.path.read_bytes()
                    cold,handler,_ = self.connect(BOOK,flags=flags,label=label,count=99,free=[])
                    self.assertEqual(cold.store.state,expected)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                    self.assertEqual(cold.store.state,expected); self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_level49_reject50_accept_and_exact30b_cap_one_over(self):
        for level,extra in ((49,0),(50,0),(160,0),(160,1)):
            mall,gifts,_ = self.connect(BOOK,flags=1,label=f'cap-{level}-{extra}',level=level,count=3)
            state = deepcopy(mall.store.state); state.wallets['xiuwei'] = 30000000000-3000+extra
            mall.store._commit(state); mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            item = next(i for i in before.items if i.template_id == BOOK)
            raw = request(batch=3,slot=item.position,actor=mall.actor,indices=(),amounts=())
            if level == 49 or extra:
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)
            else:
                use_book(self,mall,gifts,raw,item,self.mono[0],3)
                self.assertEqual(mall.store.state.wallets['xiuwei'],30000000000)

    def test_split_clicked_guid_batch100_over_count_and_wrong_request_guards(self):
        mall,gifts,_ = self.connect(BOOK,flags=0,label='split',count=99)
        state = deepcopy(mall.store.state); original = state.items.pop()
        first = replace(original,count=49)
        clicked = replace(original,guid=state.next_guid,position=8,count=50); state.next_guid += 1
        state.items.extend((first,clicked)); mall.store._commit(state); mall._restore()
        for kwargs in (dict(batch=100),dict(batch=51),dict(container=1),dict(actor=mall.actor+1),dict(slot=31),dict(indices=(0,),amounts=(1,))):
            params = dict(batch=1,slot=8,actor=mall.actor,indices=(),amounts=()); params.update(kwargs)
            raw = request(**params); before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            if 'actor' in kwargs:
                with self.assertRaisesRegex(ValueError,'foreign gift request owner'):
                    gifts.handle_request(0x3E80,raw)
            else:
                replies = gifts.handle_request(0x3E80,raw)
                self.assertTrue(not replies or result(replies)<0)
            self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)
        raw = request(batch=3,slot=8,actor=mall.actor,indices=(),amounts=())
        use_book(self,mall,gifts,raw,clicked,self.mono[0],3)
        self.assertIn(first,mall.store.state.items); self.assertIn(replace(clicked,count=47),mall.store.state.items)

    def test_cold49ms_reject_and_exact50ms_same_request_accept(self):
        mall,gifts,_ = self.connect(BOOK,flags=0,label='cooldown',count=3)
        mall.persist(); item = next(i for i in mall.store.state.items if i.template_id == BOOK)
        use_book(self,mall,gifts,request(slot=7,actor=mall.actor,indices=(),amounts=()),item,self.mono[0],1)
        deadline = mall.store.state.gift_ready_at[BOOK]
        mall,gifts,_ = self.connect(BOOK,flags=0,label='cooldown',count=3)
        self.assertEqual(mall.store.state.gift_ready_at[BOOK],deadline)
        self.mono[0] = deadline-.001
        raw = request(tick=2,slot=7,actor=mall.actor,indices=(),amounts=())
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state,before); self.assertEqual(mall.store.path.read_bytes(),saved)
        self.mono[0] = deadline
        item = next(i for i in mall.store.state.items if i.template_id == BOOK)
        use_book(self,mall,gifts,raw,item,self.mono[0],1)


class FeedbackSessions(unittest.TestCase):
    make_fixture = prior.EssenceBundleSessions.make_fixture
    enter = prior.EssenceBundleSessions.enter
    packet = prior.EssenceBundleSessions.packet
    cold = prior.EssenceBundleSessions.cold
    unchanged = prior.EssenceBundleSessions.unchanged
    open_source = prior.EssenceBundleSessions.open_source
    use_request = xiuwei.XiuweiBundleSessions.use_request

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def books(self,fixture,session,mall,*,failure=False):
        count = prior.totals(mall.store.state.items)[BOOK]
        before = mall.store.state.wallets['xiuwei']
        while (item := next((i for i in mall.store.state.items if i.template_id == BOOK),None)) is not None:
            batch = min(99,item.count); fixture.mono[0] += 1
            raw = self.use_request(fixture,item,batch)
            use_book(self,mall,session.gifts,raw,item,fixture.mono[0],batch,failure=failure)
        self.assertEqual(mall.store.state.wallets['xiuwei'],before+1000*count)

    def spend(self,fixture,session,mall,*,failure=False):
        raw = self.packet(fixture,0x458C,struct.pack('>BBBBH',0,3,0,0,0))
        adapter = session.cultivation.adapters['jingmai']
        command = adapter.decode_request(raw,mall.actor)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        plan = adapter.quote(dict(fixture.role,jingmai_point=before.cultivation['jingmai'].get('point',0)),before.cultivation['jingmai'],command,fixture.wall[0])
        self.assertEqual(plan['costs']['xiuwei'],1)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase89 jingmai save')) as failed:
                replies = session.handle_request(0x458C,raw)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
            self.assertNotIn(plan['response'],replies)
        self.assertIn(plan['response'],session.handle_request(0x458C,raw))
        self.assertEqual(mall.store.state.cultivation['jingmai'],plan['progress'])
        self.assertEqual(mall.store.state.wallets,dict(before.wallets,xiuwei=before.wallets['xiuwei']-1))
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x458C,raw); self.unchanged(mall,after,saved)

    def feed(self,fixture,session,mall,*,failure=False):
        import jingmai_gems as gems
        item = next(i for i in mall.store.state.items if i.template_id == 140102)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        target = before.cultivation['jingmai']['gems'][0]
        plan = gems.import_item_quote(dict(fixture.role,inventory=[asdict(i) for i in before.items]),before.cultivation['jingmai'],140102,flags=item.flags,guid=item.guid)
        fixture.mono[0] += 1; raw = self.use_request(fixture,item,1)
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase89 gem import save')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called); self.unchanged(mall,before,saved)
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state.cultivation['jingmai'],plan['progress'])
        self.assertEqual(prior.totals(mall.store.state.items)[140102],prior.totals(before.items)[140102]-1)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x3E80,raw); self.unchanged(mall,after,saved)
        donor, = [g for g in after.cultivation['jingmai']['gems'] if g['position'] != target['position']]
        self.assertTrue(donor['bound'])
        command = dict(action='gem_upgrade',position=target['position'],gems=[donor['position']],items=[])
        plan = gems.upgrade_quote(dict(fixture.role,inventory=[asdict(i) for i in after.items]),after.cultivation['jingmai'],command,fixture.wall[0])
        raw = self.packet(fixture,0x45A7,struct.pack('>4H',target['position'],1,donor['position'],0))
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase89 gem feed save')) as failed:
                session.handle_request(0x45A7,raw)
            self.assertTrue(failed.called); self.unchanged(mall,after,saved)
        self.assertIn(plan['response'],session.handle_request(0x45A7,raw))
        self.assertEqual(mall.store.state.cultivation['jingmai'],plan['progress'])
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        session.handle_request(0x45A7,raw); self.unchanged(mall,after,saved)

    def test_all_three_actual_sources_both_flags_books_native_spend_gem_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box,amount in ((1001130,50),(1001131,150),(1001132,300)):
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.open_source(fixture,session,mall,base,box,flags)
                    self.assertEqual(prior.totals(mall.store.state.items)[BOOK],amount)
                    session,mall = self.cold(fixture,session,mall)
                    self.books(fixture,session,mall)
                    self.spend(fixture,session,mall)
                    self.feed(fixture,session,mall)
                    self.assertEqual(mall.store.state.wallets['xiuwei'],amount*1000-1)
                    session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_each_actual_source_books_jingmai_import_and_feed_save_failures_retry(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.open_source(fixture,session,mall,base,box,1)
                self.books(fixture,session,mall,failure=True)
                self.spend(fixture,session,mall,failure=True)
                self.feed(fixture,session,mall,failure=True)
                session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_dinglingling_both_flags_collect_save_wear_io_replay_and_cold(self):
        from fashion_protocol import build_set_wire
        from role_fashion_projection import project_role_fashion
        from static.test_native_fashion_advance import wardrobe_request
        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            self.open_source(fixture,session,mall,base,1001132,flags)
            fixture.tick += 1
            session.handle_request(0x48A,wardrobe_request(fixture.actor,3,struct.pack('>Bi',0,76),fixture.tick))
            item = next(i for i in mall.store.state.items if i.template_id == 6019005)
            self.assertIs(type(item),EquipmentItem)
            self.assertEqual(session.fashion.definitions[405],self.baseline['original_fashion405'])
            for action,body in ((1,struct.pack('>BHi',2,item.position,77)),
                                (2,bytes([1])+build_set_wire([405 if n == 4 else 0 for n in range(35)])+struct.pack('>i',78)),
                                (3,struct.pack('>Bi',1,79))):
                fixture.tick += 1; raw = wardrobe_request(fixture.actor,action,body,fixture.tick)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase89 wardrobe save')) as failed:
                    if action == 1:
                        replies = session.handle_request(0x48A,raw)
                        ack = next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x48B and p[16] == action)
                        self.assertLess(struct.unpack_from('>i',ack,12)[0],0)
                    else:
                        with self.assertRaises(OSError):
                            session.handle_request(0x48A,raw)
                self.assertTrue(failed.called); self.unchanged(mall,before,saved)
                replies = session.handle_request(0x48A,raw)
                ack = next(p for p in replies if int.from_bytes(p[4:8],'big') == 0x48B and p[16] == action)
                self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
                self.assertEqual(mall.store.state.wallets,before.wallets)
                after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                session.handle_request(0x48A,raw); self.unchanged(mall,after,saved)
            self.assertNotIn(item,mall.store.state.items)
            self.assertEqual(mall.store.state.fashion_owned[405],0)
            self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'][20],6019005)
            session,mall = self.cold(fixture,session,mall)
        session.close()
