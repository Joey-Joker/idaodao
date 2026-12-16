"""原合击书的门派学习、兑换、装配、成长和事务回归。"""
import copy
import struct
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'static'))
from static import test_native_gifts as gifts
from static import test_career_session_integration as roles
from static import test_campaign_coin_exchange as exchange
from static import test_native_market as market
from static.companions.test_child_protocol import child, decode, OUTPUT
from static.mall.emulate_empty_actor import CPU
from native_items import NormalItem
from native_purchase_store import Offer
from native_role_store import save_roles
from child_skill_books import COMBINED_BOOK, COMBINED_SHOP, combined_book, LEGACY_NOTICE
import child_protocol as protocol


class CombinedBookTests(unittest.TestCase):
    setUpClass = classmethod(gifts.GiftTests.setUpClass.__func__)
    setUp = gifts.GiftTests.setUp
    tearDown = gifts.GiftTests.tearDown
    attach = gifts.GiftTests.attach
    handler_for = gifts.GiftTests.handler_for

    def fixture(self, career, *, adopted=True):
        mall = self.attach([NormalItem(COMBINED_BOOK, 5, 2, 7)])
        draft = copy.deepcopy(mall.store.state)
        if adopted:
            draft.children['children'] = [child()]
        mall.store._commit(draft)
        mall._restore()
        handler = self.handler_for(mall, dict(gifts.ROLE, career=career))
        return mall, handler

    def test_all_fourteen_careers_learn_original_rank_native_reply_and_replay(self):
        original = self.root
        expected = {0:10501,1:10101,2:10201,3:10301,4:10401,5:10701,6:11001,
                    7:10601,8:10801,9:10901,10:11101,11:11201,12:12201,13:13201}
        for career, skill in expected.items():
            with self.subTest(career=career):
                self.root = original/str(career)
                self.root.mkdir()
                mall, handler = self.fixture(career)
                packet = gifts.request()
                replies = handler.handle_request(0x3e80, packet)
                self.assertEqual(gifts.error(replies), 0)
                self.assertEqual(mall.store.state.children['skills']['entries'], [[skill,0,0]])
                self.assertEqual(mall.store.state.children['skills']['collect_value'], 19)
                self.assertEqual(mall.store.state.items[0].count, 1)
                for mid, value in ((protocol.SKILL_LEARN_SYNC, skill), (protocol.SKILL_COLLECTION_SYNC,19)):
                    raw = next(p for p in replies if gifts.op(p) == mid)
                    cpu, status, used = decode(mid, raw[12:])
                    self.assertEqual((status, used, cpu.read(OUTPUT,4)), (0,4,value))
                saved = mall.store.path.read_bytes()
                self.assertEqual(gifts.error(handler.handle_request(0x3e80, packet)), 0)
                self.assertLess(gifts.error(handler.handle_request(0x3e80, gifts.request(2))), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                # 同一本书升级后仍是已学状态；旧回执不按转职后的职业重新授予。
                draft = copy.deepcopy(mall.store.state)
                draft.children['skills']['entries'][0][0] = skill+39
                mall.store._commit(draft)
                saved = mall.store.path.read_bytes()
                self.assertLess(gifts.error(handler.handle_request(0x3e80, gifts.request(3))), 0)
                changed = self.handler_for(mall, dict(gifts.ROLE,career=(career+1)%14))
                self.assertEqual(gifts.error(changed.handle_request(0x3e80, packet)),0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(self.attach().store.state.children, mall.store.state.children)
        self.root = original

    def test_no_child_invalid_request_and_failed_save_preserve_book(self):
        mall, handler = self.fixture(1, adopted=False)
        saved = mall.store.path.read_bytes()
        self.assertLess(gifts.error(handler.handle_request(0x3e80,gifts.request())),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        draft = copy.deepcopy(mall.store.state)
        draft.children['children'] = [child()]
        mall.store._commit(draft)
        saved = mall.store.path.read_bytes()
        for kwargs in (dict(batch=2), dict(reward=1), dict(action=7), dict(action=8)):
            self.assertLess(gifts.error(handler.handle_request(0x3e80,gifts.request(**kwargs))),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('combined book disk failure')):
            with self.assertRaisesRegex(OSError,'combined book disk failure'):
                handler.handle_request(0x3e80,gifts.request())
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(mall.store.state.children['skills']['entries'],[])
        self.assertEqual(gifts.error(handler.handle_request(0x3e80,gifts.request())),0)

    def test_expired_combined_book_is_not_consumed_or_learned(self):
        source = replace(NormalItem(COMBINED_BOOK, 5, 2, 7), expire_time=int(self.now[0]) - 1)
        mall = self.attach([source])
        mall.persist()
        draft = copy.deepcopy(mall.store.state)
        draft.children['children'] = [child()]
        mall.store._commit(draft)
        mall._restore()
        handler = self.handler_for(mall)
        saved = mall.store.path.read_bytes()

        replies = handler.handle_request(0x3e80, gifts.request())

        self.assertLess(gifts.error(replies), 0)
        self.assertEqual(mall.store.state.children['skills']['entries'], [])
        self.assertIn(source, mall.store.state.items)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_legacy_missing_rank_books_return_notice_without_consumption(self):
        mall = self.attach([NormalItem(1083303,5,1,7),NormalItem(1083306,6,1,8)])
        mall.persist()
        handler = self.handler_for(mall)
        saved = mall.store.path.read_bytes()
        for slot in (7,8):
            replies = handler.handle_request(0x3e80,gifts.request(slot=slot))
            self.assertLess(gifts.error(replies),0)
            self.assertTrue(any(LEGACY_NOTICE.encode() in p for p in replies))
        self.assertEqual(mall.store.path.read_bytes(),saved)


class CombinedBookSessionTests(unittest.TestCase):
    def test_exchange_learn_load_upgrade_and_relogin_through_coordinator(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0],career=5,level=160)
        save_roles(case.root/'offline_roles.json',[role])
        session = case.fresh()
        case.login(session)
        case.select(session,role)
        mall = session.active[2]
        store = mall.store
        actor = role['actor_id']
        def stock(tid): return sum(i.count for i in store.state.items if i.template_id==tid)
        def use(tid,seq):
            item = next(i for i in store.state.items if i.template_id==tid)
            return gifts.request(seq,item.position,actor)
        def gift_result(packets):
            return struct.unpack_from('>i',next(p for p in packets if gifts.op(p)==0x3e81),13)[0]
        def call(mid,fmt,*args,seq=300):
            raw = roles.partner_request(mid,actor,struct.pack('>'+fmt,*args))
            raw = raw[:12]+struct.pack('>I',seq)+raw[16:]
            replies = session.handle_request(mid,raw)
            return raw,replies

        opened, = session.handle_request(0x37de,exchange.request(actor,1,COMBINED_SHOP))
        self.assertEqual(struct.unpack_from('>I',opened,43)[0],5)
        self.assertEqual(CPU(opened[13:]).run(0x3a64010),(0,len(opened)-13))
        buy = exchange.request(actor,2,COMBINED_SHOP,shelf=8597,sequence=100)
        saved = store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37de,buy)),0)
        self.assertEqual(store.path.read_bytes(),saved)
        draft = copy.deepcopy(store.state)
        store._deliver(draft,Offer('fixture.combined.fragments',1083002,902,'points',0,1),1)
        draft.wallets['silver'] = 500000
        store._commit(draft)
        mall._restore()
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('exchange disk failure')):
            with self.assertRaisesRegex(OSError,'exchange disk failure'):
                session.handle_request(0x37de,buy)
        self.assertEqual(store.path.read_bytes(),saved)
        for seq,sid in enumerate(combined_book()['shop']['shelf_ids'],101):
            req = exchange.request(actor,2,COMBINED_SHOP,shelf=sid,sequence=seq)
            replies = session.handle_request(0x37de,req)
            self.assertEqual(market.error(replies),0)
            ack = next(p for p in replies if gifts.op(p)==0x37dd and p[12]==2)
            self.assertEqual(CPU(ack[13:]).run(0x3a64820),(0,len(ack)-13))
            saved = store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37de,req)),0)
            self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(stock(1083002),152)
        self.assertTrue(all(i.flags&1 for i in store.state.items if i.template_id in (COMBINED_BOOK,1083301,1083302,1083304,1083305)))
        req = use(COMBINED_BOOK,201)
        self.assertLess(gift_result(session.handle_request(0x3e80,req)),0)
        self.assertEqual(store.path.read_bytes(),saved)
        draft = copy.deepcopy(store.state)
        pupil = child()
        pupil['prime'][:5] = [50,0,0,50,200]
        pupil['fashion']['sets'] = [[0]*35 for _ in range(30)]
        pupil['lesson'].update(start=0,cy=[],wy=[])
        draft.children['children'] = [pupil]
        from child_care import settle
        settle(draft.children,int(store.wall_clock()))
        store._commit(draft)
        before = list(session.profile['primary'][:5])
        self.assertEqual(gift_result(session.handle_request(0x3e80,req)),0)
        self.assertEqual(store.state.children['skills']['entries'],[[10701,0,0]])
        self.assertEqual(session.profile['primary'][:5],[v+1 for v in before])
        # 通过原装配接口加载到两页，再升级验证所有引用同步。
        for page in (0,1):
            _,replies=call(protocol.SKILL_PAGE_SELECT_REQ,'B',page,seq=300+page*2)
            self.assertEqual(struct.unpack_from('>i',replies[0],12)[0],0)
            _,replies=call(protocol.SKILL_LOAD_REQ,'4i',2,0,0,10701,seq=301+page*2)
            self.assertEqual(struct.unpack_from('>i',replies[0],12)[0],0)
        saved = store.path.read_bytes()
        with patch('native_children.randbelow',return_value=9999), patch('native_inventory_store.atomic_replace',side_effect=OSError('upgrade disk failure')):
            _, failed_replies = call(protocol.SKILL_UPGRADE_REQ,'2i',10701,2,seq=401)
        failed_reply = next(packet for packet in failed_replies
                            if gifts.op(packet) == protocol.SKILL_UPGRADE_RSP)
        self.assertEqual(struct.unpack_from('>i',failed_reply,12)[0],-120008)
        self.assertIn(b'upgrade disk failure',b''.join(failed_replies))
        self.assertEqual(store.path.read_bytes(),saved)
        with patch('native_children.randbelow',return_value=9999):
            upgrade,replies = call(protocol.SKILL_UPGRADE_REQ,'2i',10701,2,seq=401)
        self.assertEqual(store.state.children['skills']['entries'],[[10702,2,0]])
        self.assertEqual(stock(1083002),150)
        self.assertEqual(store.state.wallets['silver'],400000)
        for page in store.state.children['skills']['pages'][:2]:
            self.assertEqual(page['children'][0]['combine'],[10702,0])
        saved = store.path.read_bytes()
        session.handle_request(protocol.SKILL_UPGRADE_REQ,upgrade)
        session.handle_request(0x3e80,req)
        self.assertEqual(store.path.read_bytes(),saved)
        full, = session.handle_request(protocol.FULL_REQ,roles.partner_request(protocol.FULL_REQ,actor,b'\0'))
        _,status,used = decode(protocol.FULL_SYNC,full[12:])
        self.assertEqual((status,used),(0,len(full)-12))
        cold = case.fresh()
        case.login(cold)
        case.select(cold,role)
        self.assertEqual(cold.active[2].store.state.children,store.state.children)
        self.assertEqual(cold.profile['primary'],session.profile['primary'])


if __name__ == '__main__': unittest.main()
