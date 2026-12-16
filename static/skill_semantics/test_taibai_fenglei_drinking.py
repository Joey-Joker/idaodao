"""风雷一剑对玩家的饮血条件及破军奖励，使用临时切磋双方。"""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from native_taibai_player_fenglei import drinking_qualified
from static.shenbing.test_passive_damage import progress
from static.skill_semantics import test_player_combat_taibai_fenglei as wind


class FengleiDrinkingTests(unittest.TestCase):
    jobs = wind.FengleiPojunPlayerTests.jobs
    rewards = wind.FengleiPojunPlayerTests.rewards
    dispatch = wind.FengleiPojunPlayerTests.dispatch
    assert_area_passive = wind.FengleiPojunPlayerTests.assert_area_passive

    def prepare(self, hp, *, level=0, guard=False, exclusion=False):
        x = wind.FengleiPojunPlayerTests.ready(self, health=hp)

        def setup():
            if level:
                draft = copy.deepcopy(x.a.store.state)
                draft.shenbing = progress(level)
                x.a.store._commit(draft)
            x.a.c.world_mobs.rng.seed(3)

        x.a.call(setup)
        if guard:
            for owner, field, value in ((x.a, 37, 1000), (x.b, 38, 750)):
                def set_rate():
                    profile = copy.deepcopy(owner.c.profile)
                    profile['fight'][field] = value
                    return owner.c.sync_shenbing_profile(profile)
                for packet in owner.call(set_rate):
                    owner.send(packet)
        if exclusion:
            def exclude():
                x.b.e.state['buffs'].setdefault(str(x.b.e.actor), {})['888'] = dict(
                    id=888, group=151110, until=x.now+20, source=x.b.e.actor, serial=1,
                    definition_captured=True, effective_categories=[], categories=[], category=0, native=True)
            x.b.call(exclude)
        for owner in (x.a, x.b):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)
        x.flush(3)
        return x

    def verify(self, qualified):
        main, = self.jobs()
        self.assertTrue(main.target_committed and main.ack.accepted and main.ack.value['hit'])
        result = main.ack.value
        self.assertIs(result['target_facts']['fenglei_drinking_qualified'], qualified)
        hit, = result['plan']['hits']
        mod = result['source_modifiers']
        self.assertEqual(mod['damage_factor'], 2 if qualified else 1)
        self.assertEqual(mod['crit_rate_add'], .01)
        self.assertIs(mod['force_crit'], qualified)
        self.assertIs(mod['unblockable'], qualified)
        if qualified:
            self.assertTrue(hit['critical'])
            self.assertFalse(hit['blocked'])
            self.assertEqual(hit['block_chance'], 0)
            self.rewards()
            extra, = self.jobs(area=True)
            self.assertEqual(extra.status, 'settled')
            self.assert_area_passive(extra)
            self.assertFalse(extra.ack.value['source_modifiers']['unblockable'])
        else:
            self.assertFalse(self.jobs(area=True))
            self.assertEqual(self.x.a.state()['powers'][9], (1, 5))
            for root in self.reward_cooldowns:
                self.assertGreater(self.x.a.state()['cooldowns'][root], self.x.now)
        return hit

    def test_fenglei_critical_survives_block_roll_only_at_or_below_threshold(self):
        for hp in (200000, 200001):
            with self.subTest(hp=hp):
                x = self.prepare(hp, guard=True)
                self.dispatch(x, 7010)
                x.advance(.9)
                x.flush(8)
                hit = self.verify(hp == 200000)
                self.assertEqual(hit['blocked'], hp == 200001)
                if hp == 200001:
                    self.assertEqual(hit['block_chance'], .75)
                    self.assertFalse(hit['critical'])
                self.doCleanups()

    def test_blocked_main_hit_needs_broken_dingli_to_bind_defender(self):
        for dingli in (1, 100000):
            with self.subTest(dingli=dingli):
                x = self.prepare(200001, guard=True)
                x.b.call(lambda: x.b.effect.powers.update({3: (dingli, 100000)}))
                x.b.call(x.b.c.fashion_youyu.publish_current)
                x.flush(2)
                self.dispatch(x, 7019)
                x.flush(8)
                main, = self.jobs()
                plan = main.ack.value['plan']
                self.assertTrue(plan['hits'][0]['hit'] and plan['hits'][0]['blocked'])
                self.assertEqual(plan['new_dingli'][0] == 0, dingli == 1)
                self.assertIn('1002', x.a.state()['entry']['buffs'][str(x.a.e.actor)])
                self.assertEqual('1002' in x.b.state()['entry']['buffs'].get(str(x.b.e.actor), {}), dingli == 1)
                self.doCleanups()

    def test_fenglei_drinking_overrides_guaranteed_block_only_for_main_hit(self):
        x = self.prepare(200000)

        def defend():
            x.b.e.state['career_semantics']['0']['statuses']['daosheng_pojun_block'] = dict(
                until=x.now+20, source=18105001)

        x.b.call(defend)
        x.flush(2)
        self.dispatch(x, 7014)
        x.advance(.9)
        x.flush(8)
        self.verify(True)
        extra, = self.jobs(area=True)
        hit, = extra.ack.value['plan']['hits']
        self.assertEqual(hit['block_chance'], 1)
        self.assertTrue(hit['hit'] and hit['blocked'])
        self.assertFalse(hit['critical'])

    def test_fenglei_rose_chapters_apply_once_at_24_and_30_percent(self):
        for level, hp in ((28, 240000), (32, 300000)):
            with self.subTest(level=level):
                x = self.prepare(hp, level=level)
                raw = self.dispatch(x, 7011)
                x.advance(.9)
                x.flush(8)
                self.verify(True)
                after = x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']
                x.a.dispatch(raw)
                x.flush(4)
                self.assertEqual((x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']), after)
                self.assertEqual(len(self.jobs(area=True)), 1)
                self.doCleanups()

    def test_fenglei_live_blocking_group_denies_drinking_and_pojun_rewards(self):
        x = self.prepare(200000, level=32, exclusion=True)
        self.dispatch(x, 7012)
        x.advance(.9)
        x.flush(8)
        self.verify(False)

    def retry_across_threshold(self, before, after):
        x = self.prepare(before, level=28)
        with patch.object(x.b.store, '_commit', side_effect=OSError('风雷受方暂缓保存')):
            self.dispatch(x, 7013)
            x.advance(.9)
            x.flush(4)
        job, = self.jobs()
        self.assertIs(job.request.payload['source']['facts']['fenglei_drinking_qualified'], before == 240000)
        self.assertFalse(job.target_committed)
        self.assertEqual(x.b.state()['hp'], (before, 1000000))
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertFalse(self.jobs(area=True))

        def change_hp():
            draft = copy.deepcopy(x.b.store.state)
            draft.powers[0] = (after, 1000000)
            x.b.store._commit(draft)
            x.b.effect.powers[0] = draft.powers[0]
            x.b.sample()
            x.b.c.fashion_youyu.publish_current()

        x.b.call(change_hp)
        x.advance(.3)
        x.flush(8)
        self.verify(after == 240000)
        self.assertEqual(tuple(job.ack.value['plan']['expected_hp']), (after, 1000000))

    def test_fenglei_receiver_retry_rechecks_hp_before_pojun_rewards(self):
        self.retry_across_threshold(240001, 240000)

    def test_fenglei_receiver_recovery_cancels_preview_bonus_and_rewards(self):
        self.retry_across_threshold(240000, 240001)

    def test_fenglei_live_group_and_single_hp_threshold_boundaries(self):
        active = {}
        target = SimpleNamespace(lease=SimpleNamespace(actor=88), context={'powers': {}},
                                 state={'buffs': {'88': active}})
        for level, hp in ((0, 200000), (27, 200000), (28, 240000), (31, 240000), (32, 300000)):
            with self.subTest(level=level):
                state = progress(level)
                target.context['powers'][0] = (hp+1, 1000000)
                self.assertFalse(drinking_qualified(state, (), target, 100))
                target.context['powers'][0] = (hp, 1000000)
                self.assertTrue(drinking_qualified(state, (), target, 100))
                active['151110'] = dict(id=151110, group=1, definition_captured=True, until=103)
                self.assertTrue(drinking_qualified(state, (), target, 100))
                active['888'] = dict(id=888, group=151110, definition_captured=False, until=101)
                self.assertTrue(drinking_qualified(state, (), target, 100))
                active['888']['definition_captured'] = True
                self.assertFalse(drinking_qualified(state, (), target, 100))
                self.assertTrue(drinking_qualified(state, (), target, 101))
                active.clear()
