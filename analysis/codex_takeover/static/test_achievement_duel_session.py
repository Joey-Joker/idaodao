"""实际选角取得角色归属后恢复胜利，并在原初始条件包中发送。"""
from copy import deepcopy
from pathlib import Path
import socket
import sys
from threading import Event, Thread
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from achievement_duel_store import has_pending
from career_session import create_career_handlers
from native_purchase_store import PurchaseStore
from native_raid_team import RaidTeam, Registry


class AchievementDuelSessionTests(unittest.TestCase):
    def test_real_role_selection_recovers_after_lease_before_initial_conditions(self):
        from test_mall_wardrobe_achievements import WardrobeAchievementTests
        from test_career_session_integration import CANDIDATE

        fixture = WardrobeAchievementTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        winner = fixture.store
        old_limits = deepcopy(winner.state)
        old_limits.powers[0] = (1, 1)
        winner._commit(old_limits)
        loser = PurchaseStore(winner.path.parent / 'duel-session-loser.json', winner.actor + 1, {})
        loser._commit(deepcopy(loser.state))
        loser._commit(deepcopy(loser.state), duel_victory=(
            'e' * 32, winner.actor, 30, winner.path.name))
        before = winner.path.read_bytes()
        registry = Registry()
        session = create_career_handlers(CANDIDATE, lambda *a, **kw: None,
                                         team_registry=registry)[0]
        connection, client = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(client.close)
        session.bind_connection(connection)
        self.addCleanup(session.close)
        fixture.fixture.login(session)
        # 登录列表中的外观投影只能读取，不能抢领待恢复事件。
        self.assertEqual(winner.path.read_bytes(), before)
        self.assertTrue(has_pending(winner.path.parent, winner.actor, winner.path.name))
        calls = []
        recover = PurchaseStore.recover_duel_victories

        def recover_owned(store):
            self.assertIs(store, session.active[2].store)
            self.assertIs(type(session.team), RaidTeam)
            self.assertIs(registry.peers[session.team.lease.token].connection, connection)
            self.assertGreater(store.state.powers[0][1], 1)
            self.assertNotEqual(store.path.read_bytes(), before)
            self.assertTrue(has_pending(store.path.parent, store.actor, store.path.name))
            acquired = Event()

            def other_registry_user():
                with registry.lock:
                    acquired.set()

            worker = Thread(target=other_registry_user)
            worker.start()
            self.assertTrue(acquired.wait(2), '角色恢复不能持有Registry锁等待保存')
            worker.join(2)
            self.assertFalse(worker.is_alive())
            calls.append(store.actor)
            recover(store)

        with patch.object(PurchaseStore, 'recover_duel_victories', recover_owned):
            fixture.fixture.select(session, fixture.role)
        self.assertEqual(calls, [winner.actor])
        store = session.active[2].store
        self.assertEqual(store.state.achievements['counters']['8'], 1)
        self.assertFalse(has_pending(store.path.parent, store.actor, store.path.name))
        fixture.loaded(session)
        self.assertEqual(session.achievements.values[8], 1)
        self.assertEqual(session.achievements.values[5], 1)
        self.assertEqual(session.achievements.values[254], 30)
        saved = store.path.read_bytes()
        session.close()
        self.assertEqual(store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
