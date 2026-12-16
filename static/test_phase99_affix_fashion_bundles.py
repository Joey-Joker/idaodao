from collections import Counter
from copy import copy, deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_items import EquipmentItem, NormalItem, build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
import family_contribution_item as contribution
from static import test_phase63_affix_bundles as affix
from static import test_phase85_growth_reward_bundles as growth
from static import test_phase87_essence_bundles as fixed
from static import test_phase88_tiger_rebate_bundles as shenbing
from static import test_phase90_dye_title_bundles as wardrobe
from static import test_phase95_family_title_bundles as family_items
from static import test_phase98_invitation_bundles as previous
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase99_affix_fashion_bundles_baseline_20261202.json'

class AffixFashionRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_both_sources_flags_default_single_full38_wallet_wire_replay_and_cold = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold
    test_both_source_failed_saves_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_source_wallet_original_condition_exact_cap_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_source_levels_single_bag_slots_exact200ms = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_scripts_all_nine_source_reward_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_two_additions_all3816_previous_rules_nine_original_rows_and_consumers(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3818,2635))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(self.baseline['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(self.baseline['expected_rules']))
        for k,v in self.baseline['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        self.assertEqual(len(self.baseline['original_rows']),9)
        self.assertEqual(self.baseline['original_affix_stage']['material_id'],150241)
        self.assertEqual(self.baseline['original_affix_stage']['luck_limit'],15)
        self.assertEqual(contribution.rule(),self.baseline['original_contribution_rule'])
        self.assertEqual({k:r['fashion_id'] for k,r in self.baseline['original_fashions'].items()},{'6100905':4022,'6100938':4048})
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id'] in self.baseline['registration_ids'] for p in products for i in p['items']))

class AffixFashionSessions(unittest.TestCase):
    enter = family_items.FamilyTitleSessions.enter
    packet = family_items.FamilyTitleSessions.packet
    cold = family_items.FamilyTitleSessions.cold
    unchanged = family_items.FamilyTitleSessions.unchanged
    use_request = family_items.FamilyTitleSessions.use_request
    use_token = family_items.FamilyTitleSessions.use_token
    recover_receipt = family_items.FamilyTitleSessions.recover_receipt
    material = growth.GrowthRewardSessions.material
    fashion_action = wardrobe.DyeBundleSessions.fashion_action
    affix_plan = affix.AffixBundleSessions.affix_plan
    assert_plan = affix.AffixBundleSessions.assert_plan
    ack = affix.AffixBundleSessions.ack
    error = affix.AffixBundleSessions.error
    shenbing = shenbing.TigerRebateSessions.shenbing
    spend = previous.InvitationSessions.spend

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def advance(self,fixture,seconds=1):
        fixture.mono[0] += seconds;fixture.wall[0] += seconds

    def make_fixture(self,*,family=True):
        fixture,session,mall,_ = family_items.FamilyTitleSessions.make_fixture(self,family=family)
        execute(mall,dict(action='grant',template_id=500010020,count=1,bound=0),'99'*16)
        state = deepcopy(mall.store.state);state.wallets['shenbing_soul'] = 1000
        state.shenbing['rows'][1] = dict(level=0,zhiliao={},zhuhun=0)
        _,state.powers = session.prepare_identity_profile(state)
        mall.store._commit(state);mall._restore();session,mall = self.cold(fixture,session,mall)
        self.assertEqual(fixed.totals(mall.store.state.items)[150241],0)
        self.assertEqual(fixed.totals(mall.store.state.items)[1082001],0)
        return fixture,session,mall,deepcopy(mall.store.state)

    def source(self,fixture,session,mall,base,box,flags):
        mall.store._commit(deepcopy(base));mall._restore()
        execute(mall,dict(action='grant',template_id=box,count=1,bound=flags),f'{box*10+flags:032x}')
        self.advance(fixture);fixture.use(session,mall,box)
        rule = self.baseline['expected_rules'][str(box)];expected = fixed.totals(base.items)
        for g in rule['grants']:expected[g['template_id']] += g['count']
        self.assertEqual(fixed.totals(mall.store.state.items),expected)
        self.assertTrue(all(i.flags&1 for i in mall.store.state.items if i.template_id in self.baseline['direct_reward_ids']))
        self.assertEqual(mall.store.state.wallets,dict(base.wallets,bound_silver=base.wallets['bound_silver']+sum(g['count'] for g in rule['wallet_grants'])))

    def outfit(self,fixture,session,mall,*,failure=False):
        item, = [i for i in mall.store.state.items if str(i.template_id) in self.baseline['original_fashions']]
        self.assertIs(type(item),EquipmentItem);row = self.baseline['original_fashions'][str(item.template_id)]
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',0,990))
        self.fashion_action(fixture,session,mall,1,struct.pack('>BHi',2,item.position,991),failure=failure)
        ids = [0]*35;slot = row['allowed_set_slots'][0];ids[slot] = row['fashion_id']
        self.fashion_action(fixture,session,mall,2,bytes([1])+build_set_wire(ids)+struct.pack('>i',992),failure=failure)
        self.fashion_action(fixture,session,mall,3,struct.pack('>Bi',1,993),failure=failure)
        self.assertEqual(mall.store.state.fashion_owned[row['fashion_id']],0)
        self.assertFalse(any(i.guid==item.guid for i in mall.store.state.items))
        self.assertEqual(project_role_fashion(mall.store.state,now=fixture.wall[0])['equipment'][16+slot],item.template_id)

    def draw(self,fixture,session,mall,*,failure=False):
        card, = [i for i in mall.store.state.items if i.template_id==500010020];self.advance(fixture)
        command = dict(action='refine',bag=2,position=card.position)
        raw = self.packet(fixture,0x4342,struct.pack('>BH',2,card.position))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();plan,draws = self.affix_plan(fixture,before,command)
        self.assertEqual(plan['affix_material_cost'],[dict(template_id=150241,count=1)])
        full = before.cultivation['affix'].get('luck',{}).get('1:2',0)==15
        self.assertEqual(len(draws),2 if full else 3)
        if not full:self.assertEqual(draws[0].args,(100,))
        if failure:
            rng = Mock();rng.randrange.return_value = 0
            with patch('native_affix_refine.random.Random',return_value=rng):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase99 source refine')) as failed:
                    self.assertLess(self.error(session.handle_request(0x4342,raw),0x4343),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        rng = Mock();rng.randrange.return_value = 0
        with patch('native_affix_refine.random.Random',return_value=rng):
            replies = session.handle_request(0x4342,raw)
        self.assertEqual(self.ack(replies,0x4343),plan['response']);self.assertEqual(rng.randrange.call_args_list,draws)
        self.assert_plan(session,mall,before,command,raw,plan)
        pending, = [i for i in mall.store.state.items if type(i) is NormalItem and i.subtype==15]
        self.assertEqual((pending.guid,pending.position,pending.flags),(card.guid,card.position,1))
        self.assertEqual(pending.affix_card['cost_tid'],150241)
        self.assertEqual(fixed.totals(mall.store.state.items)[150241],fixed.totals(before.items)[150241]-1)
        if full:self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:2'],0)
        else:
            self.assertEqual(pending.affix_card['reward_tid'],self.baseline['original_affix_zero_ticket_target'])
            self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:2'],before.cultivation['affix'].get('luck',{}).get('1:2',0)+1)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        with patch('native_affix_refine.random.Random',side_effect=AssertionError('重放不得重抽')):
            self.assertEqual(self.ack(session.handle_request(0x4342,raw),0x4343),plan['response'])
        self.unchanged(mall,after,saved)
        return pending,(session.cultivation.nonce,0x4342,raw),int(full)

    def confirm(self,fixture,session,mall,pending,*,failure=False):
        command = dict(action='confirm_refine',bag=2,position=pending.position,replace=False)
        raw = self.packet(fixture,0x4344,struct.pack('>BHB',2,pending.position,0))
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();plan,draws = self.affix_plan(fixture,before,command)
        self.assertEqual(draws,[])
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase99 source confirm')) as failed:
                self.assertLess(self.error(session.handle_request(0x4344,raw),0x4345),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        with patch('native_affix_refine.random.Random',side_effect=AssertionError('确认不得重抽')):
            self.assertEqual(self.ack(session.handle_request(0x4344,raw),0x4345),plan['response'])
        self.assert_plan(session,mall,before,command,raw,plan)
        self.assertIn(replace(pending,subtype=0,affix_card=None),mall.store.state.items)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x4343,0x4345) for p in session.handle_request(0x4344,raw)))
        self.unchanged(mall,after,saved)
        return session.cultivation.nonce,0x4344,raw

    def replay_affix(self,session,mall,history):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        with patch('native_affix_refine.random.Random',side_effect=AssertionError('冷回执不得重抽')):
            for nonce,mid,raw in history:
                original = copy(session.cultivation);original.nonce = nonce;replies = original.handle_request(mid,raw)
                self.assertFalse(any(int.from_bytes(p[4:8],'big') in (0x4343,0x4345) for p in replies))
                self.unchanged(mall,before,saved)

    def pills(self,fixture,session,mall,*,failure=False,raw=None):
        item, = [i for i in mall.store.state.items if i.template_id==150021];self.assertEqual(item.count,4)
        if raw is None:self.advance(fixture);raw = self.use_request(fixture,item,4)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();expected = deepcopy(before)
        expected.items.remove(item);expected.wallets['xiuwei'] += 2000000
        offer = Offer('use.150021.1.0',150021,1,'points',0,1)
        expected.receipts['gift.'+session.gifts.nonce+'.'+sha256(raw).hexdigest()] = dict(lines=[dict(asdict(offer),quantity=4)])
        expected.gift_ready_at = {t:end for t,end in before.gift_ready_at.items() if end>fixture.mono[0]};expected.gift_ready_at[150021] = fixture.mono[0]+.2
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase99 actual pills')) as failed:
                self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw);self.assertEqual(result(replies),0);self.assertEqual(mall.store.state,expected)
        self.assertIn(build_used(150021,4,1),replies)
        self.assertEqual([struct.unpack_from('>Q',p,12)[0] for p in replies if int.from_bytes(p[4:8],'big')==0xD39],[expected.wallets['xiuwei']])
        saved = mall.store.path.read_bytes();self.assertEqual(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,expected,saved)
        return session.gifts.nonce,raw

    def test_both_actual_sources_both_flags_every_reward_all6_or50_refines_guarantees_io_and_complete_cold(self):
        fixture,session,mall,base = self.make_fixture();seen = set()
        for box in self.baseline['candidate_ids']:
            for flags in (0,1):
                with self.subTest(box=box,flags=flags):
                    self.source(fixture,session,mall,base,box,flags);session,mall = self.cold(fixture,session,mall)
                    self.outfit(fixture,session,mall,failure=bool(flags));session,mall = self.cold(fixture,session,mall)
                    for action in ('jinggong','zhuomo'):
                        self.advance(fixture);item = next(i for i in mall.store.state.items if i.template_id==10701023)
                        self.material(fixture,session,mall,item,action,2,failure=bool(flags))
                    self.assertEqual(fixed.totals(mall.store.state.items)[10701023],(100 if box==2490645 else 200)-4)
                    history = [];count = fixed.totals(mall.store.state.items)[150241];self.assertEqual(count,6 if box==2490645 else 50);full = 0
                    for index in range(count):
                        pending,entry,forced = self.draw(fixture,session,mall,failure=bool(flags));history.append(entry);full += forced
                        if index==0:
                            session,mall = self.cold(fixture,session,mall)
                            self.assertEqual(struct.unpack_from('>Q',self.ack(session.cultivation.initial(),0x4343),20)[0],pending.guid)
                        history.append(self.confirm(fixture,session,mall,pending,failure=bool(flags)))
                    self.assertEqual(full,0 if box==2490645 else 3)
                    self.assertEqual(fixed.totals(mall.store.state.items)[150241],0)
                    session,mall = self.cold(fixture,session,mall);self.replay_affix(session,mall,history)
                    if box==2490645:
                        pill_nonce,pill_raw = self.pills(fixture,session,mall,failure=bool(flags));self.spend(fixture,session,mall,failure=bool(flags))
                        self.advance(fixture);item = next(i for i in mall.store.state.items if i.template_id==3000008)
                        raw = self.use_token(fixture,session,mall,item,4,failure=bool(flags));nonce = session.session_nonce
                        session,mall = self.cold(fixture,session,mall);self.recover_receipt(fixture,session,mall,nonce,raw)
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        original = Gifts(mall,session.gifts.role,pill_nonce,lambda *a,**k:None,catalog=session.gifts.catalog)
                        self.assertEqual(result(original.handle_request(0x3E80,pill_raw)),0);self.unchanged(mall,before,saved)
                        self.assertEqual(mall.store.state.wallets['xiuwei'],1999999)
                    else:
                        self.shenbing(fixture,session,mall,dict(action='activate_zhiliao',value=101),failure=bool(flags))
                        self.assertEqual(fixed.totals(mall.store.state.items)[1082001],590)
                    seen.update(g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants'])
                    session,mall = self.cold(fixture,session,mall)
        self.assertEqual(seen,set(self.baseline['direct_reward_ids']));session.close()

    def test_both_actual_source_affix_bound_first_full_bag_selected_card_guards_pending_cold_io(self):
        fixture,session,mall,base = self.make_fixture()
        for box,bound_first in ((box,first) for box in self.baseline['candidate_ids'] for first in (False,True)):
            self.source(fixture,session,mall,base,box,1)
            state = deepcopy(mall.store.state);bound = next(i for i in state.items if i.template_id==150241)
            free = next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items})
            position = bound.position
            state.items.remove(bound);bound = replace(bound,position=position if bound_first else free);state.items.append(bound)
            unbound = NormalItem(150241,mall.store.allocate_guid(state,{i.guid for i in state.items}),5,free if bound_first else position,flags=0)
            state.items.insert(0,unbound)
            for pos in range(state.bag_slots):
                if pos not in {i.position for i in state.items}:state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,{i.guid for i in state.items}),9999,pos))
            mall.store._commit(state);mall._restore();self.assertEqual(len(state.items),state.bag_slots)
            card = next(i for i in state.items if i.template_id==500010020)
            for bag in (1,3):
                raw = self.packet(fixture,0x4342,struct.pack('>BH',bag,card.position));before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                self.assertLess(self.error(session.handle_request(0x4342,raw),0x4343),0);self.unchanged(mall,before,saved)
            pending,draw,_ = self.draw(fixture,session,mall,failure=True)
            paid,preserved = (bound,unbound) if bound_first else (unbound,bound)
            self.assertIn(preserved,mall.store.state.items);self.assertIn(replace(paid,count=paid.count-1),mall.store.state.items)
            session,mall = self.cold(fixture,session,mall);confirm = self.confirm(fixture,session,mall,pending,failure=True)
            self.assertEqual(len(mall.store.state.items),state.bag_slots)
            session,mall = self.cold(fixture,session,mall);self.replay_affix(session,mall,[draw,confirm])
        session.close()

    def test_both_actual_source_growth_second_guid_full_bag_wrong_container_io_and_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.source(fixture,session,mall,base,box,1)
            state = deepcopy(mall.store.state);original = next(i for i in state.items if i.template_id==10701023)
            state.items.remove(original);first = replace(original,count=1)
            free = next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items}|{first.position})
            second = replace(original,count=original.count-1,position=free,guid=mall.store.allocate_guid(state,{i.guid for i in state.items}|{first.guid}))
            state.items.extend((first,second))
            for pos in range(state.bag_slots):
                if pos not in {i.position for i in state.items}:state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,{i.guid for i in state.items}),9999,pos))
            mall.store._commit(state);mall._restore()
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            raw = self.packet(fixture,0x4330,struct.pack('>HBHH',0,1,second.position,1))
            replies = session.handle_request(0x4330,raw);self.assertNotIn(struct.pack('>i',0),[p[12:16] for p in replies if int.from_bytes(p[4:8],'big')==0x4331]);self.unchanged(mall,before,saved)
            for action in ('jinggong','zhuomo'):
                self.advance(fixture);item = next(i for i in mall.store.state.items if i.guid==second.guid)
                self.material(fixture,session,mall,item,action,1,failure=True)
            self.assertIn(first,mall.store.state.items);self.assertIn(replace(second,count=second.count-2),mall.store.state.items)
            self.assertEqual(len(mall.store.state.items),state.bag_slots);session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_source_pill50_reject51_exact_cap_overflow_same_bytes_io_and_cold(self):
        fixture,session,mall,_ = self.make_fixture();session.close();fixture.role['level'] = 50
        session,mall = self.enter(fixture);base = deepcopy(mall.store.state);self.source(fixture,session,mall,base,2490645,1)
        self.advance(fixture);item = next(i for i in mall.store.state.items if i.template_id==150021)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();raw = self.use_request(fixture,item,4)
        self.assertLess(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
        session,mall = self.cold(fixture,session,mall);session.close();fixture.role['level'] = 51;session,mall = self.enter(fixture)
        state = deepcopy(mall.store.state);state.wallets['xiuwei'] = 30000000000-2000000+1;mall.store._commit(state);mall._restore();self.advance(fixture)
        item = next(i for i in mall.store.state.items if i.template_id==150021);raw = self.use_request(fixture,item,4)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80,raw)),0);self.unchanged(mall,before,saved)
        state = deepcopy(before);state.wallets['xiuwei'] -= 1;mall.store._commit(state);mall._restore()
        self.pills(fixture,session,mall,failure=True,raw=raw);self.assertEqual(mall.store.state.wallets['xiuwei'],30000000000)
        session,mall = self.cold(fixture,session,mall);session.close()

    def test_actual_qinxue_tokens_missing_family_three_original_buffs_and_duel_preserve_source_rewards(self):
        fixture,session,mall,base = self.make_fixture(family=False);self.source(fixture,session,mall,base,2490645,1)
        item = next(i for i in mall.store.state.items if i.template_id==3000008);before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        replies = session.handle_request(0x3E80,self.use_request(fixture,item,4))
        self.assertLess(result(replies),0);self.assertIn('加入帮派后'.encode(),b''.join(replies));self.unchanged(mall,before,saved);session.close()
        fixture,session,mall,base = self.make_fixture();self.source(fixture,session,mall,base,2490645,1)
        item = next(i for i in mall.store.state.items if i.template_id==3000008);entry = session.active[0].entry_skills
        for buff in contribution.RESTRICTED_BUFFS:
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            with patch.object(entry,'state',{'buffs':{str(fixture.actor):{str(buff):{'until':entry.clock()+10}}}}):
                self.assertLess(result(session.handle_request(0x3E80,self.use_request(fixture,item,4))),0)
            self.unchanged(mall,before,saved)
        owner = SimpleNamespace(lease=SimpleNamespace(token='phase99-duel'),manager=SimpleNamespace(relations=SimpleNamespace(members={'phase99-duel'})))
        context = SimpleNamespace(social=session.social,session_nonce=session.session_nonce,player_combat=owner,active=session.active)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();replies = contribution.handle(context,0x3E80,self.use_request(fixture,item,4))
        self.assertLess(result(replies),0);self.assertIn('决斗'.encode(),b''.join(replies));self.unchanged(mall,before,saved);session.close()
