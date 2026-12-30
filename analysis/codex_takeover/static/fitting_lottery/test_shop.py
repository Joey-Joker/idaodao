"""原七店兑换的材料、限购、重送和失败原子性。"""
import copy
import datetime
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from fitting_lottery_shop import FittingShop,LOCAL_TIME
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import NormalItem,EquipmentItem
from native_fitting_lottery import FittingLottery

ACTOR=281475032260659


def packet(action,body,sequence=1,actor=ACTOR):
    return struct.pack('>IIIIQI',29+len(body),0x37de,0,sequence,actor,0x37de)+bytes([action])+body


class Mall:
    def __init__(self,store):self.store=store;self.actor=store.actor
    def snapshot_packets(self):return []
    def _restore(self):pass


class Shops(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'save.json'
        self.now=datetime.datetime(2026,11,11,tzinfo=LOCAL_TIME).timestamp()
        self.store=PurchaseStore(self.path,ACTOR,self.policies,
            initial_items=[NormalItem(3000729,100,100,0,flags=1),NormalItem(3000730,101,1000,1,flags=1)],
            initial_wallets={'points':5000},wall_clock=lambda:self.now)
        self.service=FittingLottery(Mall(self.store),'b'*32,lambda *a,**k:None)
        self.shop=self.service.shop
    def tearDown(self):self.temp.cleanup()
    def open(self,shop):return self.service.handle_request(0x37de,packet(9,struct.pack('>iI',1,shop)))
    def buy(self,shop,shelf,count=1,sequence=2):
        return self.service.handle_request(0x37de,packet(2,struct.pack('>QIiI',0,shop,shelf,count),sequence))
    def amount(self,tid):return sum(i.count for i in self.store.state.items if i.template_id==tid)
    def test_all_seven_original_shop_stock(self):
        for shop,count in ((4403,14),(4416,16),(4419,22),(4423,33),(4427,39),(4435,45),(4444,49)):
            reply=self.open(shop)[0]
            self.assertEqual(int.from_bytes(reply[4:8],'big'),0x37dd)
            self.assertEqual(len(self.shop.stocks(shop)),count)
            self.assertEqual(len(reply),21+34+42*count)
        self.assertIsNone(self.shop.handle_request(0x37de,packet(9,struct.pack('>iI',1,123))))
    def test_personal_limit_sync_uses_server_counts(self):
        self.open(4403);self.buy(4403,42185)
        # 原查询带的已购数不具有扣减/重置服务器额度的权限。
        response=self.service.handle_request(0x37de,packet(7,struct.pack('>i',5086)))[0]
        self.assertEqual(response[12],7)
        count=struct.unpack_from('>i',response,13)[0];self.assertEqual(count,211)
        rows={r[0]:r[1:]for r in struct.iter_unpack('>iIiii',response[17:])}
        self.assertEqual(rows[42185],(1,0,0,1))
        self.assertEqual(rows[42188],(0,0,0,2))
        unlimited={int(k)for k,r in self.shop.catalog['shelves'].items()if not r['source']['personal_limit']}
        self.assertFalse(unlimited.intersection(rows))
    def test_real_post_purchase_limit_query_keeps_session_usable(self):
        self.open(4427);self.buy(4427,42523)
        # 用户崩溃前的原始请求：action7只有iReserved，不是数组数量。
        query=bytes.fromhex('00000021000037de00000000000063da00010000034fa033000037de07000013de')
        before=self.path.read_bytes()
        reply=self.service.handle_request(0x37de,query)
        self.assertEqual(reply[0][12],7)
        self.assertEqual(self.path.read_bytes(),before)
        info=struct.pack('>IIIIQI',32,0x68b0,0,10,ACTOR,0x68b0)+bytes(4)
        self.assertEqual(int.from_bytes(self.service.handle_request(0x68b0,info)[-1][4:8],'big'),0x68b1)
        self.assertEqual(self.amount(3000392),1)
        self.assertEqual(self.amount(3000730),994)
    def test_exchange_binding_permanent_limit_replay_and_reload(self):
        self.open(4403);self.buy(4403,42185)
        self.assertEqual(self.amount(3000729),90);self.assertEqual(self.amount(1002330),1)
        self.assertEqual(next(i.flags for i in self.store.state.items if i.template_id==1002330),1)
        saved=self.path.read_bytes();self.buy(4403,42185)
        self.assertEqual(self.path.read_bytes(),saved)
        self.buy(4403,42185,sequence=3);self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.shop.counts(self.now)[42185],1)
        other=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(sorted(other.state.items,key=lambda i:i.position),sorted(self.store.state.items,key=lambda i:i.position))
        self.assertEqual(other.state.wallets,{'points':5000})
    def test_monthly_limit_resets_at_original_minute(self):
        self.open(4403);self.buy(4403,42188,2)
        self.assertEqual(self.amount(3000729),98)
        saved=self.path.read_bytes();self.buy(4403,42188,sequence=3)
        self.assertEqual(self.path.read_bytes(),saved)
        self.now=datetime.datetime(2026,12,1,0,0,59,tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(self.shop.counts(self.now)[42188],2)
        self.buy(4403,42188,sequence=4);self.assertEqual(self.path.read_bytes(),saved)
        self.now+=1
        self.assertEqual(self.shop.counts(self.now)[42188],0)
        self.buy(4403,42188,sequence=5);self.assertEqual(self.amount(3000729),97)
        # 上个月已提交的请求重送不得在新月份重复扣材料。
        self.buy(4403,42188,2);self.assertEqual(self.amount(3000729),97)
    def test_9800_condition_uses_same_season_points_progress(self):
        self.open(4403);before=copy.deepcopy(self.store.state)
        self.buy(4403,42292);self.assertEqual(self.store.state,before)
        pool=dict(count=9800,guarantee=[0]*5,groups={},special=0,extra=0)
        self.store.state.fitting_lottery['pools']['36']=copy.deepcopy(pool)
        self.buy(4403,42292);self.assertEqual(self.amount(3000729),100)
        self.store.state.fitting_lottery['pools']['16']=pool
        self.buy(4403,42292);self.assertEqual(self.amount(3000729),95)
        completed=self.shop.condition_updates()
        self.assertEqual({struct.unpack_from('>I',p,12)[0]for p in completed},{37573,38331})
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x1d6e for p in completed))
    def test_foreign_shelf_owner_and_insufficient_material(self):
        self.open(4403);before=copy.deepcopy(self.store.state)
        foreign=self.shop.catalog['shops']['4444']['shelf_ids'][0]
        self.buy(4403,foreign);self.assertEqual(self.store.state,before)
        with self.assertRaises(ValueError):self.shop.handle_request(0x37de,packet(9,struct.pack('>iI',1,4403),actor=ACTOR+1))
        self.store.state.items=[];before=copy.deepcopy(self.store.state)
        self.buy(4403,42185);self.assertEqual(self.store.state,before)
    def test_disk_failure_and_full_bag_do_not_charge(self):
        self.open(4403);before=copy.deepcopy(self.store.state)
        with patch.object(self.store,'_commit',side_effect=OSError('test disk full')):self.buy(4403,42185)
        self.assertEqual(self.store.state,before)
        p=self.policies[8110311]
        self.store.state.items=[NormalItem(3000729,100,100,0,flags=1)]+[
            EquipmentItem(8110311,200+i,i,p.durability)for i in range(1,32)]
        before=copy.deepcopy(self.store.state);self.buy(4403,42185)
        self.assertEqual(self.store.state,before);self.assertFalse(self.path.exists())


if __name__=='__main__':unittest.main()
