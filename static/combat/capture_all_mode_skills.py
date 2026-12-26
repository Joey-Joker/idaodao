"""Read-only owned-process RPM extractor for ALL PvE mode Skills, Behaviors, and Buffs.

Captures:
1. Complete SkillManager hash index (all skill IDs present in client + prefix buckets)
2. Full 0x1a4 Skill rows (+ declared subSkills closure) for:
   - All missing skill IDs from 605 FightAI XMLs, Tianbofu, Shensi, Heart Sword
   - All client skills in Tianbofu / Shensi / Yulingong / World-NPC ranges
3. Compact SkillBehavior timing summaries (animation duration & strike times) for
   ALL behaviorID > 0 across existing dungeon skills + newly captured skills
4. Key Boss Super-Armor / Born Buff definitions (2122, 1002, 2511, etc.)

No hooks, no process writes, no injection — pure ReadProcessMemory.
"""
from pathlib import Path
import argparse
import collections
import ctypes as c
from ctypes import wintypes as w
import datetime
import hashlib
import json
import math
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE))

from read_panel_attributes import MODULEENTRY32W
import offline_prototype as owned

# Known PvE non-dungeon skill ID ranges in the 2026 client
EXTRA_PVE_RANGES = (
    (97000, 97999),          # 神思 / 试炼段
    (26400000, 26599999),    # 神思之战专属段
    (26800000, 26899999),    # 天波府将领段
    (26900000, 26999999),    # 羽林宫 / 魂渊 / 神思段
    (330000000, 330099999),  # 天波府全系列技能段 (330011013, 330011022 等)
    (764000, 765999),        # 羽林宫五行事件段
)

CORE_BOSS_BUFF_IDS = (
    1002, 1015, 1016, 2122, 2307, 2511,
    60004, 60005, 60009, 60040, 60516, 60522, 60582, 60656,
    310051, 59058, 59076,
    764001, 764002, 764003, 764004, 764005, 764006, 764007, 764008, 764009, 764010,
)


def parse_ai_xml_skills(path):
    raw = path.read_bytes()
    txt = re.sub(rb'\s+\[[^\]]+\]="[^"]*"', b'', raw)
    try:
        tree = ET.fromstring(txt)
    except Exception:
        return []
    out = []
    for elem in tree.iter():
        if elem.get('iDelayMS') is not None and elem.get('iType') == '1':
            params = [p.get('v') for vp in elem.findall('vecParams') for p in vp if p.get('v')]
            if params and params[0].isdigit():
                out.append(int(params[0]))
    return list(dict.fromkeys(out))


def collect_requested_skill_ids():
    all_dung = json.loads((HERE / 'all_dungeon_npc_skills.json').read_bytes())
    existing = {r['id'] for r in all_dung['resources']['rows']}
    existing_behaviors = {r['behaviorID'] for r in all_dung['resources']['rows'] if r.get('behaviorID', 0) > 0}

    wanted = set()
    # 1. All 605 FightAI XMLs on disk
    for folder in (CORE / 'static/dungeons/all_sources', CORE / 'static/dungeons/heart_sword', CORE / 'static/dungeons'):
        if not folder.is_dir():
            continue
        for xf in folder.glob('*.xml'):
            if 'ai_' in xf.name:
                wanted.update(parse_ai_xml_skills(xf))
    # 2. Tianbofu runtime.json
    tb_p = CORE / 'static/tianbofu/runtime.json'
    if tb_p.exists():
        tb = json.loads(tb_p.read_bytes())
        for d in tb.get('definitions', {}).values():
            wanted.update(d.get('skills', []))
    # 3. Shensi runtime.json
    ss_p = CORE / 'static/shensi/runtime.json'
    if ss_p.exists():
        ss = json.loads(ss_p.read_bytes())
        for d in ss.get('definitions', {}).values():
            wanted.update(d.get('skills', []))
    # 4. World mobs catalog.json
    wm_p = CORE / 'static/world_mobs/catalog.json'
    if wm_p.exists():
        wm = json.loads(wm_p.read_bytes())
        for m in wm.get('maps', {}).values():
            for d in m.get('definitions', {}).values():
                wanted.update(d.get('skills', []))
    # Filter to valid positive ints not already in all_dungeon_npc_skills.json
    missing = sorted(s for s in wanted if isinstance(s, int) and 0 < s < 2**31 and s not in existing)
    return existing, existing_behaviors, missing


def find_live_wuxia_process():
    # First check owned offline_sessions
    for path in owned.RUNS.glob('*.json'):
        if len(path.stem) != 32 or any(v not in '0123456789abcdef' for v in path.stem):
            continue
        try:
            record = owned.load_record(path)
        except Exception:
            continue
        if record.get('state') == 'running' and record.get('game'):
            handle = owned.owned_handle(record['game'])
            if handle:
                owned.close(handle)
                return record['game']['pid'], path.stem, record['game']
    # Fallback: enumerate live WuXia_Client_dx12.exe matching EXPECTED_EXE
    snapfn = owned.api('CreateToolhelp32Snapshot', w.HANDLE, w.DWORD, w.DWORD)
    class PE32W(c.Structure):
        _fields_ = [
            ('dwSize', w.DWORD), ('cntUsage', w.DWORD), ('th32ProcessID', w.DWORD),
            ('th32DefaultHeapID', c.c_size_t), ('th32ModuleID', w.DWORD),
            ('cntThreads', w.DWORD), ('th32ParentProcessID', w.DWORD),
            ('pcPriClassBase', w.LONG), ('dwFlags', w.DWORD), ('szExeFile', w.WCHAR * 260),
        ]
    pfirst = owned.api('Process32FirstW', w.BOOL, w.HANDLE, c.POINTER(PE32W))
    pnext = owned.api('Process32NextW', w.BOOL, w.HANDLE, c.POINTER(PE32W))
    snap = snapfn(0x2, 0)
    if snap == c.c_void_p(-1).value:
        return None, None, None
    try:
        pe = PE32W()
        pe.dwSize = c.sizeof(pe)
        ok = pfirst(snap, c.byref(pe))
        while ok:
            if pe.szExeFile.lower() == 'wuxia_client_dx12.exe':
                pid = pe.th32ProcessID
                h = owned.open_process(0x1000, False, pid)
                if h:
                    try:
                        ident = owned.identity(h)
                    finally:
                        owned.close(h)
                    if Path(ident['exe']).resolve() == owned.EXE.resolve():
                        return pid, 'direct-live', dict(pid=pid, **ident)
            ok = pnext(snap, c.byref(pe))
    finally:
        owned.close(snap)
    return None, None, None


def get_module_base(pid):
    snapfn = owned.api('CreateToolhelp32Snapshot', w.HANDLE, w.DWORD, w.DWORD)
    first = owned.api('Module32FirstW', w.BOOL, w.HANDLE, c.POINTER(MODULEENTRY32W))
    nextfn = owned.api('Module32NextW', w.BOOL, w.HANDLE, c.POINTER(MODULEENTRY32W))
    snap = snapfn(0x8 | 0x10, pid)
    if snap == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        item = MODULEENTRY32W()
        item.dwSize = c.sizeof(item)
        ok = first(snap, c.byref(item))
        while ok:
            if Path(item.szExePath).resolve() == owned.EXE.resolve():
                return item.modBaseAddr
            ok = nextfn(snap, c.byref(item))
    finally:
        owned.close(snap)
    raise RuntimeError('WuXia_Client_dx12.exe module not found')


def scan_hash_table(rd, base, manager_offset, bucket_offset, count_offset, max_nodes=600000):
    def u64(p): return struct.unpack('<Q', rd(p, 8))[0]
    def u32(p): return struct.unpack('<I', rd(p, 4))[0]
    world = u64(base + 0x6ae5058)
    if not world:
        return None, {}
    manager = u64(world + manager_offset)
    if not manager:
        return None, {}
    buckets = u64(manager + bucket_offset)
    count = u32(manager + count_offset)
    if not buckets or not 1 <= count <= 2000000:
        return None, {}
    bucket_rows = struct.unpack('<' + str(count) + 'Q', rd(buckets, 8 * count))
    table = {}
    seen = set()
    scanned = 0
    for node in bucket_rows:
        chain = 0
        while node:
            if node in seen or chain >= 10000 or scanned >= max_nodes:
                break
            seen.add(node)
            chain += 1
            scanned += 1
            raw = rd(node, 24)
            key = struct.unpack_from('<I', raw)[0]
            definition, next_node = struct.unpack_from('<QQ', raw, 8)
            if definition:
                table[key] = definition
            node = next_node
    meta = dict(world=hex(world), manager=hex(manager), buckets=hex(buckets),
                bucket_count=count, scanned=scanned, entries=len(table))
    return meta, table


def read_skill_rows(rd, definitions, requested, max_total=12000):
    def vec(p, floating=False):
        begin, end = struct.unpack('<QQ', rd(p, 16))
        size = end - begin
        if size < 0 or size > 4096 or size % 4:
            return {'values': []}
        if not size:
            return {'values': []}
        return {'values': list(struct.unpack('<' + str(size // 4) + ('f' if floating else 'i'), rd(begin, size)))}

    rows = []
    missing = []
    done = set()
    todo = collections.deque((sid, 0) for sid in sorted(set(requested)))
    while todo and len(done) < max_total:
        skill, depth = todo.popleft()
        if skill in done:
            continue
        done.add(skill)
        definition = definitions.get(skill)
        if not definition:
            missing.append(skill)
            continue
        try:
            raw = rd(definition, 0x1a4)
        except Exception:
            missing.append(skill)
            continue
        words = list(struct.unpack_from('<32I', raw))
        if words[0] != skill:
            missing.append(skill)
            continue
        i32 = lambda o: struct.unpack_from('<i', raw, o)[0]
        f32 = lambda o: struct.unpack_from('<f', raw, o)[0]
        ptr = lambda o: hex(struct.unpack_from('<Q', raw, o)[0])
        subs = vec(definition + 0x80)
        row = {
            'id': skill,
            'definition': hex(definition),
            'words': words,
            'group_at8': words[2],
            'byte_at28': raw[0x28],
            'subSkills': subs,
            'behaviorID': struct.unpack_from('<I', raw, 0x1a0)[0],
            'costMP': i32(0xf4),
            'logicFunction': ptr(0x190),
            'preCastFunction': ptr(0x188),
            'selection': {
                'cooperatorType': i32(0xb0),
                'refPoint': i32(0xb4),
                'method': i32(0xb8),
                'connectivity': i32(0xbc),
                'modelType': i32(0xc0),
                'range': f32(0xd0),
                'identity': i32(0xec),
                'distanceMin': i32(0x108),
                'distanceMax': i32(0x10c),
            },
            'cdCheckType': i32(0x128),
            'cdLength': f32(0x12c),
            'noCDCount': i32(0x130),
            'gcdGroups': vec(definition + 0x138),
            'gcdLengths': vec(definition + 0x150, True),
            'gcdFactors': vec(definition + 0x168, True),
            'raw_hex': raw.hex(),
            'raw_sha256': hashlib.sha256(raw).hexdigest(),
            'raw_size': len(raw),
        }
        rows.append(row)
        if subs['values'] and depth < 8:
            for sub in subs['values']:
                if isinstance(sub, int) and 0 < sub < 2**31 and sub not in done:
                    todo.append((sub, depth + 1))
    return rows, sorted(missing)


def read_behavior_timings(rd, beh_table, behavior_ids):
    """Extract compact animation duration & strike timestamps for each behaviorID."""
    def vector(p, stride, maximum):
        begin, end = struct.unpack('<QQ', rd(p, 16))
        size = end - begin
        if size < 0 or size > stride * maximum or size % stride:
            return []
        return list(range(begin, end, stride))

    timings = {}
    missing = []
    for bid in sorted(set(behavior_ids)):
        p = beh_table.get(bid)
        if not p:
            missing.append(bid)
            continue
        try:
            strike_times = set()
            anim_ends = []
            anim_count = 0
            event_types = set()
            for el in vector(p + 0x60, 0x68, 64):
                for offset in (8, 0x20, 0x38, 0x50):
                    for st in vector(el + offset, 0x60, 64):
                        header = rd(st, 0x60)
                        at, kind = struct.unpack_from('<fI', header)
                        if math.isfinite(at) and 0.0 <= at <= 30.0:
                            if offset == 8:  # attacker timeline
                                strike_times.add(round(at * 1000))
                        for case in vector(st + 0x48, 0x58, 32):
                            atom = case + 8
                            pointers = vector(atom + 8, 8, 1024)
                            descriptors = vector(atom + 0x20, 4, 128)
                            idx = 0
                            for d in descriptors:
                                item = rd(d, 4)
                                typ = item[0]
                                number = struct.unpack_from('<H', item, 2)[0]
                                if idx + number > len(pointers):
                                    break
                                event_types.add(typ)
                                for _ in range(number):
                                    addr = struct.unpack('<Q', rd(pointers[idx], 8))[0]
                                    idx += 1
                                    if not addr:
                                        continue
                                    if typ == 0:
                                        data = rd(addr, 20)
                                        left, dur = struct.unpack_from('<ff', data, 12)
                                        if math.isfinite(left) and math.isfinite(dur) and 0 <= left <= 30 and 0 <= dur <= 30:
                                            anim_ends.append(round((left + dur) * 1000))
                                            anim_count += 1
            timings[str(bid)] = {
                'behavior_id': bid,
                'max_anim_ms': max(anim_ends) if anim_ends else 0,
                'strike_times_ms': sorted(strike_times),
                'anim_count': anim_count,
                'has_fx': bool(event_types - {0}),
            }
        except Exception:
            missing.append(bid)
    return timings, sorted(missing)


def read_buff_rows(rd, buff_table, buff_ids):
    names = ('PersistFunc', 'SkillOutFunc', 'BuffOutFunc', 'BuffInFunc',
             'ShowBehaviorFunc', 'ShowIconFunc', 'CanUseItemFunc',
             'SetDisapperableFunc', 'BreakSkillBehaviorFunc')
    rows = []
    missing = []
    for bid in sorted(set(buff_ids)):
        p = buff_table.get(bid)
        if not p:
            missing.append(bid)
            continue
        try:
            raw = rd(p, 0xc0)
            if struct.unpack_from('<I', raw)[0] != bid:
                missing.append(bid)
                continue
            rows.append({
                'id': bid,
                'definition': hex(p),
                'behavior_id': struct.unpack_from('<I', raw, 0x20)[0],
                'raw_hex': raw.hex(),
                'raw_sha256': hashlib.sha256(raw).hexdigest(),
                'functions': {name: hex(struct.unpack_from('<Q', raw, 0x28 + i * 8)[0]) for i, name in enumerate(names)},
            })
        except Exception:
            missing.append(bid)
    return rows, sorted(missing)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--wait-ready', type=int, default=120, help='Max seconds to wait for client tables to load')
    args = parser.parse_args()

    existing_skills, existing_behaviors, missing_requested = collect_requested_skill_ids()
    print(f'Existing dungeon skills: {len(existing_skills)}, existing behaviors: {len(existing_behaviors)}, explicit missing requested: {len(missing_requested)}', flush=True)

    if owned.sha(owned.EXE) != owned.EXPECTED_EXE:
        raise RuntimeError('Client executable hash mismatch')

    read_fn = owned.api('ReadProcessMemory', w.BOOL, w.HANDLE, c.c_void_p, c.c_void_p, c.c_size_t, c.POINTER(c.c_size_t))

    deadline = time.monotonic() + args.wait_ready
    print('Finding live connected WuXia_Client_dx12.exe...', flush=True)
    pid = session_id = target = None
    while time.monotonic() < deadline:
        pid, session_id, target = find_live_wuxia_process()
        if pid:
            break
        time.sleep(1.0)
    if not pid:
        raise RuntimeError('No live connected WuXia_Client_dx12.exe found within timeout')

    print(f'Attached read-only RPM to PID {pid} (session={session_id}), waiting for SkillManager...', flush=True)
    handle = owned.open_process(0x1000 | 0x10, False, pid)
    owned.checked(handle)
    try:
        base = get_module_base(pid)
        def rd(address, size):
            if type(size) is not int or not 0 <= size <= 16000000:
                raise ValueError('RPM read bound')
            buf = c.create_string_buffer(size)
            got = c.c_size_t()
            owned.checked(read_fn(handle, address, buf, size, c.byref(got)))
            if got.value != size:
                raise RuntimeError('Partial RPM read')
            return buf.raw

        skill_meta = skill_table = None
        while time.monotonic() < deadline:
            try:
                skill_meta, skill_table = scan_hash_table(rd, base, 0x190, 0x98, 0xa0)
                if skill_meta and skill_meta['entries'] > 5000:
                    break
            except Exception:
                pass
            time.sleep(1.0)
        if not skill_meta or not skill_table:
            raise RuntimeError('SkillManager did not populate within timeout')
        print(f'SkillManager ready: {skill_meta["entries"]} total skills in client!', flush=True)

        # Prefix inventory across ALL client skills
        buckets = collections.defaultdict(list)
        for sid in skill_table:
            buckets[sid // 10000].append(sid)
        prefix_inventory = [
            {'bucket_10k': b, 'count': len(v), 'min': min(v), 'max': max(v)}
            for b, v in sorted(buckets.items())
        ]

        # Build full capture list: explicit missing + PvE mode ranges not already in all_dungeon_npc_skills
        range_skills = [
            sid for sid in skill_table
            if sid not in existing_skills and any(lo <= sid <= hi for lo, hi in EXTRA_PVE_RANGES)
        ]
        capture_targets = sorted(set(missing_requested) | set(range_skills))
        print(f'Capturing {len(capture_targets)} FullSkill entries (explicit={len(missing_requested)}, pve_ranges={len(range_skills)})...', flush=True)
        captured_rows, missing_skills = read_skill_rows(rd, skill_table, capture_targets, max_total=15000)
        print(f'Captured {len(captured_rows)} FullSkill rows (with subSkills), missing={len(missing_skills)}', flush=True)

        # Scan BehaviorManager & extract compact timings for ALL PvE behaviorIDs
        beh_meta, beh_table = scan_hash_table(rd, base, 0x1a0, 0xa0, 0xa8)
        all_behaviors = set(existing_behaviors) | {r['behaviorID'] for r in captured_rows if r.get('behaviorID', 0) > 0}
        print(f'BehaviorManager: {beh_meta["entries"] if beh_meta else 0} entries; extracting timings for {len(all_behaviors)} PvE behaviorIDs...', flush=True)
        beh_timings, missing_behaviors = read_behavior_timings(rd, beh_table, all_behaviors) if beh_table else ({}, sorted(all_behaviors))
        print(f'Extracted {len(beh_timings)} behavior timings, missing={len(missing_behaviors)}', flush=True)

        # Scan BuffManager for key boss super-armor / born buffs
        buff_meta, buff_table = scan_hash_table(rd, base, 0x2f0, 0x98, 0xa0)
        buff_rows, missing_buffs = read_buff_rows(rd, buff_table, CORE_BOSS_BUFF_IDS) if buff_table else ([], list(CORE_BOSS_BUFF_IDS))
        print(f'BuffManager: {buff_meta["entries"] if buff_meta else 0} entries; captured {len(buff_rows)} core boss buffs (missing={missing_buffs})', flush=True)

    finally:
        owned.close(handle)

    now_iso = datetime.datetime.now().isoformat(timespec='seconds')
    out_skills = {
        'schema': 'all-pve-modes-client-skill-capture-v1',
        'read_only': True,
        'method': 'ReadProcessMemory',
        'captured_at': now_iso,
        'session': session_id,
        'module_base': hex(base),
        'skill_manager_meta': skill_meta,
        'buff_manager_meta': buff_meta,
        'extra_pve_ranges': list(EXTRA_PVE_RANGES),
        'explicit_requested_count': len(missing_requested),
        'range_matched_count': len(range_skills),
        'rows': captured_rows,
        'missing_skills': missing_skills,
        'core_boss_buffs': buff_rows,
        'missing_buffs': missing_buffs,
        'client_skill_prefix_buckets': prefix_inventory,
    }
    dest_skills = HERE / 'all_mode_skills_capture.json'
    dest_skills.write_text(json.dumps(out_skills, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    out_beh = {
        'schema': 'all-pve-behavior-timings-v1',
        'read_only': True,
        'method': 'ReadProcessMemory',
        'captured_at': now_iso,
        'behavior_manager_meta': beh_meta,
        'timings': beh_timings,
        'missing_behaviors': missing_behaviors,
    }
    dest_beh = HERE / 'all_pve_behavior_timings.json'
    dest_beh.write_text(json.dumps(out_beh, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print(json.dumps({
        'skills_file': str(dest_skills),
        'captured_skills': len(captured_rows),
        'missing_skills': len(missing_skills),
        'behaviors_file': str(dest_beh),
        'captured_behaviors': len(beh_timings),
        'missing_behaviors': len(missing_behaviors),
        'captured_buffs': len(buff_rows),
        'total_client_skills': skill_meta['entries'],
    }, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
