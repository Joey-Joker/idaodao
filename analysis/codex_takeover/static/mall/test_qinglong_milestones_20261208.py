"""临时角色存档验证原33项发奖事务及已核实的原生领取入口。"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import native_inventory_store
import native_qinglong_milestones as rules
from native_purchase_store import transaction_lock
import qinglong_activity_protocol as wire
from static.test_career_session_integration import op


class QinglongMilestoneTests(unittest.TestCase):
    def setUp(self):
        from static.test_career_session_integration import CareerSessionTests
        self.case = CareerSessionTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.role = self.case.session.roles.roles[0]
        self.session = self.case.session
        self.case.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.now = 1796668800
        self.store.wall_clock = lambda: self.now

    def context(self, cfg=7, progress=1200):
        draft = deepcopy(self.store.state)
        draft.identity['activities'][rules.KEY] = dict(period=f'fixture_cfg{cfg}', cfg=cfg,
            starts=self.now-1000, ends=self.now+1000, progress=progress,
            claimed=[], cards={str(i):0 for i in range(1,5)}, updated=self.now-1)
        self.store._commit(draft)
        self.mall._restore()

    def request(self, progress=701, choice=1, sequence=51, actor=None):
        owner = self.mall.actor if actor is None else actor
        body = struct.pack('>ii', progress, choice)
        return struct.pack('>IIQQI', 28+len(body), wire.PROGRESS_REQUEST, sequence, owner,
                           wire.PROGRESS_REQUEST)+body

    def send(self, request):
        return self.session.handle_request(wire.PROGRESS_REQUEST, request)

    def result(self, packets):
        packet, = [p for p in packets if op(p) == wire.PROGRESS_REPLY]
        return struct.unpack_from('>ii', packet, 12)

    def counts(self, state=None):
        from native_items import NormalItem
        state = self.store.state if state is None else state
        counts = Counter()
        for item in state.items:
            counts[item.template_id, item.flags] += item.count if type(item) is NormalItem else 1
        return counts

    def test_all33_original_items_counts_bindings_and_cards_commit_without_consuming_markers(self):
        self.assertEqual(len(rules.catalog()), 33)
        requests = rules.request_catalog()
        self.assertEqual(len(requests), 33)
        for source_id, row in rules.catalog().items():
            request_id = row['native_progress_id'] if row['native_progress_id'] is not None else source_id
            self.assertIs(requests[request_id], row)
        total = 0
        for cfg in range(1,8):
            self.context(cfg)
            before = self.counts()
            expected = Counter()
            expected_cards = {str(i):0 for i in range(1,5)}
            draft = deepcopy(self.store.state)
            with transaction_lock(self.store):
                self.store.assert_current_save()
                for source, row in rules.catalog().items():
                    if row['cfg'] != cfg:continue
                    self.assertEqual(row['original_use_num'], 0)
                    for tid, amount, flags in row['items']:
                        expected[tid,flags] += amount
                    if row['card_count']:
                        expected_cards[str(row['card_type'])] += row['card_count']
                    rules.grant(self.store, draft, source, self.now)
                    total += 1
                self.store._commit(draft)
            self.assertEqual(self.counts(), before+expected)
            ledger = self.store.state.identity['activities'][rules.KEY]
            self.assertEqual(ledger['cards'], expected_cards)
            self.assertEqual(len(ledger['claimed']), sum(r['cfg']==cfg for r in rules.catalog().values()))
            self.assertEqual(json.loads(self.store.path.read_bytes())['identity']['activities'][rules.KEY], ledger)
        self.assertEqual(total, 33)

    def test_all_five_current_native_ids_commit_and_decode_with_original_choice_bit(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        self.context()
        for sequence, progress in enumerate((701,702,703,706,707), 100):
            packets = self.send(self.request(progress, sequence=sequence))
            self.assertEqual(self.result(packets), (0,1))
            for packet in packets:
                if op(packet) not in (wire.PROGRESS_REPLY,wire.EXITEM_SYNC):continue
                cpu = CPU(packet[8:])
                self.assertEqual(cpu.run(0x3cc80f0),(0,len(packet)-8))
                if op(packet) == wire.PROGRESS_REPLY:
                    self.assertEqual((cpu.read(OUTPUT+12,4),cpu.read(OUTPUT+16,4)), (progress,2))
            self.assertEqual(len(self.store.state.identity['activities'][rules.KEY]['claimed']),sequence-99)
        self.assertEqual(self.store.state.identity['activities'][rules.KEY]['cards'],{'1':1,'2':2,'3':1,'4':1})

    def test_save_failure_rolls_back_real_disk_memory_cards_and_receipt_then_retry_succeeds(self):
        self.context()
        request = self.request()
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        replace = native_inventory_store.atomic_replace
        def fail(source,target):
            if Path(target) == self.store.path:raise OSError('qinglong isolated atomic_replace failure')
            return replace(source,target)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail):
            self.assertEqual(self.result(self.send(request)),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state,state)
        self.assertEqual(self.result(self.send(request)),(0,1))
        committed = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(0,1))
        self.assertEqual(self.store.path.read_bytes(),committed)

    def test_cold_same_request_replays_and_new_request_cannot_grant_a_second_time(self):
        self.context()
        request = self.request()
        self.assertEqual(self.result(self.send(request)),(0,1))
        saved = self.store.path.read_bytes()
        items = self.counts()
        self.session = self.case.fresh()
        self.case.login(self.session)
        self.case.select(self.session,self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.store.wall_clock = lambda:self.now
        self.assertEqual(self.store.state.identity['activities'][rules.KEY],
                         json.loads(saved)['identity']['activities'][rules.KEY])
        self.assertEqual(self.store.state.identity['history'],json.loads(saved)['identity']['history'])
        # Re-entry legitimately updates the store's saved-at timestamp; the two claim requests below must not write.
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(request)),(0,1))
        self.assertEqual(self.counts(),items)
        self.assertEqual(self.result(self.send(self.request(sequence=52))),(-120008,0))
        self.assertEqual(self.counts(),items)
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_absent_period_low_progress_wrong_period_and_unknown_choice_preserve_save(self):
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertNotEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state.identity['activities'][rules.KEY]['period'],'offline_cfg7')
        self.context(progress=8)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertNotEqual(self.store.path.read_bytes(),saved)
        saved = self.store.path.read_bytes()
        for request in (self.request(704),self.request(0),self.request(choice=0),self.request(choice=2)):
            self.assertEqual(self.result(self.send(request)),(-120008,0))
            self.assertEqual(self.store.path.read_bytes(),saved)
        self.context(cfg=6)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertNotEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state.identity['activities'][rules.KEY]['cfg'],7)
        self.context()
        saved = self.store.path.read_bytes()
        self.now += 1000
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_malformed_request_wrong_owner_and_logged_out_never_mutate(self):
        self.context()
        saved = self.store.path.read_bytes()
        good = self.request()
        for request in (good[:-1],good+b'\0',self.request(actor=self.mall.actor+1)):
            self.assertEqual(self.send(request),[])
            self.assertEqual(self.store.path.read_bytes(),saved)
        other = self.case.fresh()
        self.assertEqual(other.handle_request(wire.PROGRESS_REQUEST,good),[])

    def test_card_overflow_and_full_bag_leave_no_claim_or_reward(self):
        self.context()
        draft = deepcopy(self.store.state)
        draft.identity['activities'][rules.KEY]['cards']['1'] = 2**31-1
        self.store._commit(draft)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.context()
        from dataclasses import replace
        from original_bag_layout import allocation_slots
        draft = deepcopy(self.store.state)
        # Fill every original ordinary-bag allocation slot with valid nonstackable entries.
        from native_items import NormalItem
        template = NormalItem(1801578,1,1,0,flags=1)
        domain = allocation_slots(template,draft.bag_slots)
        occupied = {item.position for item in draft.items}
        guid = self.store.inventory_guids(draft)
        for position in domain:
            if position in occupied:continue
            draft.items.append(replace(template, guid=self.store.allocate_guid(draft,guid), position=position))
            guid.add(draft.items[-1].guid)
        # Existing rewards must not have capacity in a stack either.
        limit = self.store.policies[1801578].stack_limit
        draft.items = [replace(item,count=limit) if item.template_id==1801578 else item for item in draft.items]
        self.store._commit(draft)
        self.mall._restore()
        saved = self.store.path.read_bytes()
        self.assertEqual(self.result(self.send(self.request())),(-120008,0))
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_invalid_qualification_state_is_rejected_at_persistence_boundary(self):
        self.context()
        saved = self.store.path.read_bytes()
        base = deepcopy(self.store.state)
        for key,value in (('progress',True),('claimed',[18040701,18040701]),('cfg',999),('ends',0),('cards',{'1':-1})):
            draft = deepcopy(base)
            draft.identity['activities'][rules.KEY][key] = value
            with self.assertRaises(ValueError):self.store._commit(draft)
            self.assertEqual(self.store.path.read_bytes(),saved)


if __name__ == '__main__':unittest.main()
