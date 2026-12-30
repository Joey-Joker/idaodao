"""实际临时Coordinator的魂渊专项；由主线程授予session slot后显式运行。

只隔离备份与既有fixture的HTTP入口，不替换schema、共享hook、伤害或
魂渊纯业务。十波均从真实NPC原HP走原技能请求，不种dead/通关进度。
疾跑致死使用明确的玩家1HP夹具，NPC攻击和速度封存均执行真实路径。
"""
from collections import Counter
import copy
import json
from pathlib import Path
import random
import struct
import unittest
from unittest.mock import patch

from static.yulingong import test_yulingong_session as fixture
from static.dungeons.test_dungeon_runtime import request as cast_request
from build_scene_probe import decode_scene
from native_dungeon_runtime import actor_id
from native_jump_cleanup import BUFF, START, STATUS_KEY
from native_yulingong_hunyuan import MAP_ID
from yulingong_state import progress
import native_career_speed_owner as speed
import yulingong_hunyuan as rules


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class HunyuanSessionTests(unittest.TestCase):
    def setUp(self):
        backup = patch('gm_core.backup_store', return_value=None)
        backup.start()
        self.addCleanup(backup.stop)
        self.game = fixture.YulingongSessionTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.c = self.game.c
        self.actor = self.game.actor
        self.flow = 4000
        self.bind_hunyuan_clock()
        self.origin = copy.deepcopy(self.c.travel.location)
        self.game.load(self.c, self.origin['map_id'])
        self.assertIsNotNone(self.c.hunyuan)
        before = self.snapshot()
        self.c.hunyuan.query()
        self.assert_unchanged(before)

    @property
    def store(self):
        return self.c.active[2].store

    @property
    def state(self):
        return self.store.state.travel['yulingong']['local']['hunyuan']

    def bind_hunyuan_clock(self):
        self.c.hunyuan.dungeon.clock = self.game.clock
        self.c.hunyuan.dungeon.rng = random.Random(0)

    def snapshot(self):
        return copy.deepcopy(self.store.state), self.store.path.read_bytes()

    def assert_unchanged(self, before):
        self.assertEqual(self.store.state, before[0])
        self.assertEqual(self.store.path.read_bytes(), before[1])

    def assert_saved(self):
        saved = json.loads(self.store.path.read_bytes())
        self.assertEqual(saved['travel'], self.store.state.travel)
        self.assertEqual(saved['wallets'], self.store.state.wallets)

    def reserve(self, request_id='hunyuan-session-enter'):
        result, packets = self.c.hunyuan.challenge(1, 1, request_id=request_id)
        scene = decode_scene(next(p for p in packets if opcode(p) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['instance']), (MAP_ID, result['instance_id']))
        self.assertEqual(self.store.state.travel['instance']['phase'], 'loading')
        self.assertEqual(self.store.state.travel['pending']['yulingong_stamina'], 15)
        return result

    def enter(self):
        result = self.reserve()
        self.game.load(self.c, MAP_ID)
        runtime = self.c._dungeon_runtime()
        self.assertIs(runtime, self.c.hunyuan.dungeon)
        self.assertEqual(runtime.context['id'], result['instance_id'])
        self.assertEqual(runtime.context['phase'], 'active')
        self.assertIsNone(self.store.state.travel['pending'])
        return runtime

    def spawn(self, wave):
        runtime = self.c._dungeon_runtime()
        row = runtime.rows[wave]
        if wave:
            self.game.clock.advance(3.1)
        for _ in range(6):
            self.game.sample(self.c, row['position']['x'] + 2000, row['position']['y'], MAP_ID)
            runtime.poll_replies()
            node = runtime.boss
            if node is not None and node['actor'] == actor_id(runtime.instance, wave + 1):
                break
        self.assertIsNotNone(runtime.boss)
        self.assertEqual(runtime.index, wave)
        self.assertEqual(runtime.boss['hp'], (3000, 3000))
        self.assertEqual(runtime.boss['row']['template_id'], 2698004 if wave == 9 else 2694222)
        self.assertEqual(runtime.context['hp'][str(runtime.boss['actor'])], [3000, 3000])
        return runtime.boss

    def kill_wave(self, wave):
        runtime = self.c._dungeon_runtime()
        node = self.spawn(wave)
        actor = node['actor']
        for _ in range(100):
            if actor in runtime.context['dead']:
                break
            self.game.clock.advance(3)
            self.game.sample(self.c, node['physical'][0] - 100, node['physical'][1], MAP_ID)
            self.flow += 1
            packets = self.c.handle_request(0x172,
                cast_request(17100001, self.flow, actor, actor=self.actor))
            self.c.poll_replies()
            entry = self.c.active[0].entry_skills
            self.assertTrue(entry.last_result['accepted'], entry.last_result)
            self.assertTrue(any(opcode(p) == 0x15f for p in packets)
                            or actor in runtime.context['dead'])
        self.assertIn(actor, runtime.context['dead'], runtime.context['hp'])
        self.assertEqual(runtime.context['hp'][str(actor)][0], 0)
        self.assertEqual(len(runtime.context['dead']), wave + 1)
        return actor

    def win_ten_waves(self):
        runtime = self.enter()
        actors = [self.kill_wave(wave) for wave in range(rules.WAVES)]
        self.assertEqual(runtime.context['dead'], actors)
        self.assertEqual(runtime.context['phase'], 'complete')
        self.assertEqual(runtime.context['hunyuan']['result'], 'win')
        self.assertEqual(self.state['highest_layer'], 1)
        self.assertIsNone(self.state['current_run'])
        self.assertEqual(list(self.state['pending_rewards']), ['1'])
        self.assert_saved()

    def relog(self):
        self.c, scene = self.game.relog(self.c)
        self.game.c = self.c
        self.bind_hunyuan_clock()
        self.game.load(self.c, scene['map_id'])
        return scene

    def test_ten_real_waves_claim_quit_and_cold_reconnect(self):
        self.win_ten_waves()
        wallet = copy.deepcopy(self.store.state.wallets)
        inventory = Counter()
        for item in self.store.state.items:
            inventory[item.template_id] += item.count
        result, packets = self.c.hunyuan.claim(1, request_id='hunyuan-session-claim')
        self.assertTrue(result['outcome']['claimed'])
        for item in self.store.state.items:
            inventory[item.template_id] -= item.count
        self.assertEqual(+(-inventory), Counter({19699: 13, 18031341: 3}))
        self.assertFalse(+inventory)
        for key, amount in (('silver', 5000000), ('native_money_26', 10500), ('native_money_27', 1)):
            self.assertEqual(self.store.state.wallets[key], wallet.get(key, 0) + amount)
        money = next(p for p in packets if opcode(p) == 0x6cd)
        self.assertEqual(struct.unpack_from('>Q', money, 20 + 26 * 8)[0],
                         self.store.state.wallets['native_money_26'])
        before = self.snapshot()
        self.assertEqual(self.c.hunyuan.claim(1, request_id='hunyuan-session-claim')[0], result)
        self.assert_unchanged(before)
        _, packets = self.c.hunyuan.quit(request_id='hunyuan-session-quit')
        scene = decode_scene(next(p for p in packets if opcode(p) == 0x3fd))
        self.assertEqual((scene['map_id'], scene['instance']), (self.origin['map_id'], 0))
        self.game.load(self.c, self.origin['map_id'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertFalse(self.c.hunyuan.dungeon.dungeon_units)
        self.assertEqual(self.c.travel.location['map_id'], self.origin['map_id'])
        self.relog()
        self.assertEqual(self.state['highest_layer'], 1)
        self.assertEqual(self.state['claimed_layers'], [1])
        self.assertIsNone(self.state['current_run'])
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.c.hunyuan.claim(1, request_id='hunyuan-session-claim-again')
        self.assert_unchanged(before)

    def test_loading_disconnect_refunds_entry_and_clears_run(self):
        stamina = progress(self.store.state.travel)['stamina']
        self.reserve()
        scene = self.relog()
        self.assertEqual((scene['map_id'], scene['instance']), (self.origin['map_id'], 0))
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertIsNone(self.state['current_run'])
        self.assertEqual(self.state['highest_layer'], 0)
        self.assertEqual(progress(self.store.state.travel)['stamina'], stamina)
        self.assert_saved()

    def test_active_disconnect_after_actual_first_wave_has_no_reward_or_refund(self):
        self.enter()
        self.kill_wave(0)
        stamina = progress(self.store.state.travel)['stamina']
        wallets, items = copy.deepcopy((self.store.state.wallets, self.store.state.items))
        scene = self.relog()
        self.assertEqual((scene['map_id'], scene['instance']), (self.origin['map_id'], 0))
        self.assertIsNone(self.state['current_run'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.state['highest_layer'], 0)
        self.assertFalse(self.state['pending_rewards'])
        self.assertEqual(progress(self.store.state.travel)['stamina'], stamina)
        self.assertEqual((self.store.state.wallets, self.store.state.items), (wallets, items))
        self.assert_saved()

    def test_entry_replace_failure_preserves_store_scene_and_request_id_for_retry(self):
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('hunyuan entry disk')):
            with self.assertRaisesRegex(OSError, 'hunyuan entry disk'):
                self.c.hunyuan.challenge(1, 1, request_id='hunyuan-session-entry-io')
        self.assert_unchanged(before)
        self.assertTrue(self.c.scene_ready)
        self.assertEqual(self.c.travel.location, self.origin)
        self.reserve(request_id='hunyuan-session-entry-io')

    def test_claim_replace_failure_keeps_real_ten_wave_entitlement_then_retries_once(self):
        self.win_ten_waves()
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('hunyuan claim disk')):
            with self.assertRaisesRegex(OSError, 'hunyuan claim disk'):
                self.c.hunyuan.claim(1, request_id='hunyuan-session-claim-io')
        self.assert_unchanged(before)
        self.assertTrue(self.c.hunyuan.claim(1, request_id='hunyuan-session-claim-io')[0]['outcome']['claimed'])
        self.assertEqual(self.state['claimed_layers'], [1])
        self.assertFalse(self.state['pending_rewards'])
        self.assert_saved()

    def test_quit_replace_failure_preserves_visible_npc_current_run_and_scene(self):
        runtime = self.enter()
        node = self.spawn(0)
        before = self.snapshot()
        entry_state = copy.deepcopy(self.c.active[0].entry_skills.state)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('hunyuan quit disk')):
            with self.assertRaisesRegex(OSError, 'hunyuan quit disk'):
                self.c.hunyuan.quit(request_id='hunyuan-session-quit-io')
        self.assert_unchanged(before)
        self.assertIs(runtime.boss, node)
        self.assertTrue(node['visible'])
        self.assertTrue(self.c.scene_ready)
        self.assertEqual(self.c.active[0].entry_skills.state, entry_state)
        self.c.hunyuan.quit(request_id='hunyuan-session-quit-io')
        self.assertIsNone(self.state['current_run'])
        self.game.load(self.c, self.origin['map_id'])
        self.assertIsNone(self.store.state.travel['instance'])

    def sprint_before_combat(self):
        runtime = self.enter()
        node = self.spawn(0)
        self.assertFalse(node['aggro'])
        # 只设置玩家低血测试初态；死亡必须由后面的原NPC伤害事务产生。
        draft = copy.deepcopy(self.store.state)
        draft.powers[0] = (1, draft.powers[0][1])
        self.store._commit(draft)
        self.c.active[2]._restore()
        source = Path(__file__).resolve().parents[1] / 'movement/jump_mount_regression_20261102_jump_baseline.json'
        recording = json.loads(source.read_bytes())
        raw = next(bytes.fromhex(row['hex']) for row in recording['events']
                   if row['kind'] == 'request' and row.get('mid') == 0x172
                   and int.from_bytes(bytes.fromhex(row['hex'])[32:36], 'big') == START)
        raw = bytearray(raw)
        raw[16:24] = self.actor.to_bytes(8, 'big')
        self.flow += 1
        raw[36:38] = self.flow.to_bytes(2, 'big')
        self.game.sample(self.c, node['physical'][0] - 100, node['physical'][1], MAP_ID)
        packets = self.c.handle_request(0x172, bytes(raw))
        entry = self.c.active[0].entry_skills
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertEqual(entry.state['status'][STATUS_KEY]['source_skill'], START)
        self.assertIn(str(BUFF), entry.state['buffs'][str(self.actor)])
        self.assertIn(speed.KEY, entry.state['status'])
        self.assertTrue(any(len(p) == 32 and opcode(p) == 0xda3 and p[22] == 11 for p in packets))
        node['aggro'] = True
        return runtime, node, entry

    def test_actual_sprint_speed_then_lethal_npc_attack_uses_exact_final_store(self):
        runtime, node, entry = self.sprint_before_combat()
        for _ in range(64):
            if self.store.state.powers[0][0] == 0:
                break
            self.game.sample(self.c, node['physical'][0] - 100, node['physical'][1], MAP_ID)
            self.assertGreater(entry.state['buffs'][str(self.actor)][str(BUFF)]['until'], self.game.clock())
            node['next_attack'] = 0
            runtime._attack((node['physical'][0] - 100, node['physical'][1], 1000, 0))
            self.game.clock.advance(0.1)
        self.assertEqual(self.store.state.powers[0][0], 0, self.game.fixture.events[-8:])
        self.assertEqual(runtime.context['phase'], 'complete')
        self.assertEqual(runtime.context['hunyuan']['result'], 'loss')
        self.assertIsNone(self.state['current_run'])
        self.assertEqual(self.state['highest_layer'], 0)
        self.assertFalse(self.state['pending_rewards'])
        self.assert_saved()
        scene = self.relog()
        self.assertEqual(scene['map_id'], self.origin['map_id'])
        self.assertEqual(self.store.state.powers[0][0], self.store.state.powers[0][1])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.state['current_run'])
        self.assertFalse(self.state['pending_rewards'])
        self.assert_saved()

    def test_lethal_npc_write_failure_keeps_sprint_and_retries_same_attack(self):
        runtime, node, entry = self.sprint_before_combat()
        commit = self.store._commit
        lethal_attempts = []

        def reject_lethal(draft):
            if draft.powers[0][0] == 0:
                lethal_attempts.append(copy.deepcopy(draft))
                raise OSError('hunyuan lethal disk')
            return commit(draft)

        for _ in range(64):
            self.game.sample(self.c, node['physical'][0] - 100, node['physical'][1], MAP_ID)
            self.assertGreater(entry.state['buffs'][str(self.actor)][str(BUFF)]['until'], self.game.clock())
            node['next_attack'] = 0
            before = self.snapshot()
            transient = copy.deepcopy(entry.state)
            rng = runtime.rng.getstate()
            with patch.object(self.store, '_commit', side_effect=reject_lethal):
                try:
                    runtime._attack((node['physical'][0] - 100, node['physical'][1], 1000, 0))
                except OSError as error:
                    self.assertEqual(str(error), 'hunyuan lethal disk')
                    self.assert_unchanged(before)
                    self.assertEqual(entry.state, transient)
                    self.assertEqual(runtime.rng.getstate(), rng)
                    break
            self.game.clock.advance(0.1)
        self.assertEqual(len(lethal_attempts), 1)
        self.assertEqual(lethal_attempts[0].travel['instance']['phase'], 'complete')
        self.assertEqual(runtime.context['phase'], 'active')
        self.assertIsNotNone(self.state['current_run'])
        self.assertIn(speed.KEY, entry.state['status'])
        runtime._attack((node['physical'][0] - 100, node['physical'][1], 1000, 0))
        self.assertEqual(self.store.state.powers[0][0], 0)
        self.assertEqual(runtime.context['hunyuan']['result'], 'loss')
        self.assertIsNone(self.state['current_run'])
        self.assertFalse(self.state['pending_rewards'])
        self.assert_saved()


if __name__ == '__main__':
    unittest.main()
