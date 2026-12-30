"""离渊阵末须按受方保存后的免控状态安装击飞及珑铸。"""
import copy
import unittest
from unittest.mock import patch

import native_career_tick_owner as tick
from static.skill_semantics import test_zhenwu_liyuan_finish_deadline as deadline


class LiyuanFinishImmunityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        deadline.LiyuanFinishDeadlineTests.setUpClass()
        cls.profiles = deadline.LiyuanFinishDeadlineTests.profiles

    ready = deadline.LiyuanFinishDeadlineTests.ready
    cast = deadline.LiyuanFinishDeadlineTests.cast
    prepare = deadline.LiyuanFinishDeadlineTests.prepare

    def test_immunity_change_rejects_stale_finish_and_next_tick_cleans_array(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, lease = self.prepare(private)
                node = owner.boss if private else owner.state['mobs'][actor]
                control = copy.deepcopy(entry.state['status']['career_controls'][str(actor)])
                owner.clock.now = area['until'] + .25
                commit = owner.store._commit
                saved = []

                def immune_commit(draft):
                    result = commit(draft)
                    node['control_immune'] = True
                    saved.append(True)
                    return result

                with patch.object(owner.store, '_commit', side_effect=immune_commit):
                    packets = tick.poll(entry)
                self.assertEqual(saved, [True])
                self.assertFalse(entry.controlled(actor), '保存后免控目标仍被离渊阵末击飞')
                self.assertEqual(entry.state['status']['career_controls'][str(actor)], control)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.assertNotIn('1004', entry.state.get('buffs', {}).get(str(actor), {}))
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (7, 0x161)
                                     and int.from_bytes(p[12:20], 'big') == actor for p in packets))
                self.assertEqual(packets, [])
                tick.poll(entry)
                self.assertNotIn('liyuan_area', entry.state['career_semantics']['0']['statuses'])
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.assertNotIn('1004', entry.state.get('buffs', {}).get(str(actor), {}))
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
