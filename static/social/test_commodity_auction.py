"""临时角色交易、故障恢复与原客户端编解码验证；不读写真实存档。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import auction_protocol as p
import native_auction as auction
import native_purchase_store as saves
import family_drunk_mail_protocol as mail
from native_items import NormalItem, EquipmentItem, build_update
from native_role_store import save_roles
from role_appearance_store import store_path
from static.mall.emulate_empty_actor import CPU


class AuctionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = [1800000000]
        self.tid = 10301021
        self.policies = {self.tid:saves.ItemPolicy('normal',99,allowed_flags=(0,1))}
        self.roles = [dict(actor_id=281475032260657+i,name=f'测试{i}',model=bytes(264).hex(),career=5,
            level=150,map_id=10001,map_x=0,map_y=0,create_time=1) for i in range(3)]
        save_roles(self.root/'offline_roles.json',self.roles)
        self.stores,self.malls,self.services = [],[],[]
        for i,role in enumerate(self.roles):
            store = saves.PurchaseStore(store_path(self.root,role['actor_id']),role['actor_id'],self.policies,
                initial_items=[NormalItem(self.tid,1000+i,10,0)],initial_wallets={'silver':100000,'points':10000},
                wall_clock=lambda:self.now[0])
            store._commit(deepcopy(store.state))
            mall = SimpleNamespace(store=store,actor=store.actor,nonce=f'auction-test-{i}',_restore=lambda:None,
                snapshot_packets=lambda draft=None:[],money=lambda:b'money',account=lambda:b'account')
            social = SimpleNamespace(mall=mall,root=self.root,role=role,emit=lambda *a,**kw:None,lock=threading.RLock())
            self.stores.append(store);self.malls.append(mall);self.services.append(auction.AuctionHouse(social))
        self.seq = 0

    def packet(self,actor,mid,body,seq=None):
        self.seq += 1
        return struct.pack('>IIIIQI',28+len(body),mid,0,self.seq if seq is None else seq,actor,mid)+body

    def send(self,index,mid,body,seq=None):
        packet = self.packet(self.stores[index].actor,mid,body,seq)
        self.native(struct.pack('>I',mid)+body)
        replies = self.services[index].handle_request(mid,packet)
        return next(row for row in replies if len(row)>=12 and struct.unpack_from('>I',row,4)[0] in
                    (p.QUERY_RSP,p.SELL_RSP,p.BUY_RSP,p.CANCEL_RSP,p.OWN_RSP,p.HISTORY_RSP,p.SELL_TIMES_RSP,p.PRICE_LIMIT_RSP,p.LOWEST_RSP,p.MULTI_HISTORY_RSP))

    def native(self,body):
        cpu=CPU(body);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3c445d0),(0,len(body)))
        return cpu

    def sell(self,count=6,price=100,duration=0,seq=None):
        return self.send(0,p.SELL,struct.pack('>BHiqBBBQ',0,0,count,price,duration,0,0,0),seq)

    def query_body(self,**options):
        name=options.get('name','').encode()+b'\0'
        body=b'\0'+struct.pack('>I',len(name))+name+struct.pack('>QQiiBIB',options.get('mask',0),0,0,200,7,0x80000000,0)
        body+=struct.pack('>BQBBiiiBQ',0,0,options.get('order',1),1,options.get('start',0),options.get('count',50),options.get('custom',0),0,0)
        return body

    def query(self,**options):
        return self.send(1,p.QUERY,self.query_body(**options))

    def claim(self,index,row):
        mailbox=SimpleNamespace(store=self.stores[index],mall=self.malls[index],role=self.roles[index])
        return auction.update_mail(mailbox,row,self.now[0],mail.CLAIM_ITEMS,None)

    def test_sell_query_partial_buy_claim_and_cold_reload(self):
        self.assertEqual(self.sell()[12:],bytes(4))
        self.assertEqual(self.stores[0].state.items[0].count,4)
        self.assertEqual(self.stores[0].state.wallets['silver'],99994)
        query=self.query();self.native(query[8:])
        self.assertEqual(struct.unpack_from('>iiii',query,12),(0,1,0,1))
        own=self.send(0,p.OWN,bytes(10));self.native(own[8:])
        self.assertEqual(struct.unpack_from('>ii',own,12),(0,1))
        result=self.send(1,p.BUY,struct.pack('>QiBQ',1,2,0,0));self.native(result[8:])
        self.assertEqual(self.stores[1].state.wallets['silver'],99800)
        self.assertEqual(auction.world(self.root)['lots']['1']['count'],4)
        buyer=auction.mail_rows(self.stores[1])[0];seller=auction.mail_rows(self.stores[0])[0]
        self.assertEqual(seller['money_attachments'],[(0,198)])
        self.claim(1,buyer);self.claim(1,buyer);self.claim(0,seller)
        self.assertEqual(sum(i.count for i in self.stores[1].state.items),12)
        self.assertEqual(self.stores[0].state.wallets['silver'],100192)
        cold=saves.PurchaseStore(self.stores[1].path,self.stores[1].actor,self.policies)
        self.assertEqual(cold.state.items,self.stores[1].state.items)
        for mid,body in [(p.HISTORY,struct.pack('>BIIBI',0,self.tid,0,0,0)+bytes(9)),
            (p.MULTI_HISTORY,struct.pack('>iBIIBI',1,0,self.tid,0,0,0)),
            (p.SELL_TIMES,bytes(4)),(p.PRICE_LIMIT,bytes(4)),(p.LOWEST,struct.pack('>I',self.tid))]:
            self.native(self.send(1,mid,body)[8:])

    def test_cancel_expire_filter_and_duplicate_requests(self):
        packet=self.packet(self.stores[0].actor,p.SELL,struct.pack('>BHiqBBBQ',0,0,6,100,0,0,0,0))
        self.services[0].handle_request(p.SELL,packet);before=self.stores[0].path.read_bytes()
        self.services[0].handle_request(p.SELL,packet)
        self.assertEqual(self.stores[0].path.read_bytes(),before)
        self.assertEqual(struct.unpack_from('>i',self.query(name='不存在'),16)[0],0)
        cancel=self.send(0,p.CANCEL,struct.pack('>QBQ',1,0,0));self.native(cancel[8:])
        self.assertFalse(auction.world(self.root)['lots'])
        self.claim(0,auction.mail_rows(self.stores[0])[0])
        self.assertEqual(sum(i.count for i in self.stores[0].state.items),10)
        self.sell(count=2)
        self.now[0]+=12*3600
        rows=auction.mail_rows(self.stores[0]);self.assertEqual(len(rows),2)
        self.assertFalse(auction.world(self.root)['lots'])

    def test_rejections_and_full_bag_leave_escrow(self):
        draft=deepcopy(self.stores[0].state);draft.items[0]=replace(draft.items[0],flags=1);self.stores[0]._commit(draft)
        self.assertLess(struct.unpack_from('>i',self.sell(),12)[0],0)
        self.assertFalse(auction.world(self.root)['lots'])
        draft=deepcopy(self.stores[0].state);draft.items[0]=replace(draft.items[0],flags=0);self.stores[0]._commit(draft)
        self.sell()
        before=self.stores[0].path.read_bytes()
        result=self.send(0,p.BUY,struct.pack('>QiBQ',1,1,0,0))
        self.assertLess(struct.unpack_from('>i',result,24)[0],0)
        self.assertEqual(before,self.stores[0].path.read_bytes())
        self.send(1,p.BUY,struct.pack('>QiBQ',1,1,0,0))
        row=auction.mail_rows(self.stores[1])[0]
        with patch('native_auction.place_reward',return_value=False):
            with self.assertRaisesRegex(saves.PurchaseError,'背包空间不足'):self.claim(1,row)
        self.assertFalse(auction.mail_rows(self.stores[1])[0]['claimed'])
        self.claim(1,row)

    def test_forged_owner_and_truncated_packets_never_write_saves(self):
        originals=[store.path.read_bytes()for store in self.stores]
        for mid,body in ((p.SELL,struct.pack('>BHiqBBBQ',0,0,6,100,0,0,0,0)),
                         (p.BUY,struct.pack('>QiBQ',1,1,0,0)),
                         (0x7727,struct.pack('>iiBBQ',0,1,0,0,0)),
                         (0x7729,struct.pack('>QiBQB',1,5000,0,0,0))):
            packet=self.packet(self.stores[0].actor,mid,body)
            self.assertEqual(self.services[1].handle_request(mid,packet),[])
            self.assertEqual(self.services[0].handle_request(mid,packet[:-1]),[])
        self.assertEqual([store.path.read_bytes()for store in self.stores],originals)
        self.assertFalse((self.root/auction.WORLD_FILE).exists())

    def test_journal_failure_before_and_after_commit(self):
        before=self.stores[0].path.read_bytes()
        real=saves._replace_purchase_bytes
        def fail_journal(path,data):
            if path.name==saves._FAMILY_JOURNAL:raise OSError('disk full')
            return real(path,data)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_journal):
            self.assertLess(struct.unpack_from('>i',self.sell(),12)[0],0)
        self.assertEqual(before,self.stores[0].path.read_bytes())
        self.assertFalse(auction.world(self.root)['lots'])
        def fail_actor_once(path,data):
            if path==self.stores[0].path and not getattr(fail_actor_once,'failed',False):
                fail_actor_once.failed=True;raise OSError('interrupted')
            return real(path,data)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_actor_once):
            self.assertEqual(self.sell()[12:],bytes(4))
        self.assertEqual(auction.world(self.root)['lots']['1']['count'],6)
        self.assertEqual(self.stores[0].state.items[0].count,4)
        self.assertFalse((self.root/saves._FAMILY_JOURNAL).exists())

    def test_concurrent_buyers_only_one_gets_the_last_lot(self):
        self.sell()
        requests=[self.packet(self.stores[i].actor,p.BUY,struct.pack('>QiBQ',1,6,0,0)) for i in (1,2)]
        ready=threading.Barrier(2)
        def buy(index):
            ready.wait(timeout=5)
            replies=self.services[index].handle_request(p.BUY,requests[index-1])
            return next(row for row in replies if len(row)>=12 and struct.unpack_from('>I',row,4)[0]==p.BUY_RSP)
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies=list(pool.map(buy,(1,2)))
        errors=[struct.unpack_from('>i',reply,24)[0] for reply in replies]
        self.assertEqual(sum(error==0 for error in errors),1)
        winner=1+errors.index(0)
        self.assertFalse(auction.world(self.root)['lots'])
        self.assertEqual(sum(store.state.wallets['silver'] for store in self.stores[1:]),199400)
        self.assertEqual(len(auction.world(self.root)['mail']),2)
        self.claim(winner,auction.mail_rows(self.stores[winner])[0])
        self.assertEqual(sum(item.count for item in self.stores[winner].state.items),16)

    def test_persistent_write_failure_recovers_without_repeating_trade(self):
        packet=self.packet(self.stores[0].actor,p.SELL,struct.pack('>BHiqBBBQ',0,0,6,100,0,0,0,0))
        real=saves._replace_purchase_bytes
        failures=[]
        def fail_actor(path,data):
            if path==self.stores[0].path:
                failures.append(path)
                raise OSError('disk offline')
            return real(path,data)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_actor):
            replies=self.services[0].handle_request(p.SELL,packet)
        self.assertEqual(len(failures),2)
        self.assertLess(struct.unpack_from('>i',replies[0],12)[0],0)
        self.assertTrue((self.root/saves._FAMILY_JOURNAL).exists())
        replies=self.services[0].handle_request(p.SELL,packet)
        self.assertEqual(replies[-1][12:],bytes(4))
        self.assertEqual(self.stores[0].state.items[0].count,4)
        self.assertEqual(self.stores[0].state.wallets['silver'],99994)
        self.assertEqual(len(auction.world(self.root)['lots']),1)
        self.assertFalse((self.root/saves._FAMILY_JOURNAL).exists())
        cold=saves.PurchaseStore(self.stores[0].path,self.stores[0].actor,self.policies)
        self.assertEqual(cold.state.items,self.stores[0].state.items)

    def test_first_trade_saves_new_character_before_journaling(self):
        root=self.root/'new-character';root.mkdir()
        store=saves.PurchaseStore(store_path(root,self.roles[0]['actor_id']),self.roles[0]['actor_id'],self.policies,
            initial_items=[NormalItem(self.tid,1000,10,0)],initial_wallets={'silver':100000},
            wall_clock=lambda:self.now[0])
        self.assertFalse(store.path.exists())
        mall=SimpleNamespace(**vars(self.malls[0]));mall.store=store
        social=SimpleNamespace(mall=mall,root=root,role=self.roles[0],emit=lambda *a,**kw:None)
        service=auction.AuctionHouse(social)
        packet=self.packet(store.actor,p.SELL,struct.pack('>BHiqBBBQ',0,0,6,100,0,0,0,0))
        real=saves._replace_purchase_bytes;writes=[]
        def fail_after_baseline(path,data):
            if path==store.path:
                writes.append(path)
                if len(writes)==2:raise OSError('interrupted first trade')
            return real(path,data)
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=fail_after_baseline):
            replies=service.handle_request(p.SELL,packet)
        self.assertEqual(replies[-1][12:],bytes(4))
        cold=saves.PurchaseStore(store.path,store.actor,self.policies)
        self.assertEqual(cold.state.items[0].count,4)
        self.assertEqual(cold.state.wallets['silver'],99994)
        self.assertEqual(auction.world(root)['lots']['1']['count'],6)

    def point_fixture(self):
        for tid in (1082003,1410015,1083009,1090171):
            policy=saves.ItemPolicy('normal',99,allowed_flags=(0,1))
            self.policies[tid]=policy
            for store in self.stores:store.policies[tid]=policy
        draft=deepcopy(self.stores[0].state)
        draft.items=[NormalItem(1082003,1000,3,0),NormalItem(1083009,1001,1,1)]
        self.stores[0]._commit(draft)

    def point(self,index,mid,body,seq=None):
        payload=struct.pack('>I',mid)+body
        cpu=CPU(payload);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3ca8ef0),(0,len(payload)))
        replies=self.services[index].handle_request(mid,self.packet(self.stores[index].actor,mid,body,seq))
        result=next(row for row in replies if len(row)>=12 and struct.unpack_from('>I',row,4)[0]==mid+1)
        cpu=CPU(result[8:]);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3ca8ef0),(0,len(result)-8))
        return result

    def test_point_sell_bid_query_settle_and_bound_delivery(self):
        self.point_fixture()
        self.assertEqual(struct.unpack_from('>i',self.point(0,0x7727,struct.pack('>iiBBQ',0,1,0,0,0)),12)[0],0)
        listing=self.point(1,0x7725,self.query_body(custom=13))
        self.assertEqual(struct.unpack_from('>iiii',listing,12),(0,1,0,1))
        self.assertEqual(struct.unpack_from('>i',listing,len(listing)-4)[0],13)
        self.assertEqual(struct.unpack_from('>iiii',self.point(1,0x7725,self.query_body(name='不存在')),12),(0,0,0,0))
        bid=self.point(1,0x7729,struct.pack('>QiBQB',1,5000,0,0,0))
        self.assertEqual(struct.unpack_from('>i',bid,12)[0],0)
        self.assertEqual(self.stores[1].state.wallets['points'],5000)
        self.point(0,0x772b,bytes(13))
        self.point(1,0x772d,struct.pack('>iQBQ',1,1,0,0))
        self.point(1,0x7733,bytes(13))
        self.now[0]+=36*3600
        incoming=auction.mail_rows(self.stores[1])
        self.assertEqual(incoming[0]['exact_attachments'][0].template_id,1410015)
        self.assertEqual(self.stores[0].state.wallets['points'],15000)
        self.claim(1,incoming[0])
        self.assertTrue(any(i.template_id==1410015 and i.flags==1 for i in self.stores[1].state.items))
        self.point(1,0x7731,struct.pack('>iQ',1,1))
        result=self.point(1,0x7733,bytes(13))
        self.assertEqual(struct.unpack_from('>ii',result,12),(0,0))

    def test_point_top_bid_and_unsold_compensation(self):
        self.point_fixture()
        self.point(0,0x7727,struct.pack('>iiBBQ',0,1,0,0,0))
        self.now[0]+=36*3600
        incoming=auction.mail_rows(self.stores[0])[0]
        self.assertEqual(incoming['money_attachments'],[(2,5000)])
        self.claim(0,incoming)
        self.assertEqual(self.stores[0].state.wallets['bound_points'],5000)
        self.point(0,0x7727,struct.pack('>iiBBQ',1,1,0,0,0))
        draft=deepcopy(self.stores[1].state);draft.wallets['points']=30000;self.stores[1]._commit(draft)
        state=auction.world(self.root);rid=max(lot['id']for lot in state['point_lots'].values())
        self.point(1,0x7729,struct.pack('>QiBQB',rid,24000,0,0,0))
        self.assertEqual(self.stores[1].state.wallets['points'],6000)
        self.assertEqual(self.stores[0].state.wallets['points'],34000)
        self.assertTrue(auction.world(self.root)['point_lots'][str(rid)]['settled'])

    def test_point_outbid_refund_self_raise_duplicate_and_notifications(self):
        self.point_fixture()
        self.point(0,0x7727,struct.pack('>iiBBQ',0,1,0,0,0))
        self.point(1,0x7729,struct.pack('>QiBQB',1,5000,0,0,0))
        body=struct.pack('>QiBQB',1,5250,0,0,0)
        self.point(1,0x7729,body,seq=100)
        saved=self.stores[1].path.read_bytes()
        self.point(1,0x7729,body,seq=100)
        self.assertEqual(self.stores[1].path.read_bytes(),saved)
        self.assertEqual(self.stores[1].state.wallets['points'],4750)
        self.point(2,0x7729,struct.pack('>QiBQB',1,5513,0,0,0))
        self.assertEqual(self.stores[1].state.wallets['points'],10000)
        self.assertEqual(self.stores[2].state.wallets['points'],4487)
        replies=self.services[1].poll_replies()
        self.assertIn(b'money',replies)
        self.assertIn(b'account',replies)
        notice=next(row for row in replies if len(row)>12 and struct.unpack_from('>I',row,4)[0]==0x772f)
        cpu=CPU(notice[8:]);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3ca8ef0),(0,len(notice)-8))
        self.assertEqual(self.services[1].poll_replies(),[])
        self.now[0]+=36*3600
        replies=self.services[0].poll_replies()
        deal=next(row for row in replies if len(row)>12 and struct.unpack_from('>I',row,4)[0]==0x7730)
        cpu=CPU(deal[8:]);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3ca8ef0),(0,len(deal)-8))
        self.assertEqual(self.services[0].poll_replies(),[])
        self.assertEqual(sum(store.state.wallets['points']for store in self.stores),30000)
        self.assertEqual(len(auction.mail_rows(self.stores[2])),1)

    def test_point_unsold_return_policy_preserves_item_instead_of_currency(self):
        for tid in (9110011,9120001):
            self.policies[tid]=saves.ItemPolicy('normal',99,allowed_flags=(0,1))
            for store in self.stores:store.policies[tid]=self.policies[tid]
        draft=deepcopy(self.stores[0].state)
        draft.items=[NormalItem(9110011,1000,2,0)]
        self.stores[0]._commit(draft)
        self.point(0,0x7727,struct.pack('>iiBBQ',0,2,0,0,0))
        self.now[0]+=24*3600
        incoming=auction.mail_rows(self.stores[0])[0]
        self.assertEqual(incoming['title'],'拍卖行出售物品退还')
        self.assertFalse(incoming['money_attachments'])
        item,=incoming['exact_attachments']
        self.assertEqual((item.template_id,item.count,item.flags),(9120001,2,1))
        self.claim(0,incoming)
        self.assertEqual(self.stores[0].state.wallets['points'],10000)
        self.assertNotIn('bound_points',self.stores[0].state.wallets)

    def test_equipment_sale_transfers_exact_instance_and_new_guid(self):
        tid=9200999
        self.policies[tid]=saves.ItemPolicy('equipment',durability=2000,allowed_flags=(0,1))
        for store in self.stores:store.policies[tid]=self.policies[tid]
        draft=deepcopy(self.stores[0].state)
        equipment=EquipmentItem(tid,1000,0,1729)
        draft.items=[equipment];self.stores[0]._commit(draft)
        self.assertEqual(self.sell(count=1)[12:],bytes(4))
        self.native(self.query()[8:])
        self.send(1,p.BUY,struct.pack('>QiBQ',1,1,0,0))
        incoming=auction.mail_rows(self.stores[1])[0]
        self.claim(1,incoming)
        delivered=next(item for item in self.stores[1].state.items if item.template_id==tid)
        self.assertNotEqual(delivered.guid,equipment.guid)
        self.assertEqual(delivered,replace(equipment,guid=delivered.guid,position=delivered.position))

    def test_family_info_scope_and_atomic_mixed_history_clear(self):
        from static.social.test_family_gift_depot import FamilyGiftDepotTests
        from weekly_calendar_state import week_start
        import family_drunk_state as drunk
        import family_gift_depot as gifts
        import family_auction
        base=FamilyGiftDepotTests();base.setUp();self.addCleanup(base.doCleanups)
        cutoff=drunk.rank_cutoff(week_start(base.wall[0])+gifts.JOIN_SECONDS)
        base.wall[0]=cutoff-1
        draft=deepcopy(base.leader.state)
        draft.social['owned_family']['health']=20500
        progress=draft.social['drunk_challenge']
        encounter=f'{base.family:016x}.{base.wall[0]}'
        progress['damage'][encounter]=[20,0]
        drunk.add_rank_damage(progress,encounter,20,base.wall[0])
        base.leader._commit(draft);base.wall[0]=cutoff
        base.base.service.settle_drunk_guild()
        rid=next(iter(family_auction.lot_view(base.services[0].auction._actors())))
        body=struct.pack('>iQBQ',1,rid,0,0)
        packet=base.send(1,0x772d,body)[0x772e]
        self.assertEqual(struct.unpack_from('>ii',packet),(0,1))
        cpu=CPU(struct.pack('>I',0x772e)+packet);cpu.reg.update(r9=1)
        self.assertEqual(cpu.run(0x3ca8ef0),(0,len(packet)+4))
        self.assertEqual(struct.unpack_from('>Q',packet,8)[0],rid)
        from mall_protocol import build_account_info
        from money_protocol import build_money_sync
        for social,store in zip(base.base.services,base.base.stores):
            store.policies[1083009]=saves.ItemPolicy('normal',99,allowed_flags=(0,1))
            store.policies[1090171]=saves.ItemPolicy('normal',99,allowed_flags=(0,1))
            social.mall.snapshot_packets=lambda draft=None:[]
            social.mall.money=lambda store=store:build_money_sync(store.actor,(0,)*38)
            social.mall.account=lambda store=store:build_account_info(store.state.wallets['points'])
        draft=deepcopy(base.leader.state);draft.items=[NormalItem(1083009,1000,1,0)]
        base.leader._commit(draft)
        draft=deepcopy(base.recipient.state);draft.wallets['points']=50000
        base.recipient._commit(draft)
        self.assertEqual(struct.unpack_from('>i',base.send(0,0x7727,struct.pack('>iiBBQ',0,1,0,0,0))[0x7728])[0],0)
        self.assertEqual(struct.unpack_from('>i',base.send(1,0x7729,struct.pack('>QiBQB',1,24000,0,0,0))[0x772a])[0],0)
        self.assertEqual(struct.unpack_from('>i',base.send(1,0x7729,struct.pack('>QiBQB',rid,8000,0,0,1))[0x772a])[0],0)
        clear=struct.pack('>iQQ',2,1,rid)
        self.assertLess(struct.unpack_from('>i',base.send(1,0x7731,clear)[0x7732])[0],0)
        self.assertFalse(auction.world(base.base.root)['point_lots']['1']['bids'][str(base.recipient.actor)][2])
        self.assertFalse(base.recipient.state.social['gift_depot']['auction']['cleared'])
        base.wall[0]+=24*3600+1
        self.assertEqual(base.send(1,0x7731,clear)[0x7732],struct.pack('>iiQQ',0,2,1,rid))
        self.assertTrue(auction.world(base.base.root)['point_lots']['1']['bids'][str(base.recipient.actor)][2])
        self.assertEqual(base.recipient.state.social['gift_depot']['auction']['cleared'],[rid])
        self.assertEqual(base.send(1,0x7731,clear)[0x7732],struct.pack('>iiQQ',0,2,1,rid))
        draft=deepcopy(base.recipient.state);draft.social['family_id']=0;draft.social['joined_at']=0
        base.recipient._commit(draft)
        self.assertEqual(base.send(1,0x772d,body)[0x772e],bytes(8))

    def test_family_router_and_main_mailbox_without_guild_membership(self):
        from native_social import NativeSocial
        from native_family import FamilyService
        from native_family_drunk_mail import FamilyDrunkMail
        import personal_mail
        socials=[NativeSocial(mall,role,lambda *a,**kw:None)for mall,role in zip(self.malls,self.roles)]
        self.services=[FamilyService(social.actor,social.emit,social)for social in socials]
        self.assertTrue(all(not store.state.social['family_id']for store in self.stores))
        self.sell()
        self.send(1,p.BUY,struct.pack('>QiBQ',1,6,0,0))
        boxes=[FamilyDrunkMail(SimpleNamespace(social=social),mall,role,social.emit)
               for social,mall,role in zip(socials,self.malls,self.roles)]
        def send(index,mid,body):
            return boxes[index].handle_request(mid,self.packet(self.stores[index].actor,mid,body))
        def delete(index,ids):
            body=struct.pack('>iQi',0,0,len(ids))+b''.join(struct.pack('>Q',mid)for mid in ids)
            return send(index,mail.DELETE_REQ,body)[0]
        for index in (0,1):
            row=auction.mail_rows(self.stores[index])[0]
            listed=send(index,mail.LIST_REQ,bytes(20))[-1]
            self.assertEqual(listed,mail.mail_list([row]))
            self.assertEqual(struct.unpack_from('>i',delete(index,[row['id']]),12)[0],-1)
            read=send(index,mail.READ_REQ,struct.pack('>iQQ',1,0,row['id']))[0]
            self.assertEqual(struct.unpack_from('>iQ',read,12),(0,row['id']))
            claim=struct.pack('>iQQi',1,0,row['id'],mail.CLAIM_ITEMS)
            self.assertEqual(send(index,mail.CLAIM_REQ,claim)[-1],mail.claim_result(row['id']))
            saved=self.stores[index].path.read_bytes()
            send(index,mail.CLAIM_REQ,claim)
            self.assertEqual(self.stores[index].path.read_bytes(),saved)
            self.assertEqual(delete(index,[row['id']]),mail.delete_result())
            self.assertFalse(auction.mail_rows(self.stores[index]))
        self.point_fixture()
        self.point(0,0x7727,struct.pack('>iiBBQ',0,1,0,0,0))
        rid=max(lot['id']for lot in auction.world(self.root)['point_lots'].values())
        self.point(1,0x7729,struct.pack('>QiBQB',rid,5000,0,0,0))
        self.now[0]+=36*3600
        notice=auction.mail_rows(self.stores[0])[0]
        self.assertTrue(notice['claimed']);self.assertFalse(notice['read_at'])
        self.assertIn(mail.new_mail(),boxes[0].poll_gift_mail())
        self.assertEqual(send(0,mail.LIST_REQ,bytes(20))[-1],mail.mail_list([notice]))
        self.assertEqual(struct.unpack_from('>i',send(0,mail.READ_REQ,struct.pack('>iQQ',1,0,notice['id']))[0],12)[0],0)
        draft=deepcopy(self.stores[0].state);pid=personal_mail.MAIL_PREFIX+123
        draft.social['personal_mail']['inbox'][f'{pid:016x}']=dict(sender_id=self.stores[1].actor,
            sender=self.roles[1]['name'],title='普通邮件',text='混合删除',sent=self.now[0],read_at=0,
            kind=1,attachments=[],charge=0)
        self.stores[0]._commit(draft)
        self.assertEqual(delete(0,[notice['id'],pid]),mail.delete_result())
        self.assertFalse(self.stores[0].state.social['personal_mail']['inbox'])
        self.assertFalse(auction.mail_rows(self.stores[0]))


if __name__=='__main__':unittest.main()
