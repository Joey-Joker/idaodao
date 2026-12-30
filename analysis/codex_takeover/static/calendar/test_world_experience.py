"""真实野怪命中/死亡、待结算存档、配额与周进度，只写临时角色。"""
import copy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'world_mobs'))
from static.world_mobs import test_world_mob_runtime as fixture
from native_world_experience import WorldExperience
from native_activity_calendar import ActivityCalendar
from native_daily_calendar import DailyCalendar
from native_weekly_calendar import WeeklyCalendar
from native_purchase_store import PurchaseStore
import world_experience_state as state

NOW = 1794400000


def bind(c, root):
    mall = c.active[2]
    mall.store.wall_clock = lambda: NOW
    c.role = dict(actor_id=mall.actor, career=5, level=130)
    c.experience = None
    c.calendar = ActivityCalendar(root, mall.actor, lambda *a, **k: None,
        weekly=WeeklyCalendar(mall, c.role, 'a' * 32, lambda *a, **k: None, clock=lambda: NOW),
        daily=DailyCalendar(c, mall, c.role, 'a' * 32, lambda *a, **k: None, clock=lambda: NOW))
    c.world_experience = WorldExperience(c, lambda *a, **k: None)
    c.calendar.initial()
    return c.world_experience


class WorldExperienceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RuntimeTests.setUpClass()

    def setUp(self):
        self.f = fixture.RuntimeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.service = bind(self.f.c, self.f.tmp.name)
        self.f.spawn()
        self.w, self.store = self.f.rt, self.f.store
        definition = self.w._definition(next(iter(self.w.points.values())))
        self.assertEqual((definition['template_id'], int(definition['attributes']['nExperience'])), (20105028, 58))

    def test_real_kill_pending_receipt_then_actual_xp_pool_and_weekly_counter_once(self):
        target = self.f.target()
        packets = self.f.cast(30, target)
        self.assertIn(0x533, [fixture.op(p) for p in packets])
        self.assertFalse(self.w.state['mobs'][target]['alive'])
        self.assertEqual(len(self.store.state.world_experience['pending']), 1)
        self.assertEqual(self.store.state.actor_experience, {})
        before = self.store.state.daily_calendar['exp_pool'][0]
        packets = self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 58)
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][0], before - 58)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7088': 58})
        self.assertEqual(self.store.state.world_experience['pending'], [])
        counters = [struct.unpack('>IiI', p[12:]) for p in packets if fixture.op(p) == 0x1d6c]
        self.assertIn((7088, 0, 58), counters)
        saved = self.store.path.read_bytes()
        self.f.cast(30, target); self.service.settle()
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_cold_store_settles_saved_death_without_repeating_combat(self):
        self.f.cast(31)
        pending = copy.deepcopy(self.store.state.world_experience)
        with patch('native_purchase_store.os.replace', side_effect=OSError('test award save failure')):
            with self.assertRaises(OSError):
                self.service.settle()
        self.assertEqual(self.store.state.world_experience, pending)
        loaded = PurchaseStore(self.store.path, fixture.ACTOR, {}, wall_clock=lambda: NOW)
        self.f.mall.store = loaded
        service = WorldExperience(self.f.c, lambda *a, **k: None)
        service.settle()
        self.assertEqual(loaded.state.actor_experience['current'], 58)
        self.assertEqual(loaded.state.weekly_calendar['statistics'], {'7088': 58})
        saved = loaded.path.read_bytes(); service.settle()
        self.assertEqual(loaded.path.read_bytes(), saved)

    def test_first_combat_save_failure_cannot_publish_death_or_xp_receipt(self):
        before = copy.deepcopy(self.store.state)
        target = self.f.target()
        with patch('native_purchase_store.os.replace', side_effect=OSError('test combat save failure')):
            with self.assertRaises(OSError):
                self.f.cast(32, target)
        self.assertTrue(self.w.state['mobs'][target]['alive'])
        self.assertEqual(self.store.state, before)
        self.f.cast(32, target)
        self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 58)

    def test_respawn_new_generation_and_new_scene_can_award_again(self):
        target = self.f.target()
        point = self.w.state['mobs'][target]['point_id']
        self.f.cast(33, target); self.service.settle()
        self.f.clock.now = self.w.entries[point]['respawn_at']
        self.w.poll_replies()
        fresh = self.w.entries[point]['actor']
        self.assertNotEqual(target, fresh)
        self.f.cast(34, fresh); self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 116)
        self.f.c.npcs.scene = 'new-owned-scene'
        self.f.spawn()
        self.f.cast(35); self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 174)

    def test_partial_quota_and_no_quota_use_only_actual_amount(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.daily_calendar['exp_pool'][0] = 7
        self.store._commit(proposed)
        target = self.f.target()
        self.f.cast(36, target); self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 7)
        self.assertEqual(self.store.state.daily_calendar['exp_pool'][0], 0)
        other = next(a for a in self.w.visible if a != target)
        self.f.clock.now += 30
        self.f.cast(37, other); self.service.settle()
        self.assertFalse(self.w.state['mobs'][other]['alive'])
        self.assertEqual(self.store.state.actor_experience['current'], 7)
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7088': 7})
        self.assertEqual(sorted(self.store.state.world_experience['history'].values()), [0, 7])

    def test_zero_original_experience_does_not_invent_reward(self):
        self.w.definitions['original']['attributes']['nExperience'] = '0'
        self.f.cast(38)
        self.assertFalse(self.service.pending)
        self.assertEqual(self.service.settle(), [])
        self.assertEqual(self.store.state.actor_experience, {})
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {})

    def test_batch_kills_have_distinct_persisted_death_receipts(self):
        self.f.cast(39, target=0, spell=17106001)
        jobs = self.store.state.world_experience['pending']
        self.assertEqual(len(jobs), 2)
        self.assertEqual(len({r['token'] for r in jobs}), 2)
        self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 116)

    def test_original_ground_summon_pulse_saves_deaths_before_reward(self):
        from native_shenbing_ground_damage import pulse
        from native_shenbing_ground import ground_ranks
        self.f.c.world_mobs=self.w
        summon=dict(scope=(self.store.actor,10011,self.w.scene,0),plan=ground_ranks()[17],
                    position=(1200,1000,1000,0),actor=self.store.actor+100,flow=4,direction=0.,pulse=0)
        pulse(self.f.c,summon)
        self.assertEqual(len(self.store.state.world_experience['pending']),2)
        self.service.settle()
        self.assertEqual(self.store.state.actor_experience['current'],116)
        before=self.store.path.read_bytes();pulse(self.f.c,summon);self.service.settle()
        self.assertEqual(self.store.path.read_bytes(),before)

    def test_supported_level_cap_never_blocks_the_kill_or_invents_extra_xp(self):
        from gm_online_level import xp_thresholds
        self.f.c.role['level']=200
        proposed=copy.deepcopy(self.store.state)
        proposed.actor_experience=dict(level=200,current=xp_thresholds()[(5,200)]-1,extra=0,extra_ratio=0)
        self.store._commit(proposed)
        target=self.f.target();self.f.cast(41,target);self.service.settle()
        self.assertFalse(self.w.state['mobs'][target]['alive'])
        self.assertEqual(self.store.state.actor_experience['current'],xp_thresholds()[(5,200)]-1)
        self.assertEqual(list(self.store.state.world_experience['history'].values()),[0])

    def test_history_pruning_preserves_receipts_referenced_by_upgrade_recovery(self):
        from actor_experience_rewards import journal_key,KIND
        proposed=copy.deepcopy(self.store.state)
        token='a'*32+'.'+'a'*64
        proposed.world_experience['history'][token]=1000
        for index in range(state.MAX_HISTORY-1):
            proposed.world_experience['history']['b'*32+'.'+f'{index:064x}']=1
        proposed.gm_history[journal_key(self.store.actor,'world',token)]=dict(
            command=dict(action='experience_reward',source='world',token=token),
            result=dict(_kind=KIND,_pending_role_write=False,previous_level=1,level=2,career=5))
        self.store._commit(proposed)
        self.f.cast(42);self.service.settle()
        self.assertEqual(len(self.store.state.world_experience['history']),state.MAX_HISTORY)
        self.assertEqual(self.store.state.world_experience['history'][token],1000)
        self.assertEqual(self.store.state.actor_experience['current'],58)

    def test_missing_receipt_is_rejected_before_world_death_install(self):
        target = self.f.target()
        cast_key = (17121901, 40)
        self.w.preflight(0x172, fixture.request(*cast_key, target))
        cast = self.w.casts[cast_key]
        from skill_protocol import build_cast_visual_probe
        from static.world_mobs.world_mob_packets import accepted_identity
        packet = build_cast_visual_probe(cast_key[0], fixture.ACTOR, cast_key[1], routine=0x101)
        feedback, world, quotes = self.w._prepare_hit(packet, cast_key, cast, accepted_identity(packet), self.w._sample())
        with self.assertRaisesRegex(ValueError, '尚未保存阅历回执'):
            self.w._install_hit(world, quotes, cast_key, cast, accepted_identity(packet))
        self.assertTrue(self.w.state['mobs'][target]['alive'])

    def test_schema41_migrates_in_memory_and_rejects_malformed_death_record(self):
        raw = json.loads(self.store.path.read_bytes())
        raw['version'] = 41
        for key in ('social', 'partners', 'children', 'story_opening'):
            del raw[key]
        del raw['world_experience']
        del raw['force_calendar']
        del raw['actor_activity']
        del raw['force_completion']
        del raw['renown']
        del raw['force_ordinary']
        self.store.path.write_text(json.dumps(raw), encoding='utf8')
        saved = self.store.path.read_bytes()
        loaded = PurchaseStore(self.store.path, fixture.ACTOR, {})
        self.assertEqual(loaded.state.world_experience, state.initial())
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(loaded.state.daily_calendar, self.store.state.daily_calendar)
        bad = state.initial()
        bad['pending'] = [dict(token='a' * 32 + '.' + 'b' * 64, target=fixture.ACTOR, generation=1, template=20105028, base=58)]
        with self.assertRaises(ValueError): state.validate(bad)


class OwnedCareerWorldExperience(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.combat.test_entry_world import WorldEntryTests
        WorldEntryTests.setUpClass()

    def test_description_phase_and_feique_preserve_capture_through_sealed_store(self):
        from static.combat.test_entry_world import WorldEntryTests
        f = WorldEntryTests(); f.setUp(); self.addCleanup(f.doCleanups)
        service = bind(f.c, f.f.tmp.name)
        f.c.profile['_description_semantics_enabled'] = True
        f.skills.entry_skills.profile['_description_semantics_enabled'] = True
        f.route(17102001, 71); f.drain(3)
        self.assertTrue(service.pending)
        service.settle()
        self.assertEqual(f.w.store.state.actor_experience['current'], 58)
        from static.skill_semantics.test_career_feique_landing import LandingTests
        LandingTests.setUpClass()
        case = LandingTests(); self.addCleanup(case.doCleanups)
        v = case.public((100, 200))
        other = bind(v[1].c, v[0].f.tmp.name)
        proposal = case.prepare(v)
        self.assertEqual(len(proposal.store.world_experience['pending']), 2)
        case.commit(v, proposal); other.settle()
        self.assertEqual(v[1].store.state.actor_experience['current'], 116)

    def test_derived_action_real_coefficient_captures_its_own_death(self):
        from static.skill_semantics.test_career_action_owner import CareerActionOwnerTests
        CareerActionOwnerTests.setUpClass()
        case = CareerActionOwnerTests(); self.addCleanup(case.doCleanups)
        f, w, e, context, target = case.world()
        service = bind(w.c, f.f.tmp.name)
        proposal = case.prepare(w, e, context, dict(kind='counter_attack', target=target, multiplier=1))
        self.assertTrue(proposal.quotes[0]['damage_plan']['killed'])
        result = case.commit(w, proposal)
        w._install_hit(result['after_world_state'], result['quotes'], (context['root'], 1), dict(entry_controller=id(e)), dict(skill_id=context['root']))
        service.settle()
        self.assertEqual(w.store.state.actor_experience['current'], 58)


class CoordinatorWorldExperience(unittest.TestCase):
    def setUp(self):
        from static.world_mobs.test_world_mob_session import WorldSessionTests
        self.base=WorldSessionTests();self.base.setUp();self.addCleanup(self.base.tearDown)
        self.base.enter_world();self.c=self.base.session;self.mall=self.c.active[2]
        self.clock,self.w,_=self.base.combat_clock()
        self.c.active[0].entry_skills.clock=self.clock
        import random
        self.w.rng=random.Random(0)
        from gm_online_level import xp_thresholds
        proposed=copy.deepcopy(self.mall.store.state)
        proposed.actor_experience=dict(level=130,current=xp_thresholds()[(5,130)]-1,extra=9,extra_ratio=3)
        self.mall.store._commit(proposed)

    def attack(self):
        from static.world_mobs.test_world_mob_runtime import request
        target=next(a for a,m in self.w.state['mobs'].items()if m['point_id']=='888')
        self.raw=request(17106001,801,target,actor=self.mall.actor)
        packets=self.c.handle_request(0x172,self.raw)
        for _ in range(30):
            self.clock.now+=.1
            packets.extend(self.c.poll_replies())
            if self.actual_base():break
        return packets

    def actual_base(self):
        return sum(int(self.w._definition(self.w.points[m['point_id']])['attributes']['nExperience'])
                   for m in self.w.state['mobs'].values()if not m['alive'])

    def test_real_coordinator_kill_levels_up_after_sealed_combat_install(self):
        packets=self.attack();amount=self.actual_base()
        self.assertGreater(amount,0)
        self.assertEqual(self.c.role['level'],131)
        self.assertEqual(self.c.active[0].entry_skills.profile['level'],131)
        self.assertEqual(self.mall.store.state.actor_experience,dict(level=131,current=amount-1,extra=9,extra_ratio=3))
        self.assertEqual(self.mall.store.state.weekly_calendar['statistics']['7088'],amount)
        self.assertFalse(self.c.world_experience.pending)
        self.assertTrue(any(fixture.op(p)==0x551 for p in packets))
        saved=self.mall.store.path.read_bytes()
        self.c.handle_request(0x172,self.raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)

    def test_committed_monster_xp_recovers_role_projection_without_regrant(self):
        with patch('actor_experience_rewards.save_roles',side_effect=OSError('test world level write failure')):
            self.attack()
        amount=self.actual_base()
        self.assertGreater(amount,0)
        self.assertEqual(self.c.role['level'],130)
        self.assertTrue(self.c.experience.pending)
        packets=self.c.experience.recover()
        self.assertEqual(self.c.role['level'],131)
        self.assertEqual(self.mall.store.state.actor_experience['current'],amount-1)
        self.assertTrue(any(fixture.op(p)==0xd35 for p in packets))
        self.assertFalse(self.c.experience.pending)
        saved=self.mall.store.path.read_bytes()
        self.c.handle_request(0x172,self.raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)


if __name__ == '__main__':
    unittest.main()
