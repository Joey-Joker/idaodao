"""Verify original bound Wenxin draw results and weekly rewards on temporary saves."""
import copy
from datetime import datetime
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import family_drunk_mail_protocol as mail_wire
from mall_period_policy import LOCAL_TIME
from native_family_drunk_mail import FamilyDrunkMail
from native_fashion_encore import FashionEncore
from native_fitting_lottery import FittingLottery,BOUND_WENXIN_WEIGHTS,market_draw_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog,CatalogError
from native_purchase_store import PurchaseStore
from static.mall.emulate_empty_actor import CPU,OUTPUT
from test_transactions import ACTOR,NONCE,Mall,request


class BoundWenxin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies=MallCatalog().policies

    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.now=datetime(2026,11,22,23,59,59,tzinfo=LOCAL_TIME).timestamp()
        self.fixture('wenxin')

    def fixture(self,name):
        self.path=self.root/f'{name}.json'
        self.store=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:self.now,
                                 initial_items=[NormalItem(33350022,100,100,0,flags=1)])
        self.mall=Mall(self.store);self.mall.role={'level':161}
        self.service=FittingLottery(self.mall,NONCE,lambda *args,**kwargs:None,
                                    clock=lambda:self.now,randbelow=lambda limit:0)

    def draw(self,activity,config,sequence=1,count=0):
        packets=self.service.handle_request(0x68b2,request(0x68b2,(activity,config,count),sequence))
        return next(packet for packet in packets if packet[4:8]==bytes.fromhex('000068b3'))

    def amount(self,tid):
        return sum(item.count for item in self.store.state.items if item.template_id==tid and item.flags==1)

    def test_all_original_reward_groups_deliver_exact_bound_items_and_guids(self):
        weights=BOUND_WENXIN_WEIGHTS
        self.assertEqual(len(weights),14)
        self.assertEqual(sum(weights[-3:])*10000,sum(weights)*38)
        self.assertEqual((sum(weights[2:5])*3555,sum(weights[5:8])*3555,sum(weights[8:11])*3555),
                         (weights[0]*2500,weights[0]*2000,weights[0]*800))
        source=market_draw_catalog()
        awarded=0
        for activity,config in ((21,41),(25,49),(31,61)):
            self.fixture(f'activity-{activity}')
            cfg=source['configs'][str(config)]
            expected_group_ids=cfg['nOutputGroupArray']
            for index,group_id in enumerate(expected_group_ids):
                reward=source['groups'][str(group_id)]['nRewardId']
                original=source['rewards'][str(reward)]
                tid,=original['nRewardParam1Array'];amount,=original['nRewardParam2Array']
                if index<2:
                    self.assertEqual((tid,amount),(33350032,(2,5)[index]))
                else:
                    self.assertEqual((tid%100,amount),((2,3,4,5)[(index-2)//3],1))
                before=self.amount(tid)
                roll=sum(weights[:index])
                self.service.randbelow=lambda limit:roll
                awarded+=1
                reply=self.draw(activity,config,awarded)
                self.assertEqual(struct.unpack_from('>5i',reply,12),(0,activity,config,0,1))
                self.assertEqual(struct.unpack_from('>i',reply,32),(reward,))
                self.assertEqual(struct.unpack_from('>i',reply,44),(group_id,))
                guid,=struct.unpack_from('>Q',reply,60)
                item=next(item for item in self.store.state.items if item.guid==guid)
                self.assertEqual((type(item),item.template_id,item.flags),(NormalItem,tid,1))
                self.assertEqual(self.amount(tid)-before,amount)
                cpu=CPU(reply[12:]);self.assertEqual(cpu.run(0x3cb9ab0),(0,len(reply)-12))
                self.assertEqual(cpu.read(OUTPUT+48,8),guid)
            self.assertEqual(self.amount(33350022),86)
            before=self.path.read_bytes()
            self.assertEqual(self.draw(activity,config,awarded),reply)
            self.assertEqual(self.path.read_bytes(),before)
            self.assertEqual(self.store.state.fitting_lottery,PurchaseStore(self.path,ACTOR,self.policies).state.fitting_lottery)
        self.assertEqual(awarded,42)

    def test_six_configs_level_window_pity_and_week_limit(self):
        for seq,(activity,single,multiple,level) in enumerate(((21,41,42,92),(25,49,50,135),(31,61,62,161)),1):
            self.mall.role['level']=level-1
            self.assertLess(struct.unpack_from('>i',self.draw(activity,single,seq),12)[0],0)
            self.mall.role['level']=level
            for cfg,draws in ((single,1),(multiple,5)):
                packet=self.draw(activity,cfg,seq)
                self.assertEqual(struct.unpack_from('>5i',packet,12),(0,activity,cfg,0,draws))
        counts=dict(self.store.state.fitting_lottery['pools']['21']['weeks']['2026-11-16'])
        self.assertEqual(counts,{'41':1,'42':5,'49':1,'50':5,'61':1,'62':5})
        expected=b''.join(struct.pack('>IIHHHi',int(cfg),int(self.now),0,n,0,0) for cfg,n in counts.items())
        info=self.service.initial()
        self.assertTrue(info.endswith(struct.pack('>i',6)+expected+struct.pack('>i',0)))
        cpu=CPU(info[12:]);self.assertEqual(cpu.run(0x3cb9e60),(0,len(info)-12))
        self.assertEqual(self.amount(33350022),82)

        pool=self.store.state.fitting_lottery['pools']['21']
        pool.update(count=9999,guarantee=[79]*5,weeks={'2026-11-16':{'41':9999}})
        old=copy.deepcopy(self.store.state)
        for activity,config,count in ((21,42,0),(21,50,0),(25,49,1),(22,43,0)):
            self.assertLess(struct.unpack_from('>i',self.draw(activity,config,4,count),12)[0],0)
            self.assertEqual(self.store.state,old)
        self.assertEqual(struct.unpack_from('>i',self.draw(31,61,4),48),(2,))
        self.assertEqual(self.store.state.fitting_lottery['pools']['21']['guarantee'][2],0)
        self.assertLess(struct.unpack_from('>i',self.draw(31,61,5),12)[0],0)
        self.now+=1
        self.assertEqual(struct.unpack_from('>i',self.draw(31,61,6),12),(0,))
        self.assertEqual(self.store.state.fitting_lottery['pools']['21']['weeks'],
                         {'2026-11-16':{'41':9999,'61':1},'2026-11-23':{'61':1}})
        self.now=datetime(2030,11,11,8,0,1,tzinfo=LOCAL_TIME).timestamp()
        self.assertLess(struct.unpack_from('>i',self.draw(21,41,7),12)[0],0)

    def test_weekly_milestones_cycles_and_previous_week_mail(self):
        pools=self.store.state.fitting_lottery['pools']
        pools['21']=dict(count=125,guarantee=[0]*5,groups={},special=0,extra=0,
                         weeks={'2026-11-16':{'41':125}})
        pools['7']=dict(count=5,guarantee=[0]*5,groups={},special=0,extra=0,
                        weeks={'2026-11-16':{'13':5}})
        encore=FashionEncore(self.mall,NONCE,lambda *args,**kwargs:None,lingshi=self.service)
        self.store.state.fashion_encore['total']=4
        scores=encore.scores()
        self.assertEqual(struct.unpack_from('>qiiq',scores,16+6*24)[::3],(125,50))
        self.assertEqual(struct.unpack_from('>qi',scores,64),(5,0))
        self.assertEqual(struct.unpack_from('>qiiq',scores,len(scores)-24),(4,0,0,0))
        cpu=CPU(scores[12:]);self.assertEqual(cpu.run(0x3adb260),(0,len(scores)-12))
        row=OUTPUT+4+6*0xa8
        self.assertEqual((cpu.read(row,8),cpu.read(row+0xa0,8)),(125,50))

        def claim(stage,cycle=0):
            raw=struct.pack('>IIIIQIiiq',44,0x3fb,0,1,ACTOR,0x3fb,6,stage,cycle)
            ack,score=encore.handle_request(0x3fb,raw)
            self.assertEqual(score[4:8],bytes.fromhex('000003fa'))
            cpu=CPU(ack[12:]);self.assertEqual(cpu.run(0x38ff400),(0,12))
            self.assertEqual(cpu.read(OUTPUT+4,4),6)
            return struct.unpack_from('>iii',ack,12)

        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertLess(claim(1)[0],0)
        self.assertEqual(self.amount(33350022),100)
        self.assertEqual(claim(1),(0,6,1))
        self.assertEqual(claim(2),(0,6,2))
        self.assertEqual(claim(0,75),(0,6,0))
        self.assertLess(claim(1)[0],0)
        self.assertLess(claim(0,125)[0],0)
        self.assertEqual((self.amount(33350022),self.amount(33350032)),(102,20))
        self.now+=1
        self.assertEqual(self.service.score_record(6)[::3],(0,50))
        self.assertLess(claim(1)[0],0)
        social=SimpleNamespace(gift_inbox=lambda now:[])
        mailbox=FamilyDrunkMail(SimpleNamespace(social=social),self.mall,{'name':'测试角色'},
                               lambda *args,**kwargs:None,lingshi=self.service)

        def mail(mid,body,reply_mid):
            raw=struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body
            return next(p for p in mailbox.handle_request(mid,raw) if struct.unpack_from('>I',p,4)[0]==reply_mid)

        rows=self.service.weekly_mail_rows(self.now,365*86400)
        self.assertEqual({row['mail_template'] for row in rows},{10011,10015})
        row=next(row for row in rows if row['mail_template']==10015)
        self.assertEqual(row['attachments'],((33350022,7),(33350032,40)))
        read=mail(mail_wire.READ_REQ,struct.pack('>iQQ',0,0,row['id']),mail_wire.READ_RSP)
        cpu=CPU(read[8:]);self.assertEqual(cpu.run(0x3be7a00),(0,len(read)-8))
        self.assertEqual(cpu.read(OUTPUT+0x503,1),2)
        self.assertEqual([cpu.read(OUTPUT+off,4) for off in (0x5ae,0x939)],[33350022,33350032])
        before=self.path.read_bytes()
        payload=struct.pack('>iQQi',2,0,row['id'],2)
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            reply=mail(mail_wire.CLAIM_REQ,payload,mail_wire.CLAIM_RSP)
            self.assertNotEqual(struct.unpack_from('>Qi',reply,12),(row['id'],0))
        self.assertEqual(self.path.read_bytes(),before)
        for _ in range(2):
            reply=mail(mail_wire.CLAIM_REQ,payload,mail_wire.CLAIM_RSP)
            self.assertEqual(struct.unpack_from('>Qi',reply,12),(row['id'],0))
        self.assertEqual((self.amount(33350022),self.amount(33350032)),(109,60))

    def test_disk_failure_and_shop_level_gate(self):
        before=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i',self.draw(21,42),12)[0],0)
        self.assertEqual(self.store.state,before)
        self.assertFalse(self.path.exists())
        self.assertEqual(struct.unpack_from('>i',self.draw(21,42),12),(0,))
        catalog=MallCatalog()
        item = dict(commodity_id=24002,count=1,price=980,price_type=1)
        with self.assertRaisesRegex(CatalogError,'wenxin_purchase_level_too_low'):
            catalog.quote(item,now=self.now,level=91)
        offers = catalog.quote(item,now=self.now,level=92)
        self.assertEqual([(offer.template_id,offer.unit_price,offer.flags,n) for offer,n in offers],
                         [(33350022,980,1,1),(1000929,0,1,1)])

    def test_full_bag_preserves_brushes_weekly_count_and_pity(self):
        before=self.store.state
        before.items.extend(NormalItem(33350103,200+slot,1,slot,flags=1) for slot in range(1,before.bag_slots))
        expected=copy.deepcopy(before)
        self.assertLess(struct.unpack_from('>i',self.draw(21,42),12)[0],0)
        self.assertEqual(self.store.state,expected)
        self.assertFalse(self.path.exists())
