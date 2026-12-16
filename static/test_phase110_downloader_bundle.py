from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gm_core import execute
from native_gifts import Gifts
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from native_items import build_used
import native_recovery_medicine as medicine
from static import test_phase87_essence_bundles as fixed
from static import test_phase95_family_title_bundles as family
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase110_downloader_bundle_baseline_20261202.json'
BOX, HP, BAG = 1001166, 9554005, 10901022


class DownloaderRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_source_save_failure_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_wallet_exact_capacity_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_level9_10_batch_full_bag200ms = fixed.EssenceBundleRules.test_original_level_batch_aggregated_bag_slots_and_exact_cooldowns
    test_strict_scripts_and_all_three_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime
    test_both_flags_default_single38_wallet_wire_hot_cold = fixed.EssenceBundleRules.test_both_flags_default_single_duplicate_grants_money_wire_replay_and_cold

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.baseline['original_policies'] = {key:value['policy'] for key,value in cls.baseline['original_rows'].items()}
        cls.rules,cls.mall_catalog = load_catalog(),MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_one_original_rule_all3827_prior_rules_and_three_original_records(self):
        expected = self.baseline['expected_rules']
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3828,2625))
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']),set(expected))
        self.assertEqual(set(self.rules['unsupported']),set(self.baseline['prior_unsupported_ids'])-set(expected))
        self.assertEqual(self.rules['items'][str(BOX)],expected[str(BOX)])
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(len(self.baseline['original_rows']),3)
        self.assertTrue(all(len(value['row']) == 233 for value in self.baseline['original_rows'].values()))
        self.assertEqual(self.baseline['original_bag']['capacity'],10)
        self.assertIn('立刻回复50%',self.baseline['original_rows'][str(HP)]['row']['szExplain'])
        self.assertIn('15秒内额外回复50%',self.baseline['original_rows'][str(HP)]['row']['szExplain'])


class DownloaderSessions(unittest.TestCase):
    make_fixture = family.FamilyTitleSessions.make_fixture
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def enter(self,fixture):
        import native_gameplay
        make_inventory = native_gameplay.make_inventory
        with patch.object(native_gameplay,'make_inventory',side_effect=lambda *args,**kwargs:
                make_inventory(*args,**(kwargs|dict(clock=lambda:fixture.mono[0],wall_clock=lambda:fixture.wall[0])))):
            session,mall = family.FamilyTitleSessions.enter(self,fixture)
        self.assertEqual(mall.items.bag.effect_handler.clock(),fixture.mono[0])
        return session,mall

    def cold(self,fixture,session,mall):
        from vitality_state import advance
        from identity_vitality_policy import player_schedule
        from achievement_state import record_login
        expected = deepcopy(mall.store.state)
        record_login(expected,fixture.wall[0])
        expected.identity['vitality'] = advance(expected.identity['vitality'],int(fixture.wall[0]),
            player_schedule(expected,session.identity._base_schedule))
        expected.items.sort(key=lambda i:i.position)
        expected.equipped.sort(key=lambda i:i.position)
        remaining = {tid:round((end-fixture.mono[0])*1000) for tid,end in expected.gift_ready_at.items()}
        expected.gift_ready_at = {tid:fixture.mono[0]+ms/1000 for tid,ms in remaining.items() if ms > 0}
        expected.ready_at = {tid:end for tid,end in expected.ready_at.items() if end > fixture.mono[0]}
        nonce = session.session_nonce
        session.close()
        session,mall = self.enter(fixture)
        self.assertNotEqual(session.session_nonce,nonce)
        self.assertEqual(mall.store.state,expected)
        return session,mall

    def opening(self,fixture,session,mall,flags):
        before = deepcopy(mall.store.state)
        fixture.tick += 1
        execute(mall,dict(action='grant',template_id=BOX,count=1,bound=flags),f'{fixture.tick:032x}')
        fixture.mono[0] += 1
        raw = fixture.use(session,mall,BOX)
        self.assertEqual(fixed.totals(mall.store.state.items)-fixed.totals(before.items),{HP:3,BAG:1})
        wallets = dict(before.wallets)
        wallets['bound_silver'] += 100000
        self.assertEqual(mall.store.state.wallets,wallets)
        self.assertTrue(all((item.flags,item.expire_time,item.expire_duration) == (1,0,0) for item in mall.store.state.items if item.template_id in (HP,BAG)))
        return session.gifts.nonce,raw

    def use_raw(self,fixture,item,**kwargs):
        fixture.tick += 1
        return request(tick=fixture.tick,slot=item.position,actor=fixture.actor,indices=(),amounts=(),**kwargs)

    def bag_move(self,fixture,session,mall,item,*,install,right_click):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before)
        if install:
            self.assertEqual((before.bag_slots,before.installed_bags),(32,[]))
            expected.items.remove(item)
            expected.installed_bags.append(replace(item,container=3,position=0))
            destination = (3,0)
            expected.bag_slots = 42
            expected.items = [replace(i,position=i.position+10) if i.position >= 32 else i for i in expected.items]
        else:
            expected.installed_bags.remove(item)
            expected.bag_slots = 32
            expected.items = [replace(i,position=i.position-10) if i.position >= 42 else i for i in expected.items]
            position = next(p for p in range(32) if p not in {i.position for i in expected.items})
            destination = (2,position)
            expected.items.append(replace(item,container=2,position=position))
        if right_click:
            raw = self.use_raw(fixture,item,container=item.container)
            action = 3
        else:
            raw = self.packet(fixture,0x3E80,struct.pack('>BBHBHHi',1,item.container,item.position,*destination,0,110))
            action = 1
        callback = 99 if right_click else 110
        token = 'bag.'+session.bag_expansion.nonce+'.'+sha256(raw).hexdigest()
        expected.bag_expansion_history[token] = dict(action=action,template_id=BAG,guid=item.guid,callback=callback)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase110 bag save')) as failed:
            self.assertLess(result(session.handle_request(0x3E80,raw)),0)
        self.assertTrue(failed.called)
        self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0)
        self.assertEqual(mall.store.state,expected)
        capacities, = [p for p in replies if int.from_bytes(p[4:8],'big') == 0x6F5]
        self.assertEqual(struct.unpack_from('>ii',capacities,20),(expected.bag_slots+300,8))
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.unchanged(mall,after,saved)
        return session.bag_expansion.nonce,raw

    def dose(self,fixture,session,mall):
        item = next(i for i in mall.store.state.items if i.template_id == HP)
        raw = self.use_raw(fixture,item)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        expected = deepcopy(before)
        expected.items.remove(item)
        if item.count > 1:
            expected.items.append(replace(item,count=item.count-1))
        current,maximum = before.powers[0]
        self.assertEqual(mall.items.bag.effect_handler.received_heal(maximum//2),maximum//2)
        expected.powers[0] = (min(maximum,current+maximum//2),maximum)
        self.assertEqual(mall.items.bag.effect_handler.clock(),fixture.mono[0], 'medicine fixture must use one monotonic clock')
        expected.ready_at[HP] = fixture.mono[0]+300
        expected.medicine_recoveries[HP] = round(fixture.wall[0]*1000)+15000
        token = 'recovery.'+mall.nonce+'.'+sha256(raw).hexdigest()
        marker = Offer(f'recovery.{HP}',HP,1,'points',0,item.flags)
        expected.receipts[token] = {'lines':[dict(asdict(marker),quantity=1)]}
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase110 medicine save')) as failed:
            self.assertLess(result(session.handle_request(0x3E80,raw)),0)
        self.assertTrue(failed.called)
        self.unchanged(mall,before,saved)
        replies = session.handle_request(0x3E80,raw)
        self.assertEqual(result(replies),0)
        self.assertTrue(build_used(HP,1,1) in replies)
        self.assertEqual(mall.store.state,expected)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80,raw)),0)
        self.unchanged(mall,after,saved)
        return mall.nonce,raw

    def settle(self,fixture,session,mall):
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertGreaterEqual(round(fixture.wall[0]*1000),before.medicine_recoveries[HP])
        expected = deepcopy(before)
        del expected.medicine_recoveries[HP]
        current,maximum = before.powers[0]
        expected.powers[0] = (min(maximum,current+maximum//2),maximum)
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase110 delayed save')) as failed:
            self.assertEqual(medicine.poll(session),[])
        self.assertTrue(failed.called)
        self.unchanged(mall,before,saved)
        self.assertTrue(medicine.poll(session))
        self.assertEqual(mall.store.state,expected)
        after,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertEqual(medicine.poll(session),[])
        self.unchanged(mall,after,saved)

    def test_actual_both_flags_bag_install_remove_all_three_doses_delayed_io_cold_and_receipts(self):
        for flags in (0,1):
            with self.subTest(flags=flags):
                fixture,session,mall,_ = self.make_fixture(family=False)
                opening = self.opening(fixture,session,mall,flags)
                item = next(i for i in mall.store.state.items if i.template_id == BAG)
                install = self.bag_move(fixture,session,mall,item,install=True,right_click=not flags)
                session,mall = self.cold(fixture,session,mall)
                self.assertEqual(mall.store.state.installed_bags,[replace(item,container=3,position=0)])
                medicine_receipts = []
                for number in range(3):
                    # 明确已有气血受伤状态，不是礼包消耗或战斗结果。
                    draft = deepcopy(mall.store.state)
                    draft.powers[0] = (1,draft.powers[0][1])
                    mall.store._commit(draft)
                    mall._restore()
                    medicine_receipts.append(self.dose(fixture,session,mall))
                    if number < 2:
                        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                        item_hp = next(i for i in before.items if i.template_id == HP)
                        self.assertLess(result(session.handle_request(0x3E80,self.use_raw(fixture,item_hp))),0)
                        self.unchanged(mall,before,saved)
                    session,mall = self.cold(fixture,session,mall)
                    fixture.wall[0] += 14.999
                    fixture.mono[0] += 14.999
                    before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                    self.assertEqual(medicine.poll(session),[])
                    self.unchanged(mall,before,saved)
                    fixture.wall[0] += .001
                    fixture.mono[0] += .001
                    self.settle(fixture,session,mall)
                    fixture.wall[0] += 285
                    fixture.mono[0] += 285
                    session,mall = self.cold(fixture,session,mall)
                self.assertFalse(any(i.template_id == HP for i in mall.store.state.items))
                installed, = mall.store.state.installed_bags
                remove = self.bag_move(fixture,session,mall,installed,install=False,right_click=not flags)
                session,mall = self.cold(fixture,session,mall)
                self.assertEqual(mall.store.state.bag_slots,32)
                before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
                nonce,raw = opening
                original = Gifts(mall,session.gifts.role,nonce,session.gifts.emit,catalog=session.gifts.catalog)
                self.assertEqual(result(original.handle_request(0x3E80,raw)),0)
                self.unchanged(mall,before,saved)
                from native_bag_expansion import BagExpansion
                for nonce,raw in (install,remove):
                    handler = BagExpansion(mall,session.bag_expansion.role,nonce,session.bag_expansion.emit)
                    self.assertEqual(result(handler.handle_request(0x3E80,raw)),0)
                    self.unchanged(mall,before,saved)
                current_nonce = mall.nonce
                for nonce,raw in medicine_receipts:
                    mall.nonce = nonce
                    self.assertEqual(result(medicine.handle(session,raw)),0)
                    self.unchanged(mall,before,saved)
                mall.nonce = current_nonce
                session.close()

    def test_actual_source_invalid_bag_batch_and_medicine_dead_target_batch_preserve_rewards(self):
        fixture,session,mall,_ = self.make_fixture(family=False)
        self.opening(fixture,session,mall,0)
        for tid in (BAG,HP):
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            raw = self.use_raw(fixture,item,batch=2)
            before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
            self.assertLess(result(session.handle_request(0x3E80,raw)),0)
            self.unchanged(mall,before,saved)
        draft = deepcopy(mall.store.state)
        draft.powers[0] = (0,draft.powers[0][1])
        mall.store._commit(draft)
        mall._restore()
        item = next(i for i in mall.store.state.items if i.template_id == HP)
        before,saved = deepcopy(mall.store.state),mall.store.path.read_bytes()
        self.assertLess(result(session.handle_request(0x3E80,self.use_raw(fixture,item))),0)
        self.unchanged(mall,before,saved)
        session.close()
