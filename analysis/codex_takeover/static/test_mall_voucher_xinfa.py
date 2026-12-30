"""Dunwu shop exchange and the exact level-20 fragment data from all 38 gifts."""
import copy
import json
from pathlib import Path
import re
import struct
import unittest
from unittest.mock import patch

from native_items import NormalItem
from native_role_store import save_roles
from test_career_session_integration import CareerSessionTests as SessionFixture
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
import test_native_market as market_fixture
from xinfa_fragment_item import _catalog as fragment_attributes


class DunwuExchangeTests(unittest.TestCase):
    def test_all_original_gifts_trade_open_mount_and_survive_reload(self):
        resources = Path(__file__).parent / 'mall/voucher_shopitem_original_rows_20261118.json'
        rows = [row for row in json.loads(resources.read_bytes())['matched'] if row['dwShopIDArray'] == [4287]]
        self.assertEqual(len(rows), 38)
        source = json.loads((Path(__file__).parent/'gifts/item_gift_rows.json').read_bytes())['items']

        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=200)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets['points'] = 100000
        state.cultivation['xinfa'] = dict(bag={str(i):dict(id=heart,exp=0,level=10,cycle=1,primary=[0]*8)
                                               for i,heart in enumerate((401,402,504))},
                                          pages={'0':{'0':0,'1':1,'2':2}}, page=0, page_names=['心法一'])
        state.items = [NormalItem(1801578, state.next_guid, 1470, 0, flags=1),
                       NormalItem(1801609, state.next_guid+1, 3700, 1, flags=1)]
        state.next_guid += 2
        mall.store._commit(state)
        mall._restore()

        flow = 100
        def call(mid, body):
            nonlocal flow
            flow += 1
            return session.handle_request(mid, request(actor, mid, flow, body))

        def use_request(tid):
            nonlocal flow
            flow += 1
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            return use_item(tick=flow, actor=actor, slot=item.position, indices=(), amounts=())

        buy = checkout([(10651, 1, 28800, 0)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, buy), 0x3a6c), 0)
        self.assertEqual(result(session.handle_request(0x3e80, use_request(2491279)), 0x3e81, 13), 0)
        call(0x37de, struct.pack('>BQI', 1, 0, 4278))
        self.assertEqual(market_fixture.error(call(0x37de, struct.pack('>BQIiI', 2, 0, 4278, 17185, 100))), 0)
        self.assertFalse(any(i.template_id == 1801578 for i in mall.store.state.items))
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801609), 3800)
        call(0x37de, struct.pack('>BQI', 1, 0, 4287))
        self.assertEqual({s.shelf_id for s in session.market.stocks(4287)}, {r['dwID'] for r in rows})

        slots = {450023001:0, 450023002:2, 450023003:4, 450023004:3, 450023005:1, 450023006:5}
        primes = {int(row['nItemID']):attr for attr,row in fragment_attributes()['prime'].items() if int(row['nLevel'])==20}
        for index, row in enumerate(rows):
            shelf, gift = row['dwID'], row['dwItemID']
            with self.subTest(gift=gift):
                self.assertEqual(market_fixture.error(call(0x37de, struct.pack('>BQIiI', 2, 0, 4287, shelf, 1))), 0)
                use = use_request(gift)
                if index == 0:
                    saved = mall.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                        io_failed = session.handle_request(0x3e80, use)
                        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                        self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(result(session.handle_request(0x3e80, use), 0x3e81, 13), 0)
                self.assertFalse(any(i.template_id == gift for i in mall.store.state.items))
                saved = mall.store.path.read_bytes()
                self.assertEqual(result(session.handle_request(0x3e80, use), 0x3e81, 13), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                template, level, count, bound, skill, *sub = map(int,re.findall(r'\d+', source[str(gift)]['other_effect']))
                self.assertEqual((level,count,bound), (20,1,1))
                item = next(i for i in mall.store.state.items if i.template_id == template)
                self.assertEqual((item.flags, item.subtype, item.count), (1,13,1))
                self.assertEqual(item.xinfa_fragment, dict(exp=0, prime_attr_id=primes[template],
                                                         sub_attr_ids=sub, teji_attr_ids=[skill]))
                self.assertEqual(result(call(0x4360, struct.pack('>i', item.position)), 0x4361, 20), 0)
                collectible = next(i for i in mall.store.state.xinfa_fragments if i.guid == item.guid)
                slot = slots[template]
                self.assertEqual(result(call(0x4362, struct.pack('>ii', slot,collectible.position)), 0x4363, 20), 0)
                self.assertEqual(mall.store.state.cultivation['xinfa']['canpian']['pages'][0][slot], collectible.position)
        self.assertFalse(any(i.template_id==1801609 for i in mall.store.state.items))
        self.assertEqual(len(mall.store.state.xinfa_fragments),38)

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.xinfa_fragments, mall.store.state.xinfa_fragments)
        self.assertEqual(restored.cultivation['xinfa'], mall.store.state.cultivation['xinfa'])
