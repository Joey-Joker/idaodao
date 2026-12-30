"""黑街砍价礼的原称号、修为、帮贡和真实双角色赠花链；角色仅写Temp。"""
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
from gm_core import execute
import family_contribution_item as contribution
import family_protocol
import native_bliss_flower as fragrance
import native_flower_gifts as flowers
import native_inventory_store
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, read_purchase_save
from native_role_store import save_roles
from native_social import _family_contribution
from original_bag_layout import allocation_slots
from static import test_phase81_flower_bundles as pair
from static import test_phase87_essence_bundles as fixed
from static import test_phase90_dye_title_bundles as titles
from static import test_phase95_family_title_bundles as previous
from static.mall.test_rally_session import request as native_request
from static.test_phase49_original_fixed_bindings import result
import wardrobe_title

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase96_blackstreet_bundle_baseline_20261202.json'
BOX,TITLE,FLOWER,PILL,TOKEN = 2490378,2490377,40103050,150021,3000008

class BlackstreetRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_source_both_flags_default_single_full38_wallet_wire_replay_and_cold = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_source_io_rollback_and_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_bound_silver_exact_cap_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_level_single_batch_bag_slots_and_exact200ms = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_scripts_all_lifetimes_and_title_resources = previous.FamilyTitleRules.test_strict_source_scripts_all_lifetimes_and_protected_title_definitions

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_two_additions_all3805_previous_rules_six_original_rows_and_consumers(self):
        expected = self.baseline['expected_rules']|self.baseline['original_title_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3807,2644))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-{str(BOX)})
        self.assertEqual(len(self.baseline['original_rows']),6)
        for k,v in expected.items():self.assertEqual(self.rules['items'][k],v,k)
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        self.assertEqual(contribution.rule(),self.baseline['original_contribution_rule'])
        self.assertEqual(flowers.rules()[FLOWER],self.baseline['original_flowers'][str(FLOWER)])
        for k,v in self.baseline['existing_consumer_rules'].items():
            self.assertEqual(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False),json.dumps(v,sort_keys=True,ensure_ascii=False))
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in (BOX,TITLE) for p in products for i in p['items']))

class BlackstreetTitleRules(unittest.TestCase):
    setUpClass = classmethod(BlackstreetRules.setUpClass.__func__)
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_title_both_flags_default_single_fullstate_io_wire_replay_cold = previous.FamilyPermanentTitleRules.test_all_three_titles_both_flags_default_single_full_state_io_retry_wire_and_cold
    test_title_original_duplicate_batch_and_level_reject = previous.FamilyPermanentTitleRules.test_all_three_existing_titles_duplicate_batch_and_level_rejection_keep_items

class BlackstreetPair(unittest.TestCase):
    advance = pair.FlowerBundleSessions.advance
    reset = pair.FlowerBundleSessions.reset
    unchanged = pair.FlowerBundleSessions.unchanged
    raw_use = pair.FlowerBundleSessions.raw_use
    send_raw = pair.FlowerBundleSessions.send_raw
    expected_delivery = pair.FlowerBundleSessions.expected_delivery
    deliver = pair.FlowerBundleSessions.deliver
    consume_fragrance = pair.FlowerBundleSessions.consume_fragrance

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def setUp(self):
        pair.FlowerBundleSessions.setUp(self)
        g = self.g;mall = g.left.active[2]
        g.left.social.join_alliance(g.src,5)
        execute(mall,dict(action='grant',template_id=2002063,count=1,bound=1),'96'*16)
        draft = deepcopy(g.source.state);draft.wallets['bound_silver'] = 150000
        g.source._commit(draft)
        g.left.social.create_family(g.src,dict(name='黑街礼包验收',word='',logo=1,npc=0),request_key='96'*32)
        mall._restore()
        draft = deepcopy(g.source.state);draft.wallets.update(bound_silver=0,xiuwei=0)
        g.source._commit(draft);mall._restore()
        self.bases = [deepcopy(s.state) for s in (g.source,g.dest)]

    def cold_pair(self,*,changing_levels=False):
        from achievement_state import record_login
        g = self.g;expected = [deepcopy(s.state) for s in (g.source,g.dest)]
        profiles = [deepcopy(s.profile) for s in g.sessions]
        for state,session in zip(expected,g.sessions,strict=True):
            self.assertIsNone(session.identity)
            record_login(state,g.now)
            state.items.sort(key=lambda i:i.position);state.equipped.sort(key=lambda i:i.position)
            remaining = {k:round((end-self.mono)*1000) for k,end in state.gift_ready_at.items()}
            state.gift_ready_at = {k:self.mono+ms/1000 for k,ms in remaining.items() if ms>0}
        pair.FlowerBundleSessions.cold_pair(self,changing_levels=True)
        if not changing_levels:
            self.assertEqual([s.state for s in (g.source,g.dest)],expected)
            self.assertEqual([s.profile for s in g.sessions],profiles)

    def open_source(self,flags=1,*,second=False):
        pair.FlowerBundleSessions.open_source(self,BOX,flags,second=second)
        self.assertEqual(pair.totals(self.g.source.state)[FLOWER],1)
        return FLOWER,1

    def use_title(self,*,failure):
        g = self.g;mall = g.left.active[2];item, = [i for i in g.source.state.items if i.template_id==TITLE]
        self.advance(1);raw = self.raw_use(g.src,item)
        titles.use_title(self,mall,g.left.gifts,raw,item,self.mono,g.now,593,failure=failure)
        slots = [0]*8;slots[3] = 593
        self.tick += 1;raw = native_request(wardrobe_title.SELECT,g.src,struct.pack('>8H',*slots),self.tick)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase96 title selection')) as failed:
                g.left.handle_request(wardrobe_title.SELECT,raw)
            self.assertTrue(failed.called);self.unchanged(before,disk)
        g.left.handle_request(wardrobe_title.SELECT,raw)
        self.assertEqual(wardrobe_title.selected(g.source.state),slots)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        g.left.handle_request(wardrobe_title.SELECT,raw);self.unchanged(before,disk)

    def use_pill(self,*,failure):
        g = self.g;item, = [i for i in g.source.state.items if i.template_id==PILL]
        self.assertEqual(item.count,1);self.advance(1);raw = self.raw_use(g.src,item)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        expected = deepcopy(before[0]);expected.items.remove(item);expected.wallets['xiuwei'] += 500000
        offer = Offer('use.150021.1.0',PILL,1,'points',0,1)
        expected.receipts['gift.'+g.left.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=1)])
        expected.gift_ready_at = {k:v for k,v in expected.gift_ready_at.items() if v>self.mono};expected.gift_ready_at[PILL] = self.mono+.2
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase96 pill')) as failed:
                self.assertLess(result(g.left.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(before,disk)
        replies = g.left.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(g.source.state,expected);self.assertEqual(g.dest.state,before[1])
        self.assertIn(build_used(PILL,1,1),replies)
        self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        self.assertEqual(result(g.left.handle_request(0x3E80,raw)),0);self.unchanged(before,disk)

    def use_tokens(self,*,failure):
        g = self.g;item, = [i for i in g.source.state.items if i.template_id==TOKEN]
        self.assertEqual(item.count,4);self.advance(1);raw = self.raw_use(g.src,item,4)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        family = deepcopy(g.left.social.family_for(g.src));key = f"{family['id']:016x}"
        expected = deepcopy(before[0]);expected.items.remove(item)
        expected.social['item_contributions'][key] = expected.social['item_contributions'].get(key,0)+200
        expected.gift_ready_at[TOKEN] = self.mono+.05
        offer = Offer('familycont.3000008',TOKEN,1,'points',0,1)
        expected.receipts['familycont.'+g.left.session_nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=4)])
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase96 contribution')) as failed:
                with self.assertRaises(OSError):g.left.handle_request(0x3E80,raw)
            self.assertTrue(failed.called);self.unchanged(before,disk)
        replies = g.left.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0);self.assertEqual(g.source.state,expected);self.assertEqual(g.dest.state,before[1])
        total = _family_contribution(before[0].social,key)+200
        self.assertIn(family_protocol.build_self_contribution(total,notify=True),replies);self.assertIn(build_used(TOKEN,4,1),replies)
        next(m for m in family['members'] if m['id']==g.src)['contribution'] = total
        self.assertEqual(g.left.social.family_for(g.src),family)
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        self.assertEqual(result(g.left.handle_request(0x3E80,raw)),0);self.unchanged(before,disk)
        return raw,g.left.session_nonce

    def test_both_actual_source_flags_all_four_rewards_io_replay_and_complete_cold_pair(self):
        for flags in (0,1):
            with self.subTest(flags=flags):
                self.open_source(flags);g = self.g;self.cold_pair()
                self.use_title(failure=bool(flags));self.cold_pair()
                self.use_pill(failure=bool(flags));self.cold_pair()
                raw,nonce = self.use_tokens(failure=bool(flags));self.cold_pair()
                before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                self.assertIsNone(contribution.handle(g.left,0x3E80,raw,replay_only=True))
                context = SimpleNamespace(social=g.left.social,session_nonce=nonce)
                self.assertEqual(result(contribution.handle(context,0x3E80,raw,replay_only=True)),0);self.unchanged(before,disk)
                self.deliver([(FLOWER,1)],mode=flags);self.cold_pair()
                self.assertEqual(pair.totals(g.source.state),pair.totals(self.bases[0]))
                self.consume_fragrance(failure=bool(flags));self.cold_pair()
                self.assertEqual(pair.totals(g.dest.state),pair.totals(self.bases[1]))
                self.assertEqual(g.source.state.wallets['xiuwei'],500000)
                self.assertEqual(g.source.state.wallets['bound_silver'],1000000)
                self.assertEqual(g.dest.state.firework_ashes[fragrance.FRAGRANCE],g.now+21600)

    def test_actual_source_sender60_reject61_accept_receiver1(self):
        g = self.g;g.sender['level'] = 60;g.recipient['level'] = 1
        save_roles(g.root/'offline_roles.json',[g.sender,g.recipient]);self.cold_pair(changing_levels=True)
        self.open_source();raw = self.send_raw([(FLOWER,1)])
        before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
        self.assertLess(g.result(g.left.handle_request(flowers.SEND,raw))[1],0);self.unchanged(before,disk)
        g.sender['level'] = 61;save_roles(g.root/'offline_roles.json',[g.sender,g.recipient]);self.cold_pair(changing_levels=True)
        self.deliver([(FLOWER,1)],raw=raw);self.consume_fragrance();self.cold_pair()

    def test_actual_single_flower_full_recipient_exact_slot_and_three_journal_boundaries(self):
        for failure in ('journal','sender','receiver'):
            with self.subTest(failure=failure):
                self.open_source();g = self.g
                full = deepcopy(g.dest.state)
                for position in allocation_slots(NormalItem(40103049,1,1,0,flags=1),full.bag_slots):
                    if position not in {i.position for i in full.items}:
                        guid = g.dest.allocate_guid(full,g.dest.inventory_guids(full));full.items.append(NormalItem(40103033,guid,1,position,flags=1))
                g.dest._commit(full);raw = self.send_raw([(FLOWER,1)])
                before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                self.assertLess(g.result(g.left.handle_request(flowers.SEND,raw))[1],0);self.unchanged(before,disk)
                full = deepcopy(full);full.items.pop();g.dest._commit(full)
                before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                expected = self.expected_delivery([(FLOWER,1)],raw);original = native_inventory_store.atomic_replace
                journal = g.root/'offline_family_leadership.pending.json'
                target = journal if failure=='journal' else g.source.path if failure=='sender' else g.dest.path
                def fail(source,dest):
                    if Path(dest)==target:raise OSError('phase96 '+failure)
                    return original(source,dest)
                with patch.object(native_inventory_store,'atomic_replace',side_effect=fail):replies = g.left.handle_request(flowers.SEND,raw)
                if failure=='journal':
                    self.assertLess(g.result(replies)[1],0);self.unchanged(before,disk);self.assertFalse(journal.exists())
                    self.deliver([(FLOWER,1)],raw=raw)
                else:
                    self.assertEqual(g.result(replies),(1,0,g.dst));self.assertTrue(journal.exists())
                    self.assertEqual([s.state for s in (g.source,g.dest)],expected)
                    read_purchase_save(g.dest.path);self.assertFalse(journal.exists())
                    self.assertEqual(g.result(g.left.handle_request(flowers.SEND,raw)),(1,0,g.dst))
                self.assertEqual([s.state for s in (g.source,g.dest)],expected);self.cold_pair()

    def test_actual_second_parent_guid_bound_first_flower_and_full_sender_bag(self):
        self.open_source(second=True);g = self.g
        state = deepcopy(g.source.state)
        g.source._deliver(state,Offer('phase96.preexisting.unbound',FLOWER,2,'points',0,0),1)
        unbound, = [i for i in state.items if i.template_id==FLOWER and not i.flags&1]
        for position in range(state.bag_slots):
            if position not in {i.position for i in state.items}:
                guid = g.source.allocate_guid(state,g.source.inventory_guids(state));state.items.append(NormalItem(150241,guid,1,position,flags=1))
        g.source._commit(state);g.left.active[2]._restore()
        self.deliver([(FLOWER,1)])
        self.assertIn(unbound,g.source.state.items);self.assertEqual(pair.totals(g.source.state)[BOX],1)
        self.assertFalse(any(i.template_id==FLOWER and i.flags&1 for i in g.source.state.items));self.cold_pair()

    def test_actual_pill_original50_reject51_accept_exact_xiuwei_cap_and_overflow(self):
        g = self.g;original_bases = deepcopy(self.bases)
        for level,over in ((50,0),(51,0),(51,1)):
            with self.subTest(level=level,over=over):
                self.bases = deepcopy(original_bases);self.reset()
                g.sender['level'] = level;save_roles(g.root/'offline_roles.json',[g.sender,g.recipient]);self.cold_pair(changing_levels=True)
                self.bases = [deepcopy(s.state) for s in (g.source,g.dest)]
                self.open_source();state = deepcopy(g.source.state);state.wallets['xiuwei'] = 30000000000-500000+over
                g.source._commit(state);g.left.active[2]._restore();self.advance(1)
                if level==51 and over==0:
                    self.use_pill(failure=True);self.assertEqual(g.source.state.wallets['xiuwei'],30000000000)
                else:
                    item = next(i for i in state.items if i.template_id==PILL)
                    before,disk = [deepcopy(s.state) for s in (g.source,g.dest)],[s.path.read_bytes() for s in (g.source,g.dest)]
                    self.assertLess(result(g.left.handle_request(0x3E80,self.raw_use(g.src,item))),0);self.unchanged(before,disk)
                self.cold_pair()

if __name__=='__main__':unittest.main()
