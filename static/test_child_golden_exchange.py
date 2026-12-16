"""Native mall payment, fragment exchange, learning, and golden passive equipment."""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import child_protocol
from child_skill_books import ALREADY_LEARNED, GOLDEN_SHOP, NEEDS_CHILD, golden_exchange
from native_children import POCKET_MONEY, TRUST_POWER
from native_purchase_store import Offer
from native_role_store import save_roles
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_mall_voucher_exchange as voucher
from static import test_native_gifts as gifts
from static import test_native_mall as mall
from static import test_native_market as market
from static.companions.test_child_protocol import OUTPUT, child, decode
from static.mall.emulate_empty_actor import CPU


class GoldenChildExchangeTests(unittest.TestCase):
    def test_paid_fragments_exchange_learning_native_passives_and_relogin(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0],career=5,level=160)
        save_roles(case.root/'offline_roles.json',[role])
        actor = role['actor_id']

        def enter():
            session=case.fresh()
            case.login(session)
            case.select(session,role)
            return session,session.active[2].store

        session,store=enter()
        stock=pity_wire.stock
        products=(10097,10100,10214,10400,9676)
        costs=(1800,1500,1800,1500,800)
        before=store.state.wallets['bound_points']
        order=mall.request([(pid,1,price,1) for pid,price in zip(products,costs,strict=True)],actor=actor)
        ack=next(p for p in session.handle_request(0x3a6b,order) if roles.op(p)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        self.assertEqual(store.state.wallets['bound_points'],before-sum(costs))
        self.assertEqual([stock(store.state)[tid] for tid in range(1084401,1084407)],[1,1,1,1,1,0])
        wallets_after_mall=dict(store.state.wallets)

        shop=golden_exchange()
        opened,=session.handle_request(0x37de,exchange.request(actor,1,GOLDEN_SHOP))
        self.assertEqual(struct.unpack_from('>BQIi',opened,12),(1,0,GOLDEN_SHOP,0))
        self.assertEqual(struct.unpack_from('>I',opened,43)[0],6)
        self.assertEqual(CPU(opened[13:]).run(0x3a64010),(0,len(opened)-13))
        request=exchange.request(actor,2,GOLDEN_SHOP,shelf=8506,sequence=700)
        saved=store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37de,request)),0)
        self.assertEqual(store.path.read_bytes(),saved)
        proposed=deepcopy(store.state)
        for tid in range(1084401,1084407):
            quantity=200-stock(store.state)[tid]
            store._deliver(proposed,Offer(f'fixture.gold.child.{tid}',tid,quantity,'points',0,1),1)
        store._commit(proposed)
        session.active[2]._restore()
        saved=store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('gold exchange write failed')):
            with self.assertRaisesRegex(OSError,'gold exchange write failed'):
                session.handle_request(0x37de,request)
        self.assertEqual(store.path.read_bytes(),saved)
        for seq,(key,shelf) in enumerate(shop['shelves'].items(),710):
            order=exchange.request(actor,2,GOLDEN_SHOP,shelf=int(key),sequence=seq)
            replies=session.handle_request(0x37de,order)
            self.assertEqual(market.error(replies),0)
            ack=next(p for p in replies if roles.op(p)==0x37dd and p[12]==2)
            self.assertEqual(CPU(ack[13:]).run(0x3a64820),(0,len(ack)-13))
            book=next(i for i in store.state.items if i.template_id==shelf['item_id'])
            self.assertEqual((book.count,book.flags&1),(1,1))
            self.assertEqual(stock(store.state)[shelf['item_id']+1000],0)
            saved=store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37de,order)),0)
            self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(store.state.wallets,wallets_after_mall)

        def use(book,seq):
            item=next(i for i in store.state.items if i.template_id==book)
            return gifts.request(seq,item.position,actor)

        def gift_result(packets):
            return struct.unpack_from('>i',next(p for p in packets if roles.op(p)==0x3e81),13)[0]

        first=use(1083401,731)
        packets=session.handle_request(0x3e80,first)
        self.assertEqual(gift_result(packets),-120008)
        self.assertTrue(any(NEEDS_CHILD.encode() in p for p in packets))
        self.assertEqual(store.path.read_bytes(),saved)
        proposed=deepcopy(store.state)
        owner=child()
        owner['passive_slots']=[1]*5
        owner['powers'][TRUST_POWER]=[99,400]
        proposed.children['children']=[owner]
        store._deliver(proposed,Offer('fixture.golden.duplicate',1083401,1,'points',0,1),1)
        store._deliver(proposed,Offer('fixture.golden.trust',POCKET_MONEY,6,'points',0,1),1)
        store._commit(proposed)
        session.active[2]._restore()
        saved=store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('gold learning write failed')):
            io_failed = session.handle_request(0x3e80,first)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(store.path.read_bytes(),saved)
        entries=[]
        for i,tid in enumerate(range(1083401,1083407)):
            skill=40101+100*i
            raw=use(tid,731+i)
            packets=session.handle_request(0x3e80,raw)
            self.assertEqual(gift_result(packets),0)
            entries.append([skill,0,0])
            collect=(i+1)*39
            for mid,value in ((child_protocol.SKILL_LEARN_SYNC,skill),(child_protocol.SKILL_COLLECTION_SYNC,collect)):
                packet=next(p for p in packets if roles.op(p)==mid)
                cpu,error,length=decode(mid,packet[12:])
                self.assertEqual((error,length,cpu.read(OUTPUT,4)),(0,4,value))
            self.assertEqual(store.state.children['skills']['entries'],entries)
        saved=store.path.read_bytes()
        self.assertEqual(gift_result(session.handle_request(0x3e80,first)),0)
        duplicate=session.handle_request(0x3e80,use(1083401,740))
        self.assertEqual(gift_result(duplicate),-120008)
        self.assertTrue(any(ALREADY_LEARNED.encode() in p for p in duplicate))
        self.assertEqual(store.path.read_bytes(),saved)

        command_sequence=1000
        def child_command(mid,reply,body):
            nonlocal command_sequence
            command_sequence+=1
            raw=voucher.request(actor,mid,command_sequence,body)
            packets=session.handle_request(mid,raw)
            return struct.unpack_from('>i',next(p for p in packets if roles.op(p)==reply),12)[0]

        no_practice_primary=list(session.profile['primary'])
        self.assertEqual(child_command(child_protocol.PRACTICE_REQ,child_protocol.PRACTICE_RSP,
                                      struct.pack('>i',owner['index'])),0)
        inactive_ratio_primary=list(session.profile['primary'])
        self.assertEqual([a-b for a,b in zip(inactive_ratio_primary,no_practice_primary,strict=True)],
                         [20,20,20,20,20,0])
        self.assertEqual(child_command(child_protocol.SKILL_LOAD_REQ,child_protocol.SKILL_LOAD_RSP,
                                      struct.pack('>4i',owner['index'],1,0,40101)),0)
        self.assertEqual([a-b for a,b in zip(session.profile['primary'],inactive_ratio_primary,strict=True)],
                         [2,2,2,2,2,0])
        self.assertEqual(child_command(child_protocol.SKILL_UNLOAD_REQ,child_protocol.SKILL_UNLOAD_RSP,
                                       struct.pack('>3i',owner['index'],1,0)),0)
        self.assertEqual(session.profile['primary'],inactive_ratio_primary)
        expected=(
            (40201,{5:376,10:376,38:188,127:3,128:1},[0]*6),
            (40301,{2:80,3:80,7:277,8:277,37:130},[0]*6),
            (40401,{0:3290,127:3,128:1},[0,0,0,0,0,1570]),
            (40501,{2:117,3:117,7:188,8:188,39:94},[0]*6),
            (40601,{127:3,128:1},[118,118,118,118,118,0]),
        )
        for slot,(skill,fight,primary) in enumerate(expected):
            before_fight=list(session.profile['fight'])
            before_primary=list(session.profile['primary'])
            self.assertEqual(child_command(child_protocol.SKILL_LOAD_REQ,child_protocol.SKILL_LOAD_RSP,
                                          struct.pack('>4i',owner['index'],1,slot,skill)),0)
            for attr,delta in fight.items():
                self.assertEqual(session.profile['fight'][attr]-before_fight[attr],delta,(skill,attr))
            self.assertEqual([a-b for a,b in zip(session.profile['primary'],before_primary,strict=True)],primary)
        self.assertEqual(child_command(child_protocol.SKILL_LOAD_REQ,child_protocol.SKILL_LOAD_RSP,
                                      struct.pack('>4i',owner['index'],1,0,40101)),0)
        starting_primary=list(session.profile['primary'])
        money=next(i for i in store.state.items if i.template_id==POCKET_MONEY)
        for step,percent in enumerate((23,23,24,24,24,25),1):
            raw=voucher.request(actor,child_protocol.RAISE_REQ,750+step,
                                struct.pack('>3i',owner['index'],2,money.position))
            packets=session.handle_request(child_protocol.RAISE_REQ,raw)
            self.assertEqual(voucher.result(packets,child_protocol.RAISE_RSP),0)
            self.assertEqual(store.state.children['children'][0]['powers'][TRUST_POWER][0],99+20*step)
            delta=[value*percent//100-value*22//100 for value in owner['prime'][:5]]
            self.assertEqual([a-b for a,b in zip(session.profile['primary'],starting_primary,strict=True)],
                             [*delta,0])
            saved=store.path.read_bytes()
            self.assertEqual(voucher.result(session.handle_request(child_protocol.RAISE_REQ,raw),
                                            child_protocol.RAISE_RSP),0)
            self.assertEqual(store.path.read_bytes(),saved)
        final_fight=session.profile['fight']
        final_primary=session.profile['primary']
        session,store=enter()
        self.assertEqual(session.profile['fight'],final_fight)
        self.assertEqual(session.profile['primary'],final_primary)
        packet,=session.handle_request(child_protocol.FULL_REQ,
                                      roles.partner_request(child_protocol.FULL_REQ,actor,b'\0'))
        cpu,error,length=decode(child_protocol.FULL_SYNC,packet[12:])
        self.assertEqual((error,length),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+0x547d,4),234)
        self.assertEqual(cpu.read(OUTPUT+0x5481,4),6)
        self.assertEqual([cpu.read(OUTPUT+0x5485+9*i,4) for i in range(6)],[entry[0] for entry in entries])
