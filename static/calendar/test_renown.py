"""个人名望49B、真实持久化及海政奖励/周目标联动，仅临时角色。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
from native_purchase_store import PurchaseStore, PurchaseError
from native_renown import Renown
import renown_protocol as wire
import renown_state
from native_force_quick import ForceQuick
from native_weekly_calendar import WeeklyCalendar
import force_calendar_state
import force_completion_state
import actor_activity_state
import weekly_calendar_state
from static.calendar import test_force_quick as fixture


class RenownTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, fixture.ACTOR, {})
        self.service = Renown(SimpleNamespace(store=self.store))

    def test_full13_original_decoder_and_only_current_balance_changes(self):
        original = {field: (index + 1)*100 for index, field in enumerate(wire.FIELDS)}
        original.update(bFame_exceed_daily_limit=2, dwFame_level=5)
        proposed = copy.deepcopy(self.store.state)
        proposed.renown = copy.deepcopy(original)
        self.store._commit(proposed)
        self.service.initial()
        proposed = copy.deepcopy(self.store.state)
        renown_state.credit(proposed, 400)
        self.store._commit(proposed)
        packet, = self.service.poll_replies()
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), 0x48a9)
        self.assertEqual(len(packet) - 12, 49)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3c47620), (0, 49))
        offsets = list(range(0, 36, 4)) + [36, 37, 41, 45]
        for field, offset in zip(wire.FIELDS, offsets):
            value = original[field] + (400 if field == 'dwFame_cur_value' else 0)
            self.assertEqual(self.store.state.renown[field], value)
            self.assertEqual(cpu.read(OUTPUT + offset, 1 if offset == 36 else 4), value)
        self.assertEqual(self.service.poll_replies(), [])
        loaded = PurchaseStore(self.path, fixture.ACTOR, {})
        self.assertEqual(loaded.state.renown, self.store.state.renown)
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        conditions = Conditions(loaded.state,dict(career=5,level=150))
        self.assertEqual(conditions.value(catalog()['requirements']['215']),900)
        self.assertEqual(conditions.value(catalog()['requirements']['265']),5)

    def test_new_local_bank_zero_is_not_ctor_sentinel_and_migration45_never_writes(self):
        packet, = self.service.initial()
        self.assertEqual(packet[12:], bytes(49))
        self.store._commit(self.store.state)
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 45
        for field in ('renown', 'force_ordinary', 'social', 'partners', 'children', 'story_opening'):
            del doc[field]
        self.path.write_text(json.dumps(doc), encoding='utf-8'); saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, fixture.ACTOR, {})
        self.assertEqual(loaded.state.renown, renown_state.initial())
        self.assertEqual(self.path.read_bytes(), saved)

    def test_bad_fields_limit_sentinel_and_overflow_reject_before_state_change(self):
        for field, value in (('dwFame_cur_value', -1), ('dwFame_level', True), ('bFame_exceed_daily_limit', 256)):
            proposed = copy.deepcopy(self.store.state); proposed.renown[field] = value
            with self.assertRaises(PurchaseError): self.store._commit(proposed)
        for value in (0xfffffffe, 0xffffffff):
            proposed = copy.deepcopy(self.store.state); proposed.renown['dwFame_cur_value'] = value
            before = copy.deepcopy(proposed.renown)
            with self.assertRaises(ValueError): renown_state.credit(proposed, 400)
            self.assertEqual(proposed.renown, before)
        proposed = copy.deepcopy(self.store.state); proposed.renown['bFame_exceed_daily_limit'] = 1
        with self.assertRaises(ValueError): renown_state.credit(proposed, 400)

    def test_save_failure_never_publishes_proposed_renown(self):
        self.service.initial(); self.store._commit(self.store.state)
        saved = self.path.read_bytes(); proposed = copy.deepcopy(self.store.state)
        renown_state.credit(proposed, 400)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test renown write failure')):
            with self.assertRaises(OSError): self.store._commit(proposed)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.service.poll_replies(), [])


class HaizhengRewards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ForceQuickTests.setUpClass()

    def create(self, day, actor=fixture.ACTOR):
        f = fixture.ForceQuickTests(); f.setUp(); self.addCleanup(f.doCleanups)
        if actor != fixture.ACTOR:
            f.mall.store = f.store = PurchaseStore(f.path.with_name('other.json'), actor, f.policies,
                initial_items=f.store.state.items, initial_wallets={'silver': 123})
            f.mall.actor = actor
            f.service = ForceQuick(f.c, f.mall, f.role, 'a'*32, lambda *a, **k: None, clock=lambda: f.now)
        proposed = copy.deepcopy(f.store.state)
        proposed.force_calendar = force_calendar_state.initial()
        proposed.force_completion = force_completion_state.initial()
        proposed.actor_activity = actor_activity_state.initial()
        proposed.weekly_calendar = weekly_calendar_state.initial()
        proposed.wallets['bound_silver'] = 5000000  # 既有/初始化/GM正差不是奖励收入。
        proposed.renown.update(dwPrestige_cur_value=123, dwPrestige_period_value=456, dwFame_period_value=789,
                               dwFame_level=3, dwFame_exp_cur_value=222)
        f.store._commit(proposed); f.now = day + 100; f.service.initial()
        weekly = next(key for key in f.store.state.force_calendar['tasks'] if key in ('7', '8', '11', '12'))
        for sequence in range(1, 100):
            request = fixture.request(sequence, actor=actor)
            token = 'a'*32 + '.' + hashlib.sha256(request).hexdigest()
            eligible = f.service.eligible(f.store.state)
            eligible.sort(key=lambda key: hashlib.sha256((token + ':' + key + ':' +
                str(f.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if weekly in eligible[:2]:
                return f, request, weekly
        self.fail('Failed to select actual assigned Haizheng task')

    def assert_haizheng(self, f, request):
        before = copy.deepcopy(f.store.state.renown)
        packets = f.service.handle_request(0x3e80, request); f.success(packets)
        self.assertEqual(f.store.state.renown['dwFame_cur_value'], before['dwFame_cur_value'] + 400)
        for field in wire.FIELDS:
            if field != 'dwFame_cur_value': self.assertEqual(f.store.state.renown[field], before[field])
        self.assertEqual(f.store.state.wallets['bound_silver'], 6000000)
        self.assertEqual(f.store.state.weekly_calendar['statistics'], {'4158': 1, '4180': 1, '4294': 1000000})
        self.assertEqual(f.store.state.weekly_calendar['experience'], 0)
        receipt = next(iter(f.store.state.force_completion['history'].values()))
        target = next(str(row['id']) for row in receipt['tasks'] if str(row['id']) in ('7', '8', '11', '12'))
        expected_activity = {'7': 50, '8': 100, '11': 50, '12': 100}[target] + 50 + 50
        self.assertEqual(f.store.state.actor_activity['active'], expected_activity)
        packet = next(p for p in packets if fixture.opcode(p) == 0x48a9)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3c47620), (0, 49))
        self.assertEqual(cpu.read(OUTPUT + 16, 4), before['dwFame_cur_value'] + 400)
        counters = [struct.unpack('>IiI', p[12:]) for p in packets if fixture.opcode(p) == 0x1d6c]
        for row in ((4158, 0, 1), (4180, 0, 1), (4294, 0, 1000000)): self.assertIn(row, counters)
        return expected_activity

    def test_all_four_original_haizheng_quests_receive_full_renown_and_real_weekly_counters(self):
        found = set()
        for day in (fixture.THURSDAY - 3*fixture.DAY, fixture.THURSDAY + fixture.DAY):
            for offset in range(12):
                actor = fixture.ACTOR + offset
                data = SimpleNamespace(force_calendar=force_calendar_state.initial())
                tasks = force_calendar_state.prepare(data, actor, 150, day)['tasks']
                target = next(key for key in tasks if key in ('7', '8', '11', '12'))
                if target in found: continue
                f, request, key = self.create(day, actor)
                self.assertEqual(key, target); self.assert_haizheng(f, request); found.add(key)
                if len(found) == 4: break
        self.assertEqual(found, {'7', '8', '11', '12'})

    def test_real_income_and_default_haizheng_can_be_claimed_but_unassigned_dynamic_cannot(self):
        f, request, _ = self.create(fixture.THURSDAY - 3*fixture.DAY)
        expected_activity = self.assert_haizheng(f, request)
        weekly = WeeklyCalendar(f.mall, f.role, 'a'*32, lambda *a, **k: None, clock=lambda: f.now)
        def claim(goal, sequence):
            return weekly.handle_request(0x2012, struct.pack('>IIIIQIi', 32, 0x2012, 0, sequence, fixture.ACTOR, 0x2012, goal))
        packets = claim(20371, 1001)
        result = next(p for p in packets if fixture.opcode(p) == 0x2013)
        self.assertEqual(struct.unpack('>ii', result[12:]), (20371, 0))
        self.assertEqual(f.store.state.weekly_calendar['experience'], 40)
        self.assertEqual(f.store.state.actor_activity['active'], expected_activity)
        packets = claim(20631, 20631)
        result = next(p for p in packets if fixture.opcode(p) == 0x2013)
        self.assertNotEqual(struct.unpack('>ii', result[12:])[1], 0)
        before_items = sum(i.count for i in f.store.state.items if i.template_id == 18020005 and i.flags & 1)
        packets = claim(20831, 20831)
        result = next(p for p in packets if fixture.opcode(p) == 0x2013)
        self.assertEqual(struct.unpack('>ii', result[12:]), (20831, 0))
        self.assertEqual(f.store.state.weekly_calendar['experience'], 120)
        self.assertEqual(sum(i.count for i in f.store.state.items if i.template_id == 18020005 and i.flags & 1), before_items + 100)
        self.assertEqual(f.store.state.actor_activity['active'], expected_activity)
        saved = f.path.read_bytes()
        claim(20831, 20831)
        self.assertEqual(f.path.read_bytes(), saved)

    def test_replay_next_week_preserves_rewards_and_sends_current_zero_statistics(self):
        f, request, _ = self.create(fixture.THURSDAY - 3*fixture.DAY)
        self.assert_haizheng(f, request)
        wallets, renown, items = copy.deepcopy(f.store.state.wallets), copy.deepcopy(f.store.state.renown), copy.deepcopy(f.store.state.items)
        f.now += 7 * fixture.DAY
        packets = f.service.handle_request(0x3e80, request); f.success(packets)
        self.assertEqual(f.store.state.weekly_calendar['statistics'], {})
        self.assertEqual(f.store.state.wallets, wallets); self.assertEqual(f.store.state.renown, renown); self.assertEqual(f.store.state.items, items)
        counters = [struct.unpack('>IiI', p[12:]) for p in packets if fixture.opcode(p) == 0x1d6c]
        for key in (4158, 4180, 4294): self.assertIn((key, 0, 0), counters)

    def test_failed_haizheng_commit_rolls_back_renown_cash_counters_item_and_daily_round(self):
        f, request, _ = self.create(fixture.THURSDAY - 3*fixture.DAY)
        before, saved = copy.deepcopy(f.store.state), f.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test full haizheng save failure')):
            packets = f.service.handle_request(0x3e80, request)
        self.assertEqual(f.store.state, before); self.assertEqual(f.path.read_bytes(), saved)
        self.assertNotIn(0x48a9, [fixture.opcode(p) for p in packets])
        self.assert_haizheng(f, request)
        saved = f.path.read_bytes(); f.success(f.service.handle_request(0x3e80, request)); self.assertEqual(f.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
