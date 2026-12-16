"""初心丹/洗髓丹实际转职入口专项；仅系统临时角色和明确标注的存储基础测试。"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from career_transfer_protocol import CHECK_REQ, INFO_QUERY, START_REQ, START_RSP, start_result, transfer_info
from career_transfer_rules import confirmation_issue, original_tables, qualification_issue
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from native_role_store import save_roles
from native_system_chat import build_system_chat
from role_appearance_protocol import EMPTY_AVATAR
from static import test_career_session_integration as roles
from static import test_native_mall as mall_requests
from static.mall.emulate_empty_actor import CPU, OUTPUT
from weekly_calendar_state import LOCAL_TIME

PILLS = (180956, 180958)
NOW = int(datetime(2026, 11, 26, 12, tzinfo=LOCAL_TIME).timestamp())
NOTICE = '请选择不同的目标门派。'
READ_NOTICE = '暂时无法读写转职角色存档，丹药未消耗。'
REPORT = ROOT / 'phase320_transfer_progress_20261212/pill_tests.json'
OBSERVATIONS = {}


def request(mid, actor, body, sequence=2601):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


def confirm(session, *, owner=None, actor=None, uid=None, target=1):
    actor = session.role['actor_id'] if actor is None else actor
    uid = session.roles.uid if uid is None else uid
    return request(START_REQ, actor if owner is None else owner,
                   struct.pack('>IQB', uid, actor, target) + bytes(264) + bytes(4))


class ChildResetPillTests(unittest.TestCase):
    def enter(self, *, returning=False):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=12, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        store = session.active[2].store
        store.wall_clock = lambda: NOW
        draft = deepcopy(store.state)
        for template in PILLS:
            # Fixture delivery establishes test stock, not a successful purchase.
            store._deliver(draft, Offer(f'fixture.reset-pills.{template}', template, 2, 'points', 0, 1), 1)
        draft.wallets.update(points=100000, bound_points=100000)
        # A schema-valid qualified story fixture; no story completion is claimed.
        from story_opening import PAID, SCHOOL_PATHS, validate
        path = SCHOOL_PATHS[12]
        draft.story_opening = dict(quest=25339, since=NOW, bits=0,
            receipt=[f'{i:032x}.{i:064x}' for i, _ in enumerate(set(path[:path.index(25339)]) & PAID, 1)])
        validate(draft.story_opening)
        if returning:
            draft.career_transfer = dict(before=dict(career=1, model=role['model']),
                after=dict(career=12, model=role['model']), pending=False, at=NOW - 7200,
                returning=False, equipment=[], fashion=[])
        store._commit(draft)
        session.active[2]._restore()
        self.assertTrue(store.path.is_relative_to(case.root))
        self.assertIsNone(qualification_issue(session.role, store.state, NOW))
        return case, session

    def cold(self, case, *, lobby=False):
        session = case.fresh()
        case.login(session)
        if not lobby:
            case.select(session, session.roles.roles[0])
            session.active[2].store.wall_clock = lambda: NOW
        return session

    def preserved(self, case, session, packet, *, receiver=None):
        store = session.active[2].store
        before = deepcopy(store.state)
        saved = store.path.read_bytes()
        role_saved = (case.root / 'offline_roles.json').read_bytes()
        role = deepcopy(session.role)
        profile = deepcopy(session.profile)
        bag = dict(session.active[2].items.bag.items)
        with patch.object(store, '_commit', side_effect=AssertionError('Pending consumer attempted commit')) as commit:
            replies = (receiver or session).handle_request(int.from_bytes(packet[4:8], 'big'), packet)
        commit.assert_not_called()
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual((case.root / 'offline_roles.json').read_bytes(), role_saved)
        self.assertEqual(session.role, role)
        self.assertEqual(session.profile, profile)
        self.assertEqual(session.active[2].items.bag.items, bag)
        for reply in replies:
            self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        return replies

    def rejected(self, replies, actor, *, error=-120008, notice=NOTICE):
        self.assertEqual(replies, [start_result(actor, 1, EMPTY_AVATAR, error),
                                  build_system_chat(notice, server_time=NOW)])
        self.assertEqual(struct.unpack_from('>iQB', replies[0], 12), (error, actor, 1))

    def test_original_tables_identify_career_transfer_not_child_or_partner_reset(self):
        data = json.loads((ROOT / 'static/mall/career_transfer_box_native_source_20261118.json').read_bytes())
        tables = original_tables()
        basic = tables['basic']['rows'][0]
        self.assertEqual(basic['ForwardItemIdsArray'], [180958] * 14)
        self.assertEqual(basic['BackwardItemIdsArray'], [180956] * 14)
        self.assertEqual((basic['nLevel'], basic['nZhuanzhiCD']), (80, 1))
        self.assertEqual(basic, data['original_tables']['ZhuanzhiBasicTable']['row'])
        raw_path = ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin'
        rows = {}
        with raw_path.open('rb') as source:
            for template in PILLS:
                row = data['selected_items'][str(template)]
                source.seek(row['source_offset'])
                raw = source.read(row['source_size'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['row_sha256'])
                self.assertEqual((row['fields']['OtherEffect'], row['fields']['nUseNum'],
                                  row['fields']['nLimitLVMin']), ('', 0, 80))
                rows[str(template)] = row
        self.assertIn('只有在最终完成转回后才会扣除初心丹', rows['180956']['fields']['szExplain'])
        self.assertEqual((rows['180956']['fields']['enumExpireType'],
                          rows['180956']['fields']['nExpireDuration']), (2, 2592000))
        self.assertEqual(rows['180958']['fields']['enumExpireType'], 0)
        pending = json.loads((ROOT / 'static/mall/current_item_use_pending_store245_house_blueprint_checkout_20261121.json').read_bytes())
        records = [r for r in pending['items'] if r['id'] in PILLS]
        self.assertEqual({r['id'] for r in records}, set(PILLS))
        self.assertEqual({r['status'] for r in records}, {'career_transfer_commit_pending'})
        OBSERVATIONS['original_consumer'] = dict(items=rows, basic=basic, pending_records=records,
            raw_item_record_hashes_matched=True, raw_item_path=str(raw_path),
            real_target='player career transfer / return to original career',
            child_or_partner_reset=False, request='0x78B5', response='0x78B6')

    def test_real_checkout_source_guard_mixed_cart_exact_retry_and_cold_login(self):
        catalog = MallCatalog()
        products = [p for p in catalog.products.values() if any(i['template_id'] in PILLS for i in p['items'])]
        self.assertEqual([p['id'] for p in products], [8309])
        product, = products
        self.assertEqual(product['items'], [dict(template_id=180958, count=1), dict(template_id=180956, count=1)])
        self.assertEqual((product['price'], product['currency_id'], product['bound']), (50000, 1, 1))
        case, session = self.enter()
        actor = session.role['actor_id']
        good = (8309, 1, 50000, 1)
        bad = (8309, 1, 49999, 1)
        other = (256, 1, 6800, 0)
        for rows in ([bad,other],[other,bad]):
            replies = self.preserved(case, session, mall_requests.request(rows, actor=actor, tick=2601))
            self.assertEqual(mall_requests.MallTests.error(self, replies), -68520)
        for tick,rows in enumerate(([good],[other,good]),2602):
            order = mall_requests.request(rows,actor=actor,tick=tick)
            for _ in range(2):
                replies = session.handle_request(0x3a6b,order)
                self.assertEqual(mall_requests.MallTests.error(self,replies),0)
            state = session.active[2].store.state
            self.assertEqual(state.wallets['bound_points'], 100000 - (tick-2601)*50000)
            self.assertEqual(state.wallets['points'], 100000 - (tick-2602)*6800)
        cold = self.cold(case)
        for tid in PILLS:
            self.assertEqual(sum(item.count for item in cold.active[2].store.state.items if item.template_id == tid), 4)
        OBSERVATIONS['checkout'] = dict(mixed_cart=True, exact_retry=True, cold_login=True)

    def transferred(self, case, session, packet, consumed):
        actor = session.role['actor_id']
        store = session.active[2].store
        before = deepcopy(store.state)
        reply, listing = session.handle_request(START_REQ,packet)
        self.assertEqual(struct.unpack_from('>iQB',reply,12), (0,actor,1))
        cpu = CPU(reply[8:])
        self.assertEqual(cpu.run(0x3cb09f0), (0,len(reply)-8))
        self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+8,8)), (START_RSP,actor))
        self.assertEqual(roles.decode_login_response(listing)['roles'][0]['career'],1)
        self.assertIsNone(session.role)
        cold = self.cold(case)
        state = cold.active[2].store.state
        self.assertEqual(cold.profile['id'],1)
        self.assertEqual(state.wallets,before.wallets)
        self.assertEqual(state.story_opening,before.story_opening)
        for tid in PILLS:
            old, = [item for item in before.items if item.template_id == tid]
            item, = [item for item in state.items if item.template_id == tid]
            self.assertEqual((item.guid,item.count,item.expire_time),
                             (old.guid,old.count-int(tid==consumed),old.expire_time))
        for _ in range(2):
            self.rejected(self.preserved(case,cold,packet),actor)
        lobby = self.cold(case,lobby=True)
        with patch('career_session.time',return_value=NOW):
            self.rejected(self.preserved(case,cold,packet[:16]+bytes(8)+packet[24:],receiver=lobby),actor)
        return cold

    def test_forward_confirmation_qualified_fixture_exact_retry_cold_and_lobby(self):
        case, session = self.enter()
        actor = session.role['actor_id']
        packet = confirm(session)
        from career_transfer_protocol import decode_request
        self.assertIsNone(confirmation_issue(session.role, session.active[2].store.state,
                                              decode_request(START_REQ, packet), NOW))
        cold = self.transferred(case, session, packet, 180958)
        self.assertFalse(cold.active[2].store.state.career_transfer['returning'])
        OBSERVATIONS['forward_confirmation'] = dict(career=12, target=1, consumed=180958, quantity=1,
            raw_response_accepted_by_original_decoder=True, cold_login_and_exact_retry=True)

    def test_return_confirmation_history_and_get_lifetime_survive_cold_retry(self):
        case, session = self.enter(returning=True)
        actor = session.role['actor_id']
        packet = confirm(session)
        from career_transfer_protocol import decode_request
        self.assertIsNone(confirmation_issue(session.role, session.active[2].store.state,
                                              decode_request(START_REQ, packet), NOW))
        pills = [i for i in session.active[2].store.state.items if i.template_id in PILLS]
        first = next(i for i in pills if i.template_id == 180956)
        self.assertEqual((first.expire_time, first.expire_duration), (NOW + 2592000, 0))
        self.assertTrue(all(i.flags == 1 and i.count == 2 for i in pills))
        info = request(INFO_QUERY, actor, bytes(1))
        self.assertEqual(self.preserved(case, session, info), [transfer_info(1, NOW - 7200, int(session.role['model'][:8], 16))])
        cold = self.transferred(case,session,packet,180956)
        self.assertTrue(cold.active[2].store.state.career_transfer['returning'])
        self.assertEqual(self.preserved(case,cold,info),[transfer_info(-1,NOW,-1)])
        OBSERVATIONS['return_confirmation'] = dict(career=12, target=1, consumed=180956, quantity=1,
            raw_response_accepted_by_original_decoder=True, cold_login_and_exact_retry=True)

    def test_confirmation_receipt_owner_in_active_scene_and_role_list(self):
        case, session = self.enter()
        actor = session.role['actor_id']
        other = dict(session.role, actor_id=actor + 1, name='丹药隔离副角色')
        save_roles(case.root / 'offline_roles.json', [session.role, other])
        invalid = [confirm(session, owner=actor + 1), confirm(session, uid=case.uid + 1),
                   confirm(session, owner=0, actor=actor + 1), confirm(session)[:-1]]
        for packet in invalid:
            self.assertEqual(self.preserved(case, session, packet), [])
        lobby = self.cold(case, lobby=True)
        with patch('career_session.time', return_value=NOW):
            for packet in (invalid[0], invalid[1], invalid[3]):
                self.assertEqual(self.preserved(case, session, packet, receiver=lobby), [])
            packet = confirm(session, owner=0, target=12)
            replies = self.preserved(case, session, packet, receiver=lobby)
            self.assertEqual(replies[0], start_result(actor,12,EMPTY_AVATAR,-120008))
            second = confirm(session, owner=0, actor=other['actor_id'])
            replies = self.preserved(case, session, second, receiver=lobby)
            self.assertEqual(struct.unpack_from('>iQB', replies[0], 12), (-120008, other['actor_id'], 1))
            self.assertIn('角色背包中没有转职丹药。'.encode(), replies[1])
        unsigned = case.fresh()
        self.assertEqual(self.preserved(case, session, confirm(session), receiver=unsigned), [])
        OBSERVATIONS['receipt_ownership'] = dict(wrong_header_wrong_uid_truncation_and_unsigned_rejected=True,
            active_scene_cannot_confirm_another_owned_actor=True,
            role_list_zero_header_uses_body_actor=True, second_owned_actor_has_separate_no_inventory_reply=True,
            no_false_success_or_cross_actor_receipt_observed=True, files_and_runtime_state_unchanged=True)

    def test_confirmation_read_failures_return_owned_error_without_mutation(self):
        case, session = self.enter()
        actor = session.role['actor_id']
        packet = confirm(session)
        for symbol in ('native_role_store.load_roles', 'native_purchase_store.read_purchase_save'):
            with (patch('career_session.time', return_value=NOW),
                  patch(symbol, side_effect=OSError('isolated read failure')) as failure):
                self.rejected(self.preserved(case, session, packet), actor, notice=READ_NOTICE)
            failure.assert_called_once()
        lobby = self.cold(case, lobby=True)
        with patch('career_session.time', return_value=NOW), patch('native_purchase_store.read_purchase_save',
                side_effect=OSError('isolated lobby read failure')) as failure:
            self.rejected(self.preserved(case, session, packet, receiver=lobby), actor, notice=READ_NOTICE)
        failure.assert_called_once()
        OBSERVATIONS['read_failures'] = dict(injected=['role file read', 'active inventory freshness read', 'lobby inventory read'],
            error=-120008, owned_response=True, notice=READ_NOTICE, all_state_and_files_unchanged=True)

    def test_confirmation_failed_first_write_preserves_both_files(self):
        case, session = self.enter(returning=True)
        packet = confirm(session)
        store = session.active[2].store
        before = deepcopy(store.state)
        saved = store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()
        with (patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated inventory write failure')) as inventory,
              patch('career_transfer_store.save_roles') as identity):
            self.rejected(session.handle_request(START_REQ,packet), session.role['actor_id'], notice=READ_NOTICE)
        inventory.assert_called_once()
        identity.assert_not_called()
        self.assertEqual(store.state, before)
        self.assertEqual((store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()), saved)
        OBSERVATIONS['production_write_failure_boundary'] = dict(inventory_writer_calls=1, role_writer_calls=0,
            all_state_and_files_unchanged=True)

    def test_storage_foundation_first_write_failure_is_atomic(self):
        from career_transfer_store import prepare_and_commit
        case, session = self.enter()
        store = session.active[2].store
        draft = deepcopy(store.state)
        draft.items = [i for i in draft.items if i.template_id in PILLS]
        draft.equipped = []
        store._commit(draft)
        session.active[2]._restore()
        pill = next(i for i in store.state.items if i.template_id == 180958)
        before = deepcopy(store.state)
        saved, role_saved = store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated foundation write failure')) as writer:
            with self.assertRaisesRegex(OSError, '^isolated foundation write failure$'):
                prepare_and_commit(store, session.role, 1, session.role['model'], pill.guid, {}, lambda state, role: None)
        writer.assert_called_once()
        self.assertEqual(store.state, before)
        self.assertEqual((store.path.read_bytes(), (case.root / 'offline_roles.json').read_bytes()), (saved, role_saved))
        resumed = self.cold(case)
        self.assertEqual([i for i in resumed.active[2].store.state.items if i.template_id in PILLS], before.items)
        self.assertEqual(resumed.role['career'], 12)
        self.assertEqual(resumed.active[2].store.state.career_transfer, {})
        OBSERVATIONS['foundation_write_failure'] = dict(scope='storage foundation only; not a production consumer',
            minimal_inventory_fixture=True, progress_projection='explicit no-op; no migration success claimed',
            actual_atomic_writer_calls=1, actual_injected_error='isolated foundation write failure',
            inventory_identity_and_memory_unchanged=True, cold_login_pills_and_career_preserved=True)


if __name__ == '__main__':
    started = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ChildResetPillTests))
    if '--write-evidence' in sys.argv:
        data = dict(task='career_transfer_pills', recorded_at=datetime.now().astimezone().isoformat(),
            observations=OBSERVATIONS, verification=dict(tests_run=result.testsRun, failures=len(result.failures),
                errors=len(result.errors), passed=result.wasSuccessful(), seconds=round(time.perf_counter()-started,3),
                test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), live_saves_used=False,
                test_errors=[dict(test=t.id(), traceback=trace) for t, trace in [*result.failures, *result.errors]]))
        REPORT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
