"""用已成功结算的临时旧档验证帮派成就恢复与下一次累计。"""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions, family_event_minimum
from actor_activity_state import DAY
import family_commission
import family_health
from family_salary_rewards import salary
from native_purchase_store import ItemPolicy, Offer, PurchaseStore
from native_social import SocialError
from static.social import test_social_state as social_fixture


class FamilyAchievementHistoryTests(unittest.TestCase):
    def setUp(self):
        fixture = social_fixture.SocialStateTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.social = fixture.service
        self.store = fixture.store
        self.now = [1800000000]
        self.store.wall_clock = lambda: self.now[0]
        self.social.mall.snapshot_packets = lambda state=None: []
        self.social.join_alliance(self.social.actor, 5)
        self.social.create_family(self.social.actor, fixture.request, request_key='a' * 64)
        config = salary(self.social.role['level'])
        rewards = {config['nItemID3'], config['nHealthRewardItemID'], 20251034}
        rewards.update(template for tier in family_health.rules()['tiers']
                       for template, _ in tier['salary_items'])
        for template in rewards:
            self.store.policies[template] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        draft.wallets['bound_silver'] = 1000000
        draft.social['commission']['projects']['5'] = [0, 1, 0]
        self.store._commit(draft)

    def cold(self):
        return PurchaseStore(self.store.path, self.social.actor, self.store.policies,
                             wall_clock=lambda: self.now[0])

    def legacy_without_event(self, kind):
        # 只改本测试的临时档，保留真实结算生成的日期、奖励和施工记录。
        document = json.loads(self.store.path.read_bytes())
        counters = document['achievements']['counters']
        for rid in tuple(counters):
            if catalog()['requirements'][rid]['eAchvReqType'] == kind:
                del counters[rid]
        self.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.store = self.cold()
        self.social.mall.store = self.store

    def conditions(self, store=None):
        return Conditions(self.store.state if store is None else store.state, self.social.role)

    def material(self, count, marker, *, kind=5):
        self.social.commission_action('accept', dict(kind=kind, level=0), marker + '0' * 63)
        order = self.store.state.social['commission']['order']
        row = family_commission.quests_by_id()[order[3]]
        template = order[4]
        self.store.policies[template] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = deepcopy(self.store.state)
        self.store._deliver(draft, Offer('test.family.material', template,
                            row['iRecycleNum'] * count, 'points', 0, 1), 1)
        self.store._commit(draft)
        return dict(kind=kind, level=0, count=count), marker * 64

    def legacy_without_achievements_continues(self, version, *, salary_next):
        self.social.claim_salary()
        request, token = self.material(7, 'b')
        self.social.commission_action('commit', request, token)
        self.now[0] += DAY
        self.social.mall.nonce = 'family-history-next-session'
        if not salary_next:
            request, token = self.material(1, 'c')
        document = json.loads(self.store.path.read_bytes())
        self.assertEqual(document['achievements']['counters']['366'], 1)
        self.assertEqual(document['achievements']['counters']['21086'], 7)
        document['version'] = version
        del document['achievements']
        self.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        saved = self.store.path.read_bytes()
        legacy = json.loads(saved)
        self.assertEqual(legacy['version'], version)
        self.assertNotIn('achievements', legacy)
        self.store = self.cold()
        self.social.mall.store = self.store
        self.assertEqual(self.store.state.achievements, {})
        before = deepcopy(self.store.state)
        conditions = self.conditions()
        self.assertEqual(conditions.value(catalog()['requirements']['366']), 1)
        self.assertEqual(conditions.value(catalog()['requirements']['21086']), 7)
        self.assertTrue(conditions.eligible(catalog()['definitions']['502'], self.now[0]))
        self.assertTrue(conditions.eligible(catalog()['definitions']['21069'], self.now[0]))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        if salary_next:
            self.social.claim_salary()
        else:
            self.social.commission_action('commit', request, token)
        expected = {'366': 2 if salary_next else 1, '21086': 7 if salary_next else 8}
        cold = self.cold()
        for rid, count in expected.items():
            self.assertEqual(self.store.state.achievements['counters'][rid], count)
            self.assertEqual(cold.state.achievements['counters'][rid], count)
            self.assertEqual(self.conditions(cold).value(catalog()['requirements'][rid]), count)

    def test_v247_without_achievements_cold_read_and_next_salary(self):
        self.legacy_without_achievements_continues(247, salary_next=True)

    def test_v245_without_achievements_cold_read_and_next_salary(self):
        self.legacy_without_achievements_continues(245, salary_next=True)

    def test_v247_without_achievements_cold_read_and_next_commission(self):
        self.legacy_without_achievements_continues(247, salary_next=False)

    def test_v245_without_achievements_cold_read_and_next_commission(self):
        self.legacy_without_achievements_continues(245, salary_next=False)

    def test_old_salary_success_qualifies_on_cold_read(self):
        self.social.claim_salary()
        self.legacy_without_event(77)
        self.assertGreater(self.store.state.social['salary_day'], 0)
        self.assertTrue(self.store.state.social['salary_contributions'])
        conditions = self.conditions(self.cold())
        self.assertEqual(conditions.value(catalog()['requirements']['366']), 1)
        self.assertTrue(conditions.eligible(catalog()['definitions']['502'], self.now[0]))

    def test_next_salary_retains_old_success_after_failed_commit(self):
        self.social.claim_salary()
        self.legacy_without_event(77)
        self.now[0] += DAY
        saved = self.store.path.read_bytes()
        before = deepcopy(self.store.state)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('salary save failed')):
            with self.assertRaisesRegex(OSError, 'salary save failed'):
                self.social.claim_salary()
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.social.claim_salary()
        self.assertEqual(self.store.state.achievements['counters']['366'], 2)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['366']), 2)

    def test_old_material_completions_qualify_on_cold_read(self):
        request, token = self.material(7, 'b')
        self.social.commission_action('commit', request, token)
        self.legacy_without_event(157)
        commission = self.store.state.social['commission']
        self.assertEqual(commission['count'], 7)
        self.assertEqual(sum(job[2] for jobs in commission['work'].values() for job in jobs.values()), 7)
        conditions = self.conditions(self.cold())
        self.assertEqual(conditions.value(catalog()['requirements']['21086']), 7)
        self.assertTrue(conditions.eligible(catalog()['definitions']['21069'], self.now[0]))

    def test_old_field_completion_qualifies_without_material_work(self):
        self.social.commission_action('accept', dict(kind=0, level=0), 'b' * 64)
        field = deepcopy(self.store.state.social['commission']['field'])
        resources = family_commission.field_resources()
        quest = resources['quests'][str(field['quest'])]
        self.assertEqual(len(quest['targets']), 2)
        point = resources['entities'][str(quest['targets'][0])]['points'][0]['instance_id']
        self.assertIsNone(self.social.advance_field_commission(field, point))
        field = deepcopy(self.store.state.social['commission']['field'])
        self.assertIsNotNone(self.social.advance_field_commission(field, point))
        self.legacy_without_event(157)
        self.assertEqual(self.store.state.social['commission']['count'], 1)
        self.assertEqual(self.store.state.social['commission']['work'], {})
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 1)

    def test_next_material_completion_retains_history_across_day_and_session(self):
        request, token = self.material(7, 'b')
        self.social.commission_action('commit', request, token)
        self.legacy_without_event(157)
        self.now[0] += DAY
        self.social.mall.nonce = 'family-history-next-session'
        request, token = self.material(1, 'c')
        saved = self.store.path.read_bytes()
        before = deepcopy(self.store.state)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('commission save failed')):
            with self.assertRaisesRegex(OSError, 'commission save failed'):
                self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.state.achievements['counters']['21086'], 8)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 8)
        saved = self.store.path.read_bytes()
        self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.path.read_bytes(), saved)


    def test_same_day_material_and_field_counts_overlap_and_replay_is_read_only(self):
        request, token = self.material(7, 'b')
        self.social.commission_action('commit', request, token)
        self.social.commission_action('accept', dict(kind=0, level=0), 'c' * 64)
        resources = family_commission.field_resources()
        field = deepcopy(self.store.state.social['commission']['field'])
        quest = resources['quests'][str(field['quest'])]
        self.assertEqual(len(quest['targets']), 1)
        self.assertIsNotNone(self.social.advance_field_commission(field, 0))
        self.legacy_without_event(157)
        commission = self.store.state.social['commission']
        self.assertEqual(commission['count'], 8)
        self.assertEqual(sum(job[2] for jobs in commission['work'].values() for job in jobs.values()), 7)
        saved = self.store.path.read_bytes()
        requirement = catalog()['requirements']['21086']
        for _ in range(2):
            self.assertEqual(self.conditions(self.cold()).value(requirement), 8)
        self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.conditions().value(requirement), 8)
        self.social.mall.nonce = 'family-history-relogin'
        with self.assertRaisesRegex(SocialError, '请先接取'):
            self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.conditions(self.cold()).value(requirement), 8)

    def test_work_dates_add_once_and_overwritten_day_keeps_restored_total(self):
        request, token = self.material(4, 'b')
        self.social.commission_action('commit', request, token)
        first_day = self.store.state.social['commission']['day']
        self.now[0] += DAY
        draft = deepcopy(self.store.state)
        draft.social['commission']['projects']['3'] = [0, 1, 0]
        self.store._commit(draft)
        request, token = self.material(3, 'c', kind=3)
        self.social.commission_action('commit', request, token)
        self.legacy_without_event(157)
        commission = self.store.state.social['commission']
        jobs = next(iter(commission['work'].values()))
        self.assertEqual((jobs['5:0'][1:], jobs['3:0'][1:]),
                         ([first_day, 4], [first_day + DAY, 3]))
        self.assertEqual(family_event_minimum(self.store.state.social, 157), 7)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 7)
        self.now[0] += DAY
        self.social.mall.nonce = 'family-history-third-day'
        request, token = self.material(2, 'd', kind=3)
        self.social.commission_action('commit', request, token)
        self.assertNotIn('b' * 64, self.store.state.social['commission']['receipts'])
        self.assertNotIn('c' * 64, self.store.state.social['commission']['receipts'])
        self.assertEqual(family_event_minimum(self.store.state.social, 157), 6)
        self.assertEqual(self.store.state.achievements['counters']['21086'], 9)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 9)
        saved = self.store.path.read_bytes()
        self.social.commission_action('commit', request, token)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_leave_and_new_family_keep_personal_history_without_salary_or_work_duplication(self):
        self.social.claim_salary()
        request, token = self.material(7, 'b')
        self.social.commission_action('commit', request, token)
        self.legacy_without_event(77)
        self.legacy_without_event(157)
        before = deepcopy(self.store.state.social)
        self.social.leave_family(self.social.actor, request_key='c' * 64)
        left = self.store.state.social
        self.assertEqual(left['family_id'], 0)
        for key in ('salary_day', 'salary_contributions'):
            self.assertEqual(left[key], before[key])
        for key in ('work', 'day', 'count'):
            self.assertEqual(left['commission'][key], before['commission'][key])
        self.assertEqual(left['commission']['projects'], {})
        self.assertIsNone(left['commission']['order'])
        self.assertIsNone(left['commission']['field'])
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['366']), 1)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 7)
        self.social.create_family(self.social.actor, dict(name='新帮派', word='缘', logo=1, npc=0),
                                  request_key='d' * 64)
        with self.assertRaisesRegex(SocialError, '今日已领取'):
            self.social.claim_salary()
        draft = deepcopy(self.store.state)
        draft.social['commission']['projects']['5'] = [0, 1, 0]
        self.store._commit(draft)
        request, token = self.material(1, 'e')
        self.social.commission_action('commit', request, token)
        self.assertEqual(len(self.store.state.social['commission']['work']), 2)
        self.assertEqual(family_event_minimum(self.store.state.social, 157), 8)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['21086']), 8)
        self.assertEqual(self.conditions(self.cold()).value(catalog()['requirements']['366']), 1)


if __name__ == '__main__':
    unittest.main()
