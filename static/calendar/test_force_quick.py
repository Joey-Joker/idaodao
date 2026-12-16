"""真实分配上的减负完成、全额个人奖励、日轮与回执，只写临时角色。"""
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
from native_items import NormalItem, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, PurchaseError
from native_force_quick import ForceQuick
from native_activity_calendar import ActivityCalendar
import force_completion_state as completion
import actor_activity_state

ACTOR = 281475032260659
THURSDAY = 1794448800
DAY = 86400


def request(sequence=1, actor=ACTOR, slot=0):
    body = struct.pack('>BBHBIHHHi', 3, 2, slot, 0, 0, 1, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, sequence, actor, 0x3e80) + body


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class ForceQuickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.now = THURSDAY + 100
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(9554049, 10001, 10, 0, flags=1)], initial_wallets={'silver': 123}, wall_clock=lambda: self.now)
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR, _restore=lambda: None,
                                    snapshot_packets=lambda: [], money=lambda: response(0x6cd, bytes(8)))
        self.role = dict(actor_id=ACTOR, name='测试角色', model=bytes(264).hex(), level=150, career=5)
        self.c = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': 10009}))
        self.events = []
        self.service = ForceQuick(self.c, self.mall, self.role, 'a'*32,
            lambda name, **row: self.events.append((name, row)), clock=lambda: self.now)
        self.service.initial()

    def use(self, sequence=1):
        return self.service.handle_request(0x3e80, request(sequence))

    def receipt(self, sequence=1):
        return self.store.state.force_completion['history']['a'*32 + '.' + hashlib.sha256(request(sequence)).hexdigest()]

    def success(self, packets):
        result = next(p for p in packets if opcode(p) == 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, 9554049, 77))

    def remaining(self):
        return next(item.count for item in self.store.state.items if item.template_id == 9554049)

    def test_real_two_task_atomic_personal_rewards_daily_round_and_original_packets(self):
        original = copy.deepcopy(self.store.state)
        packets = self.use()
        self.success(packets)
        receipt = self.receipt()
        self.assertEqual(len(receipt['tasks']), 2)
        self.assertEqual(self.remaining(), 9)
        self.assertEqual((self.store.state.force_completion['rounds'], self.store.state.force_completion['count']), (1, 0))
        self.assertEqual(receipt['guild_no_recipient'], 150000)
        self.assertEqual(self.store.state.actor_activity['active'], 150)
        self.assertEqual(self.store.state.actor_activity['daily'], 150)
        self.assertEqual(self.store.state.weekly_calendar, original.weekly_calendar)
        self.assertEqual(self.store.state.actor_experience, original.actor_experience)
        self.assertEqual(self.store.state.wallets['silver'], 123)
        self.assertNotIn('family_money', self.store.state.wallets)
        rewards = [self.service.catalog['tasks'][str(row['id'])]['rewards'] for row in receipt['tasks']]
        for row in receipt['tasks']:
            self.assertIn(str(row['id']), original.force_calendar['tasks'])
            self.assertNotIn(str(row['id']), self.store.state.force_calendar['tasks'])
        for force in (1, 2, 3):
            self.assertEqual(self.store.state.wallets.get('native_force_' + str(force), 0),
                             sum(r['force_points'].get(str(force), 0) for r in rewards))
        for money_id, key in ((0, 'silver'), (1, 'bound_silver'), (6, 'native_money_6'), (9, 'tiankui'), (11, 'native_money_11')):
            self.assertEqual(self.store.state.wallets.get(key, 0), original.wallets.get(key, 0)
                             + sum(r['money'].get(str(money_id), 0) for r in rewards))
        expected = {18020010: 200}
        for reward in rewards:
            for item in reward['items']:
                expected[item['id']] = expected.get(item['id'], 0) + item['count']
        for tid, count in expected.items():
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == tid and i.flags & 1), count)
        for mid, decoder in ((0x189c, 0x3ab5310), (0x189e, 0x3ab4cd0), (0xf3d, 0x3adfe70), (0x6c3, 0x3ace3a0)):
            wire = next(p for p in packets if opcode(p) == mid)
            cpu = CPU(wire[12:])
            self.assertEqual(cpu.run(decoder), (0, len(wire) - 12))
            if mid == 0x6c3:
                q = OUTPUT + 12
                accepted = [cpu.read(q + 4 + i * 0x128, 4) for i in range(cpu.read(q, 4))]
                self.assertCountEqual(accepted, [61951, 44015])
                for row in receipt['tasks']:
                    qid = self.service.catalog['tasks'][str(row['id'])]['quest_id']
                    self.assertTrue(cpu.read(q + 0x73a4 + qid//8, 1) & (1 << (qid % 8)))

    def test_exact_retry_cold_reload_and_later_day_replay_never_grant_again(self):
        self.success(self.use())
        saved = self.path.read_bytes()
        self.success(self.use())
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = PurchaseStore(self.path, ACTOR, self.policies)
        self.mall.store = self.store = loaded
        self.service = ForceQuick(self.c, self.mall, self.role, 'a'*32, lambda *a, **k: None, clock=lambda: self.now)
        self.success(self.use())
        self.assertEqual(self.path.read_bytes(), saved)
        wallets, items = copy.deepcopy(loaded.state.wallets), copy.deepcopy(loaded.state.items)
        self.now += DAY
        self.success(self.use())
        self.assertEqual(loaded.state.items, items)
        self.assertEqual(loaded.state.wallets, wallets)
        self.assertEqual(loaded.state.force_completion['rounds'], 0)
        self.assertEqual(loaded.state.actor_activity['active'], 150)
        self.assertEqual(loaded.state.actor_activity['daily'], 0)

    def test_member_skips_unresolved_alliance_task_and_credits_family_atomically(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.social.update(alliance_id=5, family_id=999, joined_at=self.now,
            owned_family=dict(id=999, name='测试帮派', leader=ACTOR, alliance=5, logo=1, word='',
                created_at=self.now, level=1, exp=0, money=700, jade=0, health=0, member_max=150))
        self.store._commit(proposed)
        self.assertIn('4', self.store.state.force_calendar['tasks'])
        self.assertNotIn('4', self.service.eligible(self.store.state))
        before, saved = copy.deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('disk full')):
            packets = self.use()
        self.assertNotIn(0x3e84, [opcode(p) for p in packets])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        packets = self.use()
        self.success(packets)
        self.assertEqual(self.store.state.social['owned_family']['money'], 150700)
        self.assertEqual(self.receipt()['guild_no_recipient'], 0)
        self.assertFalse(any('你尚未加入帮派'.encode() in packet for packet in packets))
        self.assertEqual(self.remaining(), 9)
        saved = self.path.read_bytes()
        self.success(self.use())
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(cold.state.social['owned_family']['money'], 150700)
        self.assertEqual(cold.state.force_completion, self.store.state.force_completion)
        malformed = copy.deepcopy(cold.state)
        next(iter(malformed.force_completion['history'].values()))['guild_no_recipient'] = 1
        with self.assertRaises(PurchaseError):
            cold._commit(malformed)
        self.now += 10
        self.success(self.use(2))
        self.assertEqual(self.service.eligible(self.store.state), [])
        self.assertIn('4', self.store.state.force_calendar['tasks'])
        self.now += 10
        saved = self.path.read_bytes()
        packets = self.use(3)
        self.assertTrue(any('剩余的盟会日常暂不能用减负令完成'.encode() in p for p in packets))
        self.assertNotIn(0x3e84, [opcode(p) for p in packets])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_save_failure_has_no_success_no_consumption_and_same_request_retry_works(self):
        before, saved = copy.deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test force transaction failure')):
            packets = self.use()
        self.assertNotIn(0x3e84, [opcode(p) for p in packets])
        self.assertNotIn(0x6c3, [opcode(p) for p in packets])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.success(self.use())
        self.assertEqual(self.remaining(), 9)

    def test_ordinary_member_round_credits_shared_funds_and_replay_is_idempotent(self):
        from native_role_store import save_roles
        from native_social import NativeSocial
        from role_appearance_store import store_path
        leader_id = ACTOR + 1
        leader_role = dict(self.role, actor_id=leader_id, name='帮主', map_id=10009, map_x=0, map_y=0, create_time=1)
        save_roles(self.path.parent / 'offline_roles.json', [leader_role])
        leader_store = PurchaseStore(store_path(self.path.parent, leader_id), leader_id, self.policies)
        holder = copy.deepcopy(leader_store.state)
        holder.social.update(alliance_id=5, family_id=999, joined_at=self.now,
            owned_family=dict(id=999, name='共享测试帮派', leader=leader_id, alliance=5, logo=1, word='',
                created_at=self.now, level=1, exp=0, money=700, jade=0, health=0, member_max=150))
        leader_store._commit(holder)
        member = copy.deepcopy(self.store.state)
        member.social.update(alliance_id=5, family_id=999, joined_at=self.now)
        self.store._commit(member)
        leader_save, member_save = leader_store.path.read_bytes(), self.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('disk full')):
            self.assertNotIn(0x3e84, [opcode(p) for p in self.use()])
        self.assertEqual(self.path.read_bytes(), member_save)
        self.success(self.use())
        self.assertEqual(self.receipt()['guild_no_recipient'], 0)
        family = NativeSocial(self.mall, self.role, lambda *a, **k: None).family_for(ACTOR)
        self.assertEqual(family['money'], 150700)
        self.assertEqual(leader_store.path.read_bytes(), leader_save)
        member_save = self.path.read_bytes()
        self.success(self.use())
        self.assertEqual(self.path.read_bytes(), member_save)

    def test_cooldown_and_exhausted_qualified_tasks_do_not_consume(self):
        self.success(self.use())
        before = copy.deepcopy(self.store.state)
        self.use(2)
        self.assertEqual(self.store.state, before)
        self.now += 10
        self.success(self.use(2))
        self.assertEqual(self.store.state.force_completion['rounds'], 2)
        self.assertEqual(self.service.eligible(self.store.state), [])
        self.assertIn('4', self.store.state.force_calendar['tasks'])
        before = copy.deepcopy(self.store.state)
        self.now += 10
        self.use(3)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.remaining(), 8)

    def test_three_round_cap_and_one_remaining_task_use_real_unexpired_prior_day_grants(self):
        self.now = THURSDAY - DAY + 100
        fresh = copy.deepcopy(self.store.state)
        import force_calendar_state
        fresh.force_calendar = force_calendar_state.initial()
        fresh.force_completion = completion.initial()
        fresh.actor_activity = actor_activity_state.initial()
        self.store._commit(fresh)
        self.service.initial()
        self.now = THURSDAY + 100
        self.service.initial()
        self.assertEqual(len(self.service.eligible(self.store.state)), 7)
        for sequence in range(1, 4):
            self.success(self.use(sequence))
            self.now += 10
        self.assertEqual(self.store.state.force_completion['rounds'], 3)
        self.assertEqual(self.store.state.actor_activity['active'], 450)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 18020010), 600)
        self.success(self.use(4))
        self.assertEqual(len(self.receipt(4)['tasks']), 1)
        self.assertEqual(self.receipt(4)['rounds'], 0)
        self.assertEqual(self.store.state.force_completion['rounds'], 3)
        self.assertEqual(self.store.state.actor_activity['active'], 500)
        packet = next(p for p in self.use(4) if opcode(p) == 0x6c3)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3ace3a0), (0, len(packet)-12))
        self.assertEqual((cpu.read(OUTPUT + 12, 4), cpu.read(OUTPUT + 16, 4)), (1, 61951))
        qid = 44015
        self.assertTrue(cpu.read(OUTPUT + 12 + 0x73a4 + qid//8, 1) & (1 << (qid%8)))

    def test_activity_cap_and_full_bag_roll_back_all_proposed_grants(self):
        proposal = copy.deepcopy(self.store.state)
        proposal.actor_activity.update(active=50000, daily=0)
        self.store._commit(proposal)
        before = copy.deepcopy(self.store.state)
        self.use()
        self.assertEqual(self.store.state, before)
        proposal.actor_activity.update(active=0)
        proposal.items[0] = NormalItem(9554049, 10001, 1, 0, flags=1)
        proposal.items += [NormalItem(20261091, 20000+i, 50000, i, flags=1) for i in range(1, 32)]
        self.store._commit(proposal)
        before = copy.deepcopy(self.store.state)
        self.use()
        self.assertEqual(self.store.state, before)

    def test_owner_scene_level_map_and_malformed_boundaries(self):
        before = copy.deepcopy(self.store.state)
        self.assertEqual(self.service.handle_request(0x3e80, request(actor=ACTOR+1)), [])
        self.assertEqual(self.service.handle_request(0x3e80, request()[:-1]), [])
        self.c.scene_ready = False; self.use(); self.c.scene_ready = True
        self.c.travel.location['map_id'] = 260003; self.use(); self.c.travel.location['map_id'] = 10009
        self.role['level'] = 70; self.use(); self.role['level'] = 150
        self.assertEqual(self.store.state, before)

    def test_ten_am_daily_round_reset_is_independent_of_midnight_activity_and_old_receipt(self):
        self.now = THURSDAY + 1
        self.success(self.use())
        self.now = THURSDAY + 14*3600  # 次日零点，Force仍属同一十点周期。
        self.success(self.use())
        self.assertEqual(self.store.state.force_completion['rounds'], 1)
        self.assertEqual(self.store.state.actor_activity['daily'], 0)
        self.now = THURSDAY + DAY
        self.service.initial()
        self.assertEqual(self.store.state.force_completion['rounds'], 0)
        self.assertEqual(self.store.state.actor_activity['active'], 150)

    def test_schema44_read_migration_and_forged_completion_receipts_rejected(self):
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 44
        for field in ('force_completion', 'renown', 'force_ordinary', 'social', 'partners', 'children', 'story_opening'):
            del doc[field]
        self.path.write_text(json.dumps(doc), encoding='utf-8'); saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, ACTOR, self.policies, wall_clock=lambda: self.now)
        self.assertEqual(loaded.state.force_completion, completion.initial())
        self.assertEqual(self.path.read_bytes(), saved)
        self.mall.store = self.store = loaded
        self.success(self.use())
        bad = copy.deepcopy(self.store.state)
        key = next(iter(bad.force_completion['finished']))
        bad.force_completion['finished'][key]['token'] = 'b'*32 + '.' + 'c'*64
        with self.assertRaises(PurchaseError):
            self.store._commit(bad)

    def test_calendar_routes_force_item_before_daily_fallback(self):
        never = SimpleNamespace(handle_request=lambda *a: self.fail('daily fallback should not handle force item'))
        calendar = ActivityCalendar(self.temp.name, ACTOR, lambda *a, **k: None, daily=never, force_quick=self.service)
        self.success(calendar.handle_request(0x3e80, request()))

    def test_real_weekly_renown_limit_rolls_back_already_prepared_other_task_reward(self):
        import force_calendar_state
        self.now = THURSDAY - 3 * DAY + 100  # 周一真实保证组7。
        proposed = copy.deepcopy(self.store.state)
        proposed.force_calendar = force_calendar_state.initial()
        proposed.force_completion = completion.initial()
        proposed.actor_activity = actor_activity_state.initial()
        proposed.renown['bFame_exceed_daily_limit'] = 1
        self.store._commit(proposed)
        self.service.initial()
        sequence = None
        for candidate in range(1, 100):
            token = 'a'*32 + '.' + hashlib.sha256(request(candidate)).hexdigest()
            eligible = self.service.eligible(self.store.state)
            eligible.sort(key=lambda key: hashlib.sha256((token + ':' + key + ':' +
                str(self.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if (not self.service.catalog['tasks'][eligible[0]]['rewards']['jianghu_fame']
                    and self.service.catalog['tasks'][eligible[1]]['rewards']['jianghu_fame']):
                sequence = candidate
                break
        self.assertIsNotNone(sequence)
        before, saved = copy.deepcopy(self.store.state), self.path.read_bytes()
        packets = self.use(sequence)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn(0x3e84, [opcode(p) for p in packets])

    def test_low_level_daily_quest_uses_original_44013(self):
        import force_calendar_state
        proposed = copy.deepcopy(self.store.state)
        proposed.cultivation['xinfa'].pop('tengxin_intro')
        proposed.force_calendar = force_calendar_state.initial()
        proposed.force_completion = completion.initial()
        proposed.actor_activity = actor_activity_state.initial()
        self.store._commit(proposed)
        self.role['level'] = 71
        packet = self.service.initial()[0]
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3ace3a0), (0, len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT + 16, 4), 44013)


if __name__ == '__main__':
    unittest.main()
