"""用独立验收角色启动现有离线客户端；记录自然载入与注入入场的边界。"""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import threading
import time

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))


def prepare(output):
    import native_gameplay as gameplay
    from build_create_role_probe import cs, records_from_file
    from career_session import create_career_handlers
    from native_role_protocol import decode_create_request
    from native_role_store import save_roles
    from native_autoselect_selection import FILENAME, SCHEMA
    from native_items import EquipmentItem
    from yulingong_state import ensure_local
    import offline_prototype as offline

    if not output.is_relative_to(CORE):
        raise ValueError('验收输出必须位于codex_takeover工作区内')
    if output.exists() and any(output.iterdir()):
        raise ValueError('输出目录非空；请为本次验收指定新目录')
    if offline.sha(offline.EXE) != offline.EXPECTED_EXE:
        raise ValueError('当前客户端不符合现有离线启动器的已验证SHA256')
    output.mkdir(parents=True, exist_ok=True)
    for relative in ('skills_candidate.187.bin', 'skills_bar_candidate.343.bin',
                     'static/feature_resources/runtime_20261029_103807/skills.json'):
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CORE / relative, target)
    gameplay.HERE = output
    candidate = CORE / 'player_speed_candidate.dat'
    session = create_career_handlers(candidate, lambda *a, **kw: None)[0]
    role = dict(session.roles.roles[0], level=130, name='羽林验收')
    save_roles(output / 'offline_roles.json', [role])
    session.close()
    session = create_career_handlers(candidate, lambda *a, **kw: None)[0]
    try:
        records = records_from_file(candidate)
        login = next(p for mid, direction, p in records if mid == 0x2e4 and direction)
        creation = next(p for mid, direction, p in records if mid == 0x2f8 and direction)
        uid = decode_create_request(creation)['uid']
        session.handle_request(0x2e4, login)
        body = struct.pack('>IQ', uid, role['actor_id']) + cs(b'') + bytes(8)
        frame = struct.pack('>IIQQI', 28 + len(body), 0x320, 1, role['actor_id'], 0x320) + body
        session.handle_request(0x320, frame)
        store = session.active[2].store
        assert store.path.resolve().is_relative_to(output)
        draft = __import__('copy').deepcopy(store.state)
        ensure_local(draft.travel)
        draft.wallets['native_money_27'] = 5000
        used = {item.position for item in draft.items if item.container == 2}
        position = next(p for p in range(draft.bag_slots) if p not in used)
        draft.items.append(EquipmentItem(4030111, draft.next_guid, position, 0, flags=1))
        draft.next_guid += 1
        store._commit(draft)
        info = dict(schema='yulingong-native-qa-v1', output=str(output), actor=str(role['actor_id']),
                    role=role, store=str(store.path), exe=str(offline.EXE),
                    exe_sha256=offline.EXPECTED_EXE, candidate_sha256=offline.sha(candidate),
                    note='自然角色选择/载入由原客户端完成；入场请求由验收器明确注入，不代称原UI点击')
        (output / FILENAME).write_text(json.dumps(dict(schema=SCHEMA, actor=role['actor_id'],
            expires=time.time() + 900)), encoding='utf8')
        (output / 'preparation.json').write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding='utf8')
        print(json.dumps({key: value for key, value in info.items() if key != 'role'},
                         ensure_ascii=False), flush=True)
    finally:
        session.close()
    shutil.copyfile(CORE / 'offline_dungeon_rules.json', output / 'offline_dungeon_rules.json')
    return info


def run_native(output, info, supervisor_pid, seconds):
    import native_gameplay as gameplay
    import native_autoselect_selection as selection
    import offline_prototype as offline
    import yulingong_protocol as wire

    original_factory = gameplay.create_handlers
    original_selection = selection.read_selection
    selection.read_selection = lambda root: original_selection(output)
    observations = []
    finished = threading.Event()
    loaded = threading.Event()
    completed_normally = False
    replay_before = offline.sha(offline.ORIGINAL) if offline.ORIGINAL.exists() else None

    def observed(kind, **fields):
        row = dict(kind=kind, time=time.time(), **fields)
        observations.append(row)
        with (output / 'native_observations.jsonl').open('a', encoding='utf8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(json.dumps(row, ensure_ascii=False), flush=True)

    def factory(candidate, emit, **kwargs):
        def forwarded(kind, **fields):
            emit(kind, **fields)
            if kind.startswith('yulingong_'):
                observed(kind, **fields)

        handlers = original_factory(candidate, forwarded, **kwargs)
        session = handlers[0]
        original_handle = session.handle_request
        entered = False

        def request(mid, inner, **options):
            nonlocal entered
            packets = original_handle(mid, inner, **options)
            if mid == 0xd47 and session.scene_ready:
                store = session.active[2].store
                assert store.path.resolve().is_relative_to(output)
                current = session.travel.location['map_id']
                observed('native_client_loaded', map_id=current, actor=str(session.role['actor_id']),
                         store=str(store.path))
                if not entered and current != 43001:
                    entered = True
                    actor = session.role['actor_id']
                    def frame(opcode, body):
                        return struct.pack('>IIQQI', 28 + len(body), opcode, 1, actor, opcode) + body
                    query = original_handle(wire.QUERY, frame(wire.QUERY, struct.pack('>i', 1)))
                    body = struct.pack('>4iB', 1, 0, 0, 0, 0)
                    entry = original_handle(wire.CHALLENGE, frame(wire.CHALLENGE, body))
                    observed('yulingong_verify_entry_injected', injected=True, route=1, camp=0, node=0,
                             response_opcodes=[int.from_bytes(p[4:8], 'big') for p in entry])
                    packets = [*(packets or []), *query, *entry]
                elif current == 43001:
                    context = store.state.travel['instance']
                    assert context['phase'] == 'active' and context['yulingong']['node_id'] == 1
                    observed('yulingong_verify_native_arrived', instance=str(context['id']),
                             map_id=current, phase=context['phase'], node=context['yulingong']['node_id'])
                    loaded.set()
            return packets

        session.handle_request = request
        return handlers

    def watch():
        started = None
        while not finished.wait(1):
            for path in offline.session_paths():
                record = offline.load_record(path)
                if record['owner']['pid'] != os.getpid() or record['state'] != 'running':
                    continue
                if started is None:
                    started = time.monotonic()
                    observed('owned_native_client_running', session=str(path), pid=record['game']['pid'])
                if time.monotonic() - started >= seconds:
                    Path(record['stop']).write_text(record['token'], encoding='ascii')
                    return

    gameplay.create_handlers = factory
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        offline.run(CORE / 'player_speed_candidate.dat', supervisor_pid, native_server=True)
        completed_normally = True
    finally:
        finished.set()
        watcher.join()
        gameplay.create_handlers = original_factory
        selection.read_selection = original_selection
        owned = []
        for path in offline.session_paths():
            record = offline.load_record(path)
            if record['owner']['pid'] == os.getpid():
                owned.append(dict(path=str(path), state=record['state'],
                                  replay_cleanup=record.get('replay_cleanup'),
                                  firewall_cleanup=record.get('firewall_cleanup'),
                                  cleanup_errors=record.get('cleanup_errors'),
                                  game=record.get('game')))
        replay_after = offline.sha(offline.ORIGINAL) if offline.ORIGINAL.exists() else None
        cleanup_verified = (len(owned) == 1 and owned[0]['state'] == 'complete'
                            and owned[0]['cleanup_errors'] == []
                            and owned[0]['firewall_cleanup'] == 'complete'
                            and replay_after == replay_before)
        report = dict(preparation=info, completed_normally=completed_normally,
                      yulingong_native_loaded=loaded.is_set(), observations=observations,
                      owned_sessions=owned, cleanup_verified=cleanup_verified,
                      replay_before=replay_before, replay_after=replay_after,
                      status='native_scene_loaded' if completed_normally and loaded.is_set()
                             and cleanup_verified else 'incomplete',
                      full_native_playthrough_verified=False)
        (output / 'native_verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    return 0 if completed_normally and loaded.is_set() and cleanup_verified else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--supervisor-pid', type=int)
    parser.add_argument('--seconds', type=int, default=180, choices=range(30, 601))
    args = parser.parse_args()
    if not args.prepare_only and args.supervisor_pid is None:
        parser.error('--supervisor-pid is required for the owned native process')
    output = args.output.resolve()
    info = prepare(output)
    if not args.prepare_only:
        raise SystemExit(run_native(output, info, args.supervisor_pid, args.seconds))
