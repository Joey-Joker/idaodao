"""燕回武曲逐次规避与161140目标拦截分别通过双端施放验证。"""
import hashlib
import json
from pathlib import Path
import unittest

from static.skill_semantics import test_player_combat_taibai_tianfeng as tianfeng
from static.skill_semantics import test_taibai_wuhen_driver as weiming
from static.skill_semantics import test_taibai_yanhui_evade as yanhui
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack


class YanhuiTagTests(unittest.TestCase):
    def test_original_tag_checks_and_town_grant_are_distinct_from_evasion(self):
        data = json.loads(Path(__file__).with_name('taibai_yanhui_tag_source_20261212.json').read_bytes())
        refs = data['logical']['refs']
        expected = [16101000 + stage * 100 + level for stage in range(2, 7) for level in range(1, 6)]
        self.assertEqual(refs['161140']['skill_ids'], expected)
        self.assertEqual(refs['161140']['function'], 'NeedsStatusFunc')
        self.assertEqual(refs['161140']['conditions'][0][:4], ['IsHaveBuff', 'EventTarget', 'ID', '161140'])
        self.assertEqual(refs['161140']['operations'], [['BlockEvent', 'All']])
        self.assertEqual(refs['161141']['skill_ids'], [])
        self.assertEqual(data['behavior']['row']['mID'], 161141)
        self.assertEqual(data['behavior']['field'], 'mID')
        buffs = data['buff']['rows']
        self.assertEqual(buffs['161140']['sName'], '燕回朝阳TAG')
        self.assertFalse(buffs['161140']['functions'])
        self.assertIn('SkillOutFunc', buffs['161141']['functions'])
        self.assertIn('落地之前规避大部分攻击', data['current']['original_description'])
        town = data['town']
        raw = Path(town['path']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), town['sha256'])
        table = json.loads(raw)
        self.assertEqual(len(table['rank_skills']), 20)
        for rank, skill in table['rank_skills'].items():
            row = table['rows'][str(skill)]
            self.assertEqual(town['rows'][rank], dict(id=skill, sha256=row['raw_sha256']))
            frame = row['functions']['LogicFunc']['frames'][1]
            self.assertEqual([op['operation_name'] for op in frame['conditions']], ['None'])
            grants = [[arg['value'] for arg in op['arguments']] for op in frame['operations']
                      if op['operation_name'] == 'AddBuff']
            self.assertIn(['EventSource', 'EventSource', '161140', '2000', '1', '0', '1', 'None'], grants)

    def check_retreat(self, x, wuqu=True):
        retreat = yanhui.YanhuiEvadeTests()
        retreat.x = x
        retreat.retreat()
        self.assertEqual(bool(retreat.marker()), wuqu)
        self.assertEqual(x.b.state()['powers'][9], (2 if wuqu else 0, 5))
        self.assertFalse({'161140', '161141'} & x.b.state()['entry']['buffs'].get(str(x.b.e.actor), {}).keys())
        return retreat

    def check_driver(self, *, wuqu=True, land=False):
        duel = weiming.WuhenWeimingDriverTests()
        self.addCleanup(duel.doCleanups)
        duel.setUp()
        x = duel.x
        if wuqu:
            select_knack(x, 36902, 16112100, owner=x.b)
            weiming.duel.PlayerDaoshengTests.target_hp(x, 1000000, 1000000)
        x.b.call(lambda: x.b.effect.powers.update({9: (5, 5)}))
        duel.body()
        retreat = self.check_retreat(x, wuqu)
        before = x.b.state()
        x.driver_submitted()
        x.flush(4)
        first, = x.driver_jobs()
        self.assertTrue(first.target_committed and first.ack.accepted, first.ack)
        self.assertEqual(first.ack.value['hit'], not wuqu)
        if wuqu:
            self.assertEqual(x.b.state()['hp'], before['hp'])
            self.assertEqual(x.a.state()['powers'][10], (0, 3))
        if land:
            retreat.air(False)
        x.finish_driver()
        jobs = x.driver_jobs()
        self.assertEqual([j.request.payload['source']['facts']['phase'] for j in jobs],
                         [18103201, 18103301, 18103401, 18103501])
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in jobs))
        self.assertEqual([j.ack.value['hit'] for j in jobs], [not wuqu] + [land or not wuqu] * 3)
        self.assertEqual(bool(retreat.marker()), wuqu and not land)
        self.assertEqual(x.a.state()['powers'][9], (50, 100))
        self.assertEqual(x.a.state()['powers'][10], (int(land or not wuqu), 3))
        self.assertEqual(x.b.state()['powers'][9], before['powers'][9])
        if wuqu and not land:
            self.assertEqual(x.b.state()['hp'], before['hp'])
        else:
            self.assertLess(x.b.state()['hp'][0], before['hp'][0])

    def test_wuqu_evades_four_shadow_hits_without_blocking_driver_or_granting_yang(self):
        self.check_driver()

    def test_landing_between_shadow_hits_only_ends_future_evasion(self):
        self.check_driver(land=True)

    def test_ordinary_yanhui_spends_all_sword_and_allows_four_shadow_hits(self):
        self.check_driver(wuqu=False)

    def test_wuqu_evades_five_tianfeng_inputs_without_control_and_allows_completion_sword(self):
        case = tianfeng.TianfengPlayerTests()
        self.addCleanup(case.doCleanups)
        x = case.prepare(target_career=1)
        select_knack(x, 36902, 16112100, owner=x.b)
        x.b.call(lambda: x.b.effect.powers.update({9: (5, 5)}))
        retreat = self.check_retreat(x)
        before = x.b.state()
        for index in range(5):
            _, job = case.cast(8730 + index)
            self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
            self.assertFalse(job.ack.value['hit'])
            self.assertTrue(retreat.marker())
            after = x.b.state()
            self.assertEqual(after['hp'], before['hp'])
            self.assertEqual(after['powers'][9], (2, 5))
            actor = str(x.b.e.actor)
            self.assertNotIn(actor, after['entry']['status'].get('career_controls', {}))
            self.assertFalse({'1004', '1005', '1049', '161140', '161141'} &
                             after['entry']['buffs'].get(actor, {}).keys())
            self.assertEqual(x.a.state()['powers'][9], (int(index == 4), 5))
            if index < 4:
                x.advance(.8)
