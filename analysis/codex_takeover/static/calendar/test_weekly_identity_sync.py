"""身份事务结束后仅在真实统计变动时同步周目标。"""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from native_identity import Identity


class WeeklyIdentitySyncTest(unittest.TestCase):
    def run_commit(self, *, new, changed, week_changed=False):
        actor = Identity.__new__(Identity)
        saved = SimpleNamespace(identity={'vitality': {'current': 100}},
                                weekly_calendar={'week': 1, 'statistics': {'4281': 0}}, equipped=[])
        actor.mall = SimpleNamespace(actor=1, store=SimpleNamespace(state=saved),
                                     snapshot_packets=lambda: [], money=lambda: b'money')
        calendar = Mock()
        calendar.packets.return_value = [b'weekly']
        actor.c = SimpleNamespace(calendar=SimpleNamespace(weekly=calendar))
        actor.role = {'level': 150}
        actor.emit = Mock()
        actor.vitality_packet = lambda: b'vitality'
        actor._publish_predicates = Mock()

        def commit(*args, **kwargs):
            if changed:
                saved.weekly_calendar['statistics']['4281'] = 1
            if week_changed:
                saved.weekly_calendar['week'] = 2
            return [], new

        actor.tx = SimpleNamespace(commit=commit)
        plan = {'identity': {'activities': {}}}
        with patch('native_items.build_update', return_value=b'equipment'):
            packets = actor._commit('cook', {}, b'request', plan, now_ms=1000)
        self.assertEqual(plan['weekly_level'], 150)
        return calendar, packets

    def test_changed_commit_syncs(self):
        calendar, packets = self.run_commit(new=True, changed=True)
        calendar.packets.assert_called_once_with({'week': 1, 'statistics': {'4281': 1}})
        self.assertIn(b'weekly', packets)

    def test_unchanged_tick_and_replay_do_not_sync(self):
        for new, changed in ((True, False), (False, True)):
            calendar, packets = self.run_commit(new=new, changed=changed)
            calendar.packets.assert_not_called()
            self.assertNotIn(b'weekly', packets)

    def test_week_changed_with_equal_statistics_still_syncs(self):
        calendar, packets = self.run_commit(new=True, changed=False, week_changed=True)
        calendar.packets.assert_called_once_with({'week': 2, 'statistics': {'4281': 0}})
        self.assertIn(b'weekly', packets)


if __name__ == '__main__':
    unittest.main()
