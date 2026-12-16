"""羽林宫固定入场奖励的重登恢复回归。"""
import copy
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from static.yulingong.test_yulingong import ACTOR, POLICIES, ROLE, TestMall, request
from native_instances import Instances
from native_dungeon_runtime import actor_id
from native_travel import Travel
from native_yulingong import Yulingong, battle_rows, prepare_death
import yulingong_protocol as wire


class YulingongEntryRewardRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.role = dict(ROLE, level=130)
        self.mall = self.new_mall()
        self.initial_wallets = copy.deepcopy(self.mall.store.state.wallets)
        self.events = []
        self.c = NS(role=self.role, active=(None, None, self.mall), session_nonce='entry-reward-recovery',
                    scene_ready=True, dungeon=object(), npcs=NS(scene=1, map_id=10012))
        self.c.travel = self.new_travel(self.mall, self.c.session_nonce)
        self.c.instances = Instances(self.mall, self.role, self.c.travel, self.c.npcs,
                                     self.c.session_nonce, self.emit)
        self.service = Yulingong(self.c, self.emit, wall_clock=lambda: 1000)
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))

    def emit(self, name, **fields):
        self.events.append((name, fields))

    def new_mall(self):
        mall = TestMall(self.path, policies=dict(POLICIES))
        mall.store.wall_clock = lambda: 1000
        return mall

    def new_travel(self, mall, nonce):
        return Travel(mall, self.role, nonce, self.emit,
            lambda location, *, prepare, instance_id=0: [b'scene'] if prepare else [],
            dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0))

    def enter(self):
        raw = request(wire.CHALLENGE, struct.pack('>4iB', 1, 0, 0, 0, 0))
        packets = self.service.handle_request(wire.CHALLENGE, raw)
        self.assertEqual(packets[0], wire.challenge_reply(1, 1, 1, 0, ACTOR))
        return raw

    def reconnect(self, mall, nonce):
        travel = self.new_travel(mall, nonce)
        self.c.active = (None, None, mall)
        self.c.travel = travel
        return travel

    def test_relogin_active_context_does_not_regrant_claimed_fixed_reward(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        claimed = copy.deepcopy(self.mall.store.state)
        instance_id = claimed.travel['instance']['id']
        self.assertEqual(claimed.wallets.get('native_money_27', 0),
                         self.initial_wallets.get('native_money_27', 0) + 200)
        self.assertTrue(claimed.travel['instance']['yulingong']['fixed_reward_claimed'])
        self.assertEqual(claimed.travel['instance']['phase'], 'active')

        reloaded = self.new_mall()
        resumed = self.reconnect(reloaded, 'entry-reward-relogin')
        self.assertEqual(resumed.restored_instance_id, instance_id)
        state = reloaded.store.state
        self.assertEqual(state.wallets, claimed.wallets)
        self.assertEqual(state.travel['instance']['phase'], 'active')
        self.assertTrue(state.travel['instance']['yulingong']['fixed_reward_claimed'])
        self.assertEqual(TestMall(self.path, policies=dict(POLICIES)).store.state.wallets,
                         claimed.wallets)

    def test_relogin_unconfirmed_loading_refunds_reservation_without_reward(self):
        self.enter()
        pending = self.mall.store.state.travel['pending']
        self.assertIsNotNone(pending)
        self.assertEqual(self.mall.store.state.travel['instance']['phase'], 'loading')
        self.assertNotIn('fixed_reward_claimed',
                         self.mall.store.state.travel['instance']['yulingong'])
        reserved = copy.deepcopy(self.mall.store.state)
        self.assertEqual(reserved.wallets, self.initial_wallets)

        reloaded = self.new_mall()
        self.reconnect(reloaded, 'entry-reward-loading-relogin')
        state = reloaded.store.state
        self.assertIsNone(state.travel['pending'])
        self.assertIsNone(state.travel['instance'])
        self.assertEqual(state.wallets, self.initial_wallets)
        self.assertEqual(state.travel['yulingong']['stamina'], 100)
        self.assertEqual(TestMall(self.path, policies=dict(POLICIES)).store.state.wallets,
                         self.initial_wallets)

    def test_legacy_active_context_relogin_pays_once_and_victory_does_not_repeat(self):
        self.enter()
        self.assertTrue(self.c.travel.loaded(43001, 2))
        legacy = copy.deepcopy(self.mall.store.state)
        context = legacy.travel['instance']
        self.assertEqual(context['phase'], 'active')
        del context['yulingong']['fixed_reward_claimed']
        del context['yulingong']['fire']
        # 构造修复前的存档：挑战已进行，但尚无领取标记且入场奖励未到账。
        legacy.wallets = copy.deepcopy(self.initial_wallets)
        self.mall.store._commit(legacy)

        reloaded = self.new_mall()
        self.assertEqual(reloaded.store.state.wallets, self.initial_wallets)
        self.assertNotIn('fixed_reward_claimed',
                         reloaded.store.state.travel['instance']['yulingong'])
        self.reconnect(reloaded, 'entry-reward-legacy-relogin')
        state = reloaded.store.state
        expected_balance = self.initial_wallets.get('native_money_27', 0) + 200
        self.assertEqual(state.wallets.get('native_money_27', 0), expected_balance)
        self.assertEqual(state.travel['instance']['phase'], 'active')
        self.assertTrue(state.travel['instance']['yulingong']['fixed_reward_claimed'])

        proposed = copy.deepcopy(state)
        context = proposed.travel['instance']
        rows = battle_rows(context)
        for row in rows:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']), now=1000)
        reloaded.store._commit(proposed)

        persisted = TestMall(self.path, policies=dict(POLICIES)).store.state
        self.assertEqual(persisted.wallets.get('native_money_27', 0), expected_balance)
        self.assertEqual(persisted.travel['instance']['phase'], 'complete')
        self.assertTrue(persisted.travel['instance']['yulingong']['fixed_reward_claimed'])


if __name__ == '__main__':
    unittest.main()
