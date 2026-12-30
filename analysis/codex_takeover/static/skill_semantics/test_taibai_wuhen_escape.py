"""无痕剑意的原动作 161020、脱离标记 1057 和微明生灭的受方判定。"""
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add, build_buff_remove
from native_skill_cooldowns import binding
from native_taibai_mechanics import HUIFENG, WUHEN, WUHEN_SECOND, WUHEN_SECOND_BUFF
from static.skill_semantics import test_player_combat_weiming as weiming
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics.player_daosheng_20261117 import test_main as duel
from static.world_mobs.test_world_mob_runtime import request


def marker(state, actor):
    return state['buffs'].get(str(actor), {}).get('1057')


class WuhenEscapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()

    def ready(self, groups=()):
        self.route = private.CurrentDescriptionTests()
        self.addCleanup(self.route.doCleanups)
        return self.route.ready(groups)

    def test_wuhen_escape_independent_of_guard_and_all_knacks(self):
        for groups in ((), (16122100,), (16122200,), (16122300,)):
            with self.subTest(groups=groups):
                f, e = self.ready(groups)
                start = f.clock()
                paid = self.route.cast(f, e, WUHEN, 8101)
                phase, = (p for p in e.issued.values() if p['kind'] == 'default')
                self.assertEqual((phase['behavior'], phase['strike_type'], phase['done']), (161020, 0, True))
                mark = marker(e.state, e.actor)
                self.assertEqual((mark['source'], mark['career_effect_source'], mark['until']),
                                 (e.actor, WUHEN, start+2))
                self.assertEqual(paid.count(build_buff_add(e.actor, 1057, e.actor, mark['serial'], 2000)), 1)
                f.clock.now = start+1.999
                f.r.accepted(f.skills.poll_replies())
                self.assertEqual(marker(e.state, e.actor), mark)
                f.clock.now = start+2
                removed = f.r.accepted(f.skills.poll_replies())
                self.assertEqual(removed.count(build_buff_remove(e.actor, 1057, mark['serial'])), 1)
                self.assertIsNone(marker(e.state, e.actor))
                self.assertEqual(e.state['career_semantics']['1']['statuses']['wuhen']['until'], start+3)
                self.assertEqual(self.route.attack(f, e).damage_remaining, 0)
                self.assertEqual(f.effect.powers[9], (1, 5))
                self.route.doCleanups()

    def test_wuhen_escape_skill_out_only_on_committed_next_cast(self):
        f, e = self.ready()
        self.route.cast(f, e, WUHEN, 8102)
        self.route.pump(f, .4)
        mark = marker(e.state, e.actor)
        remove = build_buff_remove(e.actor, 1057, mark['serial'])
        with patch.object(f.store, '_commit', side_effect=OSError('暂缓回风付款')) as save:
            self.assertNotIn(remove, f.route(HUIFENG, 8103))
        self.assertEqual(save.call_count, 1)
        self.assertEqual(marker(e.state, e.actor), mark)
        self.assertEqual(self.route.cast(f, e, HUIFENG, 8103).count(remove), 1)
        self.assertIsNone(marker(e.state, e.actor))
        self.assertNotIn(remove, f.route(HUIFENG, 8103))
        self.assertEqual(self.route.attack(f, e).damage_remaining, 0)

    def test_wuhen_escape_retry_never_duplicates_or_extends_marker(self):
        f, e = self.ready()
        with patch.object(f.store, '_commit', side_effect=OSError('暂缓无痕付款')):
            f.route(WUHEN, 8104)
        self.assertFalse(e.last_result['accepted'])
        self.assertFalse(e.state and marker(e.state, e.actor))
        original = f.store._commit

        def delayed(draft):
            if save.call_count == 2:
                raise OSError('暂缓无痕默认阶段记录')
            f.clock.advance(3.2)
            return original(draft)

        with patch.object(f.store, '_commit', side_effect=delayed) as save:
            initial = self.route.cast(f, e, WUHEN, 8104)
        self.assertEqual(save.call_count, 2)
        self.assertEqual(len(f.r.context['casts']), 1)
        mark = marker(e.state, e.actor)
        self.assertEqual(mark['until'], f.clock()+2)
        add = build_buff_add(e.actor, 1057, e.actor, mark['serial'], 2000)
        self.assertEqual(initial.count(add), 1)
        f.clock.advance(.251)
        self.assertNotIn(add, f.r.accepted(f.skills.poll_replies()))
        self.assertEqual(len(f.r.context['casts']), 2)
        self.assertNotIn(add, f.route(WUHEN, 8104))
        self.assertEqual(marker(e.state, e.actor), mark)

    def test_wuhen_escape_wuqu_replaces_only_previous_serial(self):
        f, e = self.ready((16122100,))
        self.route.cast(f, e, WUHEN, 8105)
        first = marker(e.state, e.actor)
        remove = build_buff_remove(e.actor, 1057, first['serial'])
        deadline = f.r.cooldowns[binding(WUHEN)['cd_id']]
        self.route.pump(f, .1)
        self.assertNotIn(remove, f.route(WUHEN, 8106))
        self.assertFalse(e.last_result['accepted'])
        self.assertEqual(marker(e.state, e.actor), first)
        self.route.pump(f, 1.45)
        with patch.object(f.store, '_commit', side_effect=OSError('暂缓无痕武曲付款')):
            self.assertNotIn(remove, f.route(WUHEN, 8107))
        self.assertEqual(marker(e.state, e.actor), first)
        self.assertIn(str(WUHEN_SECOND_BUFF), e.state['buffs'][str(e.actor)])
        paid = self.route.cast(f, e, WUHEN, 8107)
        second = marker(e.state, e.actor)
        self.assertNotEqual(second['serial'], first['serial'])
        self.assertEqual(second['until'], f.clock()+2)
        self.assertEqual(paid.count(remove), 1)
        self.assertEqual(paid.count(build_buff_add(e.actor, 1057, e.actor, second['serial'], 2000)), 1)
        self.assertNotIn(str(WUHEN_SECOND_BUFF), e.state['buffs'][str(e.actor)])
        self.assertEqual(f.r.cooldowns[binding(WUHEN)['cd_id']], deadline)
        self.route.pump(f, 1.55)
        hit = self.route.attack(f, e)
        self.assertEqual(hit.damage_remaining, hit.original_damage)
        self.assertEqual(marker(e.state, e.actor), second)


class WuhenEscapePlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = x = weiming.PlayerWeimingTests()
        self.addCleanup(x.doCleanups)
        duel.PlayerDaoshengTests.setUp(x, careers=(0, 1))
        duel.PlayerDaoshengTests.target_hp(x, 1000000, 1000000)
        x.duel()
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))

    def counter_weiming(self, leaf):
        x = self.x
        x.submitted(8111)
        actor = x.b.role['actor_id']
        before = x.b.state()
        packets = x.b.dispatch(request(WUHEN, 8112, 0, actor=actor, direction=0.))
        add, = (p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                and int.from_bytes(p[24:28], 'big') == 1057)
        self.assertEqual(int.from_bytes(add[41:45], 'big'), 2000)
        x.flush(4)
        job, = (j for j in x.service.transfers.jobs.values() if j.request.payload['source']['facts']['flow'] == 8111)
        self.assertEqual(job.request.payload['source']['facts']['phase'], leaf)
        self.assertTrue(job.ack.accepted)
        after = x.b.state()
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after['powers'][9], (1, 5))
        return marker(after['entry'], actor)

    def test_wuhen_escape_weiming_first_clears_actual_target_marker(self):
        self.assertIsNone(self.counter_weiming(18103101))

    def test_wuhen_escape_weiming_second_without_shadow_keeps_marker(self):
        self.x.cast(8110)
        self.x.settle()
        self.assertIsNotNone(self.counter_weiming(18103201))

    def test_wuhen_escape_original_second_button_then_jump_clears_once(self):
        from static.movement.test_native_jump_cleanup import frame
        self.check_second_button(frame(1105013, self.x.b.role['actor_id'], 8115), 1105013)

    def test_wuhen_escape_original_second_button_then_roll_clears_once(self):
        self.check_second_button(request(1107005, 8115, 0, actor=self.x.b.role['actor_id'], direction=0.), 1107005)

    def check_second_button(self, movement, spell):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x = self.x
        select_knack(x, 37002, 16122100, owner=x.b)
        actor = x.b.role['actor_id']
        x.b.dispatch(request(WUHEN, 8113, 0, actor=actor))
        old = marker(x.b.state()['entry'], actor)
        x.advance(1.55)
        packets = x.b.dispatch(request(WUHEN_SECOND, 8114, 0, actor=actor))
        mark = marker(x.b.state()['entry'], actor)
        self.assertEqual(packets.count(build_buff_remove(actor, 1057, old['serial'])), 1)
        self.assertEqual(packets.count(build_buff_add(actor, 1057, actor, mark['serial'], 2000)), 1)
        self.assertNotEqual(old['serial'], mark['serial'])
        x.advance(.4)
        packets = x.b.dispatch(movement)
        result = x.b.call(lambda: x.b.e.last_result)
        self.assertEqual((result['accepted'], result['spell'], result['flow']), (True, spell, 8115))
        self.assertEqual(packets.count(build_buff_remove(actor, 1057, mark['serial'])), 1)
        self.assertIsNone(marker(x.b.state()['entry'], actor))
