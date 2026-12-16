"""实际临时Coordinator、磁盘Store、LiveGM和冷重连的赛季事务专项。

历史大统领作为明确的解锁夹具写入；不声明本测试完成了实际技能通关。
"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
from yulingong_catalog import master_node_ids, campaign_nodes
from yulingong_final import candidates
from native_yulingong import battle_rows
from yulingong_season import catalog
from yulingong_plans import rating
import yulingong_protocol as wire


class CampaignSessionTests(LocalCoordinatorFixture):
    def command(self, operation, request_id):
        command = dict(action='yulingong_season', operation=operation, season_id=6)
        bus = self.c.gm.bus
        bus.submit(self.actor, command, request_id)
        self.c.gm.next_poll = 0
        packets = self.c.gm.poll()
        return bus.get(request_id), packets

    def test_three_actual_enter_leave_failures_exhaust_boss_budget_once(self):
        self.seed_progress(stamina=800, cleared=range(1, 21))
        for count in range(1, 4):
            context, _ = self.game.enter(self.c, camp=6, node=5)
            self.quit(context)
            cycle = self.store.state.travel['yulingong']['local']['cycles']['1']
            self.assertEqual(cycle['boss_failures'], {'21': count})
            before = self.snapshot()
            self.c.yulingong_dungeon.poll_replies()
            self.assert_unchanged(before)
        before = self.snapshot()
        packets = self.send(wire.CHALLENGE, struct.pack('>4iB', 1, 5, 4, 0, 0))
        response = self.reply(packets, wire.CHALLENGE_REPLY)
        self.assertEqual(struct.unpack_from('>i', response, 24)[0], -1)
        self.assert_unchanged(before)
        self.assertEqual(self.query()['camps'][5]['nodes'][4]['attempts'], 0)

    def test_season_actual_profile_reward_receipt_and_reconnect(self):
        self.seed_progress(cleared=master_node_ids(1))
        if not self.c.scene_ready:
            self.game.load(self.c, self.c.travel.location['map_id'])
        self.query()
        observed = self.store.state.travel['yulingong']['local']['season']['observed']
        self.assertEqual(observed, dict(highest_level=1, highest_zhanli=rating(self.c.profile)['zhanli']))
        row, packets = self.command('settle', 'a1' * 16)
        self.assertEqual(row['state'], 'applied', row['result'])
        self.assert_local_notice(packets)
        frozen = copy.deepcopy(self.store.state.travel['yulingong']['local']['season']['settled'])
        reward = catalog()['rewards'][str(frozen['reward_id'])]
        wallets = copy.deepcopy(self.store.state.wallets)
        row, packets = self.command('claim', 'a2' * 16)
        self.assertEqual(row['state'], 'applied', row['result'])
        self.assert_local_notice(packets)
        for kind, amount in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True):
            wallet = {1: 'bound_silver', 26: 'native_money_26', 27: 'native_money_27'}[kind]
            self.assertEqual(self.store.state.wallets[wallet], wallets.get(wallet, 0) + amount)
        self.assert_saved()
        before = self.snapshot()
        self.assertEqual(self.command('claim', 'a2' * 16)[0]['state'], 'applied')
        self.assert_unchanged(before)
        self.assertEqual(self.command('claim', 'a3' * 16)[0]['state'], 'error')
        self.assert_unchanged(before)
        scene = self.relog()
        self.game.load(self.c, scene['map_id'])
        season = self.store.state.travel['yulingong']['local']['season']
        self.assertEqual(season['settled'], frozen)
        self.assertIn('claim', season['claims'])
        before = self.snapshot()
        self.assertEqual(self.command('claim', 'a4' * 16)[0]['state'], 'error')
        self.assert_unchanged(before)

    def test_final_gm_configuration_live_rows_frozen_snapshot_and_cold_reconnect(self):
        self.seed_progress(stamina=800, cleared=master_node_ids(10))
        if not self.c.scene_ready:
            self.game.load(self.c, self.c.travel.location['map_id'])
        node = campaign_nodes(11)[0][0]
        command = dict(action='yulingong_final', operation='configure', route_id=11,
                       node_id=node, affix_ids=[candidates(11, node)[0]], boss_value=50)

        def submit(value, request_id):
            bus = self.c.gm.bus
            bus.submit(self.actor, value, request_id)
            self.c.gm.next_poll = 0
            self.c.gm.poll()
            return bus.get(request_id)

        row = submit(command, 'b1' * 16)
        self.assertEqual(row['state'], 'applied', row['result'])
        before = self.snapshot()
        self.assertEqual(submit(command, 'b1' * 16)['state'], 'applied')
        self.assert_unchanged(before)
        context, _ = self.game.enter(self.c, level=11)
        frozen = copy.deepcopy(self.store.state.travel['instance']['yulingong']['final'])
        self.assertEqual(frozen, {key: command[key] for key in
                                 ('route_id', 'node_id', 'boss_value')} |
                                 {'affixes': command['affix_ids']})
        actual_rows = copy.deepcopy(self.c.yulingong_dungeon.rows)
        self.assertEqual(actual_rows, battle_rows(self.store.state.travel['instance']))
        neutral = copy.deepcopy(self.store.state.travel['instance'])
        neutral['yulingong']['final'].update(affixes=[], boss_value=0)
        self.assertNotEqual(actual_rows, battle_rows(neutral))
        before = self.snapshot()
        self.assertEqual(submit(dict(command, boss_value=25), 'b2' * 16)['state'], 'error')
        self.assert_unchanged(before)
        scene = self.relog()
        self.game.load(self.c, scene['map_id'])
        self.assertEqual(self.store.state.travel['instance']['yulingong']['final'], frozen)
        self.assertEqual(self.c.yulingong_dungeon.rows, actual_rows)
        self.assert_saved()
        self.quit(context)
        self.assertEqual(submit(dict(command, boss_value=25), 'b3' * 16)['state'], 'applied')
        self.assertEqual(self.store.state.travel['yulingong']['local']['final'][f'11:{node}']['boss_value'], 25)
        self.assertEqual(frozen['boss_value'], 50)

    def test_native_discard_selected_card_removes_live_bonus_in_same_commit(self):
        item = self.seed_smelter(balance=5000)
        if not self.c.scene_ready:
            self.game.load(self.c, self.c.travel.location['map_id'])
        self.c.yulingong.gm_plans(dict(action='yulingong_plans', operation='save',
            plan_slot=1, slots={'card:1': str(item.guid)}, name='丢弃验证'), 'c1' * 16)
        self.c.yulingong.gm_plans(dict(action='yulingong_plans', operation='load',
            plan_slot=1), 'c2' * 16)
        self.game.enter(self.c)
        before = copy.deepcopy(self.c.profile)
        raw = self.game.req(0x3e80, struct.pack('>BBHii', 2, 2, item.position, 0, 71))
        snapshot = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('discard bonus disk')):
            self.assertTrue(self.c.handle_request(0x3e80, raw))
        self.assert_unchanged(snapshot)
        self.assertEqual(self.c.profile, before)
        packets = self.c.handle_request(0x3e80, raw)
        self.assertTrue(packets)
        self.assertFalse(any(current.guid == item.guid for current in self.store.state.items))
        expected = self.c.compose_live_profile(self.store.state)
        self.assertNotEqual(expected['fight'], before['fight'])
        self.assertEqual(self.c.profile['fight'], expected['fight'])
        self.assertEqual(self.c.profile['primary'], expected['primary'])
        self.assertEqual(self.store.state.powers[0][1], expected['powers'][0])
        self.assertEqual(self.c.profile['_yulingong_local']['loadout']['invalid'][0]['guid'], str(item.guid))
        self.assert_saved()
        snapshot = self.snapshot()
        self.c.handle_request(0x3e80, raw)
        self.assert_unchanged(snapshot)
        self.assertEqual(self.c.profile['fight'], expected['fight'])


if __name__ == '__main__':
    unittest.main()
