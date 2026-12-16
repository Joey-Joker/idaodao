"""回读独立修边证据，并核对服务端完整水体快照覆盖相同周边。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
import housing_villa_water as water
from static.mall import emulate_empty_actor as interpreter
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


def main():
    here = Path(__file__).resolve().parent
    source = here/'villa_dirty_repair_edges_contract_20261203.json'
    evidence = json.loads(source.read_bytes())
    producer = evidence['producer']
    if sha256(Path(producer['path']).read_bytes()).hexdigest() != producer['sha256']:
        raise ValueError('captured repair producer changed after interpretation')
    if evidence['case_count'] != 19 or not evidence['adapters_restored']:
        raise ValueError('incomplete repair evidence')
    create = {tuple(case['dimensions']): case for case in evidence['cases']
              if case['mode'] == 'create'
              and case['wet_cells'] == case['dimensions'][0]*case['dimensions'][1]}
    replacement = next(case for case in evidence['cases']
        if case['mode'] == 'replace' and case['dimensions'] == [47, 47] and case['wet_cells'] == 2209)
    if len(replacement['sent']['borders']) != 368 or replacement['native_decoder']['accepted']:
        raise ValueError('original repair capacity observation changed')
    expected_gaps = {(47, 47): [2208], (47, 1): [46], (1, 47): [2162], (1, 1): [0]}
    for dimensions, indices in expected_gaps.items():
        if create[dimensions]['unvisited_wet_perimeter'] != indices:
            raise ValueError(('original repair missing corner observation changed', dimensions))
    previous_decoder = interpreter.instruction
    snapshots = []
    for dimensions in expected_gaps:
        land = next(land for land in catalog.local_areas() if water.dimensions(land) == dimensions)
        width, height = dimensions
        counter = iter(range(0x7D00000000000001, 0x7D00000000001000))
        state = water.rebuild(dict(height=50117.375, borders=[],
            cells=[[x, y, 1] for y in range(height) for x in range(width)]),
            land, lambda: next(counter), neighbors=lambda x, y:
                1 if 0 <= x < width and 0 <= y < height else None)
        water.validate(state, land, {})
        indices = {row[0] for row in state['borders']}
        expected = {y*47+x for y in range(height) for x in range(width)
                    if x in (0, width-1) or y in (0, height-1)}
        if (indices != expected or len(state['borders']) != len(expected)
                or len({row[1] for row in state['borders']}) != len(expected)):
            raise ValueError(('server authoritative perimeter coverage', dimensions))
        row = dict(dimensions=list(dimensions), land=land, cells=len(state['cells']),
                   borders=len(state['borders']), distinct_border_ids=len(expected),
                   all_corners_present=True, native_packets=[])
        slot = int(catalog.lands()[catalog.local_areas()[land][2]]['iSlotID'])
        for packet in (wire.building(land, 0, 0, slot, state['height'], water=state),
                       wire.building_dig_sync(land, water=state)):
            mid = int.from_bytes(packet[4:8], 'big')
            cpu = CPU(packet[12:])
            cpu.reg.update(rdx=mid, r8=STREAM)
            result = cpu.run(0x3BB73C0)
            offset = 0x13BA if mid == 0x71B6 else 0x13A6
            if result != (0, len(packet)-12) or cpu.read(OUTPUT+offset, 4) != len(expected):
                raise ValueError(('native server snapshot count', dimensions, mid, result))
            if mid == 0x71BF and struct.unpack_from('>Qiii', packet, 12) != (land, 0, 0, 277):
                raise ValueError('server full water snapshot unexpectedly requested dirty repair')
            row['native_packets'].append(dict(mid=hex(mid), result=list(result),
                                             body_bytes=len(packet)-12))
        snapshots.append(row)
    if interpreter.instruction is not previous_decoder:
        raise ValueError('snapshot verification left decoder changed')
    public_path = here/'villa_public_furniture_verification_20261203.json'
    public = json.loads(public_path.read_bytes())
    changes = [path for path, expected in public['source_hashes_after'].items()
               if sha256(Path(path).read_bytes()).hexdigest() != expected]
    if changes:
        raise ValueError(('previous verified sources changed', changes))
    qa = public['qa']
    qa_hash = sha256(Path(qa['path']).read_bytes()).hexdigest()
    if qa_hash != qa['after']:
        raise ValueError('QA save changed')
    output = here/'villa_dirty_repair_edges_verification_20261203.json'
    report = dict(schema='villa-dirty-repair-edges-verification-v1', as_of='2026-12-03',
        goal_status='active', passed=True,
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        native_evidence=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest(), cases=19),
        server_snapshots=snapshots, native_snapshot_packets=8,
        previous_public_verification=dict(path=str(public_path),
            sha256=sha256(public_path.read_bytes()).hexdigest(),
            compared_sources=len(public['source_hashes_after']), changed_sources=changes),
        qa=dict(path=qa['path'], sha256=qa_hash, unchanged=True),
        findings=[
            '非空缓存下原发送器仍输出零土地/操作/版本，单靠放开fix_dirty拒绝无法建立请求关联。',
            '给定满水/边缓存fixture，47x47独立周边扫描重复索引0、漏2208；窄条重复前46格、漏末格，1x1不扫描。',
            '给定47x47全周边旧件及新缓存fixture，发送器构造368条，原71B9解码器按256上限拒绝。',
            '当前服务端重建四种尺寸得到184/47/47/1个唯一包边；8个完整71B6/71BF快照由原解码器完整消费，dirty仍0。'],
        initial_attempt=dict(log=str(here/'villa_dirty_repair_edges_probe_first_20261203.log'),
            outcome='前16案例通过；内部单格fixture的期望错把非周边当可扫描，已仅修正本轮探针断言。'),
        limitations=['历史指令与当前受保护PE分别保留散列，不证明当前游戏中的相同执行结果。',
            '预计算边缓存、旧RID树、零度四元数、临时编号和保护除法ABI为显式输入边界；未执行实际EdgeMerge或发送网络。',
            '本次验证服务端生成和原协议消费，不是鼠标、物理、GPU或完整水体动作验收。'],
        remaining=['独立修边仍需原服务端请求关联契约；不得猜零RID别名或跳过版本校验。',
            '完整目标及此前全部未完成项保留，实机锁屏后尚无新的解锁回复。'],
        scope=dict(game_started=False, production_modules_modified=False,
                   production_role_saves_modified=False, qa_save_modified=False))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(output=str(output), passed=True, native_cases=19,
        native_snapshot_packets=8, previous_sources_unchanged=len(public['source_hashes_after']),
        qa_unchanged=True), ensure_ascii=False))


if __name__ == '__main__':
    main()
