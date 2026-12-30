"""当前离线行侠契约：临时存档、真实请求路由和原子提交边界。"""
import copy
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import partner_gameplay
import partner_protocol as protocol
import partner_state
from native_items import NormalItem
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, PurchaseStore
from original_bag_layout import allocation_slots

ACTOR = 0x100000010001
NOW = 1795690000
POLICIES = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in
            (3330300, 3330601, 3330602, 3330603, 3330897, 3330643, 3330644, 2100207, 1001305)}


class PartnerDispatchRegressionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'partner-dispatch.json'
        self.now = NOW
        self.sequence = 0
        self.store, self.service = self.load()
        draft = copy.deepcopy(self.store.state)
        draft.partners['owned'] = {str(pid): partner_state.new_partner() for pid in (1, 2)}
        for progression in draft.partners['owned'].values():
            progression['level'] = 60
        self.store._commit(draft)

    def load(self):
        store = PurchaseStore(self.path, ACTOR, POLICIES,
            initial_items=[NormalItem(3330300, 1, 20, 0, flags=0),
                           NormalItem(3330300, 2, 20, 1, flags=1)],
            initial_wallets={'bound_points': 2000, 'bound_silver': 100},
            wall_clock=lambda: self.now, mono_clock=lambda: 100)
        mall = SimpleNamespace(store=store, _restore=lambda: None, snapshot_packets=lambda: [])
        service = NativePartners(mall, dict(actor_id=ACTOR, level=110), lambda *a, **k: None)
        return store, service

    def raw(self, mid, *values):
        self.sequence += 1
        fmt = '>iiB' if mid == protocol.DISPATCH_REQ else '>i' if mid == protocol.INFIGHT_REQ else '>ii'
        body = struct.pack(fmt, *values)
        return struct.pack('>IIQQI', 28+len(body), mid, self.sequence, ACTOR, mid) + body

    def send(self, raw, service=None):
        mid = struct.unpack_from('>I', raw, 4)[0]
        packets = (self.service if service is None else service).handle_request(mid, raw)
        reply = next(packet for packet in packets if struct.unpack_from('>I', packet, 4)[0] == mid+1)
        return struct.unpack_from('>i', reply, 12)[0]

    def count(self, tid, store=None):
        state = (self.store if store is None else store).state
        return sum(item.count for item in state.items if item.template_id == tid)

    def start(self, did=1001, pid=1, points=0):
        raw = self.raw(protocol.DISPATCH_REQ, pid, did, points)
        self.assertEqual(self.send(raw), 0)
        return raw

    def saved(self):
        return copy.deepcopy(self.store.state), self.path.read_bytes()

    def unchanged(self, before):
        state, saved = before
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_exact_ready_boundary_reconnect_and_old_claim_replay_during_next_trip(self):
        started = self.start()
        ready = self.store.state.partners['dispatches']['1001']['ready_at']
        self.assertEqual(ready, NOW+3600)
        self.assertEqual([(item.flags,item.count) for item in self.store.state.items], [(0,20),(1,19)])
        self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[0],9)
        claim = self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)
        self.now = ready-1
        before = self.saved()
        self.assertEqual(self.send(claim),-120008)
        self.unchanged(before)
        self.now = ready
        self.store,self.service = self.load()
        self.assertEqual(partner_gameplay.dispatch_rows(self.store.state.partners),[(1,1001,ready,0)])
        self.assertEqual(self.send(claim),0)
        for tid in (3330601,3330602,3330603,3330897):
            self.assertEqual(self.count(tid),1)
            self.assertTrue(all(item.flags==1 for item in self.store.state.items if item.template_id==tid))
        claimed = self.saved()
        self.assertEqual(self.send(claim),0)
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)),-120008)
        self.unchanged(claimed)
        self.start()
        self.assertEqual(self.count(3330300),38)
        self.now = self.store.state.partners['dispatches']['1001']['ready_at']
        self.store,self.service = self.load()
        before = self.saved()
        # 上一趟成功原包只返回历史回执，不能领取或覆盖新一趟。
        self.assertEqual(self.send(claim),0)
        self.assertEqual(self.send(started),0)
        self.unchanged(before)
        self.assertEqual(self.store.state.partners['dispatches']['1001']['claimed'],0)
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)),0)
        self.assertEqual(self.count(3330601),2)
        self.assertEqual(self.load()[0].state,self.store.state)

    def test_overdue_unclaimed_stays_busy_across_midnight_and_deployment_change(self):
        self.now = ((NOW+28800)//86400+1)*86400-28800-60
        self.start()
        ready = self.store.state.partners['dispatches']['1001']['ready_at']
        self.now = ready+86400
        self.store,self.service = self.load()
        self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[0],10)
        before = self.saved()
        for raw in (self.raw(protocol.DISPATCH_REQ,1,3001,0),
                    self.raw(protocol.DISPATCH_REQ,2,1001,0),
                    self.raw(protocol.INFIGHT_REQ,1)):
            self.assertEqual(self.send(raw),-120008)
            self.unchanged(before)
        self.assertEqual(self.send(self.raw(protocol.INFIGHT_REQ,2)),0)
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)),0)
        self.assertEqual(self.store.state.partners['infight'],2)
        self.assertEqual(self.send(self.raw(protocol.INFIGHT_REQ,1)),0)
        before = self.saved()
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REQ,1,1001,0)),-120008)
        self.unchanged(before)
        self.assertEqual(self.send(self.raw(protocol.INFIGHT_REQ,2)),0)
        self.start()
        self.assertEqual(self.load()[0].state.partners,self.store.state.partners)

    def test_dispatch_save_failure_rolls_back_each_cost_mode_then_same_request_retries(self):
        for pid,did,points in ((1,1001,0),(2,3001,1)):
            with self.subTest(points=points):
                raw = self.raw(protocol.DISPATCH_REQ,pid,did,points)
                before = self.saved()
                with patch('native_inventory_store.atomic_replace',side_effect=OSError('dispatch disk full')) as replace:
                    self.assertEqual(self.send(raw),-120008)
                    self.assertEqual(replace.call_count,1)
                self.unchanged(before)
                self.assertEqual(self.load()[0].state,before[0])
                self.assertNotIn(hashlib.sha256(raw).hexdigest(),self.store.state.partners['operations'])
                self.assertEqual(self.send(raw),0)
                self.assertEqual(self.count(3330300),39)
                self.assertEqual(self.store.state.wallets['bound_points'],1800 if points else 2000)
                committed = self.saved()
                self.assertEqual(self.send(raw),0)
                self.unchanged(committed)

    def test_claim_save_failure_rolls_back_items_silver_receipt_and_achievement(self):
        self.start(3001)
        self.now += 3600
        raw = self.raw(protocol.DISPATCH_REWARD_REQ,1,3001)
        before = self.saved()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('claim disk full')) as replace:
            self.assertEqual(self.send(raw),-120008)
            self.assertEqual(replace.call_count,1)
        self.unchanged(before)
        self.assertEqual(self.load()[0].state,before[0])
        self.assertEqual(self.count(3330897),0)
        self.assertEqual(self.store.state.wallets['bound_silver'],100)
        self.assertNotIn(hashlib.sha256(raw).hexdigest(),self.store.state.partners['operations'])
        self.assertEqual(self.send(raw),0)
        self.assertEqual(self.count(3330897),1)
        self.assertEqual(self.store.state.wallets['bound_silver'],12100)
        self.assertEqual(self.store.state.partners['dispatches']['3001']['claimed'],1)
        self.assertNotEqual(self.store.state.achievements,before[0].achievements)
        self.store,self.service = self.load()
        committed = self.saved()
        self.assertEqual(self.send(raw),0)
        self.unchanged(committed)

    def test_partial_reward_bag_failure_keeps_pending_trip_and_can_retry(self):
        self.start()
        self.now += 3600
        draft = copy.deepcopy(self.store.state)
        slots = list(allocation_slots(NormalItem(3330300,1,1,0),draft.bag_slots))
        occupied = {item.position for item in draft.items}
        for position in slots[:-1]:
            if position not in occupied:
                draft.items.append(NormalItem(3330300,1000+position,9999,position,flags=1))
        self.store._commit(draft)
        before = self.saved()
        raw = self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)
        # 一格足够投放第一件，第二件失败仍必须全部回滚。
        self.assertEqual(self.send(raw),-120008)
        self.unchanged(before)
        for tid in (3330601,3330602,3330603,3330897):
            self.assertEqual(self.count(tid),0)
        self.assertEqual(self.load()[0].state,before[0])
        draft = copy.deepcopy(self.store.state)
        draft.items = [item for item in draft.items if item.position not in slots[-4:]]
        self.store._commit(draft)
        self.assertEqual(self.send(raw),0)
        for tid in (3330601,3330602,3330603,3330897):
            self.assertEqual(self.count(tid),1)

    def test_current_save_check_precedes_dispatch_claim_and_success_receipt_replay(self):
        started = self.start()
        stale = self.saved()[0]
        other,other_service = self.load()
        changed = copy.deepcopy(other.state)
        changed.wallets['bound_points'] += 1
        other._commit(changed)
        disk = self.path.read_bytes()
        self.now += 3600
        for raw in (started,self.raw(protocol.DISPATCH_REQ,2,3001,0),
                    self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)):
            self.assertEqual(self.send(raw),-120008)
            self.assertEqual(self.store.state,stale)
            self.assertEqual(self.path.read_bytes(),disk)
        claim = self.raw(protocol.DISPATCH_REWARD_REQ,1,1001)
        self.assertEqual(self.send(claim,other_service),0)
        self.store,self.service = other,other_service
        third,_ = self.load()
        changed = copy.deepcopy(third.state)
        changed.wallets['bound_points'] += 1
        third._commit(changed)
        stale = copy.deepcopy(other.state)
        disk = self.path.read_bytes()
        self.assertEqual(self.send(claim),-120008)
        self.assertEqual(self.store.state,stale)
        self.assertEqual(self.path.read_bytes(),disk)
        self.store,self.service = self.load()
        committed = self.saved()
        self.assertEqual(self.send(claim),0)
        self.unchanged(committed)

    def test_module_count_uses_dispatch_receipts_after_claim_overwrite_and_midnight(self):
        self.now = (NOW+28800)//86400*86400-28800+3600
        for remaining in (15,10,5,0):
            self.start(4001)
            self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[3],remaining)
            self.now += 3600
            self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,1,4001)),0)
            self.store,self.service = self.load()
            self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[3],remaining)
        before = self.saved()
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REQ,1,4001,0)),-120008)
        self.unchanged(before)
        self.now = ((self.now+28800)//86400+1)*86400-28800
        self.store,self.service = self.load()
        self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[3],20)
        self.start(4001)
        self.assertEqual(partner_gameplay.module_remaining(self.store.state.partners,self.now)[3],15)
        self.assertEqual(self.count(3330300),35)
        self.assertEqual(self.count(3330643),4)

    def test_voyage_rewards_are_bound_and_wrong_partner_cannot_claim(self):
        self.start(5001)
        self.now += 3600
        before = self.saved()
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,2,5001)),-120008)
        self.unchanged(before)
        self.assertEqual(self.send(self.raw(protocol.DISPATCH_REWARD_REQ,1,5001)),0)
        for tid,count in ((2100207,9),(1001305,1),(3330897,1)):
            self.assertEqual(self.count(tid),count)
            self.assertTrue(all(item.flags==1 for item in self.store.state.items if item.template_id==tid))
        self.assertEqual(self.store.state.wallets['bound_silver'],100)
        self.assertEqual(self.load()[0].state,self.store.state)


if __name__ == '__main__':
    unittest.main()
