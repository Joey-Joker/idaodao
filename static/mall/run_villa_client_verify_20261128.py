"""隔离角色与别业账本运行原客户端，正式角色存档不参与验收。"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import struct
import sys
import threading
import time

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
QA = HERE / 'villa_client_verify_20261128'


def prepare(*, template=3021):
    import native_gameplay as gameplay
    from build_create_role_probe import cs, records_from_file
    from career_session import create_career_handlers
    from native_role_protocol import decode_create_request
    from native_role_store import save_roles
    import housing_villa_auction as auction
    import housing_villa_catalog as catalog
    from native_autoselect_selection import FILENAME, SCHEMA

    QA.mkdir(exist_ok=True)
    for relative in ('skills_candidate.187.bin', 'skills_bar_candidate.343.bin',
                     'static/feature_resources/runtime_20261029_103807/skills.json'):
        target = QA / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE/relative, target)
    gameplay.HERE = QA
    candidate = HERE/'player_speed_candidate.dat'
    session = create_career_handlers(candidate, lambda *a, **kw: None)[0]
    role = dict(session.roles.roles[0], level=100, name='别业验收')
    save_roles(QA/'offline_roles.json', [role])
    session = create_career_handlers(candidate, lambda *a, **kw: None)[0]
    records = records_from_file(candidate)
    login = next(p for mid, direction, p in records if mid == 0x2e4 and direction)
    creation = next(p for mid, direction, p in records if mid == 0x2f8 and direction)
    uid = decode_create_request(creation)['uid']
    session.handle_request(0x2e4, login)
    body = struct.pack('>IQ', uid, role['actor_id'])+cs(b'')+bytes(8)
    packet = struct.pack('>IIQQI', 28+len(body), 0x320, 1, role['actor_id'], 0x320)+body
    session.handle_request(0x320, packet)
    store = session.active[2].store
    if not store.state.furniture:
        draft = deepcopy(store.state)
        draft.wallets['silver'] = 10_000_000
        draft.furniture = {3021: 3, 3022: 3, 3429: 3}
        store._commit(draft)
    if template not in store.state.furniture:
        draft = deepcopy(store.state)
        draft.furniture[template] = 3
        store._commit(draft)
    if not (QA/auction.WORLD_FILE).exists():
        now = int(time.time())
        land = next(iter(catalog.local_lands()))
        begin = now-catalog.bid_terms()['iFreeBidTime']*60-1
        world = dict(epoch=begin-600, lots={str(land): [store.actor, 500_000, begin, now-1, True]}, refunds={})
        (QA/auction.WORLD_FILE).write_bytes(auction.encode_world(world))
    (QA/FILENAME).write_text(json.dumps(dict(schema=SCHEMA, actor=role['actor_id'], expires=time.time()+900)), encoding='utf-8')
    session.close()
    print(json.dumps(dict(save_root=str(QA), actor=role['actor_id'], land=next(iter(catalog.local_lands()))), ensure_ascii=False), flush=True)


def native_probe(offline, *, auto_enter, exercise, seconds, supervisor_pid, template=3021, mask=0, edit_count=1,
                 merge_fixture=None, native_input=False, input_finish=None, static_scene=False, entity_spacing=100.,
                 support_attachment=False, native_sequence=False, native_sequence_control=None,
                 native_water=False):
    import os
    import native_gameplay as gameplay
    import housing_villa_catalog as catalog
    from dataclasses import replace
    from housing_placement_protocol import (
        VILLA_ENTER, VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE,
        MOVE_ROW, MERGE_ROW, EntityCreate, pack_create_entity,
    )

    original = gameplay.create_handlers
    import npc_terrain

    original_hook = npc_terrain.build_hook
    observer = (Path(__file__).with_name('villa_native_observer_20261128.js')).read_text(encoding='utf-8')
    npc_terrain.build_hook = lambda: original_hook()+'\n'+observer
    observations = []
    finished = threading.Event()
    synced_at = []
    completed_at = []
    native_inputs = []
    merge_plan = (
        (VILLA_CREATE, (0, 1, 2), 'after_cache_add_endpoint'),
        (VILLA_MOVE, (2,), 'modify_endpoint_detach'),
        (VILLA_RECYCLE, (0, 1, 2), 'delete_all'),
        (VILLA_CREATE, (0, 1, 2), 'after_cache_add_endpoint'),
        (VILLA_RECYCLE, (2,), 'delete_endpoint'),
        (VILLA_RECYCLE, (0, 1), 'delete_all'),
    )
    return_stage = 7 if support_attachment else len(merge_plan) if merge_fixture is not None else 3
    cleanup_stage = 6 if support_attachment else 2

    def factory(candidate, emit, **kwargs):
        def observed(kind, **fields):
            emit(kind, **fields)
            if kind.startswith(('villa_', 'travel_ground_')):
                row = dict(kind=kind, **fields)
                observations.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                if kind == 'villa_scene_synced':
                    synced_at.append(time.monotonic())

        handlers = original(candidate, observed, **kwargs)
        session = handlers[0]
        handle = session.handle_request
        poll = session.iter_replies
        entered = False
        stage = 0
        next_action = 0
        item = None
        items = []
        baseline = None
        slots = []
        input_started = None
        support_child, support_points, child_baseline = None, None, None
        native_sequence_step = 0
        native_sequence_waiting = set()

        def frame(mid, body):
            return struct.pack('>IIQQI', 28+len(body), mid, 1, session.role['actor_id'], mid)+body

        def request(mid, inner, **options):
            nonlocal entered
            live_create = native_input and entered and mid == VILLA_CREATE
            live_water = native_water and entered and mid == 0x71b9
            if live_water:
                from dataclasses import asdict
                from housing_villa_dig_protocol import decode, decode_reply
                water_commands = decode(session.role['actor_id'], inner)
            if live_create:
                from dataclasses import asdict
                from housing_placement_protocol import decode_edit
                decoded = decode_edit(mid, session.role['actor_id'], inner)
                before = session.active[2].store.state.furniture[template]
            packets = handle(mid, inner, **options)
            if live_water:
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x71ba)
                water_error, water_results = decode_reply(reply[12:])
                observed('villa_verify_native_water_request', injected=False,
                    request_source='current_original_client_sender', request_hex=inner.hex(),
                    reply_hex=reply.hex(), error=water_error,
                    commands=[asdict(row) for row in water_commands],
                    results=[asdict(row) for row in water_results],
                    saved=deepcopy(session.active[2].store.state.villa_furniture))
            if live_create:
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                saved = session.active[2].store.state
                row = dict(kind='villa_verify_native_input', injected=False, mid=mid,
                    operation=operation, error=error, request_hex=inner.hex(), reply_hex=reply.hex(),
                    decoded=dict(entities=[dict(asdict(e), color=e.color.hex()) for e in decoded.entities],
                        merged=decoded.merged, sources=decoded.sources, lands=decoded.lands,
                        create_first=decoded.create_first, use_unbound_only=decoded.use_unbound_only),
                    before_count=before, remaining=saved.furniture[template],
                    version=saved.villa_furniture['version'],
                    saved_entities=list(saved.villa_furniture['entities']), at=time.monotonic())
                native_inputs.append(row)
                observed(row.pop('kind'), **row)
            if (auto_enter and not entered and mid == 0xd47 and session.scene_ready
                    and session.travel.location['map_id'] != catalog.MAP):
                entered = True
                actor = session.role['actor_id']
                land = next(iter(catalog.local_lands()))
                body = struct.pack('>QI', land, 123)
                frame = struct.pack('>IIQQI', 28+len(body), VILLA_ENTER, 1, actor, VILLA_ENTER)+body
                observed('villa_verify_auto_entry', actor=actor, land=land)
                packets = [*(packets or []), *handle(VILLA_ENTER, frame)]
            elif (exercise and entered and stage == return_stage+1 and mid == 0xd47 and session.scene_ready
                    and session.travel.location['map_id'] != catalog.MAP and not completed_at):
                assert session.active[2].store.state.travel['instance'] is None
                observed('villa_verify_return_loaded', map_id=session.travel.location['map_id'])
                completed_at.append(time.monotonic())
            return packets

        def replies():
            nonlocal stage, next_action, item, items, baseline, slots, input_started
            nonlocal support_child, support_points, child_baseline
            nonlocal native_sequence_step
            yield from poll()
            if not exercise or not synced_at or stage > return_stage:
                return
            now = time.monotonic()
            if now < max(synced_at[0]+3, next_action):
                return
            store = session.active[2].store
            layout = store.state.villa_furniture
            version = layout['version'] if layout else 0
            land = next(iter(catalog.local_lands()))
            if native_water and stage == 2:
                owned = [record for path in offline.session_paths()
                         if (record := offline.load_record(path))['owner']['pid'] == os.getpid()
                         and record['state'] == 'running']
                assert len(owned) == 1, '原水体QA会话身份不唯一'
                hook = HERE/'offline_sessions'/(owned[0]['token']+'.hook.jsonl')
                payloads = [row['payload'] for line in hook.read_text(encoding='utf-8').splitlines()
                            if (row := json.loads(line)).get('type') == 'send']
                failures = [row for row in payloads if row.get('kind') == 'villa_native_water_failure']
                assert not failures, failures
                if not any(row.get('kind') == 'villa_native_water_complete' for row in payloads):
                    return
                assert not layout.get('water') and not layout.get('voxels'), '原水体擦除后存档未清空'
            if native_sequence and stage == 2:
                from static.mall.villa_native_sequence_protocol_20261203 import request_body
                owned = [record for path in offline.session_paths()
                         if (record := offline.load_record(path))['owner']['pid'] == os.getpid()
                         and record['state'] == 'running']
                assert len(owned) == 1, '原墙门提交QA会话身份不唯一'
                hook = HERE/'offline_sessions'/(owned[0]['token']+'.hook.jsonl')
                payloads = [row['payload'] for line in hook.read_text(encoding='utf-8').splitlines()
                            if (row := json.loads(line)).get('type') == 'send']
                failures = [row for row in payloads if row.get('kind') == 'villa_native_door_commit_failure']
                assert not failures, failures
                complete = [row for row in payloads if row.get('kind') == 'villa_native_door_commit_complete']
                if complete:
                    assert native_sequence_step == 6 and not layout['entities']
                    assert store.state.furniture[801] == baseline and store.state.furniture[815] == 3
                    stage = return_stage
                    return
                proofs = [row for row in payloads if row.get('kind') == 'villa_native_door_commit_actions'
                          and row['step'] == native_sequence_step]
                if not proofs:
                    return
                proof, = proofs
                if native_sequence_control is not None and native_sequence_step in (1, 2):
                    marker = native_sequence_control/(str(native_sequence_step)+'.continue')
                    if not marker.exists():
                        if native_sequence_step not in native_sequence_waiting:
                            observed('villa_verify_native_door_visual_wait', next_step=native_sequence_step,
                                version=version, marker=str(marker), at=time.time())
                            native_sequence_waiting.add(native_sequence_step)
                        return
                assert all(proof[key] for key in ('controller_empty', 'root_cache_empty',
                    'live_sources_unchanged', 'vector_destroyed'))
                mid, body = request_body(proof, land, version)
                packet = frame(mid, body)
                packets = handle(mid, packet)
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                assert error == 0, reply.hex()
                mapping = {}
                if mid == VILLA_CREATE:
                    count, = struct.unpack_from('>i', reply, 20)
                    mapping = dict(struct.unpack_from('>QQ', reply, 24+16*i) for i in range(count))
                observed('villa_verify_native_door_commit', injected=True,
                    action_generation='current_original_dispatcher', protocol_submission='QA_bridge',
                    step=native_sequence_step, name=proof['name'], mid=mid, operation=operation,
                    request_hex=packet.hex(), reply_hex=reply.hex(), mapping={str(k): str(v) for k, v in mapping.items()},
                    version=store.state.villa_furniture['version'],
                    stocks={str(tid): store.state.furniture[tid] for tid in (801, 815)},
                    saved=deepcopy(store.state.villa_furniture))
                native_sequence_step += 1
                next_action = now+4
                yield from packets
                return
            if support_attachment and stage in (2, 3, 4, 5):
                from housing_villa_placement import entities
                if stage == 2:
                    owned = [record for path in offline.session_paths()
                             if (record := offline.load_record(path))['owner']['pid'] == os.getpid()
                             and record['state'] == 'running']
                    assert len(owned) == 1, '支持面QA会话身份不唯一'
                    hook = HERE/'offline_sessions'/(owned[0]['token']+'.hook.jsonl')
                    proofs = [row['payload'] for line in hook.read_text(encoding='utf-8').splitlines()
                              if (row := json.loads(line)).get('type') == 'send'
                              and row['payload'].get('kind') == 'villa_support_surface_probe']
                    if not proofs:
                        return
                    proof, = proofs
                    assert proof['completed'] and proof['sources'] == [str(row.rid) for row in items]
                    support_points = {int(row['root']): tuple(row['frame']['position']) for row in proof['frames']}
                    child_baseline = store.state.furniture[3021]
                    support_child = EntityCreate(0x7500000000000090, 3021, items[0].rid,
                        support_points[items[0].rid], (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
                    mid = VILLA_CREATE
                    body = (struct.pack('>ii', 70+stage, 1)+pack_create_entity(support_child)
                            +struct.pack('>BHBH', 2, 3021, 0, 1)+bytes(6))
                elif stage in (3, 4):
                    mid = VILLA_MOVE
                    if stage == 3:
                        support_child = replace(support_child, parent=items[1].rid, position=support_points[items[1].rid])
                        target = support_child
                    else:
                        target = replace(items[1], position=(items[1].position[0]+200., items[1].position[1]+100., items[1].position[2]))
                        items[1] = target
                        support_child = replace(support_child, position=(support_child.position[0]+200.,
                            support_child.position[1]+100., support_child.position[2]))
                    body = struct.pack('>ii', 70+stage, 1)+MOVE_ROW.pack(target.rid, *target.position, *target.rotation,
                        target.parent, target.mask, target.scale, target.attach_index, target.mirror, target.color)+bytes(4)
                else:
                    mid = VILLA_RECYCLE
                    body = struct.pack('>iiQ', 70+stage, 1, support_child.rid)+bytes(4)
                body += struct.pack('>BQi', 1, land, version)
                packets = handle(mid, frame(mid, body))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                assert error == 0, reply.hex()
                if stage == 2:
                    count, = struct.unpack_from('>i', reply, 20);assert count == 1
                    old, new = struct.unpack_from('>QQ', reply, 24);assert old == support_child.rid
                    support_child = replace(support_child, rid=new)
                saved = entities(store.state.villa_furniture)
                assert store.state.furniture[template] == baseline-edit_count
                if stage == 5:
                    assert support_child.rid not in saved and store.state.furniture[3021] == child_baseline
                else:
                    assert saved[support_child.rid].parent == support_child.parent
                    assert saved[support_child.rid].position == support_child.position
                    assert store.state.furniture[3021] == child_baseline-1
                observed('villa_verify_support_attachment', injected=True, step=stage, mid=mid,
                    version=store.state.villa_furniture['version'], child=str(support_child.rid),
                    parent=str(support_child.parent), position=support_child.position,
                    child_present=stage != 5, supports=[str(row.rid) for row in items],
                    support_stock=store.state.furniture[template], child_stock=store.state.furniture[3021])
                stage += 1
                next_action = now+4
                yield from packets
                return
            if native_input and stage == 2:
                # 先交付触发预览的7213；原输入回执消费后再回收本次QA全部物件。
                if input_finish is not None:
                    if input_started is None:
                        input_started = now
                        observed('villa_verify_window_input_wait', seconds=600,
                            deadline_at=time.time()+600, finish=str(input_finish))
                    input_timed_out = now >= input_started+600
                    if not input_finish.exists() and not input_timed_out:
                        return
                if input_finish is None and not native_inputs and now < synced_at[0]+120:
                    return
                if native_inputs and now < native_inputs[-1]['at']+3:
                    return
                from housing_villa_placement import entities
                placed = entities(layout)
                body = (struct.pack('>ii', 9, len(placed))
                        +b''.join(struct.pack('>Q', rid) for rid in placed)+bytes(4)
                        +struct.pack('>BQi', 1, land, version))
                packets = handle(VILLA_RECYCLE, frame(VILLA_RECYCLE, body))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == VILLA_RECYCLE+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                assert error == 0, reply.hex()
                assert store.state.furniture[template] == baseline
                assert not entities(store.state.villa_furniture)
                observed('villa_verify_native_input_cleanup', injected=True,
                    recycled=[str(rid) for rid in placed], native_requests=len(native_inputs),
                    timed_out=input_timed_out if input_finish is not None else not native_inputs,
                    finish_reason=('timeout' if input_timed_out else 'finish_marker')
                        if input_finish is not None else 'native_request_or_timeout', remaining=baseline,
                    version=store.state.villa_furniture['version'])
                stage = return_stage
                # 交互验收结束后立即切图，避免回收和返回之间再次接受放置。
                if input_finish is not None:
                    returning = handle(0x4e2f, frame(0x4e2f, bytes(4)))
                    reply = next(p for p in returning if int.from_bytes(p[4:8], 'big') == 0x4e30)
                    assert reply[12:] == bytes(4), reply.hex()
                    observed('villa_verify_return_requested', injected=True)
                    packets = [*packets, *returning]
                    stage += 1
                next_action = now+4
                yield from packets
                return
            if merge_fixture is not None and stage < return_stage:
                mid, selected, name = merge_plan[stage]
                cases = {row['name']: row for row in merge_fixture['cases']}
                case = cases[name]
                if mid == VILLA_CREATE:
                    assert not layout or not layout['entities'], '融合消费QA地块应为空'
                    if baseline is None:
                        baseline = store.state.furniture[template]
                    height = next(row['surface_z'] for row in observations if row['kind'] == 'villa_scene_synced')
                    source_rows = cases['delete_all']['inputs']
                    assert all(row['position'][2] == height for row in source_rows), '测高与保留原生输入不同'
                    slots = [EntityCreate(0x7500000000000001+index, row['template'], land,
                        tuple(row['position']), tuple(row['quaternion']), mask, 10, 0, 0, 0, bytes(4))
                        for index, row in enumerate(source_rows)]
                    items = list(slots)
                    body = (struct.pack('>ii', 7+stage, 3)+b''.join(pack_create_entity(row) for row in slots)
                            +struct.pack('>BHBH', 2, template, 0, 1)*3)
                elif mid == VILLA_MOVE:
                    index, = selected
                    slots[index] = replace(slots[index], position=tuple(case['inputs'][0]['position']))
                    items = list(slots)
                    moved = slots[index]
                    body = struct.pack('>ii', 7+stage, 1)+MOVE_ROW.pack(moved.rid, *moved.position,
                        *moved.rotation, moved.parent, moved.mask, moved.scale, moved.attach_index, moved.mirror, moved.color)
                else:
                    body = struct.pack('>ii', 7+stage, len(selected))+b''.join(
                        struct.pack('>Q', slots[index].rid) for index in selected)
                    removed = {slots[index].rid for index in selected}
                    items = [row for row in items if row.rid not in removed]
                identities = dict(zip(merge_fixture['sources'], (row.rid for row in slots)))
                merged = tuple((identities[row['rid']], row['merged'], *row['relative_quaternion'])
                    for row in case['actions'] if row['kind'] != 2)
                body += struct.pack('>i', len(merged))+b''.join(MERGE_ROW.pack(*row) for row in merged)
                if mid == VILLA_CREATE:
                    body += bytes(2)
                body += struct.pack('>BQi', 1, land, version)
                packets = handle(mid, frame(mid, body))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                assert error == 0, reply.hex()
                if mid == VILLA_CREATE:
                    count, = struct.unpack_from('>i', reply, 20)
                    assert count == 3
                    mappings = dict(struct.unpack_from('>QQ', reply, 24+16*index) for index in range(count))
                    slots = [replace(row, rid=mappings[row.rid]) for row in slots]
                    items = list(slots)
                    merged = tuple((mappings.get(row[0], row[0]), *row[1:]) for row in merged)
                from housing_villa_placement import entities

                placed = entities(store.state.villa_furniture)
                expected_count = baseline-len(items)
                assert store.state.furniture[template] == expected_count
                assert set(placed) == {row.rid for row in items}
                assert all(placed[row.rid].position == row.position for row in items)
                saved = {row[0]: row for row in store.state.villa_furniture.get('merged', ())}
                assert all(tuple(saved[row[0]]) == row for row in merged)
                observed('villa_verify_merged_edit', injected=True, mid=mid, operation=operation, step=stage,
                    native_case=name, version=store.state.villa_furniture['version'], remaining=expected_count,
                    expected=[dict(entity=str(row.rid), position=row.position,
                        merged=saved.get(row.rid, [row.rid, 0])[1],
                        relative_quaternion=saved[row.rid][2:] if row.rid in saved else None) for row in items],
                    merged=merged, source_entities=[str(row.rid) for row in slots])
                stage += 1
                next_action = now+4
                yield from packets
                return
            if stage == return_stage:
                packets = handle(0x4e2f, frame(0x4e2f, bytes(4)))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x4e30)
                assert reply[12:] == bytes(4), reply.hex()
                observed('villa_verify_return_requested', injected=True)
            else:
                if stage == 0:
                    baseline = store.state.furniture[template]
                    assert not layout or not layout['entities'], 'QA地块应为空'
                    height = next(row['surface_z'] for row in observations if row['kind'] == 'villa_scene_synced')
                    item = EntityCreate(0x7500000000000001, template, land, (86400., 316800., height),
                                        (0., 0., 0., 1.), mask, 10, 0, 0, 0, bytes(4))
                    items = [replace(item, rid=item.rid+index,
                        position=(item.position[0]+index*entity_spacing, *item.position[1:])) for index in range(edit_count)]
                    mid = VILLA_CREATE
                    body = (struct.pack('>ii', 7, edit_count)+b''.join(pack_create_entity(row) for row in items)
                            +struct.pack('>BHBH', 2, template, 0, 1)*edit_count+bytes(6))
                elif stage == 1:
                    mid = VILLA_MOVE
                    if not static_scene:
                        item = replace(item, position=(86900., 317300., item.position[2]))
                    items[0] = item
                    body = struct.pack('>ii', 8, 1)+MOVE_ROW.pack(item.rid, *item.position, *item.rotation,
                        item.parent, item.mask, item.scale, item.attach_index, item.mirror, item.color)+bytes(4)
                else:
                    mid = VILLA_RECYCLE
                    body = struct.pack('>ii', 9, edit_count)+b''.join(struct.pack('>Q', row.rid) for row in items)+bytes(4)
                body += struct.pack('>BQi', 1, land, version)
                packets = handle(mid, frame(mid, body))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid+1)
                operation, error = struct.unpack_from('>ii', reply, 12)
                assert error == 0, reply.hex()
                if stage == 0:
                    count, = struct.unpack_from('>i', reply, 20)
                    assert count == edit_count
                    mappings = dict(struct.unpack_from('>QQ', reply, 24+16*index) for index in range(count))
                    items = [replace(row, rid=mappings[row.rid]) for row in items]
                    item = items[0]
                from housing_villa_placement import entities

                placed = entities(store.state.villa_furniture)
                expected_count = baseline if stage == cleanup_stage else baseline-edit_count
                assert store.state.furniture[template] == expected_count
                assert (not placed if stage == cleanup_stage else
                        len(placed) == edit_count and all(placed[row.rid].position == row.position for row in items))
                observed('villa_verify_edit', injected=True, mid=mid, operation=operation, entity=item.rid,
                    version=store.state.villa_furniture['version'], remaining=expected_count, placed=len(placed))
                if static_scene and stage == cleanup_stage:
                    returning = handle(0x4e2f, frame(0x4e2f, bytes(4)))
                    reply = next(p for p in returning if int.from_bytes(p[4:8], 'big') == 0x4e30)
                    assert reply[12:] == bytes(4), reply.hex()
                    observed('villa_verify_return_requested', injected=True)
                    packets = [*packets, *returning]
                    stage = return_stage
            stage += 1
            next_action = now+4
            yield from packets

        session.handle_request = request
        session.iter_replies = replies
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
                now = time.monotonic()
                done = completed_at if exercise else synced_at
                if now-started >= seconds or done and now-done[0] >= 10:
                    Path(record['stop']).write_text(record['token'], encoding='ascii')
                    return

    gameplay.create_handlers = factory
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        offline.run(HERE/'player_speed_candidate.dat', supervisor_pid, native_server=True)
    finally:
        finished.set()
        watcher.join()
        gameplay.create_handlers = original
        npc_terrain.build_hook = original_hook
        grounded = any(row['kind'] == 'travel_ground_saved'
                       and row['location']['map_id'] == catalog.MAP for row in observations)
        report = dict(auto_entry=auto_enter, exercise=exercise, template=template, mask=mask, edit_count=edit_count,
                      native_input=native_input, native_inputs=native_inputs, static_scene=static_scene,
                      entity_spacing=entity_spacing,
                      support_attachment=support_attachment,
                      native_sequence=native_sequence,
                      native_water=native_water,
                      native_sequence_control=str(native_sequence_control) if native_sequence_control is not None else None,
                      retained_merge_consumption=merge_fixture is not None,
                      native_scene_synced=bool(synced_at),
                      native_player_grounded=grounded,
                      native_return_loaded=bool(completed_at), observations=observations)
        (QA/'native_verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--supervisor-pid', type=int)
    parser.add_argument('--auto-enter', action='store_true', help='仅验收会话注入原72C6进场请求')
    parser.add_argument('--exercise', action='store_true', help='同步后注入摆放/移动/回收及通用返回请求')
    parser.add_argument('--seconds', type=int, default=180, help='原客户端最长验收时间')
    args = parser.parse_args()
    prepare()
    if not args.prepare_only:
        if args.supervisor_pid is None:
            parser.error('--supervisor-pid required for native client run')
        import native_autoselect_selection as selection
        import offline_prototype

        read_selection = selection.read_selection
        selection.read_selection = lambda root: read_selection(QA)
        report = native_probe(offline_prototype, auto_enter=args.auto_enter, exercise=args.exercise,
                              seconds=args.seconds, supervisor_pid=args.supervisor_pid)
        if args.auto_enter and not (report['native_scene_synced'] and report['native_player_grounded']):
            raise SystemExit('别业场景或角色落地验收未通过，详见native_verification.json')
        if args.exercise and not report['native_return_loaded']:
            raise SystemExit('别业返回验收未通过，详见native_verification.json')
