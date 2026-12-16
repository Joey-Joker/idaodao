"""四种黑街礼包：原30天头顶图案、实际奖励消费及Temp双角色链。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules
from gm_core import execute
from native_gifts import Gifts
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import native_head_print as prints
import family_drunk_mail_protocol as mail
import family_contribution_item as contribution
from static import test_phase81_flower_bundles as flowers
from static import test_phase85_growth_reward_bundles as growth
from static import test_phase87_essence_bundles as fixed
from static import test_phase88_tiger_rebate_bundles as tiger
from static import test_phase95_family_title_bundles as family
from static import test_phase96_blackstreet_bundle as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.mall.test_rally_session import request as native_request
from static.mall.emulate_empty_actor import CPU

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase97_timed_head_print_bundles_baseline_20261202.json'
ITEM,STYLE,SECONDS = 2490631,9015,2592000

def use_head(case,mall,gifts,raw,item,mono,wall,*,failure=False):
    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
    expected = deepcopy(before);expected.items.remove(item)
    if item.count>1:expected.items.append(replace(item,count=item.count-1))
    owned,timed,shown = prints.effective(before.head_print,wall)
    deadline = max(int(wall),timed.get(str(STYLE),0))+SECONDS
    expected.head_print = dict(owned=owned,shown=shown,timed=timed|{str(STYLE):deadline})
    bound = int(bool(item.flags&1) or gifts.catalog['items'][str(ITEM)]['binding'] in (1,2))
    offer = Offer(f'use.{ITEM}.{bound}.0',ITEM,1,'points',0,bound)
    expected.receipts['gift.'+gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=1)])
    expected.gift_ready_at = {k:v for k,v in expected.gift_ready_at.items() if v>mono};expected.gift_ready_at[ITEM] = mono+.2
    if failure:
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase97 head print')) as failed:
            case.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
        case.assertTrue(failed.called);case.assertEqual(mall.store.state,before);case.assertEqual(mall.store.path.read_bytes(),saved)
    replies = gifts.handle_request(0x3E80,raw)
    case.assertEqual(result(replies),0);case.assertEqual(mall.store.state,expected)
    case.assertIn(build_used(ITEM,1,bound),replies)
    sync = next(p for p in replies if int.from_bytes(p[4:8],'big')==prints.SYNC)
    case.assertEqual(sync,prints.initial(expected,wall)[0])
    case.assertEqual(CPU(struct.pack('>I',prints.SYNC)+sync[12:]).run(0x3CA5D80),(0,len(sync)-8))
    case.assertIn('恭喜你获得温柔一刀头顶图案'.encode(),b''.join(replies))
    saved = mall.store.path.read_bytes()
    case.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
    case.assertEqual(mall.store.state,expected);case.assertEqual(mall.store.path.read_bytes(),saved)
    return deadline

class TimedBundleRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_all_sources_both_flags_default_single_full38_wallet_wire_and_cold = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_every_source_save_failure_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_source_wallet_exact_capacity_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_source_level_single_batch_bag_and_exact200ms = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_parent_scripts_all_source_reward_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_five_additions_all3807_old_rules_and_original13_rows(self):
        expected = self.baseline['expected_rules']|{str(ITEM):self.baseline['original_head_rule']}
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3812,2640))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        self.assertEqual(len(self.baseline['original_rows']),13)
        for k,v in expected.items():self.assertEqual(self.rules['items'][k],v,k)
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        for k,v in self.baseline['existing_consumer_rules'].items():
            self.assertEqual(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False),json.dumps(v,sort_keys=True,ensure_ascii=False))
        self.assertEqual({str(k):list(v) for k,v in prints.EVENT_TIMED_PRINTS.items() if k!=ITEM},self.baseline['original_event_prints'])
        self.assertEqual({str(k):v for k,v in prints.TIMED_STYLE_SECONDS.items() if k!=STYLE},self.baseline['original_timed_styles'])
        self.assertEqual(prints.TIMED_STYLE_SECONDS[STYLE],SECONDS)
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

    def test_original_head_snapshot_and_item_policy_changes_fail_closed(self):
        read = Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}' if p==prints.BLACKSTREET_SOURCE else read(p)):
            with self.assertRaisesRegex(ValueError,'Original blackstreet head print resource changed'):prints.apply_gift_rule(deepcopy(self.rules))
        path = ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        for name in ('binding','expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'):
            changed = deepcopy(self.policies);changed[str(ITEM)][name] += 1;raw = json.dumps(changed).encode()
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
                with self.assertRaisesRegex(ValueError,'Original blackstreet head print item or policy changed'):prints.apply_gift_rule(deepcopy(self.rules))
        path = ROOT/'static/gifts/item_gift_rows.json';document = json.loads(read(path))
        document['items'][str(ITEM)]['other_effect'] += 'UnknownCall()';raw = json.dumps(document).encode()
        with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):
            with self.assertRaisesRegex(ValueError,'Original blackstreet head print item or policy changed'):prints.apply_gift_rule(deepcopy(self.rules))

class TimedPrintRules(unittest.TestCase):
    setUpClass = classmethod(TimedBundleRules.setUpClass.__func__)
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect

    def test_head_both_flags_default_single_io_fullstate_wire_replay_and_cold(self):
        for flags in (0,1):
            for batch in (0,1):
                with self.subTest(flags=flags,batch=batch):
                    label = f'head-{flags}-{batch}';mall,gifts,_ = self.connect(ITEM,flags=flags,label=label)
                    mall.persist()
                    item, = mall.store.state.items
                    raw = request(batch=batch,slot=item.position,actor=mall.actor,indices=(),amounts=())
                    deadline = use_head(self,mall,gifts,raw,item,self.mono[0],self.wall[0],failure=True)
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    cold,handler,_ = self.connect(ITEM,flags=flags,label=label)
                    self.assertEqual(cold.store.state,before)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                    self.assertEqual(cold.store.path.read_bytes(),saved)
                    self.assertEqual(cold.store.state.head_print['timed'][str(STYLE)],deadline)

    def test_original_single_batch_level_and_signed31_deadline_exact_overflow(self):
        for label,level,batch in (('level',0,1),('batch',150,2)):
            mall,gifts,_ = self.connect(ITEM,label=label,level=level)
            mall.persist()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
        for over in (0,1):
            mall,gifts,_ = self.connect(ITEM,label=f'cap-{over}')
            self.wall[0] = prints.MAX_EXPIRY-SECONDS+over
            mall.persist()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            raw = request(slot=7,actor=mall.actor,indices=(),amounts=())
            if over:
                self.assertLess(result(gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            else:
                item, = before.items
                self.assertEqual(use_head(self,mall,gifts,raw,item,self.mono[0],self.wall[0],failure=True),prints.MAX_EXPIRY)

    def test_existing_permanent_and_other_timed_prints_preserved(self):
        mall,gifts,_ = self.connect(ITEM,label='coexist')
        state = deepcopy(mall.store.state)
        state.head_print = dict(owned=[9170],shown=[9170,0,0],timed={'9001':int(self.wall[0])+500})
        mall.store._commit(state);mall._restore()
        item, = state.items
        use_head(self,mall,gifts,request(slot=7,actor=mall.actor,indices=(),amounts=()),item,self.mono[0],self.wall[0],failure=True)
        self.assertEqual(mall.store.state.head_print['shown'],[9170,0,0])
        self.assertEqual(mall.store.state.head_print['timed']['9001'],int(self.wall[0])+500)

class TimedPrintPairs(unittest.TestCase):
    advance = previous.BlackstreetPair.advance
    reset = previous.BlackstreetPair.reset
    unchanged = previous.BlackstreetPair.unchanged
    raw_use = previous.BlackstreetPair.raw_use
    send_raw = previous.BlackstreetPair.send_raw
    expected_delivery = previous.BlackstreetPair.expected_delivery
    deliver = previous.BlackstreetPair.deliver
    consume_fragrance = previous.BlackstreetPair.consume_fragrance
    use_pill = previous.BlackstreetPair.use_pill
    test_first_source_recipient_exact_slot_and_three_journal_boundaries = previous.BlackstreetPair.test_actual_single_flower_full_recipient_exact_slot_and_three_journal_boundaries
    test_first_source_sender60_reject61_accept_receiver1 = previous.BlackstreetPair.test_actual_source_sender60_reject61_accept_receiver1
    test_actual_pill_source_level50_51_exact_cap_and_overflow = previous.BlackstreetPair.test_actual_pill_original50_reject51_accept_exact_xiuwei_cap_and_overflow

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def setUp(self):
        from native_longzhu import normalize
        previous.BlackstreetPair.setUp(self)
        g = self.g;state = deepcopy(g.source.state)
        state.cultivation['longzhu'] = normalize(state.cultivation['longzhu'],g.sender['career'])
        state.wallets['silver'] = 1000000000
        _,state.powers = g.left.prepare_identity_profile(state)
        g.source._commit(state);g.left.active[2]._restore()
        self.bases = [deepcopy(s.state) for s in (g.source,g.dest)]
        for session in g.sessions:session.cultivation.clock = lambda:g.now

    def cold_pair(self,*,changing_levels=False):
        previous.BlackstreetPair.cold_pair(self,changing_levels=changing_levels)
        for session in self.g.sessions:session.cultivation.clock = lambda:self.g.now

    def open_source(self,flags=1,*,second=False,box=2490632):
        flowers.FlowerBundleSessions.open_source(self,box,flags,second=second)
        self.assertEqual(flowers.totals(self.g.source.state)[40103050],1)
        return 40103050,1

    def view(self):
        g = self.g
        return SimpleNamespace(actor=g.src,role=g.sender,wall=[g.now],mono=[self.mono],tick=self.tick,case=SimpleNamespace(events=[]))

    def finish_view(self,view):
        self.advance(view.mono[0]-self.mono);self.tick = view.tick

    def head(self,*,failure=False,batch=1):
        g = self.g;self.advance(1)
        item, = [i for i in g.source.state.items if i.template_id==ITEM]
        raw = self.raw_use(g.src,item,batch);peer = deepcopy(g.dest.state)
        deadline = use_head(self,g.left.active[2],g.left.gifts,raw,item,self.mono,g.now,failure=failure)
        self.assertEqual(g.dest.state,peer)
        return raw,g.left.gifts.nonce,deadline

    def display(self,*,failure=False,slot=0,style=STYLE):
        g = self.g;self.tick += 1
        raw = native_request(prints.SET_REQUEST,g.src,struct.pack('>ii',slot,style),self.tick)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase97 display')) as failed:
                replies = g.left.handle_request(prints.SET_REQUEST,raw)
            self.assertTrue(failed.called);self.assertLess(struct.unpack_from('>i',replies[0],12)[0],0);self.unchanged(before,disk)
        replies = g.left.handle_request(prints.SET_REQUEST,raw)
        self.assertEqual(struct.unpack_from('>i',replies[0],12)[0],0)
        expected = deepcopy(before);expected[0].head_print['shown'][slot] = style
        self.assertEqual([s.state for s in (g.source,g.dest)],expected)
        disk = [s.path.read_bytes() for s in (g.source,g.dest)]
        g.left.handle_request(prints.SET_REQUEST,raw);self.unchanged(expected,disk)

    def material(self,tid,*,failure):
        g = self.g;view = self.view();helper = growth.GrowthRewardSessions()
        item = next(i for i in g.source.state.items if i.template_id==tid);self.advance(1);view.wall[0] = g.now;view.mono[0] = self.mono
        peer = deepcopy(g.dest.state)
        helper.material(view,g.left,g.left.active[2],item,'jinggong',1,failure=failure)
        self.assertEqual(g.dest.state,peer);self.finish_view(view)

    def selections_and_compensation(self,*,failure):
        g = self.g;mall = g.left.active[2];helper = tiger.TigerRebateSessions()
        rule = self.baseline['existing_consumer_rules']['2220213']
        for choice,batch in ((0,16),(1,17),(2,17)):
            self.advance(1);view = self.view();before = fixed.totals(g.source.state.items)
            helper.use_item(view,g.left,mall,2220213,choice=choice,batch=batch,failure=failure);self.finish_view(view)
            grants = rule['choices'][choice]['grants']
            self.assertEqual(fixed.totals(g.source.state.items),before-Counter({2220213:batch})+Counter({x['template_id']:x['count']*batch for x in grants}))
            for grant in grants:self.material(grant['template_id'],failure=failure)
        self.assertEqual(fixed.totals(g.source.state.items)[2220213],0)
        view = self.view();raw = helper.mail_request(view,mail.LIST_REQ)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase97 retirement')):
                self.assertIn(mail.mail_list([],error=-1),g.left.handle_request(mail.LIST_REQ,raw))
            self.unchanged(before,disk)
        row, = helper.recover(view,g.left,mall,raw);self.assertEqual(row['count'],50)
        claim = helper.mail_request(view,mail.CLAIM_REQ,row,mail.CLAIM_ITEMS)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase97 retirement claim')):
                self.assertIn(mail.claim_result(row['id'],-1),g.left.handle_request(mail.CLAIM_REQ,claim))
            self.unchanged(before,disk)
        helper.claim(view,g.left,mall,row,claim)
        self.assertEqual(fixed.totals(g.source.state.items)[18020005],50)
        helper.use_pills(view,g.left,mall);self.finish_view(view)
        self.assertEqual(g.source.state.wallets['xiuwei'],250000)
        self.assertEqual(g.dest.state,before[1])

    def test_all_four_actual_sources_both_flags_every_reward_io_replay_and_full_cold_pair(self):
        seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.open_source(flags,box=box);g = self.g;self.cold_pair()
                    self.head(failure=bool(flags));self.display(failure=bool(flags));self.cold_pair()
                    direct = {x['template_id'] for x in self.baseline['expected_rules'][str(box)]['grants']};seen.update(direct)
                    if 150021 in direct:self.use_pill(failure=bool(flags))
                    if 3000008 in direct:
                        self.advance(1);view = self.view();helper = family.FamilyTitleSessions()
                        item = next(i for i in g.source.state.items if i.template_id==3000008)
                        nonce = g.left.session_nonce;raw = helper.use_token(view,g.left,g.left.active[2],item,item.count,failure=bool(flags));self.finish_view(view)
                        self.cold_pair();helper.recover_receipt(self.view(),g.left,g.left.active[2],nonce,raw)
                    for tid in (10701029,10701030):
                        if tid in direct:self.material(tid,failure=bool(flags))
                    if 2220213 in direct:self.selections_and_compensation(failure=bool(flags))
                    self.cold_pair();self.deliver([(40103050,1)],mode=flags);self.cold_pair()
                    self.consume_fragrance(failure=bool(flags));self.cold_pair()
                    self.assertEqual(g.source.state.head_print['shown'],[STYLE,0,0])
                    self.assertEqual(fixed.totals(g.source.state.items)[ITEM],0)
                    self.assertEqual(fixed.totals(g.source.state.items)[40103050],0)
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']))

    def test_all_four_actual_second_parent_prints_renew_existing_local_policy_and_exact30day_expiry(self):
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                self.open_source(second=True,box=box);g = self.g
                raw,nonce,first = self.head(failure=True);self.display(failure=True)
                g.left.social.maintain_family(ensure_daily=True);self.cold_pair()
                before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                original = Gifts(g.left.active[2],g.sender,nonce,lambda *a,**k:None,catalog=g.left.gifts.catalog)
                self.assertEqual(result(original.handle_request(0x3E80,raw)),0);self.unchanged(before,disk)
                self.advance(10*86400);item = next(i for i in g.source.state.items if i.template_id==box)
                raw_parent = self.raw_use(g.src,item)
                before_items = fixed.totals(g.source.state.items)
                self.assertEqual(result(g.left.handle_request(0x3E80,raw_parent)),0)
                grants = self.baseline['expected_rules'][str(box)]['grants']
                self.assertEqual(fixed.totals(g.source.state.items),before_items-Counter({box:1})+Counter({x['template_id']:x['count'] for x in grants}))
                raw,nonce,deadline = self.head(failure=True,batch=0)
                self.assertEqual(deadline,first+SECONDS)
                g.left.social.maintain_family(ensure_daily=True);self.cold_pair()
                self.advance(deadline-g.now-1)
                self.assertNotIn(prints.SYNC,[int.from_bytes(p[4:8],'big') for p in g.left.fashion.expire()])
                self.assertEqual(prints.effective(g.source.state.head_print,g.now)[2],[STYLE,0,0])
                self.advance(1);packets = g.left.fashion.expire()
                sync = next(p for p in packets if int.from_bytes(p[4:8],'big')==prints.SYNC)
                self.assertEqual(struct.unpack_from('>6i',sync,12),(0,0,3,0,0,0))
                g.left.social.maintain_family(ensure_daily=True);self.cold_pair()
                before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                original = Gifts(g.left.active[2],g.sender,nonce,lambda *a,**k:None,catalog=g.left.gifts.catalog)
                replies = original.handle_request(0x3E80,raw)
                self.assertEqual(result(replies),0);self.assertIn(sync,replies);self.unchanged(before,disk)
                self.tick += 1;select = native_request(prints.SET_REQUEST,g.src,struct.pack('>ii',0,STYLE),self.tick)
                self.assertLess(struct.unpack_from('>i',g.left.handle_request(prints.SET_REQUEST,select)[0],12)[0],0);self.unchanged(before,disk)

if __name__=='__main__':unittest.main()
