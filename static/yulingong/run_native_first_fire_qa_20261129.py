"""首节点原客户端 QA；默认仅准备，主线程放行后 --run 才调用现有隔离启动器。"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import threading
import time
import uuid

QA = Path(__file__).resolve().parent
CORE = QA.parents[1]
ROOT = CORE.parents[1]
EXE = ROOT / 'XVersion/WuXia_Client_dx12.exe'
EXPECTED_EXE = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
CANDIDATE = CORE / 'player_speed_candidate.dat'
SCHEMA = 'yulingong-native-first-fire-qa-20261129'
SLOT = 'native-client-exclusive'
ASSETS = ('skills_candidate.187.bin', 'skills_bar_candidate.343.bin',
          'static/feature_resources/runtime_20261029_103807/skills.json',
          'offline_dungeon_rules.json')
SOURCES = ('offline_prototype.py', 'native_local_server.py', 'native_gameplay.py',
           'career_session.py', 'native_autoselect_selection.py', 'native_roles.py',
           'native_role_store.py', 'native_role_protocol.py', 'native_purchase_store.py',
           'native_dungeon_runtime.py', 'story_dungeon.py', 'tianbofu_dungeon.py',
           'native_yulingong.py', 'native_yulingong_reward.py', 'native_yulingong_hunyuan.py',
           'yulingong_fire.py', 'yulingong_state.py', 'yulingong_protocol.py',
           'yulingong_catalog.py', 'yulingong_cycles.py', 'dungeon_journal.py',
           'gm_core.py', 'gm_features.py', 'npc_terrain.py', 'native_terrain_routes.py',
           'native_instance_exit_ui.py', 'skill_protocol.py')
CHECKPOINTS = ('arrived', 'combat', 'reward', 'returned')


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    os.replace(temporary, path)


def output_path(value):
    output = value.resolve()
    if output == QA or not output.is_relative_to(QA):
        raise ValueError('输出必须是 static/yulingong 内新的独立子目录')
    return output


def protected_saves():
    paths = set(CORE.glob('offline_inventory*.json'))
    paths.update(CORE.glob('offline_roles*.json'))
    paths.add(CORE / 'skill_autotest_selection.json')
    return {str(p): digest(p) if p.exists() else None for p in sorted(paths)}


def prepare(output):
    if output.exists():
        raise ValueError('准备目录已存在；冻结后的新一轮请使用新目录')
    if digest(EXE) != EXPECTED_EXE:
        raise ValueError('原客户端 SHA256 与已验证启动器不符')
    sys.path.insert(0, str(CORE))
    from build_create_role_probe import Reader, records_from_file
    from native_role_protocol import read_actor_info
    from native_role_store import save_roles

    before = protected_saves()
    records = records_from_file(CANDIDATE)
    original = next(p for mid, direction, p in records if mid == 0x303 and not direction)
    reader = Reader(original[16:-8])
    role = read_actor_info(reader)
    reader.end()
    # 仅借用捕获的外观；全新 RID，不复用用户角色或旧 QA 的身份/存档。
    role.update(actor_id=(1 << 48) | (uuid.uuid4().int & ((1 << 40) - 1)),
                name='离火原生验收', level=130, create_time=int(time.time()), newbie_flag=0,
                model=role['model'].hex())
    output.mkdir(parents=True)
    for relative in ASSETS:
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(CORE / relative, target)
    save_roles(output / 'offline_roles.json', [role])
    inputs = {str(CORE / relative): digest(CORE / relative)
              for relative in (*SOURCES, *ASSETS, 'player_speed_candidate.dat')}
    inputs[str(EXE)] = EXPECTED_EXE
    for filename in (Path(__file__).name, 'native_first_fire_desktop_20261129.cjs'):
        inputs[str(QA / filename)] = digest(QA / filename)
    info = dict(schema=SCHEMA, output=str(output), actor=str(role['actor_id']),
                career=role['career'], level=role['level'], initial_map=role['map_id'],
                inputs=inputs, copied_assets={name: digest(output / name) for name in ASSETS},
                role_sha256=digest(output / 'offline_roles.json'),
                protected_saves=before, prepared_at=time.time(), native_process_started=False,
                scope='first_fire_node_only', slot=SLOT,
                injections=['prepared temporary level-130 role from captured appearance',
                            'QUERY 0x4395 and CHALLENGE 0x4399 after real world D47',
                            'existing isolated GM queue: yulingong_fire start/heat/forge',
                            'QUIT 0x439c after delivered reward and reward screenshot'],
                combat='only original client socket skill requests; no injected casts/damage/HP/time',
                unknowns=['original server rules are not established',
                          'native UI entry/forge/exit are not covered by injected requests'])
    if protected_saves() != before:
        raise RuntimeError('准备期间正式角色文件发生变化；不进入运行阶段')
    write_json(output / 'preparation.json', info)
    return info


def verify_prepared(output):
    info = json.loads((output / 'preparation.json').read_text(encoding='utf8'))
    if info['schema'] != SCHEMA or info['output'] != str(output):
        raise ValueError('准备记录不属于本脚本/目录')
    changed = [path for path, expected in info['inputs'].items() if digest(path) != expected]
    changed += [name for name, expected in info['copied_assets'].items()
                if digest(output / name) != expected]
    if digest(output / 'offline_roles.json') != info['role_sha256']:
        changed.append('QA offline_roles.json')
    if protected_saves() != info['protected_saves']:
        changed.append('正式角色文件集合/SHA')
    if changed:
        raise ValueError('准备后输入已变化，冻结后须重新准备新目录: ' + ', '.join(changed))
    if (output / 'run_identity.json').exists():
        raise ValueError('该目录已运行过；不得复用临时角色')
    return info


def fire_operation(fire):
    if fire['phase'] == 'waiting':
        return 'start'
    if fire['phase'] != 'forging' or fire['iron'] == 0:
        return None
    return 'heat' if fire['temp'] < 830 else 'forge'


def screenshot_receipt(output, checkpoint, run_id):
    receipt = output / 'screenshots' / (checkpoint['name'] + '.json')
    if not receipt.exists():
        return None
    row = json.loads(receipt.read_text(encoding='utf8'))
    if (row['run_id'] != run_id or row['checkpoint_id'] != checkpoint['id']
            or row['stage'] != checkpoint['name'] or row['captured_at'] < checkpoint['time']
            or row['game'] != checkpoint['game'] or not row['screenshots']):
        raise ValueError('截图不属于本次 owned 客户端/当前检查点')
    for shot in row['screenshots']:
        path = (output / shot['path']).resolve()
        if not path.is_relative_to(output / 'screenshots') or digest(path) != shot['sha256']:
            raise ValueError('截图路径或 SHA 不符')
        if path.read_bytes()[:8] != b'\x89PNG\r\n\x1a\n':
            raise ValueError('截图不是 PNG')
    return row


def totals(items):
    from native_items import NormalItem
    result = Counter()
    for item in items:
        if item.container == 2:
            result[item.template_id] += item.count if isinstance(item, NormalItem) else 1
    return result


def verdict(facts):
    combat = (facts['world_loaded'] and facts['fire_loaded'] and facts['native_skill_requests'] > 0
              and facts['positive_hits'] > 0 and facts['verified_deaths'] >= 3)
    flow = (combat and facts['quality'] == 100 and facts['finish_sent']
            and facts['reward_delivered_once'] and facts['bag_delta_verified']
            and facts['return_loaded'] and all(name in facts['screenshots'] for name in CHECKPOINTS))
    return dict(native_socket_combat_verified=combat,
                first_node_native_combat_reward_exit_verified=flow and facts['cleanup_verified'],
                full_native_playthrough_verified=False, native_ui_entry_verified=False,
                native_ui_forge_verified=False, native_ui_exit_verified=False)


def run_native(output, info, supervisor_pid, seconds):
    import msvcrt
    sys.path.insert(0, str(CORE))
    import offline_prototype as offline
    import native_gameplay as gameplay
    import native_autoselect_selection as selection
    import yulingong_protocol as wire
    from dungeon_journal import reward_key
    from gm_core import validate_command
    from native_dungeon_runtime import actor_id
    from native_yulingong import random_reward_items
    from skill_protocol import decode_cast_request

    slot = (QA / 'native_client_qa.slot.lock').open('a+b')
    try:
        slot.seek(0)
        if not slot.read(1):
            slot.write(b'0')
            slot.flush()
        slot.seek(0)
        msvcrt.locking(slot.fileno(), msvcrt.LK_NBLCK, 1)
    except BaseException:
        slot.close()
        raise
    run_id = uuid.uuid4().hex
    owner = dict(offline.identity(offline.current_process()), pid=os.getpid())
    facts = dict(world_loaded=False, fire_loaded=False, native_skill_requests=0, positive_hits=0,
                 verified_deaths=0, quality=0, finish_sent=False, reward_delivered_once=False,
                 bag_delta_verified=False, return_loaded=False, screenshots={}, cleanup_verified=False)
    state = dict(stage='waiting_world', checkpoint=None, instance=None, game=None)
    stopped, done, failed = threading.Event(), threading.Event(), threading.Event()
    observations, watcher_errors = [], []
    mutex = threading.RLock()
    before_replay = digest(offline.ORIGINAL) if offline.ORIGINAL.exists() else None
    factory_before, root_before = gameplay.create_handlers, gameplay.HERE
    selection_before = selection.read_selection
    error = None
    connected_sessions = []
    write_json(output / 'run_identity.json', dict(run_id=run_id, owner=owner, preparation=info))
    (output / selection.FILENAME).write_text(json.dumps(dict(schema=selection.SCHEMA,
        actor=int(info['actor']), expires=time.time() + 900)), encoding='utf8')

    def observe(kind, **fields):
        row = dict(kind=kind, time=time.time(), **fields)
        with mutex:
            observations.append(row)
            with (output / 'observations.jsonl').open('a', encoding='utf8') as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + chr(10))
        print(json.dumps(row, ensure_ascii=False), flush=True)

    def owned_records():
        return [(path, record) for path in offline.session_paths()
                if (record := offline.load_record(path))['owner'] == owner]

    def checkpoint(name, session):
        if state['game'] is None:
            raise RuntimeError('尚未取得本次 owned 进程身份')
        store = session.active[2].store
        path = output / (name + '.save.json')
        path.write_bytes(store.path.read_bytes())
        point = dict(name=name, id=uuid.uuid4().hex, time=time.time(), game=state['game'],
                     instance=state['instance'], save=path.name, save_sha256=digest(path))
        state.update(stage=name, checkpoint=point)
        write_json(output / 'desktop_checkpoint.json', dict(schema=SCHEMA, run_id=run_id,
            owner=owner, game=state['game'], checkpoint=point, facts=facts))
        observe('qa_screenshot_required', **point)

    def screenshot_ready():
        point = state['checkpoint']
        receipt = screenshot_receipt(output, point, run_id)
        if receipt is None:
            return False
        if EXE.name.lower() not in receipt['window']['app'].lower():
            raise ValueError('截图窗口不属于目标客户端')
        facts['screenshots'][point['name']] = receipt
        observe('qa_screenshot_archived', stage=point['name'], receipt=receipt)
        return True

    def factory(candidate, emit, **kwargs):
        if connected_sessions:
            raise RuntimeError('此最小闭环只允许一次原生连接；断线重连另行验收')

        def forwarded(kind, **fields):
            emit(kind, **fields)
            if kind.startswith(('yulingong_', 'dungeon_', 'tianbofu_wave_')) or kind == 'gm_bridge_error':
                observe(kind, origin='production_runtime_event', **fields)
                if (kind == 'dungeon_player_hit' and fields['instance'] == state['instance']
                        and fields['damage'] > 0):
                    facts['positive_hits'] += 1
                if kind in ('gm_bridge_error', 'yulingong_action_rejected'):
                    failed.set()

        handlers = factory_before(candidate, forwarded, **kwargs)
        session = handlers[0]
        connected_sessions.append(session)
        received_before, handle = session.handle_received_request, session.handle_request
        poll, sent_before = session.iter_replies, session.response_sent
        pending_gm = bag_before = expected_items = origin = None
        entered = False

        def store_owned():
            store = session.active[2].store
            if (str(session.role['actor_id']) != info['actor']
                    or not store.path.resolve().is_relative_to(output)
                    or session.roles.store.resolve() != output / 'offline_roles.json'
                    or not session.gm.bus.path.resolve().is_relative_to(output)):
                raise RuntimeError('角色/角色库/物品库/GM 队列越过本次 QA 目录')
            return store

        def inject(mid, body):
            frame = struct.pack('>IIQQI', 28 + len(body), mid, 1, int(info['actor']), mid) + body
            observe('qa_request_injected', injected=True, native_ui_action=False, mid=mid,
                    frame_hex=frame.hex(), stage=state['stage'])
            return handle(mid, frame)

        def received(mid, inner, boundary):
            nonlocal origin, bag_before, expected_items
            try:
                if mid in (0x320, 0xd47, 0x172, wire.CHALLENGE, wire.QUIT):
                    boundary.validate_request(session, mid, inner)
                    observe('native_socket_request', origin='original_client_socket', injected=False,
                            mid=mid, receive_sequence=boundary.receive_sequence, frame_hex=inner.hex())
                if mid == 0x172 and state['instance'] is not None:
                    cast = decode_cast_request(inner)
                    observe('native_skill_request', **cast)
                    facts['native_skill_requests'] += 1
                packets = received_before(mid, inner, boundary)
                if mid == 0x320:
                    store_owned()
                if mid == 0xd47 and session.scene_ready:
                    store = store_owned()
                    location = dict(session.travel.location)
                    context = store.state.travel['instance']
                    if state['stage'] == 'waiting_world' and location['map_id'] == info['initial_map']:
                        if context is not None:
                            raise RuntimeError('新 QA 角色起点不应有实例')
                        origin = location
                        facts['world_loaded'] = True
                        state['stage'] = 'enter_pending'
                        observe('native_world_loaded', map_id=location['map_id'], location=location)
                    elif entered and context and location['map_id'] == 43001:
                        if (context['phase'] != 'active' or context['yulingong']['node_id'] != 1
                                or context['yulingong']['training'] or 'fire' not in context['yulingong']):
                            raise RuntimeError('自然 D47 未提交首节点正式离火实例')
                        if facts['fire_loaded']:
                            raise RuntimeError('首节点发生了额外载入')
                        facts['fire_loaded'] = True
                        state['instance'] = context['id']
                        bag_before = totals(store.state.items)
                        expected_items = random_reward_items(context)
                        checkpoint('arrived', session)
                    elif state['stage'] == 'exit_pending':
                        if context is not None or store.state.travel['pending'] is not None:
                            raise RuntimeError('退出 D47 后实例或待切图状态未清空')
                        if any(location[key] != origin[key] for key in ('map_id', 'x', 'y')):
                            raise RuntimeError('退出未回到入场前位置')
                        facts['return_loaded'] = True
                        checkpoint('returned', session)
                return packets
            except Exception as exc:
                observe('qa_callback_error', callback='received', error=repr(exc))
                failed.set()
                raise

        def sent(connection, packet):
            sent_before(connection, packet)
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (wire.CHALLENGE_REPLY, wire.FINISH, wire.QUIT_REPLY):
                observe('native_response_sent', mid=mid, packet_hex=packet.hex())
                if mid == wire.FINISH:
                    values = struct.unpack_from('>7iB', packet, 12)
                    facts['finish_sent'] = values[:4] == (1, 0, 0, 1) and values[7] == 0

        def submit(operation):
            nonlocal pending_gm
            command = dict(action='yulingong_fire', operation=operation, instance_id=str(state['instance']))
            validate_command(command, {})
            pending_gm = session.gm.bus.submit(info['actor'], command)
            observe('qa_gm_submitted', injected=True, native_ui_action=False, command=command, request_id=pending_gm)
