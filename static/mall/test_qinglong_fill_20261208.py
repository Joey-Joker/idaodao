"""临时角色验证青龙七期补进度、扣令与里程碑事务衔接。"""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import native_inventory_store
from native_purchase_store import Offer
import native_qinglong_milestones as rules
import qinglong_activity_protocol as wire
from static.mall.test_qinglong_milestones_20261208 import QinglongMilestoneTests
from static.test_career_session_integration import op


class QinglongFillTests(unittest.TestCase):
    setUp = QinglongMilestoneTests.setUp
    context = QinglongMilestoneTests.context
    counts = QinglongMilestoneTests.counts

    def request(self, amount, sequence=301, actor=None):
        owner = self.mall.actor if actor is None else actor
        body = struct.pack('>i',amount)
        return struct.pack('>IIQQI',28+len(body),wire.FILL_REQUEST,sequence,owner,wire.FILL_REQUEST)+body

    def send(self, request):
        return self.session.handle_request(wire.FILL_REQUEST,request)

    def result(self, packets):
        packet, = [p for p in packets if op(p)==wire.FILL_REPLY]
        return struct.unpack_from('>ii',packet,12)

    def tickets(self, count, flags=1, expires=0):
        draft = deepcopy(self.store.state)
        offer = Offer('qinglong.fill.fixture',1002385,count,'points',0,flags)
        self.store._offer(offer)
        self.store._deliver(draft,offer,1)
        if expires:
            draft.items = [replace(item,expire_time=expires) if item.template_id==1002385 and item.flags==flags else item
                           for item in draft.items]
        self.store._commit(draft)
        self.mall._restore()

    def test_all_seven_original_configs_consume_exact_ticket_and_return_new_total(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        self.assertEqual(set(rules.fill_catalog()),set(range(1,8)))
        for cfg in range(1,8):
            self.context(cfg,progress=0)
            self.tickets(1200)
            before = self.counts()
            packets = self.send(self.request(1200,sequence=300+cfg))
            self.assertEqual(self.result(packets),(0,1200))
            after = self.counts()
            self.assertEqual(before[1002385,1]-after[1002385,1],1200)
            row = self.store.state.identity['activities'][rules.KEY]
            self.assertEqual((row['progress'],row['updated'],row['claimed']),(1200,self.now,[]))
            self.assertEqual(json.loads(self.store.path.read_bytes())['identity']['activities'][rules.KEY],row)
            packet, = [p for p in packets if op(p)==wire.FILL_REPLY]
            cpu = CPU(packet[8:])
            self.assertEqual(cpu.run(0x3cc80f0),(0,len(packet)-8))
            self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,4)),(0,1200))

    def test_fill_then_all_five_native_milestones_use_earned_progress(self):
        self.context(progress=0)
        self.tickets(650)
        self.assertEqual(self.result(self.send(self.request(8))),(0,8))
        request = QinglongMilestoneTests.request(self,701,sequence=311)
        def claim(raw):
            packets = self.session.handle_request(wire.PROGRESS_REQUEST,raw)
            packet, = [p for p in packets if op(p)==wire.PROGRESS_REPLY]
            return struct.unpack_from('>ii',packet,12)
        self.assertEqual(claim(request),(-120008,0))
        self.assertEqual(self.result(self.send(self.request(642,sequence=312))),(0,650))
        for sequence,progress in enumerate((701,702,703,706,707),320):
            self.assertEqual(claim(QinglongMilestoneTests.request(self,progress,sequence=sequence)),(0,1))
        self.assertEqual(self.store.state.identity['activities'][rules.KEY]['cards'],{'1':1,'2':2,'3':1,'4':1})

    def test_all_six_archived_periods_select_fill_and_claim_independently(self):
        for cfg in range(1,7):
            source_id, reward = next((source_id,row) for source_id,row in rules.catalog().items()
                                     if row['cfg']==cfg and row['threshold']==9)
            first = QinglongMilestoneTests.request(self,source_id,sequence=410+cfg)
            result = QinglongMilestoneTests.result(self,self.session.handle_request(wire.PROGRESS_REQUEST,first))
            self.assertEqual(result,(-120008,0))
            state = self.store.state.identity['activities'][rules.KEY]
            self.assertEqual((state['cfg'],state['period'],state['progress']),(cfg,f'offline_cfg{cfg}',0))
            self.tickets(9)
            self.assertEqual(self.result(self.send(self.request(9,sequence=420+cfg))),(0,9))
            claim = QinglongMilestoneTests.request(self,source_id,sequence=430+cfg)
            self.assertEqual(QinglongMilestoneTests.result(self,self.session.handle_request(wire.PROGRESS_REQUEST,claim)),(0,1))
            self.assertEqual(self.store.state.identity['activities'][rules.KEY]['claimed'],[source_id])
        periods = self.store.state.identity['activities'][rules.KEY]['periods']
        self.assertEqual(set(periods),{str(cfg) for cfg in range(1,7)})
        for cfg in range(1,7):
            source_id = next(source for source,row in rules.catalog().items() if row['cfg']==cfg and row['threshold']==9)
            self.assertEqual(periods[str(cfg)]['progress'],9)
            self.assertEqual(periods[str(cfg)]['claimed'],[source_id])

    def test_archived_replays_never_spend_tickets_or_sync_cards_into_another_period(self):
        def claim(packet):
            return self.session.handle_request(wire.PROGRESS_REQUEST, packet)

        self.tickets(18)
        first = QinglongMilestoneTests.request(self, 1002379, sequence=501)
        self.assertEqual(QinglongMilestoneTests.result(self, claim(first)), (-120008, 0))
        payment = self.request(9, sequence=502)
        self.assertEqual(self.result(self.send(payment)), (0, 9))
        self.assertEqual(QinglongMilestoneTests.result(self, claim(first)), (0, 1))
        second = QinglongMilestoneTests.request(self, 18040201, sequence=503)
        switched = claim(second)
        self.assertEqual(QinglongMilestoneTests.result(self, switched), (-120008, 0))
        self.assertIn(wire.exchange_count(1, 0), switched)
        saved = self.store.path.read_bytes()
        with self.subTest(replay='claim'):
            packets = claim(first)
            self.assertEqual(QinglongMilestoneTests.result(self, packets), (0, 1))
            self.assertEqual([p for p in packets if op(p) == wire.EXITEM_SYNC],
                             [wire.exchange_count(kind, 0) for kind in range(1, 5)])
            self.assertEqual(self.store.path.read_bytes(), saved)
        with self.subTest(replay='payment'):
            self.assertEqual(self.result(self.send(payment)), (-120008, 0))
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(self.counts()[1002385, 1], 9)
        self.assertEqual(self.result(self.send(self.request(9, sequence=504))), (0, 9))
        self.assertEqual(QinglongMilestoneTests.result(self, claim(second)), (0, 1))
        self.assertEqual(self.counts()[1002385, 1], 0)
        self.assertEqual(self.store.state.identity['activities'][rules.KEY]['cards']['1'], 1)

    def test_real_save_failure_and_packet_failure_do_not_consume_then_same_request_retry(self):
        self.context(progress=0)
        self.tickets(9)
        request = self.request(9)
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        replace_file = native_inventory_store.atomic_replace
        def fail(source,target):
            if Path(target)==self.store.path:raise OSError('qinglong fill real save failure')
            return replace_file(source,target)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail):
            self.assertEqual(self.result(self.send(request)),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state,state)
        with patch.object(self.mall,'snapshot_packets',side_effect=ValueError('qinglong fill encode failure')):
            self.assertEqual(self.result(self.send(request)),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state,state)
        self.assertEqual(self.result(self.send(request)),(0,9))

    def test_cold_replay_and_new_sequence_charge_once_each_within_original_limit(self):
        self.context(progress=0)
        self.tickets(18)
        request = self.request(9)
        self.assertEqual(self.result(self.send(request)),(0,9))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(0,9))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session,self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda:self.now
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(0,9))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.result(self.send(self.request(9,sequence=302))),(0,18))
        self.assertEqual(self.counts()[1002385,1],0)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(0,18))
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_expired_ticket_is_excluded_and_bound_ticket_is_spent_before_unbound(self):
        self.context(progress=0)
        self.tickets(7,flags=1)
        self.tickets(7,flags=0)
        self.assertEqual(self.result(self.send(self.request(9))),(0,9))
        self.assertEqual((self.counts()[1002385,1],self.counts()[1002385,0]),(0,5))
        self.context(progress=0)
        self.tickets(20,flags=1,expires=self.now)
        saved = self.store.path.read_bytes()
        request = self.request(6,sequence=302)
        self.assertEqual(self.result(rules.handle_fill(self.session,request)),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        ledger = deepcopy(self.store.state.identity)
        self.assertEqual(self.result(self.send(request)),(-120008,0))
        # CareerSession's existing pre-dispatch expiry sweep removes expired items.
        self.assertEqual((self.counts()[1002385,1],self.counts()[1002385,0]),(0,5))
        self.assertEqual(self.store.state.identity,ledger)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_missing_inactive_backdated_insufficient_and_invalid_amount_preserve_save(self):
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request(1))),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.context(progress=0)
        self.tickets(8)
        saved = self.store.path.read_bytes()
        for amount in (0,-1,9,1201,2**31-1):
            self.assertEqual(self.result(self.send(self.request(amount))),(-120008,0))
            self.assertEqual(self.store.path.read_bytes(),saved)
        self.now += 1000
        self.assertEqual(self.result(self.send(self.request(1))),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.now -= 2001
        self.assertEqual(self.result(self.send(self.request(1))),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_original_maximum_malformed_actor_and_logged_out_never_consume(self):
        self.context(progress=1199)
        self.tickets(3)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request(2))),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.result(self.send(self.request(1))),(0,1200))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request(1,sequence=302))),(-120008,0))
        request = self.request(1)
        for raw in (request[:-1],request+b'\0',self.request(1,actor=self.mall.actor+1)):
            self.assertEqual(self.send(raw),[])
        self.assertEqual(self.store.path.read_bytes(),saved)
        other = self.case.fresh()
        self.assertEqual(other.handle_request(wire.FILL_REQUEST,request),[])

    def test_receipt_capacity_refuses_before_ticket_or_progress_write(self):
        self.context(progress=0)
        self.tickets(9)
        saved = self.store.path.read_bytes()
        with patch.object(rules,'remaining_receipt_capacity',return_value=0):
            self.assertEqual(self.result(self.send(self.request(9))),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)


if __name__=='__main__':unittest.main()
