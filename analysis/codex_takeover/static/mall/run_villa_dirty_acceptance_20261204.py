"""一轮隔离客户端核验明确土地的修边请求、完成回执、完整快照及真实缓存。"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import time

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_villa_ui_lifecycle_20261203 as lifecycle


def main(supervisor_pid, *, visual_hold=False):
    import housing_villa_auction as auction
    import housing_villa_catalog as catalog
    import housing_villa_dig_protocol as dig_wire
    import housing_villa_protocol as wire
    import housing_villa_scene as scene
    import housing_villa_shared_water as shared
    import housing_villa_water_state as state
    import native_gameplay as gameplay
    import native_travel
    import npc_terrain
    import offline_prototype as offline
    from native_purchase_store import PurchaseStore, _replace_purchase_bytes
    from role_appearance_store import item_policies, store_path
    from static.mall.inspect_villa_entity_create_transform_20261130 import native

    qa = HERE/'villa_dirty_acceptance_20261204'/str(time.time_ns())
    qa.mkdir(parents=True)
    control = qa/'control.txt'
    control.write_text('running', encoding='ascii')
    home, neighbor, public = (0x7300000000000000 | slot for slot in (1, 3, 33))
    lands = (home, neighbor, public)
    guards = [dict(address=start, hex=native.rd(start, end-start).hex()) for start, end in (
        (0x2e28130, 0x2e28172), (0x2e31760, 0x2e317cb), (0x2e317d0, 0x2e31b4e),
        (0x2e2a8b0, 0x2e2a92c), (0x2e2b020, 0x2e2b0b1),
        (0x2e30790, 0x2e3088f), (0x2e32490, 0x2e324e8))]
    config = dict(lands=[str(land) for land in lands], control=str(control), guards=guards)
    observer = Path(__file__).with_name('villa_dirty_acceptance_20261204.js')
    script = 'globalThis.VILLA_DIRTY_ACCEPTANCE_CONFIG='+json.dumps(config)+';\n'+observer.read_text(encoding='utf-8')
    originals = (lifecycle.verify.QA, lifecycle.verify.prepare, lifecycle.verify.native_probe,
                 npc_terrain.build_hook, gameplay.create_handlers, native_travel.Travel.change_instance)
    manifest = []
    frozen = qa/'sources'
    frozen.mkdir()
    for path in (Path(__file__), observer, HERE/'native_local_server.py', HERE/'npc_terrain.py',
                 HERE/'static/npc/villa_dirty_repair.js', HERE/'housing_villa_dig.py', HERE/'housing_villa_water_state.py',
                 HERE/'housing_villa_water.py', HERE/'housing_villa_scene.py', Path(lifecycle.__file__),
                 Path(lifecycle.verify.__file__)):
        shutil.copyfile(path, frozen/path.name)
        manifest.append(dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()))
    checks, requests, inventory = [], [], {}
    started = time.time()
    progress = qa/'progress.json'
    scenarios = [
        ('missing_corners_and_voxels', {home: [[0, 0, 1], [46, 46, 1]]}, home),
        ('repeat_without_material_or_version_change', None, home),
        ('full_private_four_corners', {home: [[x, y, 1] for y in range(47) for x in range(47)]}, home),
        ('more_than_256_edges', {home: [[x, y, 1] for y in range(12) for x in range(47) if y == 0 or x % 2 == 0]}, home),
        ('private_public_private_seam', {home: [[3, 0, 1]], public: [[3, 0, 1]], neighbor: [[3, 46, 1]]}, public),
        ('full_narrow_public', {public: [[x, 0, 1] for x in range(47)]}, public),
        ('clear_qa_water', {}, home),
    ]

    def prepare(**kwargs):
        originals[1](**kwargs)
        actor = json.loads((qa/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
        store = PurchaseStore(store_path(qa, actor), actor, item_policies())
        other = PurchaseStore(store_path(qa, actor+1), actor+1, item_policies())
        other._commit(deepcopy(other.state))
        world = auction.world_state(store)
        world['lots'][str(neighbor)] = [actor+1, *world['lots'][str(home)][1:]]
        world['formal_unions'] = [dict(members=[actor, actor+1], created=int(time.time()))]
        _replace_purchase_bytes(qa/auction.WORLD_FILE, auction.encode_world(world))
        inventory.update(actor=actor, partner=actor+1, before=deepcopy(store.state.furniture),
                         partner_before=deepcopy(other.state.furniture))

    def events():
        owned = [record for path in offline.session_paths() if (record := offline.load_record(path))['owner']['pid'] == os.getpid()
                 and record['started'] >= started]
        if not owned:
            return []
        assert len(owned) == 1
        hook = HERE/'offline_sessions'/(owned[0]['token']+'.hook.jsonl')
        rows = []
        for line in hook.read_text(encoding='utf-8').splitlines():
            record = json.loads(line)
            if record.get('type') == 'send':
                payload = record['payload']
                if payload.get('kind') == 'villa_dirty_repair':
                    if payload['status'] in ('failed', 'unsupported'):
                        raise ValueError(payload)
                    continue
                if payload.get('kind', '').startswith('villa_dirty_'):
                    rows.append(payload)
        failures = [row for row in rows if row['kind'] == 'villa_dirty_acceptance_failure']
        if failures:
            raise ValueError(failures)
        return rows

    def factory(candidate, emit, **kwargs):
        handlers = originals[4](candidate, emit, **kwargs)
        session = handlers[0]
        handle, poll = session.handle_request, session.iter_replies
        index, pending, not_before = 0, None, 0

        def layouts():
            housing = session.housing
            store = housing.store
            return state.load(store, auction.world_state(store), scene.area_access(store))[1]

        def expected():
            return {str(land): dict(version=layout.get('version', 0),
                cells=layout.get('water', {}).get('cells', []),
                borders=[[row[0], str(row[1]), row[2]] for row in layout.get('water', {}).get('borders', [])],
                voxels=layout.get('voxels', [])) for land, layout in layouts().items()}

        def request(mid, packet, **options):
            nonlocal pending
            result = handle(mid, packet, **options)
            if mid == dig_wire.REQUEST:
                commands = dig_wire.decode(session.role['actor_id'], packet)
                if commands and commands[0].fix_dirty:
                    assert pending is not None, 'unscheduled independent repair'
                    command = commands[0]
                    assert command.land == pending['trigger'] and command.operation == 0 and command.version >= 0
                    assert not command.cubes and not command.pools and not command.borders and len(packet) == 63
                    assert dig_wire.decode_reply(result[0][12:]) == (0, (dig_wire.LandResult(
                        0, expected()[str(command.land)]['version'], command.land),))
                    requests.append(dict(scenario=pending['name'], request=packet.hex(), replies=[p.hex() for p in result]))
                    pending['expected'] = expected()
                    pending['requests'] += 1
                    pending['after_save'] = {p.name: sha256(p.read_bytes()).hexdigest() for p in qa.glob('*.mall.json')}
                    progress.write_text(json.dumps(dict(stage=pending['name'], expected=pending['expected'], requests=len(requests)),
                                                   ensure_ascii=False, indent=2), encoding='utf-8')
            return result

        def replies():
            nonlocal index, pending, not_before
            yield from poll()
            if index >= len(scenarios) or time.monotonic() < not_before or session.housing is None:
                return
            housing = session.housing
            if set(housing.villa.surfaces) != set(lands) or housing.store.state.villa_furniture.get('version', 0) < 2:
                return
            rows = events()
            if not any(row['kind'] == 'villa_dirty_acceptance_armed' for row in rows):
                return
            if pending is not None:
                if pending['requests'] == 0:
                    return
                samples = [row for row in rows if row['kind'] == 'villa_dirty_version_consumed'
                           and row['sequence'] > pending['sequence']]
                matched = []
                for row in samples:
                    after = row['after']
                    actual = {r['land']: {key: r[key] for key in ('version', 'cells', 'borders', 'voxels')} for r in after['lands']}
                    if (actual == pending['expected'] and after['pending_cells'] == after['pending_edges'] == after['busy'] == 0):
                        matched.append(row)
                if not matched:
                    return
                if (visual_hold and pending['name'] in ('full_private_four_corners',
                        'private_public_private_seam', 'full_narrow_public')
                        and not (qa/(pending['name']+'.continue')).exists()):
                    return
                assert pending['requests'] == 1, 'dirty recovery loop or duplicate native send'
                assert any(row['kind'] == 'villa_dirty_reply_consumed' and row['sequence'] > pending['sequence']
                           and row['error'] == 0 and row['count'] == 1 for row in rows)
                if index == 1:
                    assert pending['before_save'] == pending['after_save'], 'repeat recovery changed saves'
                check = dict(name=pending['name'], expected=pending['expected'], observed=matched[-1], requests=1)
                checks.append(check)
                print(json.dumps(dict(dirty_acceptance_pass=check['name'], qa=str(qa)), ensure_ascii=False), flush=True)
                index += 1
                pending = None
                pause = 30 if check['name'] in ('full_private_four_corners',
                    'private_public_private_seam', 'full_narrow_public') else 8
                not_before = time.monotonic()+pause
                if index == len(scenarios):
                    control.write_text('complete', encoding='ascii')
                return
            name, desired, trigger = scenarios[index]
            if desired is not None:
                world = auction.world_state(housing.store)
                access = scene.area_access(housing.store)
                sources, old = state.load(housing.store, world, access)
                holders = shared.eligible(world, housing.store.actor)
                for land in lands:
                    previous = old[land]
                    current = deepcopy(previous) if previous else dict(land=land, version=0, entities=[], receipts={})
                    current['version'] = current.get('version', 0)+1
                    current['receipts'] = {}
                    cells = desired.get(land, [])
                    if cells:
                        current['water'] = dict(height=housing.villa.surfaces[land], cells=cells, borders=[])
                    else:
                        current.pop('water', None)
                    if land == home and index == 0:
                        current['voxels'] = [[2, 3, 4]]
                    else:
                        current.pop('voxels', None)
                    if access[land]:
                        draft = deepcopy(sources[land].state)
                        draft.villa_furniture = current
                        sources[land]._commit(draft)
                    else:
                        current.pop('land', None)
                        current.setdefault('next_guid', 1)
                        current['holders'] = holders[land]
                        world.setdefault('shared_water', {})[str(land)] = current
                _replace_purchase_bytes(qa/auction.WORLD_FILE, auction.encode_world(world))
            pending = dict(name=name, trigger=trigger, requests=0, sequence=max(row['sequence'] for row in rows),
                           before_save={p.name: sha256(p.read_bytes()).hexdigest() for p in qa.glob('*.mall.json')})
            packet = bytearray(wire.building_dig_sync(trigger, water=layouts()[trigger].get('water')))
            struct.pack_into('>i', packet, 20, 1)
            print(json.dumps(dict(dirty_acceptance_start=name, qa=str(qa)), ensure_ascii=False), flush=True)
            yield bytes(packet)

        session.handle_request, session.iter_replies = request, replies
        return handlers

    def probe(*args, **kwargs):
        kwargs.update(static_scene=True, native_water=True, seconds=600 if visual_hold else 300)
        return originals[2](*args, **kwargs)

    def arrival(travel, target, context, token, *args, **kwargs):
        if context is not None and target['map_id'] == 260007:
            target = dict(target, x=86500, y=317400)
        return originals[5](travel, target, context, token, *args, **kwargs)

    lifecycle.verify.QA, lifecycle.verify.prepare, lifecycle.verify.native_probe = qa, prepare, probe
    npc_terrain.build_hook = lambda: originals[3]()+'\n'+script
    gameplay.create_handlers, native_travel.Travel.change_instance = factory, arrival
    error = None
    try:
        lifecycle.main(supervisor_pid)
    except BaseException as caught:
        error = repr(caught)
    finally:
        (lifecycle.verify.QA, lifecycle.verify.prepare, lifecycle.verify.native_probe,
         npc_terrain.build_hook, gameplay.create_handlers, native_travel.Travel.change_instance) = originals
        owned = [record for path in offline.session_paths() if (record := offline.load_record(path))['owner']['pid'] == os.getpid()
                 and record['started'] >= started]
        report = dict(schema='villa-dirty-client-acceptance-v2', as_of='2026-12-04', qa=str(qa),
                      error=error, checks=checks, requests=requests, manifest=manifest, inventory=inventory,
                      sessions=owned, visual_hold=visual_hold,
                      scope='QA corruption and dirty trigger; production scoped builder, original sender/codec/network/receivers/cache; GPU checked separately')
        if inventory:
            store = PurchaseStore(store_path(qa, inventory['actor']), inventory['actor'], item_policies())
            inventory['after'] = store.state.furniture
            other = PurchaseStore(store_path(qa, inventory['partner']), inventory['partner'], item_policies())
            inventory['partner_after'] = other.state.furniture
            inventory['restored'] = (
                all({tid: count for tid, count in inventory[before].items() if count}
                    == {tid: count for tid, count in inventory[after].items() if count}
                    for before, after in (('before', 'after'), ('partner_before', 'partner_after')))
                and not store.state.villa_furniture.get('entities')
                and not other.state.villa_furniture.get('entities'))
        report['passed'] = error is None and len(checks) == len(scenarios) and inventory['restored']
        output = qa/'report.json'
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        assert json.loads(output.read_bytes()) == json.loads(json.dumps(report))
        print(json.dumps(dict(dirty_acceptance_report=str(output), checks_passed=len(checks),
                              passed=report['passed'], error=error), ensure_ascii=False), flush=True)
    if not report['passed']:
        raise SystemExit('独立修边客户端验收未通过，详见报告')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    parser.add_argument('--visual-hold', action='store_true')
    args = parser.parse_args()
    main(args.supervisor_pid, visual_hold=args.visual_hold)
