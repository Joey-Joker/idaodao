import copy
import json
import struct
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_inventory_store as inventory_store
import native_partner_catalog as catalog
import native_partner_growth
import partner_gameplay
import partner_promotion_quests
import partner_protocol
import partner_state
import quest_protocol
from native_items import NormalItem
from native_partners import NativePartners
from native_force_quick import ForceQuick
from native_purchase_store import ItemPolicy, Offer, PurchaseError, PurchaseStore, VERSION

ACTOR = 0x100000010001
POLICIES = {int(row['frag_id']): ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for row in catalog.partners().values()}
POLICIES.update({tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in range(3330200, 3330204)})
POLICIES.update({int(row['nCostItemId']): ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                 for row in catalog.tables()['promote']})


class PartnerBusinessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'partner.json'
        self.events = []
        self.restores = 0
        self.role = dict(actor_id=ACTOR, career=2, level=110)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_owned_state_projects_locked_catalog_partners(self):
        service = self.service()
        packet, = service.handle_request(
            partner_protocol.LIST_REQ,
            struct.pack('>IIQQI', 29, partner_protocol.LIST_REQ, 1, ACTOR, partner_protocol.LIST_REQ) + b'\0')
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), partner_protocol.LIST_RSP)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], len(catalog.partners()))
        self.assertEqual(struct.unpack_from('>iiiiiBB', packet, 16)[:6], (1, 1, 0, 1, 0, 0))

    def test_partner_list_projection_serializes_concurrent_equipment_wear(self):
        service = self.service()
        state = service.mall.store.state.partners
        state['owned']['1'] = partner_state.new_partner()
        weapon = next(row for row in catalog.equipment().values() if row['ePos'] == 'PEP_WEAPON')
        template_id = int(weapon['nId'])
        quality = partner_gameplay.QUALITIES.index(weapon['eQuality']) + 1
        state['equipment'].append(dict(id=1, template_id=template_id,
                                       partner_id=0, slot=0, quality=quality))
        service.mall.store._commit(copy.deepcopy(service.mall.store.state))

        projection_started = threading.Event()
        finish_projection = threading.Event()
        wear_started = threading.Event()
        wear_finished = threading.Event()
        original_record = service._record
        call_lock = threading.Lock()
        calls = 0
        list_packets = []
        wear_packets = []
        errors = []

        def delayed_record(partner_id, progression, state=None):
            nonlocal calls
            with call_lock:
                calls += 1
                pause = calls == 1
            if pause:
                projection_started.set()
                if not finish_projection.wait(5):
                    raise TimeoutError('list projection was not released')
            return original_record(partner_id, progression, state)

        service._record = delayed_record

        def request(mid, body, sequence):
            return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body

        def list_request():
            try:
                list_packets.extend(service.handle_request(
                    partner_protocol.LIST_REQ,
                    request(partner_protocol.LIST_REQ, b'\0', 1)))
            except Exception as error:
                errors.append(error)

        def wear_request():
            wear_started.set()
            try:
                wear_packets.extend(service.handle_request(
                    partner_protocol.WEAR_REQ,
                    request(partner_protocol.WEAR_REQ, struct.pack('>3i', 1, 0, 1), 2)))
            except Exception as error:
                errors.append(error)
            finally:
                wear_finished.set()

        list_thread = threading.Thread(target=list_request)
        wear_thread = threading.Thread(target=wear_request)
        list_thread.start()
        try:
            self.assertTrue(projection_started.wait(2))
            wear_thread.start()
            self.assertTrue(wear_started.wait(2))
            wear_was_blocked = not wear_finished.wait(0.1)
        finally:
            finish_projection.set()
            list_thread.join(2)
            if wear_thread.ident is not None:
                wear_thread.join(2)

        self.assertTrue(wear_was_blocked)
        self.assertEqual(errors, [])
        self.assertTrue(list_packets)
        wear_reply = next(packet for packet in wear_packets
                          if int.from_bytes(packet[4:8], 'big') == partner_protocol.WEAR_RSP)
        self.assertEqual(struct.unpack_from('>i', wear_reply, 12)[0], 0)
        self.assertEqual(service.mall.store.state.partners['equipment'][0]['partner_id'], 1)

    def test_dispatch_refresh_timestamp_tracks_next_utc8_midnight(self):
        from test_partner_protocol import decode, OUTPUT

        boundary = int(datetime(2026, 11, 24, tzinfo=timezone(timedelta(hours=8))).timestamp())
        for now in (boundary - 1, boundary, boundary + 1, boundary + 86399):
            with self.subTest(now=now):
                service = self.service()
                service.mall.store.wall_clock = lambda now=now: now
                packet = service.initial()
                cpu, status, consumed = decode(0x3b9d970, packet[8:])
                self.assertEqual((status, consumed), (0, len(packet) - 8))
                next_midnight = ((now + 28800) // 86400 + 1) * 86400 - 28800
                self.assertEqual(cpu.read(OUTPUT + 4 + 0x372e0, 4), next_midnight)

    def test_locked_training_returns_decodable_error_without_consuming_materials(self):
        service = self.service([NormalItem(3330203, 1, 5, 0)])
        before = copy.deepcopy(service.mall.store.state)
        body = struct.pack('>iiiii', 1, 1, 1, 3330203, 1)
        request = struct.pack('>IIQQI', 28 + len(body), partner_protocol.TRAINING_REQ,
                              1, ACTOR, partner_protocol.TRAINING_REQ) + body

        packet, notice = service.handle_request(partner_protocol.TRAINING_REQ, request)

        from test_partner_protocol import decode
        _, status, consumed = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, consumed), (0, len(packet) - 8))
        self.assertEqual(int.from_bytes(packet[4:8], 'big'), partner_protocol.TRAINING_RSP)
        self.assertEqual(struct.unpack_from('>i', packet, 12), (-120008,))
        self.assertEqual(service.mall.store.state, before)
        self.assertFalse(self.path.exists())
        self.assertIn('尚未解锁'.encode(), notice)

    def test_unlock_reply_is_serialized_before_concurrent_training(self):
        partner_id = 1
        fragment_id = int(catalog.partners()[partner_id]['frag_id'])
        fragment_count = int(catalog.partners()[partner_id]['frag_count'])
        service = self.service([
            NormalItem(fragment_id, 1, fragment_count, 0),
            NormalItem(3330203, 2, 1, 1),
        ])
        unlock_committed = threading.Event()
        finish_unlock = threading.Event()
        training_started = threading.Event()
        training_finished = threading.Event()
        original_unlock = service.unlock
        unlock_packets = []
        training_packets = []
        errors = []

        def delayed_unlock(selected_partner):
            result = original_unlock(selected_partner)
            unlock_committed.set()
            if not finish_unlock.wait(5):
                raise TimeoutError('unlock response was not released')
            return result

        service.unlock = delayed_unlock

        def request(mid, body, sequence):
            return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body

        def unlock_request():
            try:
                unlock_packets.extend(service.handle_request(
                    partner_protocol.UNLOCK_REQ,
                    request(partner_protocol.UNLOCK_REQ, struct.pack('>i', partner_id), 1)))
            except Exception as error:
                errors.append(error)

        def train_request():
            training_started.set()
            try:
                body = struct.pack('>5i', partner_id, 5, 1, 3330203, 1)
                training_packets.extend(service.handle_request(
                    partner_protocol.TRAINING_REQ,
                    request(partner_protocol.TRAINING_REQ, body, 2)))
            except Exception as error:
                errors.append(error)
            finally:
                training_finished.set()

        unlock_thread = threading.Thread(target=unlock_request)
        training_thread = threading.Thread(target=train_request)
        unlock_thread.start()
        try:
            self.assertTrue(unlock_committed.wait(2))
            training_thread.start()
            self.assertTrue(training_started.wait(2))
            training_was_blocked = not training_finished.wait(0.1)
        finally:
            finish_unlock.set()
            unlock_thread.join(2)
            if training_thread.ident is not None:
                training_thread.join(2)

        self.assertTrue(training_was_blocked)
        self.assertEqual(errors, [])
        unlock_reply = next(packet for packet in unlock_packets
                            if int.from_bytes(packet[4:8], 'big') == partner_protocol.UNLOCK_RSP)
        training_reply = next(packet for packet in training_packets
                              if int.from_bytes(packet[4:8], 'big') == partner_protocol.TRAINING_RSP)
        self.assertEqual(struct.unpack_from('>i', unlock_reply, 12)[0], 0)
        self.assertEqual(struct.unpack_from('>i', training_reply, 12)[0], 0)
        expected = native_partner_growth.project_record(partner_id, partner_state.new_partner())
        expected['unlocked'] = 1
        self.assertEqual(unlock_reply, partner_protocol.build_unlock(0, expected))
        self.assertGreater(service.mall.store.state.partners['owned']['1']['level'], 1)

    def test_concurrent_partner_requests_keep_profile_packets_separate(self):
        partner_id = 1
        partner = catalog.partners()[partner_id]
        service = self.service([
            NormalItem(int(partner['frag_id']), 1, int(partner['frag_count']), 0),
            NormalItem(3330203, 2, 1, 1),
        ])
        unlock_post_started = threading.Event()
        finish_unlock_post = threading.Event()
        training_post_started = threading.Event()
        finish_training_post = threading.Event()
        training_dispatch_started = threading.Event()
        unlock_finished = threading.Event()
        training_finished = threading.Event()
        unlock_packets = []
        training_packets = []
        errors = []
        trace = []

        def prepare_profile(proposed):
            progression = proposed.partners['owned'].get('1')
            tag = 'trained' if progression and progression['level'] > 1 else 'unlocked'
            trace.append(('prepare', tag))
            return tag, proposed.powers

        def post_commit(tag):
            trace.append(('post-start', tag))
            if tag == 'unlocked':
                unlock_post_started.set()
                if not finish_unlock_post.wait(5):
                    raise TimeoutError('unlock profile sync was not released')
            else:
                training_post_started.set()
                if not finish_training_post.wait(5):
                    raise TimeoutError('training profile sync was not released')
            trace.append(('post-finish', tag))
            return [f'profile-{tag}'.encode()]

        def observe_training_dispatch(mid, inner):
            if mid == partner_protocol.TRAINING_REQ:
                training_dispatch_started.set()
            return original_dispatch(mid, inner)

        service = NativePartners(service.mall, self.role, lambda *a, **k: None,
                                 prepare_profile=prepare_profile, post_commit=post_commit)
        original_dispatch = service._handle_request
        service._handle_request = observe_training_dispatch

        def request(mid, body, sequence):
            return struct.pack('>IIQQI', 28 + len(body), mid, sequence, ACTOR, mid) + body

        def unlock_request():
            try:
                unlock_packets.extend(service.handle_request(
                    partner_protocol.UNLOCK_REQ,
                    request(partner_protocol.UNLOCK_REQ, struct.pack('>i', partner_id), 1)))
            except Exception as error:
                errors.append(error)
            finally:
                unlock_finished.set()

        def training_request():
            try:
                body = struct.pack('>5i', partner_id, 5, 1, 3330203, 1)
                training_packets.extend(service.handle_request(
                    partner_protocol.TRAINING_REQ,
                    request(partner_protocol.TRAINING_REQ, body, 2)))
            except Exception as error:
                errors.append(error)
            finally:
                training_finished.set()

        unlock_thread = threading.Thread(target=unlock_request)
        training_thread = threading.Thread(target=training_request)
        unlock_thread.start()
        try:
            self.assertTrue(unlock_post_started.wait(2))
            training_thread.start()
            self.assertTrue(training_thread.is_alive())
            training_entered_before_unlock_return = training_dispatch_started.wait(0.1)
            finish_unlock_post.set()
            self.assertTrue(training_dispatch_started.wait(2))
            self.assertTrue(training_post_started.wait(2))
            self.assertTrue(unlock_finished.wait(2))
            finish_training_post.set()
        finally:
            finish_unlock_post.set()
            finish_training_post.set()
            unlock_thread.join(2)
            if training_thread.ident is not None:
                training_thread.join(2)

        self.assertEqual(errors, [])
        self.assertTrue(training_finished.is_set())
        self.assertFalse(training_entered_before_unlock_return, repr(trace))
        self.assertIn(b'profile-unlocked', unlock_packets, repr(trace))
        self.assertIn(b'profile-trained', training_packets)
        self.assertNotIn(b'profile-unlocked', training_packets)

    def test_training_book_excess_matches_original_conversion_rates(self):
        for template_id, excess_books in ((3330201, 3), (3330202, 23), (3330203, 98)):
            with self.subTest(template_id=template_id):
                updated, returned = native_partner_growth.train(
                    partner_state.new_partner(), 1, 1, [(template_id, 1)], 110)
                self.assertEqual((updated['level'], updated['exp']), (2, 0))
                self.assertEqual(returned, excess_books)

        progression = dict(partner_state.new_partner(), exp=1500)
        updated, returned = native_partner_growth.train(progression, 1, 1, [(3330201, 1)], 110)
        self.assertEqual((updated['level'], updated['exp'], returned), (2, 500, 5))

    def restore(self):
        self.restores += 1

    def service(self, items=()):
        store = PurchaseStore(self.path, ACTOR, POLICIES, initial_items=items,
                              wall_clock=lambda: 1794900000, mono_clock=lambda: 100)
        mall = SimpleNamespace(store=store, _restore=self.restore, nonce='partner-test', snapshot_packets=lambda: [])
        return NativePartners(mall, self.role, lambda *a, **k: self.events.append((a, k)))

    def test_equipment_and_dispatch_survive_reload_and_project_in_native_list(self):
        service = self.service()
        state = service.mall.store.state.partners
        state['equipment'].append(dict(id=1, template_id=15113, partner_id=0, slot=3, quality=3))
        state['owned']['1'] = partner_state.new_partner()
        state['dispatches']['1001'] = dict(partner_ids=[1], started_at=1794890000, ready_at=1794893600, claimed=0)
        service.mall.store._commit(copy.deepcopy(service.mall.store.state))
        from test_partner_protocol import decode
        for active in (service, self.service()):
            packet = active.initial()
            _, status, consumed = decode(0x3b9d970, packet[8:])
            self.assertEqual((status, consumed), (0, len(packet) - 8))
            self.assertEqual(active.mall.store.state.partners, state)
        self.assertEqual(self.events, [])

    def test_owned_skills_allow_native_list(self):
        service = self.service()
        state = service.mall.store.state.partners
        state['owned']['1'] = partner_state.new_partner()
        state['skills']['1'] = list(map(int, catalog.partners()[1]['skills'].split(';')))
        service.mall.store._commit(copy.deepcopy(service.mall.store.state))
        from test_partner_protocol import decode
        packet = self.service().initial()
        _, status, consumed = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, consumed), (0, len(packet) - 8))
        self.assertEqual(self.events, [])

    def test_unlock_charges_bound_fragments_first_and_survives_restart(self):
        service = self.service([NormalItem(3330221, 1, 20, 0),
                                NormalItem(3330221, 2, 15, 1, flags=1)])
        service.mall.store.state.wallets = {'silver': 321}
        self.assertTrue(service.unlock(1))
        self.assertEqual(service.mall.store.state.items, [NormalItem(3330221, 1, 5, 0)])
        self.assertEqual(service.mall.store.state.wallets, {'silver': 321})
        reloaded = self.service()
        self.assertEqual(reloaded.mall.store.state.partners['owned']['1'], partner_state.new_partner())
        saved = self.path.read_bytes()
        self.assertFalse(reloaded.unlock(1))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.restores, 1)

    def test_insufficient_materials_and_locked_level_leave_state_unchanged(self):
        service = self.service([NormalItem(3330221, 1, 29, 0)])
        before = copy.deepcopy(service.mall.store.state)
        with self.assertRaisesRegex(PurchaseError, '碎片'):
            service.unlock(1)
        self.assertEqual(service.mall.store.state, before)
        self.assertFalse(self.path.exists())
        self.role['level'] = 100
        with self.assertRaisesRegex(PurchaseError, '101级'):
            service.unlock(1)
        self.assertEqual(service.mall.store.state, before)

    def test_atomic_replace_failure_preserves_materials_owned_and_live_bag(self):
        service = self.service([NormalItem(3330221, 1, 30, 0)])
        store = service.mall.store
        store._commit(copy.deepcopy(store.state))
        before, saved = copy.deepcopy(store.state), self.path.read_bytes()
        with patch.object(inventory_store, 'atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                service.unlock(1)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.restores, 0)
        self.assertEqual(self.events, [])
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])

    def test_stale_session_cannot_overwrite_other_session_unlock(self):
        items = [NormalItem(3330221, 1, 30, 0), NormalItem(3330222, 2, 30, 1)]
        first = self.service(items)
        first.mall.store._commit(copy.deepcopy(first.mall.store.state))
        second = self.service()
        first.unlock(1)
        saved = self.path.read_bytes()
        with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
            second.unlock(2)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_formation_gates_and_single_infight_persist(self):
        service = self.service()
        store = service.mall.store
        for partner_id in range(1, 8):
            store.state.partners['owned'][str(partner_id)] = partner_state.new_partner()
        self.role['level'] = 106
        with self.assertRaisesRegex(PurchaseError, '107级'):
            service.set_formation([1, 2, 3, 4, 5, 6, 7])
        self.assertFalse(self.path.exists())
        self.role['level'] = 107
        self.assertTrue(service.set_formation([1, 2, 3, 4, 5, 6, 7]))
        self.assertTrue(service.set_infight(7))
        reloaded = self.service()
        self.assertEqual(reloaded.mall.store.state.partners['battle_array'], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(reloaded.mall.store.state.partners['infight'], 7)
        saved = self.path.read_bytes()
        self.assertFalse(reloaded.set_formation([1, 2, 3, 4, 5, 6, 7]))
        self.assertFalse(reloaded.set_infight(7))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            reloaded.set_formation([1, 1, 0, 0, 0, 0, 0])
        with self.assertRaisesRegex(PurchaseError, '尚未解锁'):
            reloaded.set_infight(8)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_selection_replay_does_not_restore_previous_formation_or_infight(self):
        from test_offline_companion_progression import request, result

        service = self.service()
        store = service.mall.store
        draft = copy.deepcopy(store.state)
        for key in ('1', '2'):
            draft.partners['owned'][key] = partner_state.new_partner()
        store._commit(draft)

        for mid, fmt, first, second in (
            (partner_protocol.FORMATION_REQ, '>7i', (1, 2, 0, 0, 0, 0, 0), (2, 1, 0, 0, 0, 0, 0)),
            (partner_protocol.INFIGHT_REQ, '>i', (1,), (2,)),
        ):
            original = request(mid, struct.pack(fmt, *first), 10)
            replacement = request(mid, struct.pack(fmt, *second), 11)
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                self.assertEqual(result(service.handle_request(mid, original), mid + 1), -120008)
            self.assertEqual(result(service.handle_request(mid, original), mid + 1), 0)
            current = service.handle_request(mid, replacement)[0]
            saved = self.path.read_bytes()
            deployment = service.deployment_version
            self.assertEqual(service.handle_request(mid, original), [current])
            self.assertEqual(self.path.read_bytes(), saved)
            self.assertEqual(service.deployment_version, deployment)

    def test_v51_save_load_migrates_in_memory_then_commits_current_version(self):
        service = self.service()
        service.mall.store._commit(copy.deepcopy(service.mall.store.state))
        doc = json.loads(self.path.read_text(encoding='utf-8'))
        doc['version'] = 51
        doc.pop('story_opening');doc.pop('children')
        doc['social'].pop('reviews');doc['social'].pop('family_funds')
        doc['social'].pop('brewing')
        doc['social'].pop('wine_scores')
        doc['partners'] = dict(owned={}, battle_array=[], infight_array=[], active_acupoints={},
                               skills={}, equipment=[], dispatches={}, operations={})
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        migrated = self.service()
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(migrated.mall.store.state.partners, partner_state.initial())
        migrated.mall.store.commit_inventory([], migrated.mall.store.state.powers, {})
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8'))['version'], VERSION)

    def _promotion_session(self, service):
        quick = SimpleNamespace(snapshot=lambda state: quest_protocol.build_snapshot(ACTOR, 1794900000))
        calendar = SimpleNamespace(force_quick=quick)
        service.mall.money = lambda: b'money'
        return SimpleNamespace(active=(None, None, service.mall), role=self.role, calendar=calendar)

    @staticmethod
    def _quest_request(mid, quest_id):
        body = struct.pack('>IB', quest_id, 0)
        if mid == quest_protocol.COMMIT_REQ:
            body += struct.pack('>I', 0)
        return struct.pack('>IIQQI', 28 + len(body), mid, 1, ACTOR, mid) + body

    @staticmethod
    def _quest_result(packets, mid):
        response_id = {
            quest_protocol.ACCEPT_REQ: quest_protocol.ACCEPT_RSP,
            quest_protocol.COMMIT_REQ: quest_protocol.COMMIT_RSP,
        }[mid]
        packet = next(row for row in packets if int.from_bytes(row[4:8], 'big') == response_id)
        return int.from_bytes(packet[16:20], 'big', signed=True)

    def test_promotion_quest_stages_require_commit_video_and_materials(self):
        service = self.service()
        store = service.mall.store
        partner_id = 1
        quest_ids = partner_promotion_quests.PROMOTIONS[partner_id][1]
        material_id = int(partner_promotion_quests.PROMOTE_ROWS[partner_id]['nCostItemId'])
        favor_cap = partner_promotion_quests._favor_limit(partner_id)
        store.state.partners['owned'][str(partner_id)] = partner_state.new_partner()
        store.state.partners['owned'][str(partner_id)].update(level=106, friendly=favor_cap)
        store._commit(copy.deepcopy(store.state))
        session = self._promotion_session(service)

        self.role['level'] = 106
        below_role_level = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ,
            self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[0]))
        self.assertEqual(self._quest_result(below_role_level, quest_protocol.COMMIT_REQ), -1)
        self.assertEqual(store.state.wallets.get('bound_silver', 0), 0)

        self.role['level'] = 107
        self.assertEqual(self._quest_result(
            partner_promotion_quests.handle_request(
                session, quest_protocol.ACCEPT_REQ, self._quest_request(quest_protocol.ACCEPT_REQ, quest_ids[0])),
            quest_protocol.ACCEPT_REQ), 0)
        self.assertEqual(store.state.wallets.get('bound_silver', 0), 0)
        self.assertEqual(sum(item.count for item in store._exchange_candidates(store.state, material_id)), 0)
        below_partner_level = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ,
            self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[0]))
        self.assertEqual(self._quest_result(below_partner_level, quest_protocol.COMMIT_REQ), -1)

        proposed = copy.deepcopy(store.state)
        proposed.partners['owned'][str(partner_id)]['level'] = 107
        store._commit(proposed)

        before, saved = copy.deepcopy(store.state), self.path.read_bytes()
        with patch.object(inventory_store, 'atomic_replace', side_effect=OSError('disk full')):
            failed = partner_promotion_quests.handle_request(
                session, quest_protocol.COMMIT_REQ,
                self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[0]))
        self.assertEqual(self._quest_result(failed, quest_protocol.COMMIT_REQ), -1)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

        first_commit = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ, self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[0]))
        self.assertEqual(self._quest_result(first_commit, quest_protocol.COMMIT_REQ), 0)
        self.assertEqual(store.state.wallets['bound_silver'], 2_000_000)
        self.assertEqual(sum(item.count for item in store._exchange_candidates(store.state, material_id)), 1)
        saved = self.path.read_bytes()
        replay = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ, self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[0]))
        self.assertEqual(self._quest_result(replay, quest_protocol.COMMIT_REQ), -1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(store.state.wallets['bound_silver'], 2_000_000)

        accepted, committed = partner_promotion_quests.snapshot_rows(
            store, store.state, self.role['level'], 1794900000)
        other_first_quests = {ids[0] for pid, (_, ids, _) in partner_promotion_quests.PROMOTIONS.items()
                              if pid != partner_id}
        self.assertEqual({row.quest_id for row in accepted}, other_first_quests | {quest_ids[1]})
        self.assertIn(quest_ids[0], committed)
        self.assertEqual(self._quest_result(
            partner_promotion_quests.handle_request(
                session, quest_protocol.ACCEPT_REQ, self._quest_request(quest_protocol.ACCEPT_REQ, quest_ids[1])),
            quest_protocol.ACCEPT_REQ), 0)
        second_commit = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ, self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[1]))
        self.assertEqual(self._quest_result(second_commit, quest_protocol.COMMIT_REQ), 0)
        self.assertEqual(store.state.partners['promotion_quests']['1']['video_watched'], 1)
        self.assertEqual(store.state.wallets['bound_silver'], 4_000_000)
        self.assertEqual(sum(item.count for item in store._exchange_candidates(store.state, material_id)), 2)

        accepted, committed = partner_promotion_quests.snapshot_rows(
            store, store.state, self.role['level'], 1794900000)
        self.assertEqual({row.quest_id for row in accepted}, other_first_quests | {quest_ids[2]})
        self.assertEqual(accepted[0].counters[0], 0)
        third_request = self._quest_request(quest_protocol.COMMIT_REQ, quest_ids[2])
        before = copy.deepcopy(store.state)
        rejected = partner_promotion_quests.handle_request(session, quest_protocol.COMMIT_REQ, third_request)
        self.assertEqual(self._quest_result(rejected, quest_protocol.COMMIT_REQ), -1)
        self.assertEqual(store.state, before)

        self.assertTrue(partner_promotion_quests.complete_offline_event(
            store, *partner_state.PROMOTION_EVENTS[partner_id], role_level=self.role['level']))
        self.assertEqual(sum(item.count for item in store._exchange_candidates(store.state, material_id)), 2)
        third_commit = partner_promotion_quests.handle_request(session, quest_protocol.COMMIT_REQ, third_request)
        self.assertEqual(self._quest_result(third_commit, quest_protocol.COMMIT_REQ), 0)
        self.assertEqual(store.state.wallets['bound_silver'], 6_000_000)
        self.assertEqual(sum(item.count for item in store._exchange_candidates(store.state, material_id)), 3)
        accepted, committed = partner_promotion_quests.snapshot_rows(
            store, store.state, self.role['level'], 1794900000)
        self.assertEqual({row.quest_id for row in accepted}, other_first_quests)
        self.assertTrue(set(quest_ids) <= committed)

    def test_offline_promotion_event_legacy_state_compatibility(self):
        service = self.service()
        store = service.mall.store
        target = partner_state.PROMOTION_EVENTS[1]
        for mask, watched in ((None, None), (0, 0), (1, 0), (3, 0), (3, 1), (7, 0), (7, 1)):
            with self.subTest(mask=mask, watched=watched):
                draft = copy.deepcopy(store.state)
                row = partner_state.new_partner()
                row.update(level=107, friendly=partner_promotion_quests._favor_limit(1))
                draft.partners['owned']['1'] = row
                draft.partners['promotion_quests'].pop('1', None)
                if mask is not None:
                    draft.partners['promotion_quests']['1'] = dict(
                        accepted_at=1794900000, video_watched=watched, reward_mask=mask)
                store._commit(draft)
                cold = PurchaseStore(self.path, ACTOR, POLICIES, wall_clock=store.wall_clock)
                self.assertEqual(cold.state.partners, store.state.partners)
                before, saved = copy.deepcopy(store.state), self.path.read_bytes()
                if (mask, watched) == (3, 1):
                    self.assertTrue(partner_promotion_quests.complete_offline_event(
                        store, *target, role_level=107))
                    self.assertEqual(store.state.partners['promotion_quests']['1']['completed_event_id'], target[0])
                    self.assertEqual(store.state.items, before.items)
                    self.assertEqual(store.state.wallets, before.wallets)
                else:
                    with self.assertRaises(PurchaseError):
                        partner_promotion_quests.complete_offline_event(store, *target, role_level=107)
                    self.assertEqual(store.state, before)
                    self.assertEqual(self.path.read_bytes(), saved)

    def test_offline_promotion_event_107_gate_and_same_partner_replay(self):
        service = self.service()
        store = service.mall.store
        draft = copy.deepcopy(store.state)
        row = partner_state.new_partner()
        row.update(level=107, friendly=partner_promotion_quests._favor_limit(1))
        draft.partners['owned']['1'] = row
        draft.partners['promotion_quests']['1'] = dict(
            accepted_at=1794900000, video_watched=1, reward_mask=3)
        store._commit(draft)
        target = partner_state.PROMOTION_EVENTS[1]
        saved = self.path.read_bytes()
        with self.assertRaises(PurchaseError):
            partner_promotion_quests.complete_offline_event(store, *target, role_level=106)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertTrue(partner_promotion_quests.complete_offline_event(store, *target, role_level=107))
        for mask, advanced in ((3, 0), (7, 0), (7, 1)):
            with self.subTest(mask=mask, advanced=advanced):
                draft = copy.deepcopy(store.state)
                draft.partners['promotion_quests']['1']['reward_mask'] = mask
                if advanced:
                    base = catalog.partners()[1]
                    draft.partners['owned']['1'].update(advanced=1, adv_level=int(base['advanced_level']),
                                                        adv_progress=int(base['advanced_acup']))
                store._commit(draft)
                for active in (store, PurchaseStore(self.path, ACTOR, POLICIES, wall_clock=store.wall_clock)):
                    for level in (107, 108):
                        before, saved = copy.deepcopy(active.state), self.path.read_bytes()
                        self.assertFalse(partner_promotion_quests.complete_offline_event(
                            active, *target, role_level=level))
                        self.assertEqual(active.state, before)
                        self.assertEqual(self.path.read_bytes(), saved)
                    with self.assertRaises(PurchaseError):
                        partner_promotion_quests.complete_offline_event(active, *target, role_level=106)
                    self.assertEqual(self.path.read_bytes(), saved)

    def test_promotion_rejects_expired_materials_after_completed_story_event(self):
        material = int(partner_promotion_quests.PROMOTE_ROWS[1]['nCostItemId'])
        service = self.service([
            NormalItem(material, 1, 3, 0, flags=1, expire_time=1794900000, expire_duration=60),
            NormalItem(material, 2, 1, 1, flags=1),
        ])
        store = service.mall.store
        draft = copy.deepcopy(store.state)
        row = partner_state.new_partner()
        row.update(level=107, friendly=partner_promotion_quests._favor_limit(1))
        draft.partners['owned']['1'] = row
        draft.partners['promotion_quests']['1'] = dict(accepted_at=1794900000,
            video_watched=1, reward_mask=7, completed_event_id=partner_state.PROMOTION_EVENTS[1][0])
        store._commit(draft)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == material), 4)
        self.assertEqual(sum(i.count for i in store._exchange_candidates(store.state, material)), 1)
        before, saved = copy.deepcopy(store.state), self.path.read_bytes()
        mid = partner_protocol.ADVANCED_REQ
        raw = struct.pack('>IIQQIi', 32, mid, 1, ACTOR, mid, 1)
        packets = service.handle_request(mid, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner_protocol.ADVANCED_RSP)
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (1, -120008))
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_repeated_below_level_promotion_accept_returns_only_failure(self):
        service = self.service()
        self.role['level'] = 106
        store = service.mall.store
        store._commit(copy.deepcopy(store.state))
        before, saved = copy.deepcopy(store.state), self.path.read_bytes()
        session = self._promotion_session(service)
        quest_ids = (10937, 10900, 10897, 10894, 3849, 3846)
        with (patch.object(session.calendar.force_quick, 'snapshot') as snapshot,
              patch.object(store, '_commit', wraps=store._commit) as commit):
            for _ in range(63):
                for quest_id in quest_ids:
                    packets = partner_promotion_quests.handle_request(
                        session, quest_protocol.ACCEPT_REQ,
                        self._quest_request(quest_protocol.ACCEPT_REQ, quest_id))
                    self.assertEqual(packets, [quest_protocol.build_result(
                        quest_protocol.ACCEPT_RSP, quest_id, -1)])
            snapshot.assert_not_called()
            commit.assert_not_called()
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.restores, 0)
        self.assertEqual(self.events, [])

    def test_rejected_promotion_accept_of_future_stage_keeps_state(self):
        service = self.service()
        store = service.mall.store
        progression = partner_state.new_partner()
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(1))
        store.state.partners['owned']['1'] = progression
        store._commit(copy.deepcopy(store.state))
        before, saved = copy.deepcopy(store.state), self.path.read_bytes()
        session = self._promotion_session(service)
        for quest_id in partner_promotion_quests.PROMOTIONS[1][1][1:]:
            with self.subTest(quest_id=quest_id):
                packets = partner_promotion_quests.handle_request(
                    session, quest_protocol.ACCEPT_REQ,
                    self._quest_request(quest_protocol.ACCEPT_REQ, quest_id))
                self.assertEqual(packets, [quest_protocol.build_result(
                    quest_protocol.ACCEPT_RSP, quest_id, -1)])
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_successful_promotion_accept_keeps_snapshot_on_replay(self):
        service = self.service()
        store = service.mall.store
        store.state.partners['owned']['1'] = partner_state.new_partner()
        store._commit(copy.deepcopy(store.state))
        session = self._promotion_session(service)
        quest_id = partner_promotion_quests.PROMOTIONS[1][1][0]
        request = self._quest_request(quest_protocol.ACCEPT_REQ, quest_id)
        expected_snapshot = session.calendar.force_quick.snapshot(store.state)
        with patch.object(session.calendar.force_quick, 'snapshot',
                          wraps=session.calendar.force_quick.snapshot) as snapshot:
            first = partner_promotion_quests.handle_request(session, quest_protocol.ACCEPT_REQ, request)
            before, saved = copy.deepcopy(store.state), self.path.read_bytes()
            replay = partner_promotion_quests.handle_request(session, quest_protocol.ACCEPT_REQ, request)
            self.assertEqual(snapshot.call_count, 2)
        for packets in (first, replay):
            self.assertEqual(self._quest_result(packets, quest_protocol.ACCEPT_REQ), 0)
            self.assertEqual(packets[-1], expected_snapshot)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_rejected_promotion_cancel_does_not_create_quest_state(self):
        service = self.service()
        store = service.mall.store
        partner_id = 1
        progression = partner_state.new_partner()
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(partner_id))
        proposed = copy.deepcopy(store.state)
        proposed.partners['owned'][str(partner_id)] = progression
        store._commit(proposed)
        before, saved = copy.deepcopy(store.state), self.path.read_bytes()

        quest_id = partner_promotion_quests.PROMOTIONS[partner_id][1][0]
        body = struct.pack('>I', quest_id)
        request = struct.pack('>IIQQI', 28 + len(body), quest_protocol.CANCEL_REQ,
                              1, ACTOR, quest_protocol.CANCEL_REQ) + body
        packets = partner_promotion_quests.handle_request(
            self._promotion_session(service), quest_protocol.CANCEL_REQ, request)
        response = next(packet for packet in packets
                        if int.from_bytes(packet[4:8], 'big') == quest_protocol.CANCEL_RSP)

        self.assertEqual(int.from_bytes(response[16:20], 'big', signed=True), -1)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_direct_promotion_settles_unclaimed_silver_without_faking_video(self):
        service = self.service()
        store = service.mall.store
        partner_id = 1
        rule = partner_promotion_quests.PROMOTE_ROWS[partner_id]
        material_id, material_count = int(rule['nCostItemId']), int(rule['nCostItemNum'])
        store.state.partners['owned'][str(partner_id)] = partner_state.new_partner()
        progression = store.state.partners['owned']['1']
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(partner_id))
        store.state.partners['promotion_quests']['1'] = dict(
            accepted_at=1794900000, video_watched=0, reward_mask=0)
        offer = Offer('test.partner.promotion', material_id, material_count, 'points', 0, 1)
        store._offer(offer)
        proposed = copy.deepcopy(store.state)
        store._deliver(proposed, offer, 1)
        store._commit(proposed)

        before = store.state.wallets.get('bound_silver', 0)
        proposed = copy.deepcopy(store.state)
        with patch('companion_rewards.deliver'):
            partner_gameplay.apply(store, proposed, partner_protocol.ADVANCED_REQ,
                                   dict(partner_id=partner_id), 1794900000, 107)

        quest_state = proposed.partners['promotion_quests']['1']
        self.assertEqual(quest_state['video_watched'], 0)
        self.assertEqual(quest_state['reward_mask'], 7)
        self.assertEqual(proposed.partners['owned']['1']['advanced'], 1)
        self.assertEqual(proposed.wallets['bound_silver'] - before, 6_000_000)
        partner_state.validate(proposed.partners)

        store._commit(proposed)
        session = self._promotion_session(service)
        video_quest = partner_promotion_quests.PROMOTIONS[partner_id][1][1]
        before_video_commit = store.state.wallets['bound_silver']
        video_commit = partner_promotion_quests.handle_request(
            session, quest_protocol.COMMIT_REQ,
            self._quest_request(quest_protocol.COMMIT_REQ, video_quest))

        self.assertEqual(self._quest_result(video_commit, quest_protocol.COMMIT_REQ), 0)
        self.assertEqual(store.state.partners['promotion_quests']['1']['video_watched'], 1)
        self.assertEqual(store.state.partners['promotion_quests']['1']['reward_mask'], 7)
        self.assertEqual(store.state.wallets['bound_silver'], before_video_commit)

    def test_initial_task_snapshot_includes_eligible_partner_promotion(self):
        service = self.service()
        store = service.mall.store
        progression = partner_state.new_partner()
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(1))
        store.state.partners['owned']['1'] = progression
        store._commit(copy.deepcopy(store.state))
        service.mall.actor = ACTOR
        quick = ForceQuick(None, service.mall, self.role, 'promotion-test', lambda *args, **kwargs: None)

        packets = quick.initial()

        self.assertEqual(len(packets), 1)
        self.assertIn(partner_promotion_quests.PROMOTIONS[1][1][0].to_bytes(4, 'big'), packets[0])
        self.assertNotIn('1', store.state.partners['promotion_quests'])


if __name__ == '__main__':
    unittest.main()
