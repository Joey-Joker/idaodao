"""保存真实7304回显断线、最小传输修复及后续隔离客户端验收。"""
import difflib
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).resolve().parent
FAILED = 'f8fed93571b54668a4d3989c525a1e4a'
PASSED = 'f2f8974db45349849e946e4b6c11588f'
CLEAR = '00000010000073040000730400000000'
BACKUP = HERE/'backups/villa_access_clear_transport_20261202'


def log_rows(path):
    return [dict(line=index, **json.loads(line)) for index, line in
            enumerate(path.read_text(encoding='utf-8').splitlines(), 1)]


def main():
    before_path = HERE/'offline_sessions'/f'{FAILED}.server.jsonl'
    after_path = HERE/'offline_sessions'/f'{PASSED}.server.jsonl'
    before, after = log_rows(before_path), log_rows(after_path)
    failures = [row for row in before if row['kind'] == 'connection_error'
                and '268435456 prefix='+CLEAR in row['error']]
    if len(failures) != 1:
        raise ValueError('原7304裸回显分帧错误未唯一找到')
    failure, = failures
    sent = [row for row in before if row['kind'] in ('response', 'scheduled_response')
            and row['hex'] == CLEAR and row['time'] < failure['time']]
    if not sent:
        raise ValueError('原连接未保留断线前的完整7304清理回复')
    record_path = HERE/'offline_sessions'/f'{PASSED}.json'
    record = json.loads(record_path.read_bytes())
    stop = HERE/'offline_sessions'/f'{PASSED}.stop'
    stop_time = stop.stat().st_mtime
    errors = [row for row in after if row['kind'] == 'connection_error']
    if record['state'] != 'complete' or record['cleanup_errors'] or any(
            row['time'] < stop_time for row in errors):
        raise ValueError('最终隔离会话未完成或停止请求前出现连接错误')
    verification_path = HERE/'offline_sessions'/f'{PASSED}.villa_verification.json'
    if not verification_path.exists():
        raw = (HERE/'villa_client_verify_20261128/native_verification.json').read_bytes()
        verification = json.loads(raw)
        edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
        if [row['entity'] for row in edits] != [9079256848779968522]*3:
            raise ValueError('当前验收文件不属于最终客户端会话')
        verification_path.write_bytes(raw)
    verification = json.loads(verification_path.read_bytes())
    if not all(verification[key] for key in
               ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')):
        raise ValueError('最终进场、实际落地或返回验收失败')
    edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
    if ([row['version'] for row in edits] != [28, 29, 30]
            or [row['remaining'] for row in edits] != [2, 2, 3]):
        raise ValueError('最终普通墙编辑版本或库存不符')
    returns = [row for row in after if row['kind'] == 'villa_verify_return_loaded']
    if len(returns) != 1 or returns[0]['map_id'] != 10001 or returns[0]['time'] >= stop_time:
        raise ValueError('返回10001未在停止请求前完成')
    hook_path = HERE/'offline_sessions'/f'{PASSED}.hook.jsonl'
    hook = [row.get('payload', {}) for row in log_rows(hook_path)]
    if any(row.get('kind', '').startswith('villa_native_batch_probe') for row in hook):
        raise ValueError('最终功能验收不应启用实验融合批次')
    observed = [row for row in hook if row.get('kind') == 'villa_native_observed']
    handlers = {row['mid'] for row in observed if row['event'] == 'handler_returned'}
    if not {0x7211, 0x7212, 0x7213} <= handlers:
        raise ValueError('原创建、移动或回收消息消费者未全部返回')
    registered = [row for row in observed if row['event'] == 'entity_registered'
                  and row['entity'] == '9079256848779968522']
    moved = [row for row in observed if row['event'] == 'entity_lookup'
             and row['entity'] == '9079256848779968522' and row['found']
             and row['position'] == [86900, 317300, 50117.375]]
    if len(registered) != 1 or registered[0]['position'] != [86400, 316800, 50117.375] or not moved:
        raise ValueError('原实体注册或移动后查询坐标未匹配普通墙事务')
    tests = []
    for filename, count in (('villa_access_clear_transport_regression_20261202.log', 52),
                            ('villa_access_clear_access_regression_20261202.log', 10)):
        path = OUTPUT/filename
        result = re.search(r'Ran (\d+) tests in ([0-9.]+)s\s+OK', path.read_text(encoding='utf-8'))
        if result is None or int(result[1]) != count:
            raise ValueError(('专项回归结果不符', path))
        tests.append(dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest(),
                          tests=count, seconds=float(result[2]), passed=True))
    diff = ''
    for old, new in ((BACKUP/'native_local_server.py', HERE/'native_local_server.py'),
                     (BACKUP/'test_native_local_server.py', HERE/'static/test_native_local_server.py')):
        diff += ''.join(difflib.unified_diff(old.read_text(encoding='utf-8').splitlines(True),
            new.read_text(encoding='utf-8').splitlines(True), fromfile=str(old), tofile=str(new)))
    diff_path = OUTPUT/'villa_access_clear_transport_repair_20261202.diff'
    diff_path.write_text(diff, encoding='utf-8')
    sources = [before_path, after_path, record_path, verification_path, hook_path, Path(__file__),
               HERE/'native_local_server.py', HERE/'static/test_native_local_server.py',
               BACKUP/'native_local_server.py', BACKUP/'test_native_local_server.py']
    report = dict(schema='villa-access-clear-transport-repair-v1', as_of='2026-12-02',
        failure=dict(session=FAILED, outgoing=sent[-1], incoming_error=failure,
                     complete_received_prefix_bytes=16, original_tests=dict(run=2, errors=1, failures=1)),
        fix=dict(message='0x7304', accepted_shape='exact 16-byte zero-count response sent on this connection',
                 credit='one consumption per noted send; existing connection-local bounded queue',
                 framing_relaxed=False, nonempty_7304_allowed=False),
        tests=tests, sources=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
                              for path in sources], diff=str(diff_path),
        live=dict(session=PASSED, game_sha256=record['game_sha256'], verification=verification,
                  return_loaded_at=returns[0]['time'], stop_requested_at=stop_time,
                  post_stop_connection_errors=errors, cleanup_errors=record['cleanup_errors'],
                  native_consumer_observations=observed,
                  clear_echoes=[row for row in after if row['kind'] == 'native_instance_entry_echo_ignored'
                                and row['mid'] == 0x7304], experimental_batch_enabled=False),
        limitations=['最终实机未再次出现7304裸回显；精确回显消费分支由真实本地socket专项覆盖。',
                     '返回成功后约11秒才请求停止；10054发生在停止请求后，不是验收期间断线。',
                     '原UI自动融合及视觉效果尚未完成验收。'],
        production_files_changed=['native_local_server.py'], goal_status='active',
        official_services_contacted=False, production_role_saves_modified=False)
    path = OUTPUT/'villa_access_clear_transport_repair_20261202.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(path.read_bytes())['live']['verification'] != verification:
        raise ValueError('7304修复报告读回不符')
    probes = []
    for sid, source in (('fb1989de98de416c9fdd994263fa17cc',
                         HERE/'backups/villa_native_batch_20261202/first_villa_native_batch_probe_20261202.js'),
                        (FAILED, BACKUP/'villa_native_batch_probe_20261202.js')):
        log = HERE/'offline_sessions'/f'{sid}.hook.jsonl'
        payloads = [row.get('payload', {}) for row in log_rows(log)]
        result, = [row for row in payloads if row.get('kind') == 'villa_native_batch_probe']
        if not result['completed'] or len(result['actions']) != 2 or result['entries']:
            raise ValueError('两次临时批次实际观测与未生成连接件结论不符')
        probes.append(dict(session=sid, result=result,
            hook=dict(path=str(log), sha256=sha256(log.read_bytes()).hexdigest()),
            probe_source=dict(path=str(source), sha256=sha256(source.read_bytes()).hexdigest())))
    batch = dict(schema='villa-native-batch-observations-v1', as_of='2026-12-02', probes=probes,
        findings=['两次隔离NativeFunction调用返回，临时控制器为空且动作向量已由原析构清理。',
                  '两次输出仅保留两条Add输入，均未观测到type4连接件动作或内部入口回调。',
                  '第二次原生资源返回：NeedMergeIntersection=1、Edge=0、Blocking=0、LogicalTid=801、RealTid=[801,808]；步长缓存查询返回0。',
                  '第二次返回验收因独立7304裸回显分帧错误失败；该缺陷已单独修复并复验。'],
        limitations=['显式临时控制器和动作不能替代原UI动作生命周期。',
                     'traps=all仍未记录到内部入口，不能宣称完整原生批次闭环已经执行。',
                     '步长0是此探针时点的观测值，尚未证明它是用户UI融合失败的原因。'],
        next_action='检查原36d9eb0及36d9f2a尺寸缓存初始化生命周期，再核对原UI触发路径；不硬编码步长替换未初始化状态。',
        automatic_merge_verified=False, production_changed=False)
    batch_path = OUTPUT/'villa_native_batch_observations_20261202.json'
    batch_path.write_text(json.dumps(batch, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if len(json.loads(batch_path.read_bytes())['probes']) != 2:
        raise ValueError('临时批次报告读回不符')
    print(json.dumps(dict(report=str(path), tests=sum(row['tests'] for row in tests),
        final_session=PASSED, live_echoes=len(report['live']['clear_echoes']),
        batch_report=str(batch_path)), ensure_ascii=False))


if __name__ == '__main__':
    main()
