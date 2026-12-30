"""Song money gift through the original mall, use and actor detail routes."""

import copy
from datetime import datetime, timedelta, timezone
import json
import struct
import unittest
from unittest.mock import patch

from island_profit_state import BALANCE_LIMIT_NOTICE, WEEKLY_LIMIT_NOTICE
import native_inventory_store
from native_role_store import save_roles
import test_career_session_integration as session_fixture
from test_career_session_integration import op
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item


class SongMoneyGiftTests(unittest.TestCase):
    def setUp(self):
        self.fixture = session_fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.role = dict(self.fixture.session.roles.roles[0], career=5, level=90)
        self.actor = self.role['actor_id']
        self.now = datetime(2026,11,22,23,59,59,tzinfo=timezone(timedelta(hours=8))).timestamp()
        self.mono = 100.0
        self.tick = 20

    def login(self, *, level=None):
        if level is not None:
            self.role['level'] = level
        save_roles(self.fixture.root/'offline_roles.json',[self.role])
        self.session = self.fixture.fresh()
        self.fixture.login(self.session)
        self.fixture.select(self.session,self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.session.gifts.clock = lambda: self.mono

    def buy(self, count):
        self.tick += 1
        raw = checkout([(6759,count,100*count,1)],tick=self.tick,actor=self.actor)
        return self.session.handle_request(0x3a6b,raw)

    def item(self):
        return next(i for i in self.store.state.items if i.template_id==2490845)

    def original_use(self, batch=1):
        self.tick += 1
        return use_item(tick=self.tick,slot=self.item().position,actor=self.actor,batch=batch,indices=(),amounts=())

    def use(self, raw=None):
        return self.session.handle_request(0x3e80,raw or self.original_use())

    def change(self, *, balance, profit=None):
        state = copy.deepcopy(self.store.state)
        state.wallets['native_money_11']=balance
        if profit is not None:
            state.island_profit=profit
        self.store._commit(state)
        self.mall._restore()

    def test_gift_song_money_pays_the_original_bookshelf_book_shelf(self):
        from housing_legacy_bookshelf import SONG_MONEY_SLOT, SONG_SHOP, SONG_WALLET
        from test_native_market import error, group
        from test_npc_shops import req

        self.login()
        self.assertEqual(result(self.buy(5), 0x3a6c), 0)
        for _ in range(5):
            self.assertEqual(result(self.use(), 0x3e81, 13), 0)
            self.mono += 1
        self.assertEqual(self.store.state.wallets[SONG_WALLET], 50000)
        self.assertEqual(self.store.state.island_profit['weekly'], 50000)

        outgoing = self.session.handle_request(0x37de, group([SONG_SHOP], actor=self.actor))
        self.assertTrue(any(op(p) == 0x37dd and p[12] == 9 for p in outgoing))
        buy = req(2, 0, SONG_SHOP, 5400, 1, sequence=83)
        buy = buy[:16]+struct.pack('>Q', self.actor)+buy[24:]
        result_packets = self.session.handle_request(0x37de, buy)
        self.assertEqual(error(result_packets), 0)
        money, = [p for p in result_packets if op(p) == 0x6cd]
        self.assertEqual(struct.unpack_from('>Q', money, 20+8*SONG_MONEY_SLOT), (0,))
        self.session.close()
        self.login()
        book, = [item for item in self.store.state.items if item.template_id == 231001]
        self.assertEqual((book.template_id, book.count, book.flags), (231001, 1, 1))
        self.assertFalse(any(item.template_id == 2490845 for item in self.store.state.items))
        self.assertEqual(self.store.state.wallets[SONG_WALLET], 0)
        self.assertEqual(self.store.state.island_profit['total'], 50000)

    def test_original_balance_and_profit_bounds_and_monday_reset(self):
        self.login()
        self.assertEqual(self.session.profile['fight'][117],900000000)
        self.change(balance=99990000,profit=dict(total=1890000,weekly=890000,updated=int(self.now)))
        bound_before = self.store.state.wallets['bound_points']
        self.assertEqual(result(self.buy(25),0x3a6c),0)
        self.assertEqual(self.store.state.wallets['bound_points'],bound_before-2500)
        self.assertEqual((self.item().count,self.item().flags),(25,1))
        saved = self.store.path.read_bytes()
        self.assertLess(result(self.buy(1),0x3a6c),0)
        self.assertEqual(self.store.path.read_bytes(),saved)

        raw = self.original_use()
        packets = self.use(raw)
        self.assertEqual(result(packets,0x3e81,13),0)
        sync = next(p for p in packets if op(p)==0x6cd)
        self.assertEqual(struct.unpack_from('>Q',sync,20+8*11)[0],100000000)
        self.assertEqual(self.store.state.island_profit,dict(total=1900000,weekly=900000,updated=int(self.now)))
        self.assertEqual(self.item().count,24)
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.use(raw),0x3e81,13),0)
        self.assertEqual(self.store.path.read_bytes(),saved)

        self.mono+=1
        denied = self.use()
        self.assertLess(result(denied,0x3e81,13),0)
        self.assertTrue(any(BALANCE_LIMIT_NOTICE.encode() in p for p in denied))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.change(balance=99990000)
        saved = self.store.path.read_bytes()
        denied = self.use()
        self.assertLess(result(denied,0x3e81,13),0)
        self.assertTrue(any(WEEKLY_LIMIT_NOTICE.encode() in p for p in denied))
        self.assertEqual(self.store.path.read_bytes(),saved)

        self.now+=1
        self.login()
        self.assertEqual(result(self.buy(1),0x3a6c),0)
        self.assertEqual(result(self.use(),0x3e81,13),0)
        self.assertEqual(self.store.state.island_profit,dict(total=1910000,weekly=10000,updated=int(self.now)))
        self.assertEqual(self.item().count,24)
        self.login()
        self.assertEqual(self.store.state.wallets['native_money_11'],100000000)
        self.assertEqual(self.store.state.island_profit,dict(total=1910000,weekly=10000,updated=int(self.now)))
        query=struct.pack('>iiQi',3,1,self.actor,1)
        detail=next(p for p in self.session.handle_request(0xbe6,request(self.actor,0xbe6,89,query)) if op(p)==0xbe7)
        self.assertIn(struct.pack('>qqi',1910000,10000,int(self.now)),detail)

    def test_level_rule_batch_and_failed_save_leave_both_ledgers_intact(self):
        self.login(level=11)
        self.assertLess(result(self.buy(1),0x3a6c),0)
        self.login(level=40)
        self.assertLess(result(self.buy(1),0x3a6c),0)
        self.login(level=41)
        self.assertEqual(result(self.buy(2),0x3a6c),0)
        self.assertEqual(self.session.profile['fight'][117],0)
        saved = self.store.path.read_bytes()
        denied = self.use()
        self.assertTrue(any(WEEKLY_LIMIT_NOTICE.encode() in p for p in denied))
        self.assertEqual(self.store.path.read_bytes(),saved)

        legacy=json.loads(saved)
        version57_fields={
            'schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets','receipts','next_guid',
            'equipped','fashion_owned','fashion_sets','fashion_active','gm_history','shenbing','shenbing_history',
            'cultivation','cultivation_history','travel','identity','installed_bags','bag_expansion_history','skill_books',
            'shenbing_runtime','xinfa_fragments','fitting_lottery','fashion_encore','weekly_calendar','actor_experience',
            'daily_calendar','welfare','fashion_dyes','membership','monthly_welfare','gift_cooldowns','world_experience',
            'force_calendar','actor_activity','force_completion','renown','force_ordinary','social','partners','children',
            'story_opening','wardrobe_achievements',
        }
        legacy={key:value for key,value in legacy.items() if key in version57_fields}
        legacy['version']=57
        self.assertNotIn('island_profit',legacy)
        self.store.path.write_text(json.dumps(legacy),encoding='utf8')
        self.login(level=90)
        self.assertEqual(self.store.state.island_profit,{})
        saved = self.store.path.read_bytes()
        self.assertLess(result(self.use(self.original_use(batch=2)),0x3e81,13),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        raw=self.original_use()
        before=copy.deepcopy(self.store.state)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('fixture disk failure')):
            io_failed = self.use(raw)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.store.state,before)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(result(self.use(raw),0x3e81,13),0)
        self.assertEqual(self.store.state.wallets['native_money_11'],10000)
        self.assertEqual(self.store.state.island_profit['total'],10000)
        self.assertEqual(self.item().count,1)

    def test_song_income_weekly_target_sync_rollback_and_replay(self):
        import time
        self.now = time.time()
        self.login()
        self.change(balance=123456)
        self.assertNotIn('4290', self.store.state.weekly_calendar['statistics'])
        self.assertEqual(result(self.buy(1), 0x3a6c), 0)
        raw = self.original_use()
        before = copy.deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture disk failure')):
            self.assertLess(result(self.use(raw), 0x3e81, 13), 0)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(result(self.use(raw), 0x3e81, 13), 0)
        self.assertEqual(self.store.state.wallets['native_money_11'], 133456)
        self.assertEqual(self.store.state.island_profit['weekly'], 10000)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4290'], 10000)
        query = request(self.actor, 0x2018, 80, struct.pack('>i', 0))
        packets = self.session.handle_request(0x2018, query)
        counters = [struct.unpack_from('>IiI', p, 12) for p in packets if op(p) == 0x1d6c]
        self.assertIn((4290, 0, 10000), counters)
        claim = request(self.actor, 0x2012, 81, struct.pack('>i', 20301))
        self.assertEqual(result(self.session.handle_request(0x2012, claim), 0x2013, 16), 0)
        self.assertEqual(self.store.state.weekly_calendar['experience'], 35)
        later = request(self.actor, 0x2012, 82, struct.pack('>i', 20302))
        self.assertLess(result(self.session.handle_request(0x2012, later), 0x2013, 16), 0)
        saved = self.store.path.read_bytes()
        self.use(raw)
        self.session.handle_request(0x2012, claim)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.session.close()
        self.login()
        self.assertEqual(self.store.state.wallets['native_money_11'], 133456)
        self.assertEqual(self.store.state.weekly_calendar['statistics']['4290'], 10000)
        self.assertIn(20301, self.store.state.weekly_calendar['claimed'])
        saved = self.store.path.read_bytes()
        self.use(raw)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_song_income_weekly_counter_limit_and_reset_preserve_money(self):
        import time
        from calendar_statistic_protocol import weekly_statistic_packets
        from weekly_calendar_events import prepare
        from weekly_calendar_state import MAX_COUNTER, initial
        self.now = time.time()
        self.login()
        self.assertEqual(result(self.buy(2), 0x3a6c), 0)
        for old_week in (False, True):
            state = copy.deepcopy(self.store.state)
            if old_week:
                state.weekly_calendar = initial()
            prepare(state, 90, self.now - 7 * 86400 if old_week else self.now)
            state.weekly_calendar['statistics']['4290'] = MAX_COUNTER - 5000
            self.store._commit(state)
            before = self.store.state.wallets.get('native_money_11', 0)
            self.assertEqual(result(self.use(), 0x3e81, 13), 0)
            self.assertEqual(self.store.state.wallets['native_money_11'], before + 10000)
            expected = 10000 if old_week else MAX_COUNTER
            self.assertEqual(self.store.state.weekly_calendar['statistics']['4290'], expected)
            self.mono += 1
        counters = [struct.unpack_from('>IiI', p, 12) for p in weekly_statistic_packets({})]
        self.assertIn((4290, 0, 0), counters)
