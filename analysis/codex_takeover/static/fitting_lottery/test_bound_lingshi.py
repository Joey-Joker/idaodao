"""Replay the six original bound Lingshi draw entries with temporary saves."""
from dataclasses import asdict
import copy
from datetime import datetime
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
import family_drunk_mail_protocol as mail_wire
from fitting_lottery_state import validate
from lingshi_equipment import quote_equip
from mall_period_policy import LOCAL_TIME
from native_fashion_encore import FashionEncore
from native_family_drunk_mail import FamilyDrunkMail
from native_fitting_lottery import FittingLottery,BOUND_LINGSHI_WEIGHTS,market_draw_catalog
from native_growth_profile import lingshi_item_power
from native_items import NormalItem
from native_lingshi_catalog import tables,enum_quality
from native_mall_catalog import CatalogError,MallCatalog
from native_purchase_store import PurchaseStore
from test_transactions import ACTOR,NONCE,Mall,request


class BoundLingshi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies=MallCatalog().policies
        cls.profile=load_profiles(160)[5]
        cls.now=datetime(2026,11,22,23,59,59,tzinfo=LOCAL_TIME).timestamp()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'role.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies,
            initial_items=[NormalItem(3333041,100,100,0,flags=1)])
        self.mall=Mall(self.store);self.mall.role={'level':160}
        self.service=FittingLottery(self.mall,NONCE,lambda *a,**kw:None,clock=lambda:self.now,
            randbelow=lambda stop:0,lingshi_item_power=lambda tid,ext:lingshi_item_power(self.profile,tid,ext))

    def draw(self,activity,config,seq=1,draw_num=0):
        packets=self.service.handle_request(0x68b2,request(0x68b2,(activity,config,draw_num),seq))
        return next(packet for packet in packets if struct.unpack_from('>I',packet,4)[0]==0x68b3)

    def amount(self,tid):
        return sum(item.count for item in self.store.state.items if item.template_id==tid)

    def test_checkout_validates_original_currency_level_window_and_price(self):
        catalog=MallCatalog()
        buy=dict(commodity_id=10660,count=1,price=1980,price_type=1)
        grants=catalog.quote(buy,now=self.now,level=120)
        self.assertEqual([(offer.template_id,offer.currency,offer.unit_price,count) for offer,count in grants],
                         [(3333041,'bound_points',1980,1),(1000929,'bound_points',0,1)])
        for level,now,request,reason in ((119,self.now,buy,'actor_level_too_low'),
           (120,0,buy,'sale_not_started'),(120,2**31-1,buy,'sale_ended'),
           (120,self.now,dict(buy,price=1979),'price_mismatch'),
           (120,self.now,dict(buy,price_type=0),'price_mismatch')):
            with self.assertRaisesRegex(CatalogError,reason):catalog.quote(request,now=now,level=level)

    def test_six_configs_and_weekly_count_packets(self):
        for sequence,(activity,config,quantity,tid) in enumerate(((7,13,1,3333001),(7,14,5,3333001),
             (12,23,1,3333004),(12,24,5,3333004),(17,33,1,3333007),(17,34,5,3333007)),1):
            initial=self.amount(tid)
            reply=self.draw(activity,config,sequence)
            self.assertEqual(struct.unpack_from('>5i',reply,12),(0,activity,config,0,quantity))
            self.assertEqual(self.amount(tid),initial+6*quantity)
            self.assertEqual(reply,self.draw(activity,config,sequence))
        self.assertEqual(self.amount(3333041),82)
        state=self.store.state.fitting_lottery
        self.assertEqual(state['pools']['7']['weeks'],{'2026-11-16':{'13':1,'14':5,'23':1,'24':5,'33':1,'34':5}})
        self.assertEqual(state,PurchaseStore(self.path,ACTOR,self.policies).state.fitting_lottery)
        packet=self.service.initial()
        expected=b''.join(struct.pack('>IIHHHi',k,int(self.now),0,n,0,0)
                          for k,n in ((13,1),(14,5),(23,1),(24,5),(33,1),(34,5)))
        self.assertTrue(packet.endswith(struct.pack('>i',6)+expected+struct.pack('>i',0)))

    def test_all_twelve_gold_rewards_equip_in_original_slots(self):
        rates=sum(BOUND_LINGSHI_WEIGHTS)
        self.assertEqual(sum(BOUND_LINGSHI_WEIGHTS[3:])*50,rates)
        catalog=market_draw_catalog()
        entries={int(r['iEntryId']):r for r in tables()['LingshiEntryTable']}
        for start,(activity,config) in enumerate(((7,13),(12,23),(17,33))):
            for slot,group in enumerate(catalog['configs'][str(config)]['nOutputGroupArray'][3:]):
                index=slot+3;roll=sum(BOUND_LINGSHI_WEIGHTS[:index])
                self.service.randbelow=lambda stop:roll
                reply=self.draw(activity,config,start*4+slot+1)
                self.assertEqual(struct.unpack_from('>i',reply,44)[0],group)
                guid=struct.unpack_from('>Q',reply,60)[0]
                item=next(i for i in self.store.state.items if i.guid==guid)
                self.assertEqual(item.flags,1)
                ext=item.lingshi
                self.assertEqual(len(ext['entries']),5)
                self.assertEqual(sum(enum_quality(entries[row['id']]['eEntryQuality'],True)==4 for row in ext['entries']),1)
                self.assertGreater(ext['lingli'],0)
                target=start*4+slot
                result=quote_equip({'level':160,'inventory':[asdict(item)]},{},dict(action=1,count=1,
                    source=2,destination=52,source_slot=item.position,destination_slot=target),self.now)
                (moved,)=result['equipment_transfer']['equipped']
                self.assertEqual((moved['guid'],moved['container'],moved['position']),(guid,52,target))

    def test_week_limit_and_pity_cross_tiers_and_calendar(self):
        pool=dict(count=4999,guarantee=[49]*5,groups={},special=0,extra=0,weeks={'2026-11-16':{'13':4999}})
        self.store.state.fitting_lottery['pools']['7']=pool
        before=copy.deepcopy(self.store.state)
        self.assertLess(struct.unpack_from('>i',self.draw(12,24),12)[0],0)
        self.assertEqual(self.store.state,before)
        self.assertEqual(struct.unpack_from('>i',self.draw(17,33,2),48)[0],2)
        self.assertEqual(self.store.state.fitting_lottery['pools']['7']['guarantee'][2],0)
        capped=copy.deepcopy(self.store.state)
        self.assertLess(struct.unpack_from('>i',self.draw(7,13,3),12)[0],0)
        self.assertEqual(self.store.state,capped)
        self.now+=1
        self.assertEqual(struct.unpack_from('>i',self.draw(7,13,4),12)[0],0)
        self.assertEqual(self.store.state.fitting_lottery['pools']['7']['weeks'],
                         {'2026-11-16':{'13':4999,'33':1},'2026-11-23':{'13':1}})
        invalid=copy.deepcopy(self.store.state.fitting_lottery)
        invalid['pools']['7']['weeks']['2026-11-16']['24']=1
        with self.assertRaises(ValueError):validate(invalid)

    def test_ineligible_or_partial_draw_rolls_back(self):
        self.mall.role['level']=119
        initial=copy.deepcopy(self.store.state)
        self.assertLess(struct.unpack_from('>i',self.draw(7,13),12)[0],0)
        self.mall.role['level']=160
        self.assertLess(struct.unpack_from('>i',self.draw(7,0,2),12)[0],0)
        self.assertLess(struct.unpack_from('>i',self.draw(7,23,3),12)[0],0)
        self.assertLess(struct.unpack_from('>i',self.draw(7,13,4,1),12)[0],0)
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i',self.draw(7,14,5),12)[0],0)
        self.assertEqual(self.store.state,initial)
        self.assertFalse(self.path.exists())
        self.assertEqual(struct.unpack_from('>i',self.draw(7,14,5),12)[0],0)
        self.assertEqual(self.amount(3333041),95)

    def test_five_draw_with_room_for_only_one_gold_preserves_tickets(self):
        self.store.state.items.extend(NormalItem(3333001,200+slot,1,slot,flags=1)
                                      for slot in range(1,self.store.state.bag_slots-1))
        before=copy.deepcopy(self.store.state)
        self.service.randbelow=lambda n:sum(BOUND_LINGSHI_WEIGHTS[:3])
        self.assertLess(struct.unpack_from('>i',self.draw(7,14),12)[0],0)
        self.assertEqual(self.store.state,before)
        self.assertFalse(self.path.exists())

    def test_all_five_weekly_milestones_and_repeatable_cycle(self):
        self.store.state.fitting_lottery['pools']['7']=dict(count=125,guarantee=[0]*5,
            groups={},special=0,extra=0,weeks={'2026-11-16':{'13':125}})
        encore=FashionEncore(self.mall,NONCE,lambda *a,**kw:None,lingshi=self.service)
        self.store.state.fashion_encore['total']=4
        self.assertEqual(struct.unpack_from('>qi',encore.scores(),64),(125,0))
        self.assertEqual(struct.unpack_from('>qiiq',encore.scores(),len(encore.scores())-24),(4,0,0,0))

        def claim(stage,cycle=0):
            raw=struct.pack('>IIIIQIiiq',44,0x3fb,0,1,ACTOR,0x3fb,2,stage,cycle)
            ack,score=encore.handle_request(0x3fb,raw)
            self.assertEqual(struct.unpack_from('>I',score,4)[0],0x3fa)
            return struct.unpack_from('>iii',ack,12)

        self.assertLess(claim(0,100)[0],0)
        self.assertLess(claim(3,75)[0],0)
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertLess(claim(1)[0],0)
        self.assertEqual(self.amount(3333041),100)
        for stage in (5,1,3,4,2):self.assertEqual(claim(stage),(0,2,stage))
        self.assertLess(claim(3)[0],0)
        for cycle in (75,100,125):self.assertEqual(claim(0,cycle),(0,2,0))
        self.assertLess(claim(0,125)[0],0)
        self.assertLess(claim(0,150)[0],0)
        self.assertEqual((self.amount(3333041),self.amount(3333051)),(109,5))
        pool=PurchaseStore(self.path,ACTOR,self.policies).state.fitting_lottery['pools']['7']
        self.assertEqual(pool['week_rewards'],{'2026-11-16':{'stages':[1,2,3,4,5],'cycle':125}})
        self.assertEqual(self.service.score_record()[::3],(125,125))
        self.now+=1
        self.assertEqual(self.service.score_record()[::3],(0,50))
        self.assertLess(claim(1)[0],0)

    def test_previous_week_mail_has_only_unclaimed_items_and_is_atomic(self):
        from static.mall.emulate_empty_actor import CPU,OUTPUT
        self.store.wall_clock=lambda:self.now
        self.store.state.fitting_lottery['pools']['7']=dict(count=100,guarantee=[0]*5,
            groups={},special=0,extra=0,weeks={'2026-11-16':{'13':100}},
            week_rewards={'2026-11-16':{'stages':[1,3],'cycle':75}})
        social=SimpleNamespace(gift_inbox=lambda now:[])
        mailbox=FamilyDrunkMail(SimpleNamespace(social=social),self.mall,{'name':'测试角色'},lambda *a,**kw:None,lingshi=self.service)

        def ask(mid,body,reply_mid):
            raw=struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body
            packets=mailbox.handle_request(mid,raw)
            return next(p for p in packets if struct.unpack_from('>I',p,4)[0]==reply_mid)

        empty=ask(mail_wire.LIST_REQ,bytes(20),mail_wire.LIST_RSP)
        self.assertEqual(struct.unpack_from('>i',empty,20)[0],0)
        self.now+=1
        listing=ask(mail_wire.LIST_REQ,bytes(20),mail_wire.LIST_RSP)
        count,mail=struct.unpack_from('>iQ',listing,20)
        self.assertEqual(count,1)
        read=ask(mail_wire.READ_REQ,struct.pack('>iQQ',0,0,mail),mail_wire.READ_RSP)
        cpu=CPU(read[8:]);self.assertEqual(cpu.run(0x3be7a00),(0,len(read)-8))
        self.assertEqual(cpu.read(OUTPUT+0x503,1),2)
        self.assertEqual([cpu.read(OUTPUT+off,4) for off in (0x5ae,0x939)],[3333041,3333051])
        saved=self.path.read_bytes();initial=copy.deepcopy(self.store.state)
        payload=struct.pack('>iQQi',2,0,mail,2)
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertNotEqual(struct.unpack_from('>Qi',ask(mail_wire.CLAIM_REQ,payload,mail_wire.CLAIM_RSP),12),(mail,0))
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.store.state,initial)
        for _ in range(2):
            reply=ask(mail_wire.CLAIM_REQ,payload,mail_wire.CLAIM_RSP)
            self.assertEqual(struct.unpack_from('>Qi',reply,12),(mail,0))
        self.assertEqual((self.amount(3333041),self.amount(3333051)),(104,5))
        pool=PurchaseStore(self.path,ACTOR,self.policies).state.fitting_lottery['pools']['7']
        self.assertEqual(pool['week_mail']['2026-11-16'],dict(read_at=int(self.now),claimed=True))
