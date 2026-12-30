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
from native_gifts import Gifts
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import family_contribution_item as contribution
from static import test_phase87_essence_bundles as fixed
from static import test_phase89_feedback_bundles as previous
from static import test_phase95_family_title_bundles as family
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase98_invitation_bundles_baseline_20261202.json'
BOOK = 40102230

def use_book(case,mall,gifts,raw,item,now,amount,*,failure=False):
    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    expected = deepcopy(before);expected.items.remove(item)
    if item.count>amount:expected.items.append(replace(item,count=item.count-amount))
    expected.wallets['xiuwei'] = before.wallets.get('xiuwei',0)+5000*amount
    bound = int(bool(item.flags&1))
    offer = Offer(f'use.{BOOK}.{bound}.0',BOOK,1,'points',0,bound)
    expected.receipts['gift.'+gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=amount)])
    expected.gift_ready_at = {k:end for k,end in before.gift_ready_at.items() if end>now}
    expected.gift_ready_at[BOOK] = now+.05
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase98 book save')) as failed:
            case.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        case.assertTrue(failed.called);case.assertEqual(mall.store.state,before);case.assertEqual(mall.store.path.read_bytes(),saved)
    replies = gifts.handle_request(0x3E80,raw)
    case.assertEqual(result(replies),0);case.assertEqual(mall.store.state,expected)
    case.assertIn(build_used(BOOK,amount,bound),replies)
    case.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
    saved = mall.store.path.read_bytes()
    case.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
    case.assertEqual(mall.store.state,expected);case.assertEqual(mall.store.path.read_bytes(),saved)

class InvitationRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_both_flags_default_single_aggregate_rewards_full38_wallet_wire_and_cold = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_every_source_failed_save_same_request_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_source_wallet_exact_cap_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_four_additions_all3812_previous_rules_and_five_original_records(self):
        expected = self.baseline['expected_rules']|{str(BOOK):self.baseline['original_book_rule']}
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3816,2637))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        for key,value in expected.items():self.assertEqual(self.rules['items'][key],value,key)
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(self.baseline['original_rows']),5)
        self.assertEqual(contribution.rule(),self.baseline['original_contribution_rule'])
        book = self.rows[str(BOOK)]
        self.assertEqual((book['min_level'],book['batch_max'],book['cooldown'],self.policies[str(BOOK)]['binding']),(80,99,50,0))
        self.assertEqual(book['other_effect'],'LuaAddActorXiuwei(5000*GetItemBatchUseCount())')
        self.assertTrue(all(self.rows[str(t)]['min_level']==30 for t in self.baseline['candidate_ids']))
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_strict_both_compilers_and_every_source_reward_lifetime(self):
        bindings = {int(k):v['binding'] for k,v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return IsVIP()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
        limits = json.loads((ROOT/'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json').read_bytes())['tables']['xiuwei_limits']
        row = self.rows[str(BOOK)]
        for change in (dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition=row['condition'].replace('5000','5001')),
                dict(condition='return IsVIP()'),dict(cost_item=1),dict(extra_type=1),dict(other_batch_effect='UnknownCall()')):
            with self.assertRaises(ValueError):compile_xiuwei(dict(row,**change),self.mall_catalog.items,bindings,limits)
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json';read = Path.read_bytes
        expected = self.baseline['expected_rules']|{str(BOOK):self.baseline['original_book_rule']}
        for key in self.baseline['original_policies']:
            changed = deepcopy(self.policies);changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode();document = deepcopy(self.rules)
            for source in expected:del document['items'][source]
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):apply_simple_rules(document)
            for source,rule in expected.items():
                affected = source==key or int(key) in {g['template_id'] for g in rule['grants']}
                self.assertEqual(source in document['items'],not affected,(key,source))

    def test_source_level_single_batch_aggregate_bag_and_exact200ms(self):
        for box in self.baseline['candidate_ids']:
            rule = self.rules['items'][str(box)];amounts = Counter()
            for grant in rule['grants']:amounts[grant['template_id']] += grant['count']
            slots = sum((count+self.mall_catalog.policies[tid].stack_limit-1)//self.mall_catalog.policies[tid].stack_limit for tid,count in amounts.items())
            self.assertEqual(slots,1 if box==1002030 else 2)
            for label,level,batch in (('level',29,1),('batch',150,2)):
                mall,gifts,_ = self.connect(box,label=f'{box}-{label}',level=level);mall.persist()
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            for free_count in range(max(0,slots-2),slots):
                mall,gifts,_ = self.connect(box,label=f'{box}-bag-{free_count}',free=[i for i in range(32) if i!=7][:free_count]);mall.persist()
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                code = result(gifts.handle_request(0x3E80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
                if free_count+1==slots:self.assertEqual(code,0)
                else:
                    self.assertLess(code,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0] = 100.;mall,gifts,_ = self.connect(box,label=f'{box}-cooldown')
            state = deepcopy(mall.store.state)
            state.items.append(NormalItem(box,mall.store.allocate_guid(state,{i.guid for i in state.items}),1,8,flags=1))
            mall.store._commit(state);mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80,request(slot=7,actor=mall.actor,indices=(),amounts=()))),0)
            self.mono[0] = 100.199;raw = request(tick=2,slot=8,actor=mall.actor,indices=(),amounts=())
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0] = 100.2;self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)

class BookRules(unittest.TestCase):
    setUpClass = classmethod(InvitationRules.setUpClass.__func__)
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect

    def test_both_flags_default_single_three_max_full_bag_io_wire_replay_and_cold(self):
        for flags in (0,1):
            for batch in (0,1,3,99):
                with self.subTest(flags=flags,batch=batch):
                    label = f'book-{flags}-{batch}'
                    mall,gifts,_ = self.connect(BOOK,flags=flags,label=label,count=99,free=[]);mall.persist()
                    self.assertEqual(len(mall.store.state.items),32)
                    item = next(i for i in mall.store.state.items if i.template_id==BOOK)
                    raw = request(batch=batch,slot=item.position,actor=mall.actor,indices=(),amounts=())
                    use_book(self,mall,gifts,raw,item,self.mono[0],batch or 1,failure=True)
                    expected = deepcopy(mall.store.state);expected.items.sort(key=lambda i:i.position)
                    saved = mall.store.path.read_bytes()
                    cold,handler,_ = self.connect(BOOK,flags=flags,label=label,count=99,free=[])
                    self.assertEqual(cold.store.state,expected)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                    self.assertEqual(cold.store.state,expected);self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_original79_reject80_accept_and_exact30b_xiuwei_one_over(self):
        for level,extra in ((79,0),(80,0),(160,0),(160,1)):
            mall,gifts,_ = self.connect(BOOK,flags=1,label=f'cap-{level}-{extra}',level=level,count=3)
            state = deepcopy(mall.store.state);state.wallets['xiuwei'] = 30000000000-15000+extra
            mall.store._commit(state);mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();item = next(i for i in before.items if i.template_id==BOOK)
            raw = request(batch=3,slot=item.position,actor=mall.actor,indices=(),amounts=())
            if level==79 or extra:
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            else:
                use_book(self,mall,gifts,raw,item,self.mono[0],3)
                self.assertEqual(mall.store.state.wallets['xiuwei'],30000000000)

    def test_split_clicked_guid_over99_over_count_foreign_request_and_selection_rejected(self):
        mall,gifts,_ = self.connect(BOOK,flags=0,label='split',count=99)
        state = deepcopy(mall.store.state);original = state.items.pop()
        first = replace(original,count=49);clicked = replace(original,guid=state.next_guid,position=8,count=50);state.next_guid += 1
        state.items.extend((first,clicked));mall.store._commit(state);mall._restore()
        for kwargs in (dict(batch=100),dict(batch=51),dict(container=1),dict(actor=mall.actor+1),dict(slot=31),dict(indices=(0,),amounts=(1,))):
            params = dict(batch=1,slot=8,actor=mall.actor,indices=(),amounts=());params.update(kwargs)
            raw = request(**params);before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            if 'actor' in kwargs:
                with self.assertRaisesRegex(ValueError,'foreign gift request owner'):gifts.handle_request(0x3E80,raw)
            else:
                replies = gifts.handle_request(0x3E80,raw);self.assertTrue(not replies or result(replies)<0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        use_book(self,mall,gifts,request(batch=3,slot=8,actor=mall.actor,indices=(),amounts=()),clicked,self.mono[0],3)
        self.assertIn(first,mall.store.state.items);self.assertIn(replace(clicked,count=47),mall.store.state.items)

    def test_cold49ms_reject_exact50ms_accept(self):
        mall,gifts,_ = self.connect(BOOK,flags=0,label='cooldown',count=3);mall.persist()
        item = next(i for i in mall.store.state.items if i.template_id==BOOK)
        use_book(self,mall,gifts,request(slot=7,actor=mall.actor,indices=(),amounts=()),item,self.mono[0],1)
        deadline = mall.store.state.gift_ready_at[BOOK]
        mall,gifts,_ = self.connect(BOOK,flags=0,label='cooldown',count=3)
        self.assertEqual(mall.store.state.gift_ready_at[BOOK],deadline);self.mono[0] = deadline-.001
        raw = request(tick=2,slot=7,actor=mall.actor,indices=(),amounts=());before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        self.mono[0] = deadline;item = next(i for i in mall.store.state.items if i.template_id==BOOK)
        use_book(self,mall,gifts,raw,item,self.mono[0],1)

class InvitationSessions(unittest.TestCase):
    enter = family.FamilyTitleSessions.enter
    make_fixture = family.FamilyTitleSessions.make_fixture
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged
    cold = family.FamilyTitleSessions.cold
    use_token = family.FamilyTitleSessions.use_token
    recover_receipt = family.FamilyTitleSessions.recover_receipt
    use_request = previous.FeedbackSessions.use_request
    spend = previous.FeedbackSessions.spend

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def source(self,fixture,session,mall,base,box,flags):
        mall.store._commit(deepcopy(base));mall._restore()
        execute(mall,dict(action='grant',template_id=box,count=1,bound=flags),f'{box*10+flags:032x}')
        fixture.mono[0] += 1;fixture.use(session,mall,box)
        rule = self.baseline['expected_rules'][str(box)];items = fixed.totals(base.items)
        for g in rule['grants']:items[g['template_id']] += g['count']
        self.assertEqual(fixed.totals(mall.store.state.items),items)
        self.assertTrue(all(i.flags&1 for i in mall.store.state.items if i.template_id in self.baseline['direct_reward_ids']))
        self.assertEqual(mall.store.state.wallets,dict(base.wallets,bound_silver=base.wallets['bound_silver']+sum(g['count'] for g in rule['wallet_grants'])))

    def books(self,fixture,session,mall,*,failure=False):
        count = fixed.totals(mall.store.state.items)[BOOK];before = mall.store.state.wallets['xiuwei'];history = []
        while (item := next((i for i in mall.store.state.items if i.template_id==BOOK),None)) is not None:
            amount = min(99,item.count);fixture.mono[0] += 1
            raw = self.use_request(fixture,item,amount)
            use_book(self,mall,session.gifts,raw,item,fixture.mono[0],amount,failure=failure)
            history.append((session.gifts.nonce,raw))
        self.assertEqual(mall.store.state.wallets['xiuwei'],before+5000*count)
        return history

    def replay_books(self,session,mall,history):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        for nonce,raw in history:
            original = Gifts(mall,session.gifts.role,nonce,lambda *a,**k:None,catalog=session.gifts.catalog)
            self.assertEqual(result(original.handle_request(0x3E80,raw)),0)
            self.unchanged(mall,before,saved)

    def test_three_actual_sources_both_flags_all_books_tokens_jingmai_io_replay_and_complete_cold(self):
        fixture,session,mall,base = self.make_fixture();seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags);session,mall = self.cold(fixture,session,mall)
                    count = fixed.totals(mall.store.state.items)[BOOK];self.assertEqual(count,{1002028:20,1002029:50,1002030:100}[box])
                    history = self.books(fixture,session,mall,failure=bool(flags))
                    self.spend(fixture,session,mall,failure=bool(flags))
                    self.assertEqual(mall.store.state.wallets['xiuwei'],count*5000-1)
                    if box!=1002030:
                        item = next(i for i in mall.store.state.items if i.template_id==3000008);fixture.mono[0] += 1
                        raw = self.use_token(fixture,session,mall,item,item.count,failure=bool(flags));nonce = session.session_nonce
                    seen.update(g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants'])
                    session,mall = self.cold(fixture,session,mall);self.replay_books(session,mall,history)
                    if box!=1002030:self.recover_receipt(fixture,session,mall,nonce,raw)
                    self.assertTrue(all(not fixed.totals(mall.store.state.items)[tid] for tid in self.baseline['direct_reward_ids']))
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']));session.close()

    def test_real30level_source_book_rejects30_and79_then_accepts80_with_full_cold_state(self):
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                fixture,session,mall,_ = self.make_fixture();session.close();fixture.role['level'] = 30
                session,mall = self.enter(fixture);base = deepcopy(mall.store.state)
                self.source(fixture,session,mall,base,box,1)
                for level in (30,79,80):
                    if fixture.role['level']!=level:
                        session.close();fixture.role['level'] = level;session,mall = self.enter(fixture)
                    item = next(i for i in mall.store.state.items if i.template_id==BOOK);fixture.mono[0] += 1;fixture.wall[0] += 1
                    raw = self.use_request(fixture,item,1);before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    if level<80:
                        self.assertLess(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
                    else:
                        use_book(self,mall,session.gifts,raw,item,fixture.mono[0],1,failure=True)
                    session,mall = self.cold(fixture,session,mall)
                session.close()

    def test_actual100_books_reject_batch100_then99_plus1_at_capacity_without_partial_consumption(self):
        for flags in (0,1):
            with self.subTest(flags=flags):
                fixture,session,mall,base = self.make_fixture();self.source(fixture,session,mall,base,1002030,flags)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();item = next(i for i in before.items if i.template_id==BOOK)
                self.assertEqual(item.count,100);raw = self.use_request(fixture,item,100)
                self.assertLess(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
                proposed = deepcopy(before);proposed.wallets['xiuwei'] = 30000000000-500000+1
                mall.store._commit(proposed);mall._restore();history = []
                item = next(i for i in mall.store.state.items if i.template_id==BOOK);fixture.mono[0] += 1;raw = self.use_request(fixture,item,99)
                use_book(self,mall,session.gifts,raw,item,fixture.mono[0],99,failure=True);history.append((session.gifts.nonce,raw))
                fixture.mono[0] += 1;item = next(i for i in mall.store.state.items if i.template_id==BOOK);self.assertEqual(item.count,1)
                raw = self.use_request(fixture,item,1);before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
                proposed = deepcopy(before);proposed.wallets['xiuwei'] -= 1;mall.store._commit(proposed);mall._restore()
                use_book(self,mall,session.gifts,raw,item,fixture.mono[0],1,failure=True);history.append((session.gifts.nonce,raw))
                self.assertEqual(mall.store.state.wallets['xiuwei'],30000000000)
                session,mall = self.cold(fixture,session,mall);self.replay_books(session,mall,history);session.close()
