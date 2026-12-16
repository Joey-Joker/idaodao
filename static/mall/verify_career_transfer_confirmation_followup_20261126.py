"""仅复核转职确认边界；所有测试写入限制在系统临时目录。"""
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
TEMP = Path(tempfile.gettempdir()).resolve()
WRITES = set()


def guard_path(path):
    if isinstance(path, int):
        return
    resolved = Path(os.fsdecode(path)).resolve()
    if not resolved.is_relative_to(TEMP):
        raise AssertionError(f'测试写入越过系统临时目录: {resolved}')
    WRITES.add(str(resolved))


def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if (mode and any(c in mode for c in 'wax+')) or flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            guard_path(path)
    elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
        guard_path(args[0])
    elif event == 'os.rename':
        source, target = args[:2]
        guard_path(source)
        guard_path(target)


sys.addaudithook(audit)

from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

from career_transfer_protocol import START_REQ, decode_request, start_result
from career_transfer_rules import TRANSFER_REJECTED, confirmation_issue
from native_purchase_store import Offer
from native_role_store import save_roles
from native_system_chat import build_system_chat
from role_appearance_protocol import EMPTY_AVATAR
from static.mall.test_career_transfer_foundation import CareerTransferFoundation
from static.test_career_session_integration import CareerSessionTests, partner_request
from story_opening import PAID, SCHOOL_PATHS

SCENARIOS = []


class ConfirmationBoundaryTests(CareerSessionTests):
    def test_qualified_confirmation_remains_non_consuming(self):
        now = 1795053600
        role = dict(self.session.roles.roles[0], career=12, level=80)
        save_roles(self.root / 'offline_roles.json', [role])
        session = self.fresh()
        self.login(session)
        self.select(session, role)
        store = session.active[2].store
        store.wall_clock = lambda: now
        lobby = self.fresh()
        self.login(lobby)
        actor = role['actor_id']
        target = 0
        packet = partner_request(START_REQ, actor,
            struct.pack('>IQB', self.uid, actor, target) + bytes(264) + bytes(4))
        command = decode_request(START_REQ, packet)
        unavailable = '完整转职与转回尚未接通，丹药未消耗。'

        proposed = deepcopy(store.state)
        path = SCHOOL_PATHS[12]
        proposed.story_opening = dict(quest=25339, since=now, bits=0,
            receipt=[f'{i:032x}.{i:064x}'
                     for i, _ in enumerate(set(path[:path.index(25339)]) & PAID, 1)])
        for tid in (180958, 180956):
            store._deliver(proposed, Offer(f'confirmation.fixture.{tid}', tid, 1, 'points', 0, 1), 1)
        store._commit(proposed)

        def check(name, owner, message, result=TRANSFER_REJECTED):
            saved = store.path.read_bytes(), (self.root / 'offline_roles.json').read_bytes()
            state = deepcopy(store.state)
            request = packet if owner is session else packet[:16] + bytes(8) + packet[24:]
            with patch('career_session.time', return_value=now):
                replies = owner.handle_request(START_REQ, request)
            self.assertEqual(replies, [start_result(actor, target, EMPTY_AVATAR, result),
                                      build_system_chat(message, server_time=now)])
            self.assertEqual(store.state, state)
            self.assertEqual((store.path.read_bytes(),
                              (self.root / 'offline_roles.json').read_bytes()), saved)
            SCENARIOS.append(name)

        self.assertIsNone(confirmation_issue(role, store.state, command, now))
        check('qualified_forward_scene_rejected_without_consumption', session, unavailable)
        check('qualified_forward_lobby_rejected_without_consumption', lobby, unavailable)

        proposed = deepcopy(store.state)
        proposed.career_transfer = dict(before=dict(career=0, model=role['model']),
            after=dict(career=12, model=role['model']), at=now-3600,
            pending=False, returning=False, equipment=[], fashion=[])
        store._commit(proposed)
        self.assertIsNone(confirmation_issue(role, store.state, command, now))
        check('qualified_return_scene_rejected_without_consumption', session, unavailable)
        check('qualified_return_lobby_rejected_without_consumption', lobby, unavailable)

        proposed = deepcopy(store.state)
        proposed.items = [replace(i, expire_time=now) if i.template_id == 180956 else i
                          for i in proposed.items]
        store._commit(proposed)
        check('expired_return_pill_scene_rejected_without_consumption', session,
              '角色背包中没有有效的初心丹。')

        proposed = deepcopy(store.state)
        proposed.career_transfer['pending'] = True
        store._commit(proposed)
        check('pending_transfer_scene_rejected_without_consumption', session,
              '角色仍有转职记录待恢复，请重新登录。')

        with patch('native_role_store.load_roles', side_effect=OSError('isolated role read failure')):
            check('role_read_failure_scene_uses_existing_rejection', session,
                  '暂时无法读取转职角色存档，丹药未消耗。')
            check('role_read_failure_lobby_uses_existing_rejection', lobby,
                  '暂时无法读取转职角色存档，丹药未消耗。')

        with patch('native_purchase_store.read_purchase_save',
                   side_effect=OSError('isolated inventory read failure')):
            check('inventory_read_failure_scene_uses_existing_rejection', session,
                  '暂时无法读取转职角色存档，丹药未消耗。')

        saved = store.path.read_bytes(), (self.root / 'offline_roles.json').read_bytes()
        with patch('career_transfer_protocol.start_result',
                   side_effect=ValueError('isolated encoding failure')):
            with self.assertRaisesRegex(ValueError, 'isolated encoding failure'):
                session.handle_request(START_REQ, packet)
        self.assertEqual((store.path.read_bytes(),
                          (self.root / 'offline_roles.json').read_bytes()), saved)
        SCENARIOS.append('encoding_error_propagates_without_consumption')


if __name__ == '__main__':
    foundation = (
        'test_start_request_rejects_bounds_truncation_and_trailing',
        'test_check_info_and_start_response_codecs',
        'test_transfer_gender_preserves_supported_current_gender_and_restores_origin',
        'test_return_confirmation_checks_cooldown_expiry_and_original_gender',
        'test_transfer_precheck_distinguishes_quest_completion_from_stage_reached',
    )
    suite = unittest.TestSuite(CareerTransferFoundation(name) for name in foundation)
    suite.addTest(CareerSessionTests(
        'test_native_transfer_confirmation_checks_signed_in_owner_in_scene_and_lobby'))
    suite.addTest(ConfirmationBoundaryTests('test_qualified_confirmation_remains_non_consuming'))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print('confirmation_scenarios=' + repr(SCENARIOS))
    print('guarded_temp_inventory_destinations=' + repr(sorted(
        p for p in WRITES if p.endswith('.mall.json'))))
    print('guarded_write_paths=' + str(len(WRITES)))
    sys.exit(not result.wasSuccessful())
