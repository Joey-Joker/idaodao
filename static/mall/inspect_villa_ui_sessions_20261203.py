"""核验完整入口和原UI延迟任务的缓存、事务、退出及隔离清理记录。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from housing_placement_protocol import VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE

OUT = Path(__file__).with_name('villa_ui_lifecycle_progress_20261203.json')
BASELINES = {
    'native_local_server.py': '3bd9565771dfe90049560a586369b4961c78746246ddabb0011c1aed0503aed6',
    'housing_villa_placement.py': '397b7adf43ed6d442c161d169ead4b391b3bacb8c47ea14a417195d8df96ef97',
    'housing_placement_protocol.py': 'ff4507edb039b088cde1cf76e77cda76b6482cabcedce20ce77ea1c58f1c6739',
    'native_travel.py': '29b5a22a8d6454dec41e0c52c41fcee41647084d754a5aad2e82dfb380873696',
    'npc_terrain.py': '01b7abd165725479de2a762f01ba2ed23270a0f91db77ed722cf115f25787455',
    'static/npc/terrain_bridge.js': 'cf2a5585553b82e684ddaefbab333db32d8739cd03d20b24c3e4386a4ba52b7c',
}


def source(path):
    path = Path(path)
    return dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())


def session(token):
    root = HERE/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json', '.ui_lifecycle.json')]
    state, verification, metadata = [json.loads(path.read_bytes()) for path in (paths[0], paths[3], paths[4])]
    assert state['state'] == 'complete' and state['cleanup_errors'] == [], (token, 'cleanup')
    assert state['replay_cleanup'] == 'restored' and state['firewall_cleanup'] == 'complete'
    assert state['game_sha256'] == 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
    checked = []
    for row in metadata['manifest']:
        observed = source(row['frozen'])
        assert observed['sha256'] == row['sha256'], (token, row['frozen'])
        checked.append(observed)
    hook = [json.loads(line) for line in paths[1].read_text(encoding='utf-8').splitlines()]
    script_errors = [row for row in hook if row['type'] == 'error']
    assert not script_errors, (token, script_errors)
    payloads = [row['payload'] for row in hook if row['type'] == 'send']
    entries = [row for row in payloads if row.get('kind') == 'villa_native_editor_lifecycle']
    entry, = entries
    assert entry['completed'] and entry['direct_cache_initialize_called'] is False, (token, entry)
    before, after = entry['before'], entry['after']
    assert [before[k] for k in ('in_editor', 'villa_map', 'initialized', 'cache_size')] == [0, 1, 0, 0]
    assert [after[k] for k in ('in_editor', 'villa_map', 'initialized', 'cache_size')] == [1, 1, 1, 40]
    assert entry['step'] == 2 and before['furniture_rows'] == 1897 and before['brush_rows'] == 17
    exit_event, = [row for row in payloads if row.get('kind') == 'villa_native_editor_exit_observed']
    # 编辑退出采样可早于地图卸载；最终返回10001由下方原会话事件独立核验。
    assert [exit_event[k] for k in ('in_editor', 'initialized', 'cache_size')] == [0, 1, 40]
    deferred = metadata.get('deferred_ui', False)
    if deferred:
        assert entry['entry_mode'] == 'ui_task'
        assert [entry['immediate'][k] for k in ('in_editor', 'initialized', 'cache_size')] == [0, 0, 0]
        queued, = [row for row in payloads if row.get('kind') == 'villa_native_editor_task_queued']
        assert queued['queued_at'] == entry['queued_at']
        assert 0 <= entry['observed_after_ms'] <= 3250
    assert all(verification[k] for k in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))
    edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
    assert [row['remaining'] for row in edits] == [2, 2, 3]
    assert [row['placed'] for row in edits] == [1, 1, 0]
    assert [row['mid'] for row in edits] == [VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE]
    server = [json.loads(line) for line in paths[2].read_text(encoding='utf-8').splitlines()]
    stopped_at = Path(state['stop']).stat().st_mtime
    errors = [row for row in server if row['kind'] == 'connection_error']
    assert all(row.get('winerror') == 10054 and row['time'] >= stopped_at for row in errors), (token, errors)
    returns = [row for row in server if row['kind'] == 'villa_verify_return_loaded']
    assert returns and returns[-1]['map_id'] == 10001 and returns[-1]['time'] < stopped_at
    return dict(token=token, state=state['state'], cleanup_errors=state['cleanup_errors'],
        replay_cleanup=state['replay_cleanup'], firewall_cleanup=state['firewall_cleanup'],
        sources=[source(path) for path in paths], frozen_files_checked=checked,
        entry_mode='ui_task' if deferred else 'full_entry', entry=entry, exit_event=exit_event,
        edits=edits, return_loaded_at=returns[-1]['time'], stop_requested_at=stopped_at,
        post_stop_connection_errors=errors, verification=verification)


def main(tokens):
    baseline = []
    for name, expected in BASELINES.items():
        item = source(HERE/name)
        assert item['sha256'] == expected, (name, item['sha256'])
        baseline.append(item)
    sessions = [session(token) for token in tokens]
    assert [row['entry_mode'] for row in sessions] == ['full_entry', 'ui_task']
    contract = Path(__file__).with_name('villa_ui_lifecycle_contract_20261203.json')
    static = json.loads(contract.read_bytes())
    assert len(static['instruction_checks']) == 24
    result = dict(schema='villa-original-ui-lifecycle-progress-v1', as_of='2026-12-03',
        classification='progress', overall_goal_complete=False, production_changed=[],
        producer=source(__file__), static_contract=source(contract),
        production_baselines_checked=baseline, sessions=sessions,
        completed=[
            '真实VillaStartPanel.OnButton到EnterBuildingMode、两层原任务及原EnterVilla的静态调用链已建立。',
            '完整原EnterVilla和按钮后台任务分别在独立隔离进程中建立缓存，未直接调用缓存初始化。',
            '两轮原切图均自然退出编辑状态，并完成单墙增改删、库存还原和返回普通地图。'],
        remaining=[
            '实际鼠标点击、Flash外部接口分派及GPU画面仍未验收。',
            '原UI预览摆放到原融合dispatcher的完整自动路径及其他墙族、旋转根、门框、水体仍待完成。'])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    readback = json.loads(OUT.read_bytes())
    assert readback['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(OUT), sessions=[dict(token=row['token'], entry_mode=row['entry_mode'],
        versions=[edit['version'] for edit in row['edits']]) for row in sessions],
        frozen_hashes_verified=sum(len(row['frozen_files_checked']) for row in sessions),
        production_hashes_verified=len(baseline), instruction_checks=24), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sessions', nargs=2, required=True)
    main(parser.parse_args().sessions)
