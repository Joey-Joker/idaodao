"""照性真实双档事务、回执、冷却和故障恢复；全部角色存档位于系统临时目录。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from build_create_role_probe import cs, records_from_file
from cooldown_protocol import CooldownRow, decode_cooldown
import native_inventory_store
from native_items import NormalItem, build_update
from native_purchase_store import ItemPolicy, PurchaseStore
from native_role_face import (CHANGE_GENDER, CHANGE_GENDER_RESULT, GENDER_CHANGE_GENDERS,
                              REJECTED, RESET, RESULT, RoleFace, gender_target_available)
from native_role_protocol import decode_create_request
from native_role_store import load_roles, save_roles
from role_appearance_store import store_path


class MallView:
    """只提供RoleFace所需的库存投影；消费和保存使用真实PurchaseStore。"""
    def __init__(self, store):
        self.store, self.actor, self.nonce = store, store.actor, 'gender-test-session'

    def _restore(self):
        pass

    def snapshot_packets(self):
        return [build_update(self.store.state.items)]


class GenderChangeSuccess(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root/'offline_roles.json'
        self.actor = 0x1000000001
        captured = next(raw for mid,direction,raw in records_from_file(ROOT/'player_speed_candidate.dat')
                        if mid == 0x2f8 and direction == 1)
        model = decode_create_request(captured)['model']
        self.role = dict(actor_id=self.actor, name='照性事务', model=model.hex(), career=0, level=130,
                         map_id=100, map_x=0, map_y=0, create_time=1795700000)
        save_roles(self.path, [self.role])
        self.clock = [1795700000., 5000.]
        self.policies = {tid:ItemPolicy('normal',9999) for tid in (2490231,2490232,2491032,150300)}
        initial = [NormalItem(tid,0x700000000000001+i,2,i)
                   for i,tid in enumerate(self.policies)]
        self.store = PurchaseStore(store_path(self.root,self.actor), self.actor,
                                   self.policies, initial_items=initial,
                                   wall_clock=lambda:self.clock[0], mono_clock=lambda:self.clock[1])
        self.store._commit(deepcopy(self.store.state))
        self.mall = MallView(self.store)
        self.events, self.projections = [], []
        self.face = RoleFace(self.path, lambda *a,**kw:self.events.append((a,kw)))

    def advance(self, seconds):
        self.clock[:] = [value+seconds for value in self.clock]

    def model(self, gender=None, skin=None):
        model = bytearray.fromhex(self.role['model'])
        if gender is not None:
            struct.pack_into('>i', model, 0, gender)
        if skin is not None:
            struct.pack_into('>i', model, 44, skin)
        return bytes(model)

    def request(self, *, tick=1, item=2490231, model=None, unlocks=(), actor=None):
        if model is None:
            model = self.model((struct.unpack_from('>i',self.model())[0]+1)%3)
        body = model+struct.pack(f'>ii{len(unlocks)}i',item,len(unlocks),*unlocks)
        return struct.pack('>IIQQI',28+len(body),CHANGE_GENDER,tick,
                           self.actor if actor is None else actor,CHANGE_GENDER)+body

    def count(self, tid):
        return sum(i.count for i in self.store.state.items if i.template_id == tid)

    def durable(self):
        return self.path.read_bytes(), self.store.path.read_bytes()

    def project(self, operation):
        role = self.role
        old_gender = role['model'][:8]
        packets = operation()
        self.assertIs(self.role,role)
        if old_gender != role['model'][:8]:
            self.assertFalse(list(self.root.glob('*.pending.json')))
            self.assertEqual(load_roles(self.path)[0]['model'],role['model'])
            self.projections.append(dict(role))
        return packets

    def send(self, raw, **kwargs):
        return self.project(lambda:self.face.handle_gender(raw,self.role,self.mall,**kwargs))

    def poll(self):
        return self.project(lambda:self.face.poll(self.role,self.mall))

    def result(self, packets):
        packet = next(p for p in packets if int.from_bytes(p[4:8],'big') == CHANGE_GENDER_RESULT)
        self.assertEqual(int.from_bytes(packet[:4],'big'),len(packet))
        actor, old, error = struct.unpack_from('>Qii',packet,12)
        self.assertEqual(actor,self.actor)
        return old, error, packet[28:]

    def cooldown(self, packets):
        packet = next(p for p in packets if int.from_bytes(p[4:8],'big') == 0x4269)
        actor, rows = decode_cooldown(packet)
        self.assertIsNone(actor)
        return rows

    def reload_store(self):
        self.store = PurchaseStore(self.store.path,self.actor,self.policies,
                                   wall_clock=lambda:self.clock[0],mono_clock=lambda:self.clock[1])
        self.mall = MallView(self.store)
        self.face = RoleFace(self.path,lambda *a,**kw:self.events.append((a,kw)))

    def test_each_cost_commits_and_replays_without_consuming_or_extending_cd(self):
        for tick,tid,duration in ((1,2490231,1800000),(2,2490232,200)):
            with self.subTest(template=tid):
                raw = self.request(tick=tick,item=tid)
                old = struct.unpack_from('>i',self.model())[0]
                before = self.count(tid)
                replies = self.send(raw)
                self.assertEqual(self.result(replies),(old,0,raw[28:-8]))
                self.assertEqual(self.count(tid),before-1)
                self.assertEqual(self.cooldown(replies),[CooldownRow(2,tid,duration,duration)])
                deadline = self.store.state.ready_at[tid]
                self.assertAlmostEqual(deadline,self.clock[1]+duration/1000)
                self.assertRegex(self.role['face_request'],r'^[0-9a-f]{64}$')
                durable = self.durable()
                projection_count = len(self.projections)
                self.advance(.05)
                repeated = self.send(raw,unavailable_reason='当前处于组队状态。')
                self.assertEqual(self.result(repeated)[0:2],(old,0))
                self.assertEqual(self.durable(),durable)
                self.assertEqual(self.store.state.ready_at[tid],deadline)
                self.assertEqual(len(self.projections),projection_count)
                self.assertEqual(self.cooldown(repeated),[CooldownRow(2,tid,duration-50,duration)])
                self.reload_store()
                self.assertEqual(self.count(tid),before-1)
                self.assertEqual(self.result(self.send(raw))[0:2],(old,0))
                self.assertAlmostEqual(self.store.state.ready_at[tid],deadline,places=5)
                self.assertEqual(len(self.projections),projection_count)
        self.assertEqual(len(self.projections),2)

    def test_older_paid_request_cannot_publish_over_a_later_edit(self):
        first = self.request()
        self.send(first)
        second = self.request(tick=2,item=2490232)
        self.send(second)
        durable, model, ready = self.durable(),self.role['model'],dict(self.store.state.ready_at)
        self.assertEqual(self.send(first),[])
        self.assertEqual((self.durable(),self.role['model'],self.store.state.ready_at),(durable,model,ready))
        self.assertEqual(len(self.projections),2)

    def test_pending_poll_preserves_original_gender_and_parent_projects_once(self):
        raw = self.request()
        old_model = self.model()
        old = struct.unpack_from('>i',old_model)[0]
        replace = native_inventory_store.atomic_replace
        def fail_inventory(src,dst):
            if Path(dst) == self.store.path:
                raise OSError('inventory replace failed after durable journal')
            return replace(src,dst)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_inventory):
            pending = self.send(raw)
            self.assertFalse(any(int.from_bytes(p[4:8],'big') == CHANGE_GENDER_RESULT for p in pending))
            self.assertEqual(self.poll(),[])
        self.assertEqual(self.model(),old_model)
        self.assertEqual(self.projections,[])
        self.assertTrue(list(self.root.glob('*.pending.json')))
        deadline = self.store.state.ready_at[2490231]
        self.advance(.1)
        replies = self.poll()
        self.assertEqual(self.result(replies),(old,0,raw[28:-8]))
        self.assertEqual(self.count(2490231),1)
        self.assertEqual(self.store.state.ready_at[2490231],deadline)
        self.assertEqual(len(self.projections),1)
        self.assertEqual(self.poll(),[])
        self.assertEqual(self.result(self.send(raw))[0:2],(old,0))
        self.assertEqual(len(self.projections),1)

    def test_cold_store_recovers_pending_and_receipt_old_gender(self):
        raw = self.request(item=2490232)
        old = struct.unpack_from('>i',self.model())[0]
        nonce = self.mall.nonce
        replace = native_inventory_store.atomic_replace
        def fail_inventory(src,dst):
            if Path(dst) == self.store.path:
                raise OSError('interrupted inventory replace')
            return replace(src,dst)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_inventory):
            self.send(raw)
        self.advance(.05)
        self.reload_store()
        self.assertEqual(self.mall.nonce,nonce)
        self.assertFalse(list(self.root.glob('*.pending.json')))
        self.assertEqual(self.count(2490232),1)
        self.assertNotEqual(load_roles(self.path)[0]['model'],self.role['model'])
        durable = self.durable()
        deadline = self.store.state.ready_at[2490232]
        self.assertEqual(self.result(self.send(raw)),(old,0,raw[28:-8]))
        self.assertEqual(self.cooldown(self.send(raw)),[CooldownRow(2,2490232,150,200)])
        self.assertEqual(self.count(2490232),1)
        self.assertEqual(self.store.state.ready_at[2490232],deadline)
        self.assertEqual(self.durable(),durable)
        self.assertEqual(len(self.projections),1)

    def test_role_file_only_drift_rejects_new_request_without_touching_inventory(self):
        raw = self.request()
        online = dict(self.role)
        cosmetic = bytearray(self.model())
        struct.pack_into('>f',cosmetic,36,.25)
        other_gender = (struct.unpack_from('>i',self.model())[0]+2)%3
        changed_roles = (dict(online,career=1), dict(online,model=cosmetic.hex()),
                         dict(online,model=self.model(other_gender).hex()))
        inventory_before = self.store.path.read_bytes()
        digest_before = self.store.persisted_sha256
        for changed in changed_roles:
            with self.subTest(career=changed['career'],body=changed['model'][:8]):
                save_roles(self.path,[changed])
                self.assertEqual(self.store.path.read_bytes(),inventory_before)
                self.assertEqual(self.store.persisted_sha256,digest_before)
                before = self.durable()
                replies = self.send(raw)
                self.assertEqual(self.result(replies)[1],REJECTED)
                self.assertTrue(any('重新登录'.encode() in packet for packet in replies))
                self.assertEqual(self.durable(),before)
                self.assertEqual(self.role,online)
                self.assertEqual(self.count(2490231),2)
                self.assertEqual(self.store.state.ready_at,{})
                self.assertEqual(self.store.state.receipts,{})
                self.assertEqual(self.projections,[])
                self.assertFalse(list(self.root.glob('*.pending.json')))

    def test_failure_before_journal_leaves_both_files_and_state_unchanged(self):
        raw = self.request()
        before = self.durable()
        replace = native_inventory_store.atomic_replace
        def fail_journal(src,dst):
            if Path(dst).name.endswith('.pending.json'):
                raise OSError('cannot publish journal')
            return replace(src,dst)
        with patch.object(native_inventory_store,'atomic_replace',side_effect=fail_journal):
            self.assertEqual(self.result(self.send(raw))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        self.assertEqual(self.count(2490231),2)
        self.assertEqual(self.store.state.ready_at,{})
        self.assertEqual(self.store.state.receipts,{})
        self.assertFalse(list(self.root.glob('*.pending.json')))
        self.assertEqual(self.projections,[])
        self.assertEqual(self.result(self.send(raw))[1],0)

    def test_skin_unlock_material_model_pill_and_cd_commit_together(self):
        target = self.model((struct.unpack_from('>i',self.model())[0]+1)%3,skin=409)
        before = self.durable()
        self.assertEqual(self.result(self.send(self.request(model=target)))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        raw = self.request(tick=2,model=target,unlocks=(1,))
        self.assertEqual(self.result(self.send(raw))[1],0)
        self.assertEqual((self.count(2490231),self.count(2491032)),(1,1))
        self.assertEqual(self.store.state.appearance_unlocks,[1])
        self.reload_store()
        self.assertEqual(self.store.state.appearance_unlocks,[1])
        self.assertEqual(load_roles(self.path)[0]['model'],target.hex())
        durable = self.durable()
        self.send(raw)
        self.assertEqual(self.durable(),durable)
        self.assertEqual(self.count(2491032),1)

    def test_unknown_unlock_or_missing_material_does_not_partially_consume(self):
        before = self.durable()
        self.assertEqual(self.result(self.send(self.request(unlocks=(1,999999))))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        draft = deepcopy(self.store.state)
        draft.items = [i for i in draft.items if i.template_id != 2491032]
        self.store._commit(draft)
        before = self.durable()
        self.assertEqual(self.result(self.send(self.request(unlocks=(1,))))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        self.assertEqual(self.count(2490231),2)
        self.assertEqual(self.store.state.appearance_unlocks,[])

    def test_same_body_whitelist_and_server_restriction_reject_before_consuming(self):
        before = self.durable()
        self.assertEqual(self.result(self.send(self.request(model=self.model())))[1],REJECTED)
        self.assertEqual(self.result(self.send(self.request(),unavailable_reason='请切回主门派。'))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        for career,gender,target in ((7,1,0),(10,0,2),(6,0,1),(11,0,1)):
            with self.subTest(career=career,target=target):
                self.role.update(career=career,model=self.model(gender).hex())
                save_roles(self.path,[self.role])
                before = self.durable()
                self.assertEqual(self.result(self.send(self.request(model=self.model(target))))[1],REJECTED)
                self.assertEqual(self.durable(),before)
                self.assertEqual(self.count(2490231),2)

    def test_wire_bounds_owner_and_selector_are_checked(self):
        good = self.request()
        def changed(offset,fmt,value):
            raw = bytearray(good)
            struct.pack_into(fmt,raw,offset,value)
            return bytes(raw)
        bad = [good[:-1],good+b'\0',changed(0,'>I',len(good)+1),
               changed(16,'>Q',self.actor+1),changed(24,'>I',RESET),
               changed(28+136,'>i',31),changed(len(good)-4,'>i',-1),
               changed(len(good)-4,'>i',11)]
        before = self.durable()
        for raw in bad:
            with self.subTest(raw=raw[:28].hex()):
                self.assertEqual(self.send(raw),[])
        for raw in (self.request(item=150300),self.request(model=self.model(-1)),self.request(model=self.model(3))):
            self.assertEqual(self.result(self.send(raw))[1],REJECTED)
        self.assertEqual(self.durable(),before)

    def test_cd_refuses_new_use_and_expired_cold_replay_does_not_restart_it(self):
        raw = self.request(item=2490232)
        self.send(raw)
        before = self.durable()
        again = self.request(tick=2,item=2490232)
        self.assertEqual(self.result(self.send(again))[1],REJECTED)
        self.assertEqual(self.durable(),before)
        self.advance(.3)
        self.reload_store()
        self.assertNotIn(2490232,self.store.state.ready_at)
        before = self.durable()
        replies = self.send(raw)
        self.assertEqual(self.result(replies)[1],0)
        self.assertEqual(self.cooldown(replies),[CooldownRow(2,2490232,0,200)])
        self.assertEqual(self.durable(),before)
        self.assertNotIn(2490232,self.store.state.ready_at)
        self.assertEqual(self.result(self.send(again))[1],0)
        self.assertEqual(self.count(2490232),0)

    def test_target_availability_uses_only_actual_career_and_current_model(self):
        self.assertFalse(gender_target_available(None))
        self.assertFalse(gender_target_available({'actor_id':self.actor}))
        for career in range(14):
            for gender in range(3):
                role = dict(self.role,career=career,model=self.model(gender).hex())
                self.assertEqual(gender_target_available(role),
                                 any(target != gender for target in GENDER_CHANGE_GENDERS.get(career,())))

    def test_existing_same_body_face_reset_and_its_gender_rejection_are_preserved(self):
        model = bytearray(self.model())
        struct.pack_into('>f',model,36,.25)
        def request(model,tick):
            body = bytes(model)+struct.pack('>iii',150300,0,-1)+cs(b'')
            return struct.pack('>IIQQI',len(body)+28,RESET,tick,self.actor,RESET)+body
        replies = self.face.handle(request(model,1),self.role,self.mall)
        reply = next(p for p in replies if int.from_bytes(p[4:8],'big') == RESULT)
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],0)
        self.assertEqual(self.count(150300),1)
        before = self.durable()
        gender = (struct.unpack_from('>i',model)[0]+1)%3
        struct.pack_into('>i',model,0,gender)
        replies = self.face.handle(request(model,2),self.role,self.mall)
        reply = next(p for p in replies if int.from_bytes(p[4:8],'big') == RESULT)
        self.assertEqual(struct.unpack_from('>i',reply,12)[0],REJECTED)
        self.assertEqual(self.durable(),before)

    def test_immediate_publish_updates_same_role_for_parent_projection(self):
        live_role = self.role
        raw = self.request()
        self.assertEqual(self.result(self.send(raw))[1],0)
        self.assertIs(self.role,live_role)
        self.assertEqual(live_role['model'],raw[28:-8].hex())
        self.assertEqual(self.count(2490231),1)
        self.assertEqual(load_roles(self.path)[0]['model'],self.role['model'])
        self.assertEqual(len(self.projections),1)
        self.assertEqual(self.result(self.send(raw))[1],0)
        self.assertEqual(self.count(2490231),1)
        self.assertEqual(len(self.projections),1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
