from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import call, patch

import child_adoption
import child_care
import child_protocol as child_wire
from child_skill_progression import rules as child_rules
from gift_catalog import load_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase99_affix_fashion_bundles as previous

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT/'phase100_strawberry_bundle_baseline_20261202.json'
BOX = 3000138

class StrawberryRules(unittest.TestCase):
    setUp = previous.AffixFashionRules.setUp
    connect = previous.AffixFashionRules.connect
    test_both_flags_default_single_full38_wallet_wire_replay_and_cold = previous.AffixFashionRules.test_both_sources_flags_default_single_full38_wallet_wire_replay_and_cold
    test_source_failed_saves_same_bytes_retry = previous.AffixFashionRules.test_both_source_failed_saves_same_bytes_retry
    test_source_wallet_exact_cap_one_over = previous.AffixFashionRules.test_source_wallet_original_condition_exact_cap_one_over
    test_source_levels_single_bag_slots_exact200ms = previous.AffixFashionRules.test_source_levels_single_bag_slots_exact200ms
    test_strict_scripts_all_five_source_reward_lifetimes = previous.AffixFashionRules.test_strict_scripts_all_nine_source_reward_lifetimes

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_exact_one_addition_all3818_rules_and_original_five_records(self):
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3819,2634))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),{str(BOX)})
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-{str(BOX)})
        self.assertEqual(self.rules['items'][str(BOX)],self.baseline['expected_rules'][str(BOX)])
        for k,v in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][k],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),v,k)
        self.assertEqual(len(self.baseline['original_rows']),5)
        self.assertEqual(self.baseline['original_fashions']['4017395']['allowed_set_slots'],[16])
        self.assertEqual(child_rules()[1],self.baseline['original_training_rolls'])
        products = json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
        self.assertFalse(any(i['template_id']==BOX for p in products for i in p['items']))

class StrawberrySessions(unittest.TestCase):
    enter = previous.AffixFashionSessions.enter
    packet = previous.AffixFashionSessions.packet
    cold = previous.AffixFashionSessions.cold
    unchanged = previous.AffixFashionSessions.unchanged
    advance = previous.AffixFashionSessions.advance
    source = previous.AffixFashionSessions.source
    material = previous.AffixFashionSessions.material
    fashion_action = previous.AffixFashionSessions.fashion_action
    outfit = previous.AffixFashionSessions.outfit
    affix_plan = previous.AffixFashionSessions.affix_plan
    assert_plan = previous.AffixFashionSessions.assert_plan
    ack = previous.AffixFashionSessions.ack
    error = previous.AffixFashionSessions.error
    draw = previous.AffixFashionSessions.draw
    confirm = previous.AffixFashionSessions.confirm
    replay_affix = previous.AffixFashionSessions.replay_affix
    test_actual_source_affix_both_material_position_orders_full_bag_io_and_cold = previous.AffixFashionSessions.test_both_actual_source_affix_bound_first_full_bag_selected_card_guards_pending_cold_io

    @classmethod
    def setUpClass(cls):cls.baseline = json.loads(BASELINE.read_bytes())

    def make_fixture(self):
        fixture,session,mall,_ = previous.AffixFashionSessions.make_fixture(self,family=False)
        state = deepcopy(mall.store.state)
        self.assertFalse(set(previous.fixed.totals(state.items))&set(self.baseline['direct_reward_ids']))
        owner = child_adoption.new_child(dict(name='草莓来源验收',nickname='师兄',trend=3,powers=[6,9]),
            slot=1,rid=0x100000020100,now=int(fixture.wall[0]),career=5)
        state.children['children'] = [owner];child_care.settle(state.children,int(fixture.wall[0]))
        state.children['skills'].update(entries=[[30101,0,0]],collect_value=19)
        _,state.powers = session.prepare_identity_profile(state)
        mall.store._commit(state);mall._restore();session,mall = self.cold(fixture,session,mall)
        return fixture,session,mall,deepcopy(mall.store.state)

    def child_batch(self,fixture,session,mall,attempts,*,failure=False,raw=None):
        from achievement_events import record_changes,record_child_skill
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes();expected = deepcopy(before)
        entry, = expected.children['skills']['entries'];skill = entry[0]
        if raw is None:raw = self.packet(fixture,child_wire.SKILL_UPGRADE_REQ,struct.pack('>ii',skill,attempts))
        ranks = self.baseline['original_training_ranks'];outcomes,lines = [],[]
        for _ in range(attempts):
            current,exp,_ = entry;row = ranks[str(current)];(tid,quantity), = row[4]
            self.assertEqual(tid,1083002);expected.wallets['silver'] -= row[3]
            remaining = quantity
            for item in sorted([i for i in expected.items if i.template_id==tid],key=lambda i:(not bool(i.flags&1),i.position)):
                used = min(item.count,remaining);expected.items.remove(item)
                if item.count>used:expected.items.append(replace(item,count=item.count-used))
                remaining -= used
                if not remaining:break
            self.assertEqual(remaining,0)
            exp += 1
            if exp>=row[2]:
                entry[:] = [current+1,exp-row[2],0]
                expected.children['skills']['collect_value'] += ranks[str(current+1)][6]
            else:entry[1] = exp
            outcomes.append((0,current,1,entry[0],entry[1]))
            offer = Offer(f'child.skill.upgrade.{current}',tid,quantity,'silver',row[3],min(mall.store.policies[tid].allowed_flags))
            lines.append(dict(asdict(offer),quantity=1))
        if entry[0]!=skill:record_child_skill(expected,entry[0],previous=skill)
        record_changes(before,expected,mall.store)
        if entry[0]!=skill:_,expected.powers = session.prepare_identity_profile(expected)
        expected.receipts['child.skill.'+sha256(raw).hexdigest()] = dict(lines=lines)
        if failure:
            with patch('native_children.randbelow',return_value=0):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase100 child batch')) as failed:
                    replies = session.handle_request(child_wire.SKILL_UPGRADE_REQ,raw)
            self.assertTrue(failed.called);self.assertIn(child_wire.build_skill_upgrade(-120008),replies);self.unchanged(mall,before,saved)
        with patch('native_children.randbelow',return_value=0) as rng:
            replies = session.handle_request(child_wire.SKILL_UPGRADE_REQ,raw)
        self.assertEqual(rng.call_args_list,[call(10000)]*attempts)
        self.assertIn(child_wire.build_skill_upgrade(0,outcomes),replies)
        self.assertEqual(mall.store.state,expected)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        with patch('native_children.randbelow',side_effect=AssertionError('师妹热重放不得重抽')):
            self.assertIn(child_wire.build_skill_upgrade(0),session.handle_request(child_wire.SKILL_UPGRADE_REQ,raw))
        self.unchanged(mall,after,saved)
        return raw

    def test_both_flags_every_actual_reward_all50_refines_all20_purple_two_levels_io_and_full_cold(self):
        fixture,session,mall,base = self.make_fixture()
        for flags in (0,1):
            with self.subTest(flags=flags):
                self.source(fixture,session,mall,base,BOX,flags);session,mall = self.cold(fixture,session,mall)
                self.outfit(fixture,session,mall,failure=bool(flags));session,mall = self.cold(fixture,session,mall)
                for action in ('jinggong','zhuomo'):
                    self.advance(fixture);item = next(i for i in mall.store.state.items if i.template_id==10701024)
                    self.material(fixture,session,mall,item,action,2,failure=bool(flags))
                self.assertEqual(previous.fixed.totals(mall.store.state.items)[10701024],246)
                child_history = [self.child_batch(fixture,session,mall,10,failure=bool(flags))]
                self.assertEqual(previous.fixed.totals(mall.store.state.items)[1083002],6)
                session,mall = self.cold(fixture,session,mall)
                child_history.append(self.child_batch(fixture,session,mall,3,failure=bool(flags)))
                self.assertEqual(previous.fixed.totals(mall.store.state.items)[1083002],0)
                self.assertEqual(mall.store.state.children['skills']['entries'],[[30103,0,0]])
                self.assertEqual(mall.store.state.children['skills']['collect_value'],22)
                self.assertEqual(mall.store.state.wallets['silver'],base.wallets['silver']-1000000)
                history = [];full = 0
                for index in range(50):
                    pending,entry,forced = self.draw(fixture,session,mall,failure=bool(flags));history.append(entry);full += forced
                    if index==0:session,mall = self.cold(fixture,session,mall)
                    history.append(self.confirm(fixture,session,mall,pending,failure=bool(flags)))
                self.assertEqual(full,3);self.assertEqual(previous.fixed.totals(mall.store.state.items)[150241],0)
                session,mall = self.cold(fixture,session,mall);self.replay_affix(session,mall,history)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                with patch('native_children.randbelow',side_effect=AssertionError('师妹冷重放不得重抽')):
                    for raw in child_history:
                        self.assertIn(child_wire.build_skill_upgrade(0),session.handle_request(child_wire.SKILL_UPGRADE_REQ,raw));self.unchanged(mall,before,saved)
        session.close()

    def test_actual_source_child_missing_skill_material_silver_guard_same_bytes_retry_and_cold(self):
        fixture,session,mall,base = self.make_fixture();self.source(fixture,session,mall,base,BOX,1)
        opened = deepcopy(mall.store.state)
        for reason in ('skill','material','silver'):
            state = deepcopy(opened)
            if reason=='skill':state.children['skills'].update(entries=[],collect_value=0)
            elif reason=='material':state.items = [i for i in state.items if i.template_id!=1083002]
            else:state.wallets['silver'] = 49999
            mall.store._commit(state);mall._restore()
            raw = self.packet(fixture,child_wire.SKILL_UPGRADE_REQ,struct.pack('>ii',30101,1))
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            with patch('native_children.randbelow',side_effect=AssertionError('拒绝不得抽取')):
                self.assertIn(child_wire.build_skill_upgrade(-120008),session.handle_request(child_wire.SKILL_UPGRADE_REQ,raw))
            self.unchanged(mall,before,saved);mall.store._commit(deepcopy(opened));mall._restore()
            self.child_batch(fixture,session,mall,1,raw=raw,failure=True)
            session,mall = self.cold(fixture,session,mall)
        session.close()

    def test_actual_source_growth_second_guid_full_bag_wrong_container_both_actions_io_and_cold(self):
        fixture,session,mall,base = self.make_fixture();self.source(fixture,session,mall,base,BOX,1)
        state = deepcopy(mall.store.state);original = next(i for i in state.items if i.template_id==10701024)
        state.items.remove(original);first = replace(original,count=1)
        free = next(p for p in range(state.bag_slots) if p not in {i.position for i in state.items}|{first.position})
        second = replace(original,count=249,position=free,guid=mall.store.allocate_guid(state,{i.guid for i in state.items}|{first.guid}))
        state.items.extend((first,second))
        for pos in range(state.bag_slots):
            if pos not in {i.position for i in state.items}:state.items.append(NormalItem(2002018,mall.store.allocate_guid(state,{i.guid for i in state.items}),9999,pos))
        mall.store._commit(state);mall._restore()
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        raw = self.packet(fixture,0x4330,struct.pack('>HBHH',0,1,second.position,1))
        replies = session.handle_request(0x4330,raw)
        self.assertNotIn(struct.pack('>i',0),[p[12:16] for p in replies if int.from_bytes(p[4:8],'big')==0x4331]);self.unchanged(mall,before,saved)
        for action in ('jinggong','zhuomo'):
            self.advance(fixture);item = next(i for i in mall.store.state.items if i.guid==second.guid)
            self.material(fixture,session,mall,item,action,1,failure=True)
        self.assertIn(first,mall.store.state.items);self.assertIn(replace(second,count=247),mall.store.state.items)
        self.assertEqual(len(mall.store.state.items),state.bag_slots);session,mall = self.cold(fixture,session,mall);session.close()
