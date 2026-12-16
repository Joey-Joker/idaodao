"""复核本轮窗口输入证据；不启动游戏、不修改角色存档。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.mall.villa_window_input_check_20261203 import validate


def audit(token):
    root = ROOT/'offline_sessions'/token
    paths = [root.with_suffix(suffix) for suffix in
             ('.json', '.hook.jsonl', '.server.jsonl', '.villa_verification.json', '.ui_lifecycle.json')]
    record = json.loads(paths[0].read_bytes())
    hook = [json.loads(line) for line in paths[1].read_text(encoding='utf8').splitlines()]
    server = [json.loads(line) for line in paths[2].read_text(encoding='utf8').splitlines()]
    report = json.loads(paths[3].read_bytes())
    assert (record['state'], record['replay_cleanup'], record['firewall_cleanup'],
            record['cleanup_errors']) == ('complete', 'restored', 'complete', [])
    assert all(report[name] for name in
               ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))
    payloads = [row['payload'] for row in hook if row.get('type') == 'send']
    cleanup, = [row for row in report['observations'] if row['kind'] == 'villa_verify_native_input_cleanup']
    stop_at = root.with_suffix('.stop').stat().st_mtime
    errors = [row for row in server if row['kind'] == 'connection_error']
    running_errors = [row for row in errors if row['time'] < stop_at]
    return dict(session=token, record=record, hook=hook, payloads=payloads, report=report,
                cleanup=cleanup, stop_at=stop_at, errors=errors, running_errors=running_errors,
                artifacts=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
                           for path in paths])


def main():
    mixed = audit('c9c9ff0e978f4cf8b1c6705772f10945')
    requests = mixed['report']['native_inputs']
    assert [row['error'] for row in requests] == [0, 0, -7812559]
    assert [(row['before_count'], row['remaining']) for row in requests] == [(2, 1), (1, 0), (0, 0)]
    assert requests[2]['version'] == requests[1]['version']
    assert requests[2]['saved_entities'] == requests[1]['saved_entities']
    prefix = [row for row in mixed['hook'] if row.get('payload', {}).get('kind') not in
              ('villa_physical_input', 'villa_physical_chain') or row['payload']['at_ms'] < 1796291720376]
    positive = validate(prefix, requests[:2])
    try:
        validate(mixed['hook'], requests)
    except ValueError as error:
        whole_positive_failure = str(error)
    else:
        raise AssertionError('库存不足的负例被误当作全成功正例')
    entities = []
    for request in requests[:2]:
        packet = bytes.fromhex(request['reply_hex'])
        count, = struct.unpack_from('>i', packet, 20)
        assert count == len(request['decoded']['entities']) == 1
        temporary, assigned = struct.unpack_from('>QQ', packet, 24)
        entity, = request['decoded']['entities']
        assert temporary == entity['rid']
        found = [row for row in mixed['payloads'] if row.get('kind') == 'villa_native_observed'
                 and row.get('event') == 'entity_lookup' and row['entity'] == str(assigned)]
        assert found and all(row['found'] and row['position'] == entity['position']
                             and int(row['parent']) == entity['parent'] for row in found)
        entities.append(dict(temporary=temporary, assigned=str(assigned),
                             position=entity['position'], original_entity_lookup_verified=True))
    assert mixed['cleanup']['remaining'] == 3 and len(mixed['cleanup']['recycled']) == 3
    waiting = audit('13367352eb6e47b88c34452c5dfe7696')
    assert waiting['report']['native_inputs'] == [] and waiting['cleanup']['timed_out']
    assert waiting['cleanup']['remaining'] == 3
    save = ROOT/'villa_client_verify_20261128/offline_inventory.mall.json'
    state = json.loads(save.read_bytes())
    assert state['villa_furniture']['entities'] == [] and state['furniture']['801'] == 3
    sources = [Path(__file__), ROOT/'static/mall/villa_window_input_check_20261203.py',
               ROOT/'static/test_villa_window_input_validation_20261203.py',
               *(ROOT/'static/mall'/name for name in ('run_villa_ui_lifecycle_20261203.py',
                  'run_villa_client_verify_20261128.py', 'run_villa_ui_lifecycle_admin_20261203.ps1'))]
    sessions = []
    for item in (mixed, waiting):
        sessions.append(dict(session=item['session'], cleanup=item['cleanup'],
            state=item['record']['state'], replay_cleanup=item['record']['replay_cleanup'],
            firewall_cleanup=item['record']['firewall_cleanup'], cleanup_errors=item['record']['cleanup_errors'],
            running_connection_errors=item['running_errors'], stop_at=item['stop_at'],
            connection_errors=item['errors'], artifacts=item['artifacts']))
    result = dict(schema='villa-manual-mouse-progress-v1', as_of='2026-12-03',
        goal_status='active', overall_goal_complete=False, production_modules_modified_by_this_work=False,
        production_role_saves_modified_by_this_work=False, sessions=sessions,
        mixed_input_session=dict(successful_window_chain=positive, entities=entities,
            manual_confirmation=dict(question='本轮游戏在17:54–17:55是否手动移动鼠标并点击场景',
                answer='是，我刚才手动操作了', provenance='本对话用户确认'),
            tool_actions=['一次sky.activate_window', '一次sky.click(left)', '一次较晚sky.press_key(Escape)'],
            attribution='同轮人工参与已确认；工具与人工输入混合，逐请求硬件来源未独立归因。',
            original_left_down_up_pairs=3, successful_requests=2,
            warehouse_shortage=dict(error=-7812559, count_unchanged=True,
                                    version_unchanged=True, entities_unchanged=True),
            positive_prefix_only=True, whole_positive_validation=whole_positive_failure,
            wrapper_exit_code=None, wrapper_exit_not_captured=True,
            visual_observation='本对话电脑控制图像显示草地上的石白墙构件；未声称相邻墙融合、全部家具或GPU完整验收。'),
        manual_only_retry=dict(session=waiting['session'], wrapper_pid=64552, wrapper_exit_code=1,
            placement_input_observed=False, reason='旧240秒交互期限内未收到放置请求，自动回收并返回。'),
        unowned_sessions_excluded=['6e197d9254ab4856993a0e7cc97ded4a', 'a793b60b12774720b44787c1d91a86f8'],
        failed_wrapper_without_owned_session=dict(wrapper_pid=50620, exit_code=1,
            detail='原共用日志未保留可归属的失败原因；不将其他supervisor会话算作本包装器。'),
        qa_repairs=['正例必须有原左键配对、释放内自动建造、成功执行、融合及网络实体逐字段匹配。',
            '启动日志按包装器PID独立保存。',
            '人工交互从等待阶段开始计600秒并记录deadline及finish_reason；总会话900秒。'],
        qa_verification=dict(unit_tests=8, unit_result='passed',
            positive_retained_prefix='passed', notification_only_input='rejected',
            new_600_second_wait_runtime_verified=False),
        qa_final=dict(path=str(save), sha256=sha256(save.read_bytes()).hexdigest(),
            schema_version=state['version'], layout_version=state['villa_furniture']['version'],
            furniture_801=state['furniture']['801'], entity_count=0),
        remaining_scope=['纯人工来源的单次正例及相邻墙门完整融合动作',
            '普通家具、门框、水体完整原动作链与画面',
            '共建跨根物理附着、公摊底板及高Z几何实机', '独立修边请求安全关联', '完整别业最终验收'],
        source_fingerprints=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()) for path in sources])
    output = Path(__file__).with_name('villa_manual_mouse_progress_20261203.json')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), successful_requests=2, original_entity_lookups=2,
        correctly_rejected_shortage=1, manual_only_retry='timed_out', goal_status='active'), ensure_ascii=False))


if __name__ == '__main__':
    main()
