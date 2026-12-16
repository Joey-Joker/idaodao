"""本地GM冶炼：真实临时Coordinator、LiveGM与SQLite队列，不启动客户端。"""
import copy
from dataclasses import replace
import sqlite3
import struct
import unittest
from unittest.mock import patch

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
from gm_core import snapshot as gm_snapshot, validate_command
from native_growth_profile import apply_sources
import yulingong_protocol as wire
import yulingong_smelter as forge


class YulingongLocalGMSmelterTests(LocalCoordinatorFixture):
    def setUp(self):
        super().setUp()
        self.game.enter(self.c)
        self.c.hunyuan.query()
        self.item = self.seed_smelter(balance=5000)
        self.assertIs(self.c.gm.coordinator, self.c)
        self.bus = self.c.gm.bus
        self.sequence = 0
        self.reconnect()

    def data(self):
        return self.store.state.travel['yulingong']['local']['forge']

    def command(self, operation, *, request_id=None, **fields):
        command = dict(action='yulingong_smelter', operation=operation,
                       item_guid=str(self.item.guid), bag_pos=self.item.position)
        command.update(fields)
        validate_command(command, self.c.active[2].catalog.policies)
        if request_id is None:
            self.sequence += 1
            request_id = format(self.sequence, '032x')
        self.bus.submit(self.actor, command, request_id)
        self.c.gm.next_poll = 0
        packets = self.c.gm.poll()
        return self.bus.get(request_id), packets

    def applied(self, operation, **fields):
        row, packets = self.command(operation, **fields)
        self.assertEqual(row['state'], 'applied', row['result'])
        self.assertIn('本地', row['result'])
        self.assert_local_notice(packets)
        mid = wire.FORGE_DO if operation == 'smelt' else wire.FORGE_SAVE
        reply = self.reply(packets, mid + 1)
        if operation == 'smelt':
            code, success, guid, bag, position = struct.unpack_from('>iBQii', reply, 12)
            self.assertIn(success, (0, 1))
        else:
            code, guid, bag, position = struct.unpack_from('>iQii', reply, 12)
        self.assertEqual((code, guid, bag, position), (0, self.item.guid, 2, self.item.position))
        self.assertEqual(self.store.state.gm_history[row['id']]['command'], row['command'])
        self.assert_saved()
        return row, packets

    def reconnect(self):
        scene = self.relog()
        self.game.load(self.c, scene['map_id'])
        self.bus = self.c.gm.bus
        self.assertTrue(self.c.scene_ready)

    def test_published_panel_options_saved_attributes_and_pending_match_live_snapshot(self):
        before = self.snapshot()
        self.c.gm.next_poll = self.c.gm.last_publish = 0
        self.c.gm.poll()
        panel = self.bus.read_snapshot(self.actor)['yulingong_smelter']
        self.assert_unchanged(before)
        self.assertEqual(panel, gm_snapshot(self.c.active[2], self.c.role, self.c.profile, True)['yulingong_smelter'])
        self.assertEqual((panel['currency'], panel['forge_level'], panel['pending']), (5000, 1, None))
        self.assertEqual(panel['costs'], {'1': 100, '5': 100, '2': 300, '4': 200, '3': 200})
        item = next(item for item in panel['items'] if item['guid'] == str(self.item.guid))
        self.assertEqual(item['bag_pos'], self.item.position)
        self.assertEqual(item['attributes'], {})
        self.assertGreater(len(item['options']), 1)
        selected = item['options'][1]['AttrID']
        self.assertGreater(selected, len(item['options']))
        self.applied('smelt', forge_type=4, target_attr=selected)
        candidate = copy.deepcopy(self.data()['pending'])
        expected_pending = dict(candidate, guid=str(self.item.guid))
        panel = self.bus.read_snapshot(self.actor)['yulingong_smelter']
        self.assertEqual(panel['pending'], expected_pending)
        self.assertEqual(panel['pending']['target_attr'], selected)
        self.assertEqual(panel['currency'], 4800)
        self.applied('keep')
        panel = self.bus.read_snapshot(self.actor)['yulingong_smelter']
        self.assertIsNone(panel['pending'])
        item = next(item for item in panel['items'] if item['guid'] == str(self.item.guid))
        self.assertEqual(item['attributes'], {str(selected): candidate['value']})
        option = next(option for option in item['options'] if option['AttrID'] == selected)
        self.assertEqual(option['AttrValue'], candidate['value'])
        self.assertEqual(panel, gm_snapshot(self.c.active[2], self.c.role, self.c.profile, True)['yulingong_smelter'])

    def test_five_ui_modes_charge_actual_costs_and_preserve_saved_attributes_until_keep(self):
        for attr in (21011, 21211):
            self.applied('smelt', forge_type=4, target_attr=attr)
            self.applied('keep')
        saved = copy.deepcopy(self.data()['items'][str(self.item.guid)])
        for tab, mode, cost in ((0, 1, 100), (1, 5, 100), (2, 2, 300),
                                (3, 4, 200), (4, 3, 200)):
            with self.subTest(tab=tab, forge_type=mode):
                balance = self.store.state.wallets[forge.CURRENCY]
                roll = self.data()['roll']
                target = 21011 if mode == 2 else 21211 if mode == 4 else 0
                _, packets = self.applied('smelt', forge_type=mode, target_attr=target)
                self.assertEqual(self.store.state.wallets[forge.CURRENCY], balance - cost)
                self.assertEqual(self.data()['roll'], roll + 1)
                self.assertEqual(self.data()['items'][str(self.item.guid)], saved)
                success = self.reply(packets, wire.FORGE_DO + 1)[16]
                candidate = self.data()['pending']
                if success:
                    self.assertEqual((candidate['guid'], candidate['forge_type']), (self.item.guid, mode))
                    if mode in (2, 4):
                        self.assertEqual(candidate['target_attr'], target)
                    if mode == 3:
                        self.assertEqual(candidate['attributes'].keys(), saved.keys())
                        self.assertEqual(sum(candidate['attributes'].values()), sum(saved.values()))
                        self.assertTrue(all(1 <= tier <= 7 for tier in candidate['attributes'].values()))
                    self.applied('discard')
                else:
                    self.assertEqual(mode, 2)
                    self.assertIsNone(candidate)
                self.assertIsNone(self.data()['pending'])
                self.assertEqual(self.data()['items'][str(self.item.guid)], saved)
                self.assertEqual(self.store.state.wallets[forge.CURRENCY], balance - cost)

    def test_attribute_id_selection_keep_and_relogin_update_actual_profile(self):
        before = self.snapshot()
        row, _ = self.command('smelt', forge_type=4, target_attr=1)
        self.assertEqual(row['state'], 'error', row['result'])
        self.assertIn('目标属性不属于', row['result'])
        self.assertNotIn(row['id'], self.store.state.gm_history)
        self.assert_unchanged(before)
        baseline = copy.deepcopy(self.c.profile)
        self.applied('smelt', forge_type=4, target_attr=21011)
        candidate = copy.deepcopy(self.data()['pending'])
        self.assertEqual(candidate['target_attr'], 21011)
        self.assertEqual(self.c.profile['fight'], baseline['fight'])
        self.assertEqual(self.c.profile['primary'], baseline['primary'])
        expected = apply_sources(baseline, [forge._source(21011, candidate['value'])])
        self.applied('keep')
        self.assertIsNone(self.data()['pending'])
        self.assertEqual(self.data()['items'][str(self.item.guid)], {'21011': candidate['value']})
        self.assertNotEqual(expected['fight'], baseline['fight'])
        for key in ('primary', 'fight', 'powers'):
            self.assertEqual(self.c.profile[key], expected[key], key)
        self.assertEqual(self.store.state.powers[0][1], self.c.profile['powers'][0])
        self.assertEqual(self.c.profile['_yulingong_local']['smelter_guids'], [self.item.guid])
        self.assertEqual(self.c.active[0].entry_skills.profile['fight'], expected['fight'])
        self.assertEqual(self.c.active[1].profile['fight'], expected['fight'])
        self.assertEqual(self.c.gm.profile['fight'], expected['fight'])
        self.reconnect()
        self.assertEqual(self.c.profile['fight'], expected['fight'])
        self.assertEqual(self.c.profile['_yulingong_local']['smelter_guids'], [self.item.guid])
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)

    def test_pending_reload_and_discard_do_not_save_attributes_or_refund(self):
        baseline = copy.deepcopy(self.c.profile['fight'])
        self.applied('smelt', forge_type=4, target_attr=21011)
        candidate = copy.deepcopy(self.data()['pending'])
        self.assertEqual(self.c.profile['fight'], baseline)
        self.reconnect()
        self.assertEqual(self.data()['pending'], candidate)
        self.assertNotIn(str(self.item.guid), self.data()['items'])
        self.assertEqual(self.c.profile['fight'], baseline)
        self.applied('discard')
        self.assertIsNone(self.data()['pending'])
        self.assertNotIn(str(self.item.guid), self.data()['items'])
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.c.profile['fight'], baseline)
        self.reconnect()
        self.assertIsNone(self.data()['pending'])
        self.assertNotIn(str(self.item.guid), self.data()['items'])
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)

    def test_slot_replacement_rejects_stale_smelt_and_keep_but_allows_discard(self):
        other = self.seed_smelter(balance=5000)
        self.applied('smelt', forge_type=4, target_attr=21011)
        draft = copy.deepcopy(self.store.state)
        draft.items = [replace(item, position=other.position) if item.guid == self.item.guid
                       else replace(item, position=self.item.position) if item.guid == other.guid
                       else item for item in draft.items]
        self.store._commit(draft)
        for operation, fields, message in (
                ('smelt', dict(forge_type=4, target_attr=21011), '位置或编号已变化'),
                ('keep', {}, '位置或编号已变化'),
                ('keep', dict(item_guid=str(other.guid)), 'GUID与当前位置物品不符')):
            with self.subTest(operation=operation, fields=fields):
                before = self.snapshot()
                row, _ = self.command(operation, **fields)
                self.assertEqual(row['state'], 'error', row['result'])
                self.assertIn(message, row['result'])
                self.assertNotIn(row['id'], self.store.state.gm_history)
                self.assert_unchanged(before)
        self.applied('discard')
        self.assertIsNone(self.data()['pending'])
        self.assertEqual(self.data()['items'], {})
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)

    def test_identical_requests_replay_without_charging_or_replacing_new_candidates(self):
        first, _ = self.applied('smelt', forge_type=4, target_attr=21011)
        before = self.snapshot()
        replayed, _ = self.command('smelt', request_id=first['id'], forge_type=4, target_attr=21011)
        self.assertEqual(replayed['state'], 'applied')
        self.assertEqual(replayed['result'], first['result'])
        self.assert_unchanged(before)
        kept, _ = self.applied('keep')
        self.applied('smelt', forge_type=4, target_attr=21211)
        before = self.snapshot()
        replayed, _ = self.command('keep', request_id=kept['id'])
        self.assertEqual(replayed['state'], 'applied')
        self.assert_unchanged(before)
        discarded, _ = self.applied('discard')
        self.applied('smelt', forge_type=5, target_attr=0)
        before = self.snapshot()
        replayed, _ = self.command('discard', request_id=discarded['id'])
        self.assertEqual(replayed['state'], 'applied')
        self.assert_unchanged(before)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4500)
        self.assertEqual(self.data()['roll'], 3)
        self.assertEqual(len(self.store.state.gm_history), 5)
        changed = dict(first['command'], target_attr=21211)
        with self.assertRaisesRegex(ValueError, '重复请求内容不一致'):
            self.bus.submit(self.actor, changed, first['id'])
        self.assert_unchanged(before)

    def test_sqlite_ack_interruption_relogin_replays_committed_receipt_without_charging(self):
        request_id = 'a' * 32
        original_bus_path = self.bus.path
        with patch.object(self.bus, 'finish', side_effect=sqlite3.OperationalError('smelter ack interrupted')) as finish:
            row, packets = self.command('smelt', request_id=request_id, forge_type=4, target_attr=21011)
        finish.assert_called_once()
        self.assertEqual(row['state'], 'pending')
        self.assertEqual(packets, [])
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.data()['roll'], 1)
        candidate = copy.deepcopy(self.data()['pending'])
        receipt = copy.deepcopy(self.store.state.gm_history[request_id])
        self.assert_saved()
        self.reconnect()
        self.assertEqual(self.bus.path, original_bus_path)
        self.assertEqual(self.bus.get(request_id)['state'], 'pending')
        before = self.snapshot()
        row, packets = self.command('smelt', request_id=request_id, forge_type=4, target_attr=21011)
        self.assertEqual(row['state'], 'applied', row['result'])
        self.assertIn(self.reply(packets, wire.FORGE_DO + 1).hex(), receipt['result']['packets'])
        self.assertIn(self.c.active[2].money(), packets)
        self.assert_unchanged(before)
        self.assertEqual(self.data()['pending'], candidate)
        self.assertEqual(self.data()['roll'], 1)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.store.state.gm_history[request_id], receipt)

    def test_save_failure_keeps_balance_candidate_profile_and_receipt_unchanged(self):
        before = self.snapshot()
        profile = copy.deepcopy(self.c.profile)
        with patch.object(self.store, '_commit', side_effect=OSError('temporary smelter save failure')):
            row, _ = self.command('smelt', forge_type=4, target_attr=21011)
        self.assertEqual(row['state'], 'error', row['result'])
        self.assertIn('temporary smelter save failure', row['result'])
        self.assertNotIn(row['id'], self.store.state.gm_history)
        self.assert_unchanged(before)
        self.assertEqual(self.c.profile, profile)
        self.applied('smelt', forge_type=4, target_attr=21011)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.data()['roll'], 1)
        before = self.snapshot()
        with patch.object(self.store, '_commit', side_effect=OSError('temporary keep save failure')):
            row, _ = self.command('keep')
        self.assertEqual(row['state'], 'error', row['result'])
        self.assertIn('temporary keep save failure', row['result'])
        self.assertNotIn(row['id'], self.store.state.gm_history)
        self.assert_unchanged(before)
        self.assertEqual(self.c.profile, profile)
        self.applied('keep')
        self.assertIsNone(self.data()['pending'])
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.data()['roll'], 1)

    def test_keep_ack_interruption_relogin_replays_profile_without_requiring_pending(self):
        self.applied('smelt', forge_type=4, target_attr=21011)
        request_id = 'b' * 32
        with patch.object(self.bus, 'finish', side_effect=sqlite3.OperationalError('keep ack interrupted')) as finish:
            row, _ = self.command('keep', request_id=request_id)
        finish.assert_called_once()
        self.assertEqual(row['state'], 'pending')
        self.assertIsNone(self.data()['pending'])
        expected = copy.deepcopy(self.c.profile)
        receipt = copy.deepcopy(self.store.state.gm_history[request_id])
        self.reconnect()
        self.assertEqual(self.bus.get(request_id)['state'], 'pending')
        before = self.snapshot()
        row, packets = self.command('keep', request_id=request_id)
        self.assertEqual(row['state'], 'applied', row['result'])
        self.assertIn(self.reply(packets, wire.FORGE_SAVE + 1).hex(), receipt['result']['packets'])
        self.assertIn(self.c.active[2].money(), packets)
        self.assert_unchanged(before)
        for key in ('primary', 'fight', 'powers'):
            self.assertEqual(self.c.profile[key], expected[key], key)
        self.assertEqual(self.store.state.wallets[forge.CURRENCY], 4800)
        self.assertEqual(self.data()['roll'], 1)
        self.assertEqual(self.store.state.gm_history[request_id], receipt)


if __name__ == '__main__':
    unittest.main()
