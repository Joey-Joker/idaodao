"""Check original point Lingshi rewards and shared weekly limits on temporary saves."""
from collections import Counter
import copy
from datetime import datetime
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from career_profiles import load_profiles
from mall_period_policy import LOCAL_TIME
from native_fitting_lottery import FittingLottery, POINT_LINGSHI_WEIGHTS, market_draw_catalog
from native_growth_profile import lingshi_item_power
from native_items import NormalItem
from native_lingshi_catalog import enum_quality, tables
from native_lingshi_gold import quote
from native_mall_catalog import CatalogError, MallCatalog
from native_purchase_store import PurchaseStore
from static.mall.emulate_empty_actor import CPU, OUTPUT
from test_transactions import ACTOR, NONCE, Mall, request


class PointLingshi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.profile = load_profiles(160)[5]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.now = datetime(2026, 11, 22, 23, 59, 59, tzinfo=LOCAL_TIME).timestamp()
        self.reset_store('point')

    def reset_store(self, name):
        self.path = self.root/f'{name}.json'
        self.store = PurchaseStore(
            self.path, ACTOR, self.catalog.policies,
            initial_items=[NormalItem(3333042, 100, 100, 0, flags=1)])
        self.mall = Mall(self.store)
        self.mall.role = {'level': 160}
        self.power = lambda tid, ext: lingshi_item_power(self.profile, tid, ext)
        self.service = FittingLottery(self.mall, NONCE, lambda *a, **k: None,
                                     clock=lambda: self.now, randbelow=lambda n: 0,
                                     lingshi_item_power=self.power)

    def draw(self, activity, config, sequence):
        packets = self.service.handle_request(0x68b2, request(0x68b2, (activity, config, 0), sequence))
        return next(p for p in packets if struct.unpack_from('>I', p, 4)[0] == 0x68b3)

    def count(self, tid, flags):
        return sum(i.count for i in self.store.state.items if i.template_id == tid and i.flags == flags)

    def test_all_groups_wire_binding_quantity_and_identify(self):
        from dataclasses import asdict
        source = market_draw_catalog()
        weights = POINT_LINGSHI_WEIGHTS
        total = sum(weights)
        self.assertEqual(sum(weights[3:11])*10000, total*388)
        self.assertEqual(sum(weights[11:15])*10000, total*12)
        self.assertEqual(sum(weights[3:7]), 7*sum(weights[7:11]))
        qualities = {int(r['iEntryId']): enum_quality(r['eEntryQuality'], True) for r in tables()['LingshiEntryTable']}
        drawn = 0
        for activity, config in ((8,15), (13,25), (18,35)):
            self.reset_store(str(activity))
            for index, group in enumerate(source['configs'][str(config)]['nOutputGroupArray']):
                entry = source['groups'][str(group)]
                reward = source['rewards'][str(entry['nRewardId'])]
                tid, = reward['nRewardParam1Array']
                amount, = reward['nRewardParam2Array']
                self.assertEqual(reward['nRewardParam3Array'], [0])
                self.service.randbelow = lambda limit: sum(weights[:index])
                before = self.count(tid,0) if entry['eQuality'] == -1 else 0
                drawn += 1
                result = self.draw(activity, config, drawn)
                self.assertEqual(struct.unpack_from('>5i',result,12), (0,activity,config,0,1))
                self.assertEqual(struct.unpack_from('>i',result,44), (group,))
                guid, = struct.unpack_from('>Q',result,60)
                cpu = CPU(result[12:])
                self.assertEqual(cpu.run(0x3cb9ab0),(0,len(result)-12))
                self.assertEqual(cpu.read(OUTPUT+48,8),guid)
                item = next(i for i in self.store.state.items if i.guid == guid)
                self.assertEqual((item.template_id,item.flags),(tid,0))
                if entry['eQuality'] == -1:
                    self.assertEqual(self.count(tid,0)-before,amount)
                    continue
                self.assertEqual((item.lingshi['identified'],item.lingshi['entries']),(0,[]))
                role = dict(level=160, inventory=[asdict(item)], lingshi_seed=b'point-reward-test',
                            lingshi_power_for_item=self.power)
                update, = quote(role,{},dict(action='identify',guid=guid),self.now)['equipment_updates']
                self.assertTrue(update['bind'])
                ext = update['lingshi']
                self.assertGreater(ext['lingli'],0)
                quality = Counter(qualities[r['id']] for r in ext['entries'])
                expected = (1,0) if index<7 else (2,0) if index<11 else (1,1)
                self.assertEqual((sum(quality.values()),quality[4],quality[5]),(5,*expected))
            self.assertEqual(self.count(3333042,1),83)
            self.assertEqual(self.draw(activity,config,drawn),result)
            self.assertEqual(PurchaseStore(self.path,ACTOR,self.catalog.policies).state.fitting_lottery,
                             self.store.state.fitting_lottery)
        self.assertEqual(drawn,51)

    def test_directed_first_identify_all_gold_draw_templates(self):
        from dataclasses import asdict
        from native_items import EquipmentItem
        from native_lingshi_gold import unidentified_reward

        source = market_draw_catalog()
        resources = tables()
        entries = {int(row['iEntryId']): row for row in resources['LingshiEntryTable']}
        templates = {int(row['iItemId']): row for row in resources['LingshiTable']}
        tested = 0
        for config in (15,25,35):
            for index,group in enumerate(source['configs'][str(config)]['nOutputGroupArray'][3:15],3):
                tid, = source['rewards'][str(source['groups'][str(group)]['nRewardId'])]['nRewardParam1Array']
                expected_cost = 5_000_000 if index<7 else 10_000_000 if index<11 else 100_000_000
                quality = 4 if index<11 else 5
                permitted = {int(v) for v in templates[tid]['iSubEntryGroupAllow'].split(';')}
                entry_id = next(i for i,r in entries.items() if int(r['iEntryGroupId']) in permitted
                                and int(r['iIdentifyWeight']) > 0 and enum_quality(r['eEntryQuality'],True)==quality)
                item = EquipmentItem(tid,1,0,0,flags=0,lingshi=unidentified_reward(tid))
                role = dict(level=160,inventory=[asdict(item)],lingshi_seed=b'directed-test-seed',
                            lingshi_power_for_item=self.power)
                request = dict(action='identify',guid=1,selected_entry=entry_id,entry_quality=quality)
                plan = quote(role,{},request,self.now)
                self.assertEqual(plan['costs'],{'silver':expected_cost})
                self.assertEqual(struct.unpack_from('>4i',plan['response'],12),(0,0,entry_id,quality))
                update, = plan['equipment_updates']
                self.assertTrue(update['bind'])
                result = update['lingshi']
                self.assertGreater(result['lingli'],0)
                self.assertEqual(sum(r['id']==entry_id for r in result['entries']),1)
                self.assertEqual(len({entries[r['id']]['iEntryGroupId'] for r in result['entries']}),5)
                self.assertEqual(item.lingshi['identified'],0)
                with self.assertRaisesRegex(ValueError,'无法指定'):
                    quote(role,{},dict(request,entry_quality=3),self.now)
                tested += 1
        self.assertEqual(tested,36)

    def test_checkout_level_price_window_and_all_six_draw_settings(self):
        row = dict(commodity_id=10661,count=1,price=1980,price_type=0)
        grants = self.catalog.quote(row, now=self.now, level=120)
        self.assertEqual([(o.template_id,o.currency,o.unit_price,o.flags,count) for o,count in grants],
                         [(3333042,'points',1980,1,1),(1000929,'points',0,1,1)])
        for request,row_time,level,error in ((row,self.now,119,'actor_level_too_low'),
                (dict(row,price_type=1),self.now,120,'price_mismatch'),
                (row,0,120,'sale_not_started'),(row,2**31-1,120,'sale_ended')):
            with self.assertRaisesRegex(CatalogError,error):
                self.catalog.quote(request,now=row_time,level=level)
        for sequence,(activity,single,five,level) in enumerate(((8,15,16,120),(13,25,26,140),(18,35,36,155)),1):
            self.mall.role['level'] = level-1
            self.assertLess(struct.unpack_from('>i',self.draw(activity,single,sequence),12)[0],0)
            self.mall.role['level'] = level
            for config,amount in ((single,1),(five,5)):
                result = self.draw(activity,config,sequence)
                self.assertEqual(struct.unpack_from('>5i',result,12),(0,activity,config,0,amount))
        self.assertEqual(self.count(3333042,1),82)
        self.assertEqual(self.store.state.fitting_lottery['pools']['8']['weeks']['2026-11-16'],
                         {'15':1,'16':5,'25':1,'26':5,'35':1,'36':5})

    def test_pity_collision_cap_rollover_and_failed_write(self):
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i',self.draw(8,16,1),12)[0],0)
        self.assertEqual(self.count(3333042,1),100)
        self.assertFalse(self.path.exists())
        self.store.state.fitting_lottery['pools']['8'] = dict(
            count=4998,guarantee=[0,0,39,999,0],groups={},special=0,extra=0,
            weeks={'2026-11-16':{'15':4998}})
        before = copy.deepcopy(self.store.state)
        self.assertLess(struct.unpack_from('>i',self.draw(8,16,2),12)[0],0)
        self.assertEqual(self.store.state,before)
        self.assertEqual(struct.unpack_from('>i',self.draw(13,25,3),48),(3,))
        self.assertEqual(struct.unpack_from('>i',self.draw(18,35,4),48),(2,))
        self.assertLess(struct.unpack_from('>i',self.draw(8,15,5),12)[0],0)
        self.now += 1
        self.assertEqual(struct.unpack_from('>i',self.draw(8,15,6),12),(0,))
        self.assertEqual(self.store.state.fitting_lottery['pools']['8']['weeks']['2026-11-23'],{'15':1})

    def test_weekly_stage_cycle_and_prior_week_mail(self):
        self.store.state.fitting_lottery['pools']['8'] = dict(
            count=80,guarantee=[0]*5,groups={},special=0,extra=0,
            weeks={'2026-11-16':{'15':80}})
        self.assertEqual(self.service.score_record(1)[::3],(80,35))
        for stage,cycle in ((1,0),(2,0),(3,0),(0,50)):
            response = next(p for p in self.service.claim_weekly_score(1,stage,cycle)
                            if struct.unpack_from('>I',p,4)[0] == 0x3fc)
            self.assertEqual(struct.unpack_from('>iii',response,12),(0,1,stage))
        self.assertEqual((self.count(3333051,0),self.count(3333042,1)),(7,102))
        self.now += 1
        self.assertEqual(self.service.score_record(1)[::3],(0,35))
        row, = self.service.weekly_mail_rows(self.now,30*86400)
        self.assertEqual((row['mail_template'],row['attachments'],row['attachment_flags']),
                         (10012,((3333042,3),(3333051,16)),{3333051:0}))
        proposed = copy.deepcopy(self.store.state)
        self.assertTrue(self.service.update_week_mail(proposed,row,int(self.now),True)[1])
        self.assertFalse(self.service.update_week_mail(proposed,row,int(self.now),True)[1])
        self.store._commit(proposed)
        self.assertEqual((self.count(3333051,0),self.count(3333042,1)),(23,105))
