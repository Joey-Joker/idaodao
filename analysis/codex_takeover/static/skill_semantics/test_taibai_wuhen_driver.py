"""原微明驱影接管、太白脱离标记和逐段受方结算。"""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_remove
from native_player_combat_skills import LEAVES, WEIMING
from native_taibai_mechanics import WUHEN, WUHEN_SECOND
from static.skill_semantics import test_player_combat_taibai_tianfeng as tianfeng
from static.skill_semantics import test_player_combat_weiming_driver as driver
from static.skill_semantics import test_taibai_wuhen_escape as escape
from static.skill_semantics.player_daosheng_20261117 import test_main as duel
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class DriverOriginalTests(unittest.TestCase):
    def test_weiming_takeover_and_block_conditions_match_original_rows(self):
        path = Path(__file__).with_name('taibai_wuhen_driver_source_20261212.json')
        data = json.loads(path.read_bytes())
        skills = data['logical']['rows']
        takeover, actions = skills[str(driver.DRIVER)]['LogicFunc']['frames'][0]
        self.assertEqual(takeover[0][:4], ['IsHaveBuff', 'EventSource', 'ID', '180101'])
        self.assertEqual(takeover[1:], [['IsHaveSkillDeco', 'EventSource', '0', '18112200'], ['Not'], ['And']])
        self.assertIn(['ComboToSchannel'], actions)
        self.assertIn(['ClearBuff', '99', 'All', 'EventTarget', 'ID', '1057'], actions)
        self.assertEqual(data['buff']['rows']['180201']['name'], '傀儡5连击中')
        for leaf in LEAVES[WEIMING][1:]:
            row = skills[str(leaf)]
            (conditions, block), (interrupt, stop) = row['NeedsStatusFunc']['frames']
            self.assertEqual([c[:4] for c in conditions], [
                ['IsHaveBuff', 'EventTarget', 'ID', '161140'],
                ['IsHaveBuff', 'EventTarget', 'ID', '1057'],
                ['IsHaveBuff', 'EventSource', 'ID', '180201'], ['And'], ['Or']])
            self.assertEqual(interrupt[0][:4], ['IsHaveBuff', 'EventSource', 'ID', '181407'])
            self.assertEqual(block, [['BlockEvent', 'All']])
            self.assertEqual(stop, block)
            guard, ops = row['PreCastFunc']['frames'][0]
            self.assertEqual(guard[0][:4], ['IsHaveBuff', 'EventSource', 'Group', '180201'])
            self.assertIn(['ModifyEventSkill', 'CooperatorType', 'Replace', 'Puppet', 'Cooperator', '0'], ops)


class WuhenWeimingDriverTests(unittest.TestCase):
    def setUp(self):
        self.x = x = driver.PlayerWeimingDriverTests()
        self.addCleanup(x.doCleanups)
        duel.PlayerDaoshengTests.setUp(x, careers=(0, 1))
        duel.PlayerDaoshengTests.target_hp(x, 1000000, 1000000)
        x.yin()
        x.duel()
        x.b.call(lambda: x.b.effect.powers.update({9: (0, 5)}))
        self.actor = x.b.e.actor

    def body(self, stages=1):
        for i in range(stages):
            self.x.cast(8420 + i)
            self.x.settle()

    def wuhen(self, second=False):
        x = self.x
        x.b.dispatch(request(WUHEN_SECOND if second else WUHEN, 8430 + int(second), 0,
                             actor=self.actor, direction=0.))
        mark = escape.marker(x.b.state()['entry'], self.actor)
        self.assertIsNotNone(mark)
        self.assertAlmostEqual(mark['until'] - x.now, 2)
        return mark

    def blocked(self, reason, leaf=18103201):
        x = self.x
        before = x.b.state()
        powers = x.a.state()['powers']
        # 先结算本段双方回执，再让常规轮询结算独立的杀意自然增长。
        x.player_poll(x.b)
        x.player_poll(x.a)
        job = x.driver_jobs()[-1]
        self.assertEqual(job.request.payload['source']['facts']['phase'], leaf)
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertEqual(job.ack.error, reason)
        self.assertIsNone(x.a.call(lambda: x.a.e._career_driver_parent.active))
        after = x.b.state()
        for key in ('hp', 'powers', 'file'):
            self.assertEqual(after[key], before[key])
        self.assertEqual(x.a.state()['powers'], powers)
        self.assertEqual(powers[9], (50, 100))
        x.flush(4)
        self.assertIs(x.driver_jobs()[-1], job)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(x.b.state()['powers'][9], before['powers'][9])
        self.assertEqual(x.a.state()['powers'][10], powers[10])

    def test_new_wuhen_after_driver_request_stops_shadow_without_hit_rewards(self):
        x = self.x
        self.body()
        x.driver_submitted()
        mark = self.wuhen()
        self.blocked('目标脱离阻止微明驱影续击')
        self.assertEqual(escape.marker(x.b.state()['entry'], self.actor), mark)
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        self.assertEqual(x.b.state()['powers'][9], (0, 5))
        x.advance(3.1)
        self.assertEqual(len(x.driver_jobs()), 1)

    def test_driver_clears_preexisting_wuhen_once_on_receiver_store_retry(self):
        x = self.x
        self.body()
        old = self.wuhen()
        x.flush(2)
        remove = build_buff_remove(self.actor, 1057, old['serial'])
        start = len(x.sent[self.actor])
        raw, _ = x.driver()
        x.answer_driver_retreat()
        x.a.pump()
        before = x.b.state()
        with patch.object(x.b.store, '_commit', side_effect=OSError('微明驱影受方保存失败')):
            x.b.pump()
            x.a.pump()
        self.assertEqual(x.b.state()['file'], before['file'])
        self.assertEqual(escape.marker(x.b.state()['entry'], self.actor), old)
        self.assertNotIn(remove, x.sent[self.actor][start:])
        self.assertEqual(x.b.state()['powers'][9], (0, 5))
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        x.advance(.26)
        x.flush(3)
        self.assertIsNone(escape.marker(x.b.state()['entry'], self.actor))
        self.assertEqual(x.b.state()['powers'][9], (1, 5))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        self.assertEqual(x.b.state()['hp'], before['hp'])
        x.finish_driver()
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.sent[self.actor][start:].count(remove), 1)
        self.assertEqual(len(x.driver_jobs()), 4)
        self.assertTrue(all(j.target_committed for j in x.driver_jobs()))
        self.assertEqual(x.a.state()['powers'][9], (50, 100))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))

    def test_wuqu_renewed_marker_survives_clear_of_previous_serial(self):
        x = self.x
        select_knack(x, 37002, 16122100, owner=x.b)
        self.body()
        old = self.wuhen()
        x.flush(2)
        x.driver_submitted()
        # 保留待提交请求，只推进两端采样，武曲二段在首次受方报价之前生效。
        x.now += 1.55
        for o in (x.a, x.b):
            o.call(o.sample)
        new = self.wuhen(second=True)
        self.assertNotEqual(new['serial'], old['serial'])
        self.blocked('目标脱离阻止微明驱影续击')
        self.assertEqual(escape.marker(x.b.state()['entry'], self.actor), new)

    def test_wuhen_between_shadow_hits_preserves_first_receipt_and_yang(self):
        x = self.x
        self.body()
        x.driver_submitted()
        x.flush(3)
        first, = x.driver_jobs()
        self.assertTrue(first.target_committed)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        mark = self.wuhen()
        hp = x.b.state()['hp']
        x.finish_driver()
        committed, stopped = x.driver_jobs()
        self.assertIs(committed, first)
        self.assertEqual(stopped.request.payload['source']['facts']['phase'], 18103301)
        self.assertEqual(stopped.ack.error, '目标脱离阻止微明驱影续击')
        self.assertFalse(stopped.target_committed)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.b.state()['powers'][9], (0, 5))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        self.assertEqual(escape.marker(x.b.state()['entry'], self.actor), mark)

    def test_qisha_exclusion_keeps_old_wuhen_on_last_leaf_takeover(self):
        x = self.x
        select_knack(x, 44103, 18112200)
        self.body(4)
        old = self.wuhen()
        x.flush(2)
        x.driver_submitted()
        self.blocked('目标脱离阻止微明驱影续击', 18103501)
        self.assertEqual(escape.marker(x.b.state()['entry'], self.actor), old)

    def test_yanhui_tag_blocks_driver_independently_of_wuhen(self):
        x = self.x
        town = tianfeng.TianfengPlayerTests()
        town.x, town.extra = x, ()
        town.equip_town()
        self.body(3)
        x.driver_submitted()
        tag = town.cast_town(8431)
        self.blocked('目标状态161140阻止微明驱影续击', 18103401)
        self.assertEqual(x.b.state()['entry']['buffs'][str(self.actor)]['161140'], tag)

    def test_wuji_interrupt_on_source_blocks_driver_before_quote(self):
        x = self.x
        self.body()
        x.driver()
        x.buff(x.a, 181407)
        x.answer_driver_retreat()
        x.a.pump()
        self.blocked('微明驱影已被无迹打断')

    def test_expired_escape_keeps_wuhen_counter_and_allows_shadow_hit(self):
        x = self.x
        self.body()
        x.driver()
        mark = self.wuhen()
        x.now += .25
        for o in (x.a, x.b):
            o.call(o.sample)
        x.answer_driver_retreat()
        x.a.pump()
        pending, = x.driver_jobs()
        self.assertEqual(pending.status, 'pending')
        x.now = mark['until']
        for o in (x.a, x.b):
            o.call(o.sample)
        hp = x.b.state()['hp']
        x.flush(4)
        self.assertTrue(pending.target_committed)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertEqual(x.b.state()['powers'][9], (1, 5))
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
