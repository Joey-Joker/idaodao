"""逐包核对隔离DX12客户端读取的融合实体字段。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.test_housing_villa_merged import merged_rows
from static.mall.test_housing_placement_protocol import native_decode


def source(path):
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def main(token, runtime_directory='backups/villa_live_merged_consumption_20261202/runtime'):
    root = HERE/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json')]
    state, verification = [json.loads(paths[index].read_bytes()) for index in (0, 3)]
    hook, server = [[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
                    for path in paths[1:3]]
    payloads = [row['payload'] for row in hook if row.get('type') == 'send']
    errors = [row for row in hook if row.get('type') == 'error']
    unavailable = [row for row in payloads if row.get('kind') == 'villa_merged_consumption_unavailable']
    if state['state'] != 'complete' or state['cleanup_errors'] or errors or unavailable:
        raise ValueError('客户端会话、清理或融合观察不完整')
    edits = [row for row in server if row['kind'] == 'villa_verify_merged_edit']
    reads = [row for row in payloads if row.get('kind') == 'villa_merged_consumption']
    if len(edits) != 6 or len(reads) != 6 or not verification['retained_merge_consumption']:
        raise ValueError('六步融合响应消费未完成')
    if [row['remaining'] for row in edits] != [0, 0, 3, 0, 1, 3]:
        raise ValueError('客户端验收隔离库存变化不符')
    packets = [row for row in server if row['kind'] == 'scheduled_response'
               and row.get('mid') in (0x7211, 0x7212, 0x7213)][-6:]
    pairs = []
    for index, (edit, read, sent) in enumerate(zip(edits, reads, packets)):
        if (edit['step'] != index or read['sequence'] != index
                or read['mid'] != sent['mid'] or sent['time'] < edit['time']):
            raise ValueError(('动作、实际发包、客户端处理顺序不符', index))
        packet = bytes.fromhex(sent['hex'])
        if len(packet) != sent['length'] or native_decode(sent['mid'], packet[12:]) != (0, len(packet)-12):
            raise ValueError(('实际出站包不完整或原解码失败', index))
        if tuple(merged_rows(packet)) != tuple(map(tuple, edit['merged'])):
            raise ValueError(('实际出站融合字段不同', index))
        expected = {row['entity']: row for row in edit['expected']}
        found = {row['entity']: row for row in read['rows'] if row['found']}
        if set(found) != set(expected):
            raise ValueError(('客户端实体新增或删除不符', index, found, expected))
        for rid, row in found.items():
            target = expected[rid]
            if row['template'] != 801 or row['position'] != target['position'] or row['merged'] != target['merged']:
                raise ValueError(('客户端基础实体/位置/融合模板不同', index, rid))
            if target['relative_quaternion'] is not None and struct.pack('<4f', *row['relative_quaternion']) != struct.pack('<4f', *target['relative_quaternion']):
                raise ValueError(('客户端相对四元数float32不同', index, rid))
        pairs.append(dict(step=index, server=edit, sent=sent, client=read,
                          packet_sha256=sha256(packet).hexdigest()))
    stop_time = root.with_suffix('.stop').stat().st_mtime
    transport = [row for row in server if row['kind'] == 'connection_error']
    unexpected = [row for row in transport if not (row['winerror'] == 10054 and row['time'] >= stop_time)]
    if unexpected or not verification['native_scene_synced'] or not verification['native_return_loaded']:
        raise ValueError('停止前传输错误或进出场未完成')
    matrix = Path(__file__).with_name('villa_native_edit_matrix_contract_20261202.json')
    if sha256(matrix.read_bytes()).hexdigest() != '36584e64c84baca551cc4649974948e1840207581be03a984ee9dde48761635e':
        raise ValueError('原DX12矩阵身份不同')
    frozen = HERE/runtime_directory
    manifest = json.loads((frozen/'manifest.json').read_bytes())
    for row in manifest:
        if sha256(Path(row['snapshot']).read_bytes()).hexdigest() != row['sha256']:
            raise ValueError(('冻结验收源码身份不同', row['snapshot']))
    cache = [row for row in payloads if row.get('kind') == 'villa_cache_lifecycle']
    manual = [row for row in payloads if row.get('kind') == 'villa_native_edit_matrix' or
              row.get('kind') == 'villa_native_merge_batch' and row.get('event') != 'ready']
    if manual or any(row.get('cache_size', 0) != 0 or row.get('initialized', 0) != 0 for row in cache):
        raise ValueError('本次响应消费不应执行临时融合批次或初始化缓存')
    report = dict(schema='villa-live-merged-consumption-v1', as_of='2026-12-02',
        producer=source(Path(__file__)), session=token, sources=[source(path) for path in paths]+[source(matrix)],
        runtime_sources=manifest, client_sha256=state['game_sha256'], pairs=pairs,
        passed=dict(merged_response_consumption=True, float32_quaternions=True,
            deleted_entities_absent=True, inventory_restored=True, native_return_loaded=True,
            native_player_grounded=verification['native_player_grounded']),
        transport=dict(stop_requested_at=stop_time, errors=transport, unexpected=unexpected),
        ground_events=[row for row in server if row['kind'].startswith('travel_ground_')],
        cache_observations=cache, cleanup_errors=state['cleanup_errors'],
        limitations=['本次网络请求由隔离QA注入，融合输出来自已保留的原生矩阵；没有执行正常UI摆放。',
            '读回证明客户端BasicInfo已应用模板及四元数，不等同于GPU模型或屏幕画面验收。',
            '落地结果单独记录；融合消费通过不掩盖未落地的整体验收失败。'],
        overall_goal_complete=False)
    output = root.with_suffix('.merged_consumption.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    saved = json.loads(output.read_bytes())
    if len(saved['pairs']) != 6:
        raise ValueError('融合消费报告读回缺失')
    print(json.dumps(dict(report=str(output), pairs=len(saved['pairs']), passed=saved['passed']), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    parser.add_argument('--runtime-directory', default='backups/villa_live_merged_consumption_20261202/runtime')
    args = parser.parse_args()
    main(args.session, args.runtime_directory)
