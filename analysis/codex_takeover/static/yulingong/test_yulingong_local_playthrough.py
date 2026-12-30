"""本地羽林宫规则：临时 Coordinator 的交易、重登与回执隔离。"""
import copy
import json
import struct
import unittest
from unittest.mock import patch

from static.yulingong import test_yulingong_session as session_fixture
from native_dungeon_runtime import actor_id
from native_items import EquipmentItem, NormalItem
from native_purchase_store import VERSION
from native_yulingong import battle_rows, prepare_cycle, prepare_death
from yulingong_catalog import campaign_nodes, node_at
from yulingong_state import ensure
import yulingong_protocol as wire


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(mid, body, actor, tick=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


class LocalCoordinatorFixture(unittest.TestCase):
    def setUp(self):
        self.game = session_fixture.YulingongSessionTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.c = self.game.c
        self.actor = self.game.actor

    @property
    def store(self):
        return self.c.active[2].store

    def send(self, mid, body):
        return self.c.handle_request(mid, self.game.req(mid, body))

    def reply(self, packets, mid):
        replies = [packet for packet in packets if opcode(packet) == mid]
        self.assertEqual(len(replies), 1, [hex(opcode(packet)) for packet in packets])
        packet = replies[0]
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), mid, mid))
        return packet

    def assert_local_notice(self, packets):
        self.assertTrue(any('本地'.encode('utf8') in packet for packet in packets))

    def assert_saved(self):
        document = json.loads(self.store.path.read_bytes())
        self.assertEqual(document['version'], VERSION)
        self.assertEqual(document['travel']['yulingong'], self.store.state.travel['yulingong'])
        return document

    def query(self):
        packet = self.reply(self.send(wire.QUERY, struct.pack('>i', 1)), wire.QUERY_REPLY)
        levels, _ = struct.unpack_from('>2i', packet, 12)
        offset = 20 + 4 * levels
        route, count = struct.unpack_from('>2i', packet, offset)
        self.assertEqual((route, count), (1, 6))
        offset += 8
        camps = []
        for _ in range(count):
            nodes_count, = struct.unpack_from('>i', packet, offset)
            offset += 4
            nodes = []
            for _ in range(nodes_count):
                status, attempts, quality, affix_count = struct.unpack_from('>4i', packet, offset)
                offset += 16
                affixes = struct.unpack_from('>' + 'i' * affix_count, packet, offset)
                offset += 4 * affix_count + 8
                nodes.append(dict(status=status, attempts=attempts, quality=quality,
                                  affixes=list(affixes)))
            purchased_count, imprint_count = struct.unpack_from('>2i', packet, offset)
            offset += 8
            imprints = [list(struct.unpack_from('>2i', packet, offset + 8 * index))
                        for index in range(imprint_count)]
            offset += 8 * imprint_count
            selected, = struct.unpack_from('>i', packet, offset)
            offset += 4
            candidates = [list(struct.unpack_from('>2i', packet, offset + 8 * index))
                          for index in range(3)]
            offset += 24
            camps.append(dict(nodes=nodes, purchased_count=purchased_count, imprints=imprints,
                              selected=selected, candidates=candidates))
        imprint_count, = struct.unpack_from('>i', packet, offset)
        offset += 4 + 8 * imprint_count
        stamina, = struct.unpack_from('>i', packet, offset)
        return dict(camps=camps, stamina=stamina, forge=packet[offset + 16:])

    def snapshot(self):
        return copy.deepcopy(self.store.state), self.store.path.read_bytes()

    def assert_unchanged(self, snapshot):
        self.assertEqual(self.store.state, snapshot[0])
        self.assertEqual(self.store.path.read_bytes(), snapshot[1])

    def relog(self):
        self.c, scene = self.game.relog(self.c)
        self.game.c = self.c
        self.assert_saved()
        return scene

    def seed_progress(self, *, stamina=100, cleared=()):
        draft = copy.deepcopy(self.store.state)
        ensure(draft.travel).update(stamina=stamina, stamina_at=int(self.game.wall_clock()),
                                    cleared_nodes=sorted(set(cleared)))
        local = prepare_cycle(draft, 1, now=int(self.game.wall_clock()), can_reset=True)
        route_nodes, _, _ = campaign_nodes(1)
        local['cycles']['1']['cleared_nodes'] = sorted(set(cleared) & set(route_nodes))
        self.store._commit(draft)

    def seed_smelter(self, *, balance=1000):
        from yulingong_state import ensure_local
        draft = copy.deepcopy(self.store.state)
        ensure_local(draft.travel)
        draft.wallets['native_money_27'] = balance
        used = {item.position for item in draft.items if item.container == 2}
        position = next(pos for pos in range(128) if pos not in used)
        item = EquipmentItem(4030111, draft.next_guid, position, 0, flags=1)
        draft.next_guid += 1
        draft.items.append(item)
        self.store._commit(draft)
        return item

    def seed_materials(self, materials, *, balance=1000):
        from yulingong_state import ensure_local
        draft = copy.deepcopy(self.store.state)
        ensure_local(draft.travel)
        draft.wallets['native_money_27'] = balance
        used = {item.position for item in draft.items if item.container == 2}
        for template_id, count in materials.items():
            position = next(pos for pos in range(128) if pos not in used)
            draft.items.append(NormalItem(template_id, draft.next_guid, count, position, flags=1))
            draft.next_guid += 1
            used.add(position)
        self.store._commit(draft)

    def material_count(self, template_id):
        return sum(item.count for item in self.store.state.items
                   if item.template_id == template_id and item.container == 2)

    def challenge(self, *, double=0, training=False, camp=0):
        if not self.c.scene_ready:
            self.game.load(self.c, self.c.travel.location['map_id'])
        packets = self.send(wire.CHALLENGE, struct.pack('>4iB', 1, camp, 0, double, int(training)))
        reply = self.reply(packets, wire.CHALLENGE_REPLY)
        errors = [packet[12:].decode('utf8', errors='replace')
                  for packet in packets if opcode(packet) == 0x1343]
        self.assertEqual(struct.unpack_from('>4iQ', reply, 12),
                         (1, camp, 0, 0, self.actor), errors)
        return copy.deepcopy(self.store.state.travel['instance'])

    def arrive(self, context):
        self.game.load(self.c, context['map_id'])
        self.assertEqual(self.store.state.travel['instance']['phase'], 'active')
        self.assertIsNone(self.store.state.travel['pending'])

    def quit(self, context):
        reply = self.reply(self.send(wire.QUIT, struct.pack('>i', 0)), wire.QUIT_REPLY)
        self.assertEqual(struct.unpack_from('>i', reply, 12), (0,))
        self.game.load(self.c, context['origin']['map_id'])
        self.assertIsNone(self.store.state.travel['instance'])


class YulingongLocalChallengeTests(LocalCoordinatorFixture):
    def test_local_double_entry_pays_twice_once_and_active_exit_does_not_refund(self):
        self.seed_progress()
        initial = copy.deepcopy(self.store.state)
        cost = int(node_at(1, 1, 1)['Tili'])
        context = self.challenge(double=1)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100 - 2 * cost)
        self.assertEqual(self.store.state.wallets, initial.wallets)
        self.arrive(context)
        self.assertEqual(self.store.state.wallets.get('native_money_27', 0),
                         initial.wallets.get('native_money_27', 0) + 400)
        paid_wallets = copy.deepcopy(self.store.state.wallets)
        self.game.load(self.c, context['map_id'])
        self.assertEqual(self.store.state.wallets, paid_wallets)
        self.relog()
        self.assertEqual(self.store.state.wallets, paid_wallets)
        self.arrive(context)
        self.quit(context)
        self.assertEqual(self.store.state.wallets, paid_wallets)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100 - 2 * cost)
        self.assert_saved()

    def test_local_double_unconfirmed_entry_cancellation_refunds_exact_reservation(self):
        self.seed_progress()
        before = copy.deepcopy(self.store.state)
        self.challenge(double=1)
        self.assertEqual(self.store.state.travel['pending']['yulingong_stamina'],
                         2 * int(node_at(1, 1, 1)['Tili']))
        self.c.travel.cancel_pending()
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100)
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertIsNone(self.store.state.travel['pending'])
        self.relog()
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100)

    def test_local_double_unconfirmed_entry_relogin_refunds_without_reward(self):
        self.seed_progress()
        before = copy.deepcopy(self.store.state)
        self.challenge(double=1)
        self.relog()
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 100)

    def test_local_training_at_zero_stamina_has_no_entry_victory_or_forge_payout(self):
        self.seed_progress(stamina=0)
        before = copy.deepcopy(self.store.state)
        context = self.challenge(training=True, camp=1)
        self.arrive(context)
        draft = copy.deepcopy(self.store.state)
        current = draft.travel['instance']
        rows = battle_rows(current)
        for row in rows:
            prepare_death(draft, rows, actor_id(current['id'], row['boss_id']),
                          now=int(self.game.wall_clock()))
        self.assertEqual(current['phase'], 'complete')
        self.store._commit(draft)
        self.assertEqual(self.store.state.wallets, before.wallets)
        self.assertEqual(self.store.state.items, before.items)
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], [])
        self.assertEqual(self.store.state.travel['yulingong']['forge_total_score'], 0)
        self.quit(context)
        self.assertEqual(self.store.state.travel['yulingong']['stamina'], 0)
        self.assert_saved()

    def test_local_training_double_combination_fails_without_spending(self):
        self.seed_progress()
        self.game.load(self.c, self.c.travel.location['map_id'])
        before = self.snapshot()
        packets = self.send(wire.CHALLENGE, struct.pack('>4iB', 1, 0, 0, 1, 1))
        reply = self.reply(packets, wire.CHALLENGE_REPLY)
        self.assertNotEqual(struct.unpack_from('>i', reply, 24)[0], 0)
        self.assert_unchanged(before)


class YulingongLocalImprintTests(LocalCoordinatorFixture):
    def test_local_query_generate_select_relogin_and_reset_refunds_selected_and_pending(self):
        self.seed_materials({19211: 1})
        query = self.query()
        self.assertEqual(struct.unpack_from('>2i', query['forge']), (1, 0))
        initial = query['camps'][0]
        self.assertEqual((initial['purchased_count'], initial['imprints'], initial['candidates']),
                         (0, [], [[0, 0]] * 3))
        packets = self.send(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
        reply = self.reply(packets, wire.IMPRINT_GET + 1)
        self.assertEqual(struct.unpack_from('>4i', reply, 12), (1, 0, 0, 3))
        expected = [[1, 1], [14, 1], [6, 1]]
        self.assertEqual([list(struct.unpack_from('>2i', reply, 28 + 8 * index))
                          for index in range(3)], expected)
        self.assert_local_notice(packets)
        self.assertEqual(self.query()['camps'][0]['candidates'], expected)
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        # 新请求在候选未选时返回同组，不再扣费。
        self.send(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        selected = self.reply(self.send(wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, 1)),
                              wire.IMPRINT_SELECT + 1)
        self.assertEqual(struct.unpack_from('>6i', selected, 12), (1, 0, 1, 0, 14, 1))
        selected_camp = self.query()['camps'][0]
        self.assertEqual((selected_camp['imprints'], selected_camp['selected']), ([[14, 1]], 1))
        self.relog()
        self.assertEqual(self.query()['camps'][0], selected_camp)
        self.send(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)
        self.assertEqual(self.query()['camps'][0]['purchased_count'], 2)
        self.assertEqual(self.store.state.travel['yulingong']['local']['camps']['1:0']['spent'], 200)
        packets = self.send(wire.IMPRINT_RESET, struct.pack('>2i', 1, 0))
        self.assertEqual(struct.unpack_from('>3i', self.reply(packets, wire.IMPRINT_RESET + 1), 12),
                         (1, 0, 0))
        self.assert_local_notice(packets)
        self.assertEqual(self.material_count(19211), 0)
        self.assertEqual(self.store.state.wallets['native_money_27'], 1000)
        camp = self.store.state.travel['yulingong']['local']['camps']['1:0']
        self.assertEqual(camp, dict(imprints=[], candidates=[], selected=0, spent=0, roll=2))
        self.relog()
        self.assertEqual(self.query()['camps'][0], initial)

    def test_local_reset_without_material_and_select_without_candidates_are_explicit_failures(self):
        self.seed_materials({})
        before = self.snapshot()
        selected = self.reply(self.send(wire.IMPRINT_SELECT, struct.pack('>3i', 1, 0, 0)),
                              wire.IMPRINT_SELECT + 1)
        self.assertNotEqual(struct.unpack_from('>i', selected, 24)[0], 0)
        self.assert_unchanged(before)
        self.send(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
        before = self.snapshot()
        reset = self.reply(self.send(wire.IMPRINT_RESET, struct.pack('>2i', 1, 0)),
                           wire.IMPRINT_RESET + 1)
        self.assertNotEqual(struct.unpack_from('>i', reset, 20)[0], 0)
        self.assert_unchanged(before)

    def test_local_imprint_write_failure_preserves_wallet_and_receipt_then_retries_once(self):
        self.seed_materials({})
        raw = self.game.req(wire.IMPRINT_GET, struct.pack('>2i', 1, 0))
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local imprint disk failure')):
            with self.assertRaisesRegex(OSError, 'local imprint disk failure'):
                self.c.handle_request(wire.IMPRINT_GET, raw)
        self.assert_unchanged(before)
        self.c.handle_request(wire.IMPRINT_GET, raw)
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        self.assertEqual(len(self.store.state.travel['yulingong']['local']['receipts']), 1)
        before_retry = self.snapshot()
        self.c.handle_request(wire.IMPRINT_GET, raw)
        self.assert_unchanged(before_retry)
        self.assert_saved()


class YulingongLocalAffixTests(LocalCoordinatorFixture):
    def test_local_recon_consumes_first_and_later_material_and_survives_reload(self):
        self.seed_materials({19201: 2, 19202: 2})
        initial_wallets = copy.deepcopy(self.store.state.wallets)
        raw = self.game.req(wire.RECON, struct.pack('>3i', 1, 0, 0))
        packets = self.c.handle_request(wire.RECON, raw)
        reply = self.reply(packets, wire.RECON_REPLY)
        self.assertEqual(struct.unpack_from('>4i', reply, 12), (1, 0, 0, 0))
        self.assert_local_notice(packets)
        self.assertEqual((self.material_count(19201), self.material_count(19202)), (1, 2))
        first = copy.deepcopy(self.store.state.travel['yulingong']['local']['nodes']['1'])
        self.assertEqual(first['refreshes'], 1)
        self.assertTrue(first['affixes'])
        before_retry = self.snapshot()
        self.assertEqual(self.reply(self.c.handle_request(wire.RECON, raw), wire.RECON_REPLY), reply)
        self.assert_unchanged(before_retry)
        self.send(wire.RECON, struct.pack('>3i', 1, 0, 0))
        self.assertEqual((self.material_count(19201), self.material_count(19202)), (1, 1))
        second = copy.deepcopy(self.store.state.travel['yulingong']['local']['nodes']['1'])
        self.assertEqual(second['refreshes'], 2)
        self.assertNotEqual(second['affixes'], first['affixes'])
        queried = self.query()['camps'][0]['nodes'][0]
        self.assertEqual(queried, dict(status=2, attempts=second['attempts'],
                                      quality=second['quality'], affixes=second['affixes']))
        self.relog()
        self.assertEqual(self.store.state.travel['yulingong']['local']['nodes']['1'], second)
        self.assertEqual(self.query()['camps'][0]['nodes'][0], queried)
        self.assertEqual(self.store.state.wallets, initial_wallets)

    def test_local_recon_missing_material_and_locked_node_fail_without_changes(self):
        self.seed_materials({})
        before = self.snapshot()
        reply = self.reply(self.send(wire.RECON, struct.pack('>3i', 1, 0, 0)), wire.RECON_REPLY)
        self.assertNotEqual(struct.unpack_from('>i', reply, 24)[0], 0)
        self.assert_unchanged(before)
        self.seed_materials({19201: 1})
        before = self.snapshot()
        reply = self.reply(self.send(wire.RECON, struct.pack('>3i', 1, 0, 2)), wire.RECON_REPLY)
        self.assertNotEqual(struct.unpack_from('>i', reply, 24)[0], 0)
        self.assert_unchanged(before)

    def test_local_recon_write_failure_preserves_material_result_and_receipt(self):
        self.seed_materials({19201: 1})
        raw = self.game.req(wire.RECON, struct.pack('>3i', 1, 0, 0))
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local recon disk failure')):
            with self.assertRaisesRegex(OSError, 'local recon disk failure'):
                self.c.handle_request(wire.RECON, raw)
        self.assert_unchanged(before)
        self.c.handle_request(wire.RECON, raw)
        self.assertEqual(self.material_count(19201), 0)
        self.assertEqual(len(self.store.state.travel['yulingong']['local']['receipts']), 1)
        before_retry = self.snapshot()
        self.c.handle_request(wire.RECON, raw)
        self.assert_unchanged(before_retry)
        self.assert_saved()


class YulingongLocalSmelterTests(LocalCoordinatorFixture):
    def test_local_pending_reload_keep_and_same_inner_is_scoped_to_session_nonce(self):
        item = self.seed_smelter()
        raw = self.game.req(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0))
        packets = self.c.handle_request(wire.FORGE_DO, raw)
        self.assertEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_DO + 1), 12),
                         (0,))
        self.assert_local_notice(packets)
        pending = copy.deepcopy(self.store.state.travel['yulingong']['local']['forge']['pending'])
        first_nonce = self.c.session_nonce
        self.relog()
        self.assertNotEqual(self.c.session_nonce, first_nonce)
        self.assertEqual(self.store.state.travel['yulingong']['local']['forge']['pending'], pending)
        forge_wire = self.query()['forge']
        _, _, mode, guid, attr, value, count = struct.unpack_from('>iiBQiiB', forge_wire)
        self.assertEqual((mode, guid, attr, value, count),
                         (0, item.guid, pending['target_attr'], pending['value'], 0))

        packets = self.c.handle_request(wire.FORGE_DO, raw)
        self.assertEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_DO + 1), 12),
                         (0,))
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)
        self.assertEqual(self.store.state.travel['yulingong']['local']['forge']['roll'], 2)
        before_retry = self.snapshot()
        self.c.handle_request(wire.FORGE_DO, raw)
        self.assert_unchanged(before_retry)
        pending = copy.deepcopy(self.store.state.travel['yulingong']['local']['forge']['pending'])
        packets = self.send(wire.FORGE_SAVE, struct.pack('>iiB', 2, item.position, 1))
        self.assertEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_SAVE + 1), 12),
                         (0,))
        saved = {str(pending['target_attr']): pending['value']}
        self.relog()
        forge = self.store.state.travel['yulingong']['local']['forge']
        self.assertEqual(forge['items'][str(item.guid)], saved)
        self.assertIsNone(forge['pending'])
        self.assertEqual(self.store.state.wallets['native_money_27'], 800)

    def test_local_smelter_disk_failure_propagates_and_retry_commits_cost_and_receipt_once(self):
        item = self.seed_smelter()
        raw = self.game.req(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0))
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local smelter disk failure')):
            with self.assertRaisesRegex(OSError, 'local smelter disk failure'):
                self.c.handle_request(wire.FORGE_DO, raw)
        self.assert_unchanged(before)
        packets = self.c.handle_request(wire.FORGE_DO, raw)
        self.assertEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_DO + 1), 12),
                         (0,))
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        local = self.store.state.travel['yulingong']['local']
        self.assertEqual((local['forge']['roll'], len(local['receipts'])), (1, 1))
        before_retry = self.snapshot()
        self.c.handle_request(wire.FORGE_DO, raw)
        self.assert_unchanged(before_retry)
        self.assert_saved()

    def test_local_keep_disk_failure_preserves_pending_until_successful_retry(self):
        item = self.seed_smelter()
        self.send(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0))
        raw = self.game.req(wire.FORGE_SAVE, struct.pack('>iiB', 2, item.position, 1))
        before = self.snapshot()
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('local keep disk failure')):
            with self.assertRaisesRegex(OSError, 'local keep disk failure'):
                self.c.handle_request(wire.FORGE_SAVE, raw)
        self.assert_unchanged(before)
        packets = self.c.handle_request(wire.FORGE_SAVE, raw)
        self.assertEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_SAVE + 1), 12),
                         (0,))
        self.assertIsNone(self.store.state.travel['yulingong']['local']['forge']['pending'])
        self.assertEqual(self.store.state.wallets['native_money_27'], 900)
        self.assert_saved()

    def test_local_insufficient_currency_rejects_without_candidate_cost_or_receipt(self):
        item = self.seed_smelter(balance=99)
        before = self.snapshot()
        packets = self.send(wire.FORGE_DO, struct.pack('>iiBi', 2, item.position, 0, 0))
        self.assertNotEqual(struct.unpack_from('>i', self.reply(packets, wire.FORGE_DO + 1), 12)[0], 0)
        self.assert_unchanged(before)


if __name__ == '__main__':
    unittest.main()
