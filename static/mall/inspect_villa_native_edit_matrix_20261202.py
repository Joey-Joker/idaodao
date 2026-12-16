"""核对真实DX12三墙Add/Modify/Delete输出及同进程缓存对照。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).parent


def source(path):
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def main(token):
    root = HERE/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json')]
    state = json.loads(paths[0].read_bytes())
    verification = json.loads(paths[3].read_bytes())
    hook = [json.loads(line) for line in paths[1].read_text(encoding='utf-8').splitlines()]
    server = [json.loads(line) for line in paths[2].read_text(encoding='utf-8').splitlines()]
    result, = [row['payload'] for row in hook if row.get('type') == 'send' and
               row['payload'].get('kind') == 'villa_native_edit_matrix']
    if (state['state'] != 'complete' or state['cleanup_errors'] or not result['completed']
            or verification['edit_count'] != 3 or not all(verification[key] for key in
                ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))):
        raise ValueError('三墙原生矩阵或隔离验收尚未完成')
    cases = {row['name']: row for row in result['cases']}
    expected_names = ('before_cache_add_endpoint', 'after_cache_add_endpoint',
        'modify_endpoint_detach', 'delete_endpoint', 'delete_middle', 'delete_all')
    if tuple(cases) != expected_names or any(not row['controller_empty'] or
            not row['vector_destroyed'] for row in cases.values()):
        raise ValueError('原生批次覆盖或清理缺失')
    before, after = [cases[name] for name in expected_names[:2]]
    if before['inputs'] != after['inputs'] or (before['step'], after['step']) != (0, 2):
        raise ValueError('初始化前后不是同进程同输入对照')
    if result['cache_initialization'] != dict(flag_before=0, size_before=0, flag_after=1, size_after=40):
        raise ValueError('原缓存初始化读回变化不符')
    first, middle, last = result['sources']
    expected = {
        expected_names[0]: [(last, 0, 0)],
        expected_names[1]: [(last, 0, 802)],
        expected_names[2]: [(last, 1, 0), (middle, 4, 802)],
        expected_names[3]: [(last, 2, 0), (middle, 4, 802)],
        expected_names[4]: [(middle, 2, 0)],
        expected_names[5]: [(first, 2, 0), (middle, 2, 0), (last, 2, 0)],
    }
    for name, rows in expected.items():
        actual = [(row['rid'], row['kind'], row['merged']) for row in cases[name]['actions']]
        if actual != rows:
            raise ValueError(('原生融合动作变化', name, actual, rows))
    edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
    if [row['remaining'] for row in edits] != [0, 0, 3] or [row['placed'] for row in edits] != [3, 3, 0]:
        raise ValueError('三墙真实事务库存或回收不符')
    frozen = HERE/'backups/villa_native_edit_matrix_sources_20261202'
    stop_path = root.with_suffix('.stop')
    stop_time = stop_path.stat().st_mtime
    returned, = [row for row in server if row['kind'] == 'villa_verify_return_loaded']
    errors = [row for row in server if row['kind'] == 'connection_error']
    shutdown = [row for row in errors if row['winerror'] == 10054 and row['time'] >= stop_time]
    unexpected = [row for row in errors if row not in shutdown]
    if returned['time'] >= stop_time or unexpected:
        raise ValueError('返回验收时间或请求停止前传输错误不符')
    report = dict(schema='villa-native-edit-matrix-v1', as_of='2026-12-02',
        producer=source(Path(__file__)), session=token, source_files=[source(path) for path in paths],
        runtime_sources=[source(path) for path in sorted(frozen.iterdir()) if path.is_file()],
        client_sha256=state['game_sha256'], result=result, expected_actions=expected,
        verification=verification, cleanup_errors=state['cleanup_errors'],
        transport_errors=errors, shutdown=dict(stop_requested_at=stop_time,
            return_loaded=returned, resets_after_requested_stop=shutdown, unexpected_errors=unexpected),
        script_errors=[row for row in hook if row.get('type') == 'error'],
        observations=[
            '初始化前后同一原生Add输入完全相同，唯一显式配置变化是调用完整原缓存初始化入口。',
            '原程序建立40项缓存并得到801步长2；没有用测试代码写入步长。',
            '原生Add输出802；Modify/Delete末端产生相邻墙的kind4更新；中间/全部删除保留相应Delete输入。',
            '原批次按脏键及邻域增量输出；单个末端动作不等于对全场景全部外观重算。',
        ], limitations=[
            '全部批次输出来自原DX12函数的临时动作数组，未提交到游戏场景或正式存档。',
            '场景三墙由隔离服务通知建立，不是原生UI摆放操作或视觉验收。',
            '覆盖801单位姿态和同一底板；门框、其他墙族、旋转附着根与水池未由本矩阵证明。',
        ], overall_goal_complete=False)
    output = STATIC/'villa_native_edit_matrix_contract_20261202.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    saved = json.loads(output.read_bytes())
    if saved['producer']['sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('原生矩阵producer读回失败')
    print(json.dumps(dict(report=str(output), cases=len(cases), client_scene=True,
        inventories=[3, *[row['remaining'] for row in edits]],
        versions=[row['version'] for row in edits]), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    main(parser.parse_args().session)
