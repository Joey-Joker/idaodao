"""One new reward request: real Mall owner, flushed-draft fsync failure."""
from copy import deepcopy
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import traceback
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/companions')]

from static import test_mall_partner_receipt_freshness_20261126 as fixture
import native_inventory_store
import native_partner_catalog
import partner_gameplay
import partner_protocol as protocol

FACTS, CHECKS = {}, []
BASE = ROOT / 'static/mall/partner_new_request_io_boundary_20261126'
INPUTS = [
    'native_partners.py', 'partner_gameplay.py', 'partner_protocol.py', 'partner_state.py',
    'native_partner_catalog.py', 'native_partner_growth.py', 'native_purchase_store.py',
    'native_inventory_store.py', 'native_mall.py', 'native_mall_catalog.py',
    'native_items.py', 'native_item_lifetime.py', 'native_system_chat.py',
    'static/test_mall_partner_receipt_freshness_20261126.py',
    'static/companions/test_partner_dispatch_regression_20261126.py',
    'static/test_partner_new_request_io_boundary_20261126.py',
    'static/companions/PartnerDispatchTable_0_rows.json',
    'static/companions/PartnerTable_0_rows.json',
    'static/companions/PartnerParamTable_0_rows.json',
]


def identity(path):
    path = Path(path)
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=path.as_posix(), bytes=path.stat().st_size, sha256=digest)


def packet_fact(packets, mid):
    ack = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid)
    return dict(packet_mids=[hex(int.from_bytes(packet[4:8], 'big')) for packet in packets],
                ack_hex=ack.hex(), ack_fields=list(struct.unpack_from('>ii', ack, 12)))


class PartnerNewRequestIOBoundaryTests(unittest.TestCase):
    def check(self, name, value):
        self.assertTrue(value, name)
        CHECKS.append(name)

    def test_new_reward_flushed_draft_fsync_failure_ack_and_single_retry(self):
        fixture.RewardReceiptFreshness.setUpClass()
        owner = fixture.RewardReceiptFreshness()
        self.addCleanup(owner.doCleanups)
        owner.setUp()
        store, service, mall = owner.store, owner.partners, owner.mall
        raw, mid = owner.raw, protocol.DISPATCH_REWARD_REQ
        token = hashlib.sha256(raw).hexdigest()
        self.check('real_Mall_and_NativePartners_owner',
                   type(mall).__name__ == 'Mall' and type(service).__name__ == 'NativePartners')
        self.check('save_is_under_system_Temp', store.path.resolve().is_relative_to(fixture.TEMP_ROOT))
        self.check('request_is_new_reward_not_a_receipt_replay',
                   mid == owner.mid and token not in store.state.partners['operations'])
        self.check('existing_fixture_trip_is_ready_and_unclaimed',
                   owner.now == store.state.partners['dispatches']['1001']['ready_at']
                   and store.state.partners['dispatches']['1001']['claimed'] == 0)
        rule = native_partner_catalog.dispatches()[1001]
        grants, wallets = partner_gameplay.dispatch_rewards(rule)
        self.check('selected_current_contract_is_fixed_item_rewards',
                   grants == [(3330601, 1), (3330602, 1), (3330603, 1), (3330897, 1)] and wallets == [])
        before_state, before_bag, before_bytes, before_digest = owner.snapshot()
        original_receipts = deepcopy(store.state.receipts)
        fault_calls = []
        FACTS.update(dict(owner='NativePartners.handle_request with real Mall/PurchaseStore',
                          isolated_root=owner.root.as_posix(), save_path=store.path.as_posix(),
                          request=dict(mid=hex(mid), action='dispatch_reward', partner_id=1, dispatch_id=1001,
                                       bytes=raw.hex(), token=token),
                          deterministic_rule=dict(row=rule, current_grants=grants, current_wallet_rewards=wallets,
                                                  interpretation='Current implemented offline contract; no original random guarantee inferred.'),
                          fixture='RewardReceiptFreshness.setUp/attach only; no inherited old test executed'))

        def fail_fsync(fd):
            candidates = list(owner.root.glob(store.path.name + '.*.tmp'))
            self.check('fsync_fault_targets_one_purchase_staging_file', len(candidates) == 1)
            staged = candidates[0]
            data = staged.read_bytes()
            proposed = json.loads(data)
            self.check('draft_bytes_are_written_and_flushed_before_fault',
                       os.fstat(fd).st_size == len(data) and len(data) > 0)
            self.check('proposed_claim_and_new_receipt_exist_only_in_staging',
                       proposed['partners']['dispatches']['1001']['claimed'] == 1
                       and proposed['partners']['operations'][token]['action'] == 'dispatch_reward')
            self.check('proposed_draft_contains_all_current_fixed_rewards',
                       all(sum(item['count'] for item in proposed['items'] if item['template_id'] == tid)
                           == sum(item.count for item in before_state.items if item.template_id == tid) + count
                           for tid, count in grants))
            fault_calls.append(dict(path=staged.as_posix(), bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                                    stack=[dict(path=frame.filename, line=frame.lineno, function=frame.name, source=frame.line)
                                           for frame in traceback.extract_stack()
                                           if Path(frame.filename).name in ('native_partners.py', 'native_purchase_store.py')]))
            raise OSError('isolated new partner reward fsync failure 20261126')

        event_start = len(owner.events)
        with patch('native_purchase_store.os.fsync', side_effect=fail_fsync) as fsync, \
                patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as replace:
            failed = service.handle_request(mid, raw)
            self.check('one_new_request_fsync_failure', fsync.call_count == 1)
            self.check('atomic_replace_not_reached_after_failed_fsync', replace.call_count == 0)
        FACTS['failure'] = dict(**packet_fact(failed, protocol.DISPATCH_REWARD_RSP),
                                fault_calls=fault_calls, events=deepcopy(owner.events[event_start:]))
        self.check('business_failure_ACK_and_existing_system_hint_only',
                   [int.from_bytes(packet[4:8], 'big') for packet in failed]
                   == [protocol.DISPATCH_REWARD_RSP, 0x1343])
        self.check('failure_ACK_is_existing_native_contract',
                   failed[0] == protocol.build_dispatch_reward(-120008, 1))
        _, decoder_status, decoder_consumed = fixture.decode(0x3B9D970, failed[0][8:])
        self.check('failure_ACK_decodes_with_retained_existing_decoder',
                   (decoder_status, decoder_consumed) == (0, len(failed[0]) - 8))
        self.check('entire_store_and_projected_bag_and_disk_unchanged',
                   owner.snapshot() == (before_state, before_bag, before_bytes, before_digest))
        self.check('purchase_and_partner_operation_receipts_unchanged',
                   store.state.receipts == original_receipts
                   and token not in store.state.partners['operations'])
        self.check('failed_staging_file_removed', not Path(fault_calls[0]['path']).exists())

        with patch.object(store, '_commit', wraps=store._commit) as commit:
            recovered = service.handle_request(mid, raw)
            self.check('same_request_after_recovery_commits_exactly_once', commit.call_count == 1)
        self.check('recovered_ACK_reports_success',
                   next(packet for packet in recovered if int.from_bytes(packet[4:8], 'big')
                        == protocol.DISPATCH_REWARD_RSP) == protocol.build_dispatch_reward(0, 1))
        self.check('each_fixed_reward_granted_once_and_bound',
                   all(sum(item.count for item in store.state.items if item.template_id == tid)
                       == sum(item.count for item in before_state.items if item.template_id == tid) + count
                       and all(item.flags & 1 for item in store.state.items if item.template_id == tid)
                       for tid, count in grants))
        self.check('claim_flag_and_single_new_operation_receipt_committed_together',
                   store.state.partners['dispatches']['1001']['claimed'] == 1
                   and store.state.partners['operations'][token]['action'] == 'dispatch_reward'
                   and len(store.state.partners['operations']) == len(before_state.partners['operations']) + 1)
        self.check('unrelated_wallets_and_purchase_receipts_preserved',
                   store.state.wallets == before_state.wallets and store.state.receipts == original_receipts)
        committed = owner.snapshot()
        with patch.object(store, '_commit', side_effect=AssertionError('hot replay must not commit')):
            hot = service.handle_request(mid, raw)
        self.check('hot_replay_success_and_no_additional_state_or_disk_change',
                   packet_fact(hot, protocol.DISPATCH_REWARD_RSP)['ack_fields'] == [0, 1]
                   and owner.snapshot() == committed)
        owner.attach()
        cold_store = owner.store
        self.check('cold_owner_restores_committed_assets_and_receipts', cold_store.state == committed[0])
        cold_before = owner.snapshot()
        with patch.object(cold_store, '_commit', side_effect=AssertionError('cold replay must not commit')):
            cold = owner.partners.handle_request(mid, raw)
        self.check('cold_replay_success_and_no_additional_state_or_disk_change',
                   packet_fact(cold, protocol.DISPATCH_REWARD_RSP)['ack_fields'] == [0, 1]
                   and owner.snapshot() == cold_before)
        FACTS.update(dict(
            failure_preserves=dict(entire_state=True, projected_bag=True, save_bytes=True,
                                   persisted_digest=True, purchase_receipts=True, operation_receipts=True),
            recovery=dict(**packet_fact(recovered, protocol.DISPATCH_REWARD_RSP),
                          real_commit_calls=1, grants=grants, all_reward_items_bound=True,
                          operation_receipt_count_before=len(before_state.partners['operations']),
                          operation_receipt_count_after=len(store.state.partners['operations']),
                          save_sha256=hashlib.sha256(committed[2]).hexdigest()),
            hot_replay=packet_fact(hot, protocol.DISPATCH_REWARD_RSP),
            cold_replay=packet_fact(cold, protocol.DISPATCH_REWARD_RSP),
        ))


def main():
    outputs = [BASE.with_suffix(ext) for ext in ('.json', '.log', '.sha256')]
    for path in outputs:
        if path.exists():
            raise FileExistsError(path)
    before = [identity(ROOT / path) for path in INPUTS]
    active = [False]
    sys.addaudithook(lambda event, args: fixture.temp_write_guard(event, args) if active[0] else None)
    active[0] = True
    output = io.StringIO()
    try:
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(unittest.TestSuite([
            PartnerNewRequestIOBoundaryTests('test_new_reward_flushed_draft_fsync_failure_ack_and_single_retry')]))
    finally:
        active[0] = False
    after = [identity(ROOT / path) for path in INPUTS]
    drift = [dict(before=a, after=b) for a, b in zip(before, after) if a != b]
    report = dict(
        schema='partner-new-request-io-boundary/v1',
        generated_at=datetime.datetime.now().astimezone().isoformat(),
        status='existing_failure_ACK_boundary_verified_no_production_change' if result.wasSuccessful() else 'verification_failed',
        tests_run=result.testsRun, success=result.wasSuccessful(), explicit_checks_passed=len(CHECKS), checks=CHECKS,
        failures=[dict(test=str(test), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=str(test), traceback=trace) for test, trace in result.errors],
        scope=dict(selected_new_boundary='New dispatch_reward request: actual staging write+flush, OSError at fsync before atomic replace',
                   production_changes=0, formal_character_access=0, game_or_service_operations=0,
                   IO_failure_scenarios=1, old_test_methods_run=0,
                   actual_owner='NativePartners.handle_request -> real Mall/PurchaseStore',
                   career_session_route_tested=False, system_Temp_only_during_scenario_enforced=True,
                   production_rule_claim='Only current deterministic offline dispatch 1001 implementation; no original probability claim'),
        existing_coverage_not_replayed=[
            dict(path='static/companions/test_partner_dispatch_regression_20261126.py',
                 methods=['test_dispatch_save_failure_rolls_back_each_cost_mode_then_same_request_retries',
                          'test_claim_save_failure_rolls_back_items_silver_receipt_and_achievement'],
                 distinction='Existing atomic_replace failures with minimal stub Mall'),
            dict(path='static/test_mall_partner_receipt_freshness_20261126.py',
                 methods=['ReceiptChecks.test_uncommitted_write_failure_does_not_publish_receipt'],
                 distinction='Existing atomic_replace failure with real Mall; not a missing test claim'),
        ],
        catch_evidence=dict(path=(ROOT / 'native_partners.py').as_posix(), lines=[275, 295, 298],
                            catches=['PurchaseError', 'ValueError', 'OSError'],
                            failure_ACK='partner_gameplay.reply -> 0x7f3c, error=-120008, partner_id=1; then 0x1343 hint'),
        evidence=FACTS, source_identity=dict(selected_inputs_before=before, selected_inputs_after=after, drift=drift),
        temp_cleaned=not Path(FACTS.get('isolated_root', '/missing')).exists(),
        observed_scenario_write_paths=sorted(fixture.WRITES), runner_output=output.getvalue(),
    )
    log_bytes = (output.getvalue() + '\n' + json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    report['log_sha256'] = hashlib.sha256(log_bytes).hexdigest()
    report['artifacts'] = [Path(__file__).as_posix(), *[path.as_posix() for path in outputs]]
    report_bytes = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    manifest = '\n'.join(hashlib.sha256(data).hexdigest() + '  ' + path.name
                         for path, data in ((outputs[0], report_bytes), (outputs[1], log_bytes))) + '\n'
    for path, data in ((outputs[0], report_bytes), (outputs[1], log_bytes), (outputs[2], manifest.encode('utf-8'))):
        with path.open('xb') as stream:
            stream.write(data)
        assert path.read_bytes() == data
    print(output.getvalue(), end='')
    print(json.dumps(dict(status=report['status'], tests_run=result.testsRun,
                          explicit_checks_passed=len(CHECKS), source_drift=drift,
                          artifacts=[identity(path) for path in outputs]), ensure_ascii=False))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
