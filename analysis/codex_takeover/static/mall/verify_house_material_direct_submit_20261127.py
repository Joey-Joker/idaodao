"""Local evidence probes for optional house materials; never enable or consume them."""
from contextlib import nullcontext
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
import housing_construction as construction
import housing_legacy_protocol as protocol


def main():
    sources = [
        'housing_legacy_protocol.py', 'housing_construction.py', 'housing_deed_placement.py',
        'static/mall/fengshui_evidence_20261125.json',
        'static/mall/house_build_material_consumer_trace_20261127.json',
        'static/mall/house_construction_phase_wire_and_sources_20261120.json',
    ]
    before = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
    parser_cases = []
    for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
        for tid in (575003, 575004):
            material = struct.pack('>Biii2i', 1, tid, 1, 0, 0, 0)
            prefix = struct.pack('>iQ', 1001, 0) if mid == protocol.HOUSE_BUILD_REQ else struct.pack('>Q', 123)
            with patch.object(protocol, '_mutate', return_value=[]) as mutate, patch.object(protocol, '_near_city_clerk', return_value=True):
                protocol._handle_body(None, mid, prefix + material, None, None, None)
            forwarded = mutate.call_args.kwargs
            expected = {'house': 1001, 'land': 0, 'use_fs': 1} if mid == protocol.HOUSE_BUILD_REQ else {'rid': 123, 'use_fs': 1}
            assert forwarded == expected, forwarded
            parser_cases.append({'opcode': hex(mid), 'item_id_on_wire': tid, 'quantity_on_wire': 1,
                                 'body_bytes': len(prefix + material), 'forwarded': forwarded,
                                 'item_id_and_quantity_forwarded': False})

    blocked = []
    for mid in (protocol.HOUSE_BUILD_REQ, protocol.HOUSE_UPGRADE_REQ):
        project = None if mid == protocol.HOUSE_BUILD_REQ else dict(rid=123, house=1001, level=1, started=0, speedup=0)
        state = SimpleNamespace(legacy_house={'active': project, 'mail': {}})
        original = deepcopy(state.legacy_house)
        store = SimpleNamespace(state=state, wall_clock=lambda: 1_800_000_000,
                                _consume_exchange_items=Mock(), _commit=Mock())
        mall = SimpleNamespace(store=store)
        with patch.object(construction, 'poll', return_value=[]), patch.object(protocol, 'transaction_lock', return_value=nullcontext()), patch.object(protocol, 'purchase_save_guard', nullcontext()):
            replies = protocol._mutate(mall, mid, None, None, None, house=1001, rid=123, use_fs=1)
        assert replies[0] == protocol._reply(mid, protocol.HOUSE_STATUS_INCORRECT)
        assert len(replies) == 2
        store._consume_exchange_items.assert_not_called()
        store._commit.assert_not_called()
        assert state.legacy_house == original
        blocked.append({'opcode': hex(mid), 'result': protocol.HOUSE_STATUS_INCORRECT,
                        'inventory_consumer_calls': 0, 'commit_calls': 0, 'state_unchanged': True})

    saved = {'active': dict(rid=123, house=1001, level=1, started=0, speedup=0), 'mail': {}}
    construction.validate(saved, set())
    with_history = deepcopy(saved)
    with_history['active']['fs_submissions'] = [{'phase': 0, 'item_id': 575003, 'quantity': 1}]
    try:
        construction.validate(with_history, set())
    except ValueError as error:
        schema_error = str(error)
    else:
        raise AssertionError('current schema unexpectedly accepts optional material history')

    recipes = construction.rows()
    phase_count = 0
    for recipe in recipes.values():
        for phase in recipe['phases']:
            phase_count += 1
            assert not ({575003, 575004} & {int(tid) for tid in phase['materials']})
    withdrawn = json.loads((CORE / 'static/mall/fengshui_evidence_20261125.json').read_text('utf-8'))['rejected_naive_formula']['withdrawn']
    assert withdrawn is True
    assert before == {name: sha256((CORE / name).read_bytes()).hexdigest() for name in sources}
    result = {
        'schema': 'housing-fengshui-direct-submit-local-evidence-v1',
        'date': '2026-11-27',
        'scope': {'products': [499, 500, 501, 502], 'material_items': [575003, 575004]},
        'source_sha256': before,
        'probe_script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'execution': {'kind': 'isolated local source probes', 'live_client': False,
                      'native_binary_analysis_completed_this_batch': False,
                      'production_source_changed': False, 'role_save_written': False,
                      'guard_fixture': 'transaction contexts and timer poll replaced only in this isolated process; no live ownership or transaction durability claim'},
        'parser_cases': parser_cases,
        'blocked_optional_submissions': blocked,
        'project_schema': {'existing_project_accepted': True, 'candidate_material_history_rejected': True,
                           'candidate_field': 'fs_submissions', 'error': schema_error},
        'base_phase_recipes': {'house_count': len(recipes), 'phase_count': phase_count,
                               'target_material_references': 0},
        'rejected_naive_formula_still_withdrawn': withdrawn,
        'conclusion': 'No complete deterministic use has been established for either material on the checked direct-submit and existing-building paths. Optional submit remains rejected; no purchase release or material consumption was implemented.',
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
