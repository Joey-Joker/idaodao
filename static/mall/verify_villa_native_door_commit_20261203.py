"""核对当前原墙门融合输出、QA提交、持久状态和原回包消费的逐步一致性。"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from housing_placement_protocol import decode_edit
from housing_villa_placement import entities, wire_entities
from villa_native_sequence_protocol_20261203 import request_body
from static.mall.test_housing_placement_protocol import native_decode


def main(token, decoder_evidence=None):
    root = HERE/'offline_sessions'
    path = root/(token+'.native_door_commit.json')
    report = json.loads(path.read_bytes())
    session = json.loads((root/(token+'.json')).read_bytes())
    if (report['owned_sessions'] != [token] or report['error'] is not None
            or session['state'] != 'complete' or session['replay_cleanup'] != 'restored'
            or session['firewall_cleanup'] != 'complete' or session['cleanup_errors']):
        raise ValueError('原墙门验收会话或清理不完整')
    hook = root/(token+'.hook.jsonl')
    if sha256(hook.read_bytes()).hexdigest() != report['hook_sha256']:
        raise ValueError('原墙门hook报告绑定变化')
    hook_rows = [json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()]
    if any(row.get('type') == 'error' for row in hook_rows):
        raise ValueError('原墙门会话有Frida错误')
    payloads = [r['payload'] for r in hook_rows if r.get('type') == 'send']
    patch, = [r for r in payloads if r.get('kind') == 'villa_root_cache_repair']
    if patch['status'] != 'applied' or patch['full_function_guards'] != 6:
        raise ValueError('正常启动根缓存修复未生效')
    armed, = [r for r in report['results'] if r['kind'] == 'villa_native_door_commit_armed']
    if armed['root_branch'] != 'eb12' or armed['execution_mode'] != 'current_native_dispatch_in_handler_onleave':
        raise ValueError('不是当前原dispatcher更新线程执行')
    actions = [r for r in report['results'] if r['kind'] == 'villa_native_door_commit_actions']
    consumed = [r for r in report['results'] if r['kind'] == 'villa_native_door_commit_consumed']
    complete, = [r for r in report['results'] if r['kind'] == 'villa_native_door_commit_complete']
    names = ['fuse_walls', 'add_door', 'move_door_out', 'move_door_back', 'delete_door', 'recycle_walls']
    if ([r['name'] for r in actions] != names or [r['name'] for r in consumed] != names
            or not complete['completed'] or complete['steps'] != 6):
        raise ValueError('当前原墙门六步序列不完整')
    lifecycle_path = root/(token+'.villa_verification.json')
    lifecycle = json.loads(lifecycle_path.read_bytes())
    if not all(lifecycle[k] for k in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')):
        raise ValueError('原进场、落地或返回未通过')
    submissions = [r for r in lifecycle['observations'] if r['kind'] == 'villa_verify_native_door_commit']
    if len(submissions) != 6:
        raise ValueError('墙门提交数不匹配')
    decoder_parent = None
    if decoder_evidence is not None:
        parent_path = root/(decoder_evidence+'.native_door_commit.audit.json')
        parent = json.loads(parent_path.read_bytes())
        parent_lifecycle = root/(decoder_evidence+'.villa_verification.json')
        if (not parent['passed'] or parent['original_request_decoder_checks'] != 6
                or parent['lifecycle_sha256'] != sha256(parent_lifecycle.read_bytes()).hexdigest()):
            raise ValueError('保留的原请求解码证据未通过或绑定变化')
        prior = [r for r in json.loads(parent_lifecycle.read_bytes())['observations']
                 if r['kind'] == 'villa_verify_native_door_commit']
        if [r['request_hex'] for r in prior] != [r['request_hex'] for r in submissions]:
            raise ValueError('当前六份实际请求与保留原解码证据不完全相同')
        decoder_parent = dict(session=decoder_evidence, audit_sha256=sha256(parent_path.read_bytes()).hexdigest(),
            exact_request_packets_equal=True)
    versions = [r['version'] for r in submissions]
    if versions != list(range(versions[0], versions[0]+6)):
        raise ValueError('墙门事务版本不连续')
    caps, handler_counts = [], []
    handler = None
    for row in payloads:
        if row.get('kind') == 'villa_native_observed' and row.get('event') == 'handler_returned':
            handler = row
        elif row.get('kind') == 'villa_native_door_commit_consumed':
            if handler is None or handler['mid'] != row['mid']:
                raise ValueError('原消费记录缺少对应handler返回')
            handler_counts.append(handler['count'])
    for step, (proof, submit, observed) in enumerate(zip(actions, submissions, consumed)):
        if any(row['step'] != step for row in (proof, submit, observed)):
            raise ValueError('动作、提交与消费步数不一致')
        if not all(proof[k] for k in ('controller_empty', 'root_cache_empty', 'live_sources_unchanged', 'vector_destroyed')):
            raise ValueError('原scratch动作清理或无副作用检查失败')
        packet = bytes.fromhex(submit['request_hex'])
        if decoder_parent is None and native_decode(submit['mid'], packet[28:]) != (0, len(packet)-28):
            raise ValueError('当前提交字节未被原请求解码器完整消费')
        edit = decode_edit(submit['mid'], report['inventory']['actor'], packet)
        land, before_version = edit.lands[0]
        mid, body = request_body(proof, land, before_version)
        if packet[28:] != body or submit['mid'] != mid or submit['operation'] != 100+step:
            raise ValueError('原输出与实际提交字节不一致')
        reply = bytes.fromhex(submit['reply_hex'])
        if struct.unpack_from('>ii', reply, 12) != (100+step, 0):
            raise ValueError('真实提交未成功')
        saved = entities(submit['saved'])
        wire_saved = {row.rid: row for row in wire_entities(land, saved.values())}
        merged = {row[0]: row for row in submit['saved'].get('merged', ())}
        seen = {int(row['rid']): row for row in observed['rows'] if row['found']}
        if set(saved) != set(seen):
            raise ValueError('原客户端实体集合与持久布局不同')
        for rid, entity in saved.items():
            actual = seen[rid]
            if (actual['template'] != entity.template or int(actual['parent']) != wire_saved[rid].parent
                    or max(abs(a-b) for a, b in zip(actual['position'], entity.position)) > .01
                    or actual['merged'] != merged.get(rid, (rid, 0))[1]):
                raise ValueError(('原客户端实体或融合值与落盘不同', step, rid))
            if rid in merged and actual['merged'] and min(
                    max(abs(a-b) for a, b in zip(actual['relative_quaternion'], merged[rid][2:])),
                    max(abs(a+b) for a, b in zip(actual['relative_quaternion'], merged[rid][2:]))) > .000006:
                raise ValueError('原客户端相对融合姿态与落盘不同')
        caps.append(sum(row['found'] and row.get('template') == 801 and row.get('merged') == 802
                        for row in observed['rows']))
    if caps != [2, 1, 2, 1, 2, 0]:
        raise ValueError(('墙端原融合、门阻挡与恢复序列不符', caps))
    if handler_counts != [3, 1, 1, 1, 1, 3]:
        raise ValueError(('原处理器主实体数不符', handler_counts))
    if any(r['found'] for r in complete['rows']) or not report['inventory']['restored']:
        raise ValueError('墙门回收与库存恢复未完成')
    sources = []
    for item in report['manifest']:
        if sha256(Path(item['frozen']).read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('冻结的原墙门验收源发生变化')
        sources.append(dict(path=item['path'], sha256=item['sha256']))
    audit = dict(schema='villa-native-door-commit-audit-v1', passed=True, goal_status='active', session=token,
        source_report_sha256=sha256(path.read_bytes()).hexdigest(), hook_sha256=report['hook_sha256'],
        server_log_sha256=sha256((root/(token+'.server.jsonl')).read_bytes()).hexdigest(),
        lifecycle_sha256=sha256(lifecycle_path.read_bytes()).hexdigest(), names=names, versions=versions,
        cap_counts=caps, original_handler_counts=handler_counts, sources=sources,
        current_native_actions_committed=True, original_client_consumption_matches_persistent_state=True,
        original_request_decoder_checks=6,
        retained_exact_decoder_evidence=decoder_parent,
        inventory_restored=True, cleanup_verified=True, boundaries=report['boundaries'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output = root/(token+'.native_door_commit.audit.json')
    output.write_text(json.dumps(audit, ensure_ascii=False, indent=2)+chr(10), encoding='utf-8')
    if json.loads(output.read_bytes()) != audit:
        raise ValueError('原墙门审计读回不一致')
    print(json.dumps(dict(path=str(output), passed=True, versions=versions, cap_counts=caps,
        original_handler_counts=handler_counts), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True)
    parser.add_argument('--decoder-evidence')
    args = parser.parse_args()
    main(args.session, args.decoder_evidence)
