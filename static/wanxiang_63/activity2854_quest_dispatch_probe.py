"""只读复核QRT_ACTIVITY_START的任务分派；仅build写同目录指定JSON。"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ROOT = PROJECT.parents[1]
OUTPUT = HERE / 'activity2854_quest_dispatch.json'
spec = importlib.util.spec_from_file_location('activity2854_probe', HERE / 'activity2854_producer_probe.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
n = p.n

RANGES = [
    ('goal_enum', 0x4d2769e, 0x27, 'QRT_ACTIVITY_START名称与0x84枚举绑定。', True),
    ('quest_request_vector', 0x4d1b225, 0xc8, 'QuestTable.request向量位于行+0x18。', True),
    ('goal_field', 0x4d238d4, 0x4b, 'QuestRequest.enumGoal位于+4。', True),
    ('parameter_field', 0x4d239fd, 0x6b, 'QuestRequest.dwGoalParam1位于+8。', True),
    ('request_copy', 0xea4ca0, 0x118, '复制requestIndex、enumGoal、dwGoalParam1等目标字段。', True),
    ('quest_model_binding', 0x24406aa, 0x28, '任务实例的模型以任务ID取得QuestTable行并存入model+0x18。', True),
    ('model_row_source', 0x2453e42, 0x55, '通过任务实例虚表+0x20取得模型，再读取model+0x18。', True),
    ('goal_dispatch', 0x2453e9e, 0x7e, '遍历request向量，复制后以enumGoal-1作两级跳表分派。', True),
    ('goal_remap', 0x2456190, 0x84, '原始goal 1..0x84的字节映射表，最后一项为0x39。', False),
    ('goal_jump_table', 0x24560a4, 0xec, '59项32位RVA跳表，项0x39为RVA0x2055e61。', False),
    ('activity_start_case', 0x2455e61, 0xe9, '0x84分支：查活动表开始时刻，写目标0/1计数及要求值1。', True),
    ('selector', 0x1e25390, 0x12, '从全局0x67f0dc8所指对象+0x29读取正式/测试选择标志。', True),
    ('table_getters', 0x1dec8e0, 0x18, '正式表槽+0xd58，测试表槽+0xd60。', True),
    ('activity_row_lookup', 0x1fb70a0, 0x55, '以dwGoalParam1逐行匹配活动ID，活动行步长0xf0，未找到返回0。', True),
    ('start_array_field', 0x1fb6938, 0x3c, 'ActivityConfig.StartTimeArray注册偏移为行+0x38。', True),
    ('start_time_predicate', 0x1e69e10, 0x165, '仅比较校正当前时间是否到达配置开始时刻，不读EndTime或运行时活动树。', True),
    ('goal_record_writer', 0x2440140, 0x27f, '目标记录向量写入count、required、enumGoal、dwGoalParam1。', True),
    ('goal_record_reader', 0x24407f0, 0x32, '按目标序号比较count>=required。', True),
    ('dispatch_loop_exit', 0x245605a, 0x49, '处理后递增非空目标序号，退出时返回0，不在该处提交任务。', True),
    ('instance_update_caller', 0x2442eef, 0x26, '任务实例更新路径直接调用目标分派函数。', True),
    ('quest_message_caller', 0x1d6caff, 0x1b, '任务相关接收处理路径直接调用目标分派函数；不作为2854实包证据。', True),
    ('excluded_npc_predicate', 0x245e3f0, 0x6d, '此前IsActivityOpen直接消费者属于NPC功能条件。', True),
    ('npc_vtable', 0x55d8c38, 0x18, 'RTTI指针与NPC条件虚表方法指针0x245e3f0。', False),
    ('npc_rtti', 0x5b83e98, 0x18, 'MSVC CompleteObjectLocator的TypeDescriptor RVA。', False),
    ('npc_rtti_name', 0x65173c0, 0x24, 'AxNPCFuncActivityStateCond类型名。', False),
    ('enum_name', 0x52b38a8, 0x13, 'QRT_ACTIVITY_START名称。', False),
    ('goal_field_name', 0x52b4cb8, 9, 'enumGoal字段名。', False),
    ('parameter_field_name', 0x52b4d58, 13, 'dwGoalParam1字段名。', False),
    ('request_field_name', 0x52b5b48, 8, 'request字段名。', False),
    ('start_field_name', 0x55509c8, 15, 'StartTimeArray字段名。', False),
]


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inspect_dispatch():
    remap_address = 0x2456190 + 0x84 - 1
    index = n.rd(remap_address, 1)[0]
    entry = 0x24560a4 + index * 4
    target_rva, = struct.unpack('<I', n.rd(entry, 4))
    assert n.IB == 0x400000 and index == 0x39 and n.IB + target_rva == 0x2455e61
    instructions = {ins.address: ins for name, va, size, _, decode in RANGES if decode
                    for ins in n.MD.disasm(n.rd(va, size), va)}
    for site, target in [(0x2455e66, 0x1e25390), (0x2455e76, 0x1dec8f0),
                         (0x2455e7d, 0x1dec8e0), (0x2455e8e, 0x1fb70a0),
                         (0x2455e9b, 0x1e69e10), (0x2455ee2, 0x2440140)]:
        ins = instructions[site]
        assert ins.mnemonic == 'call' and ins.op_str == hex(target), (hex(site), ins.op_str)
    assert instructions[0x2453ed8].op_str == 'edx, dword ptr [rsp + 0x54]'
    assert instructions[0x2455e61].op_str == 'rdi, dword ptr [rsp + 0x58]'
    assert instructions[0x2455ed6].op_str == 'r9d, 1'
    assert instructions[0x2440360].op_str == 'dword ptr [rcx], eax'
    assert instructions[0x244036a].op_str == 'dword ptr [rcx + 4], r12d'
    assert instructions[0x2440395].op_str == 'dword ptr [rcx + 0x14], eax'
    assert instructions[0x24403a7].op_str == 'dword ptr [rcx + 0x18], eax'
    assert instructions[0x1e69f66].mnemonic == 'setge'
    assert not any('0x1c9c700' in ins.op_str or '0x2f7c5e0' in ins.op_str
                   for va, ins in instructions.items() if 0x2455e61 <= va < 0x2455f4a
                   or 0x1e69e10 <= va < 0x1e69f75)
    assert not any('[rdi + 0x50]' in ins.op_str for va, ins in instructions.items()
                   if 0x1e69e10 <= va < 0x1e69f75)
    return dict(enum='0x84', remap_address=hex(remap_address), remap_index=hex(index),
                jump_entry=hex(entry), target_rva=hex(target_rva), handler=hex(n.IB + target_rva))


def build():
    refs = ['static/story_activity_2854_audit.json',
            'static/wanxiang_63/activity2854_producer_followup.json',
            'story_wanxiang_main.py', 'static/story_wanxiang_main.json']
    preserved = {name: file_hash(PROJECT / name) for name in refs}
    old = json.loads((PROJECT / refs[0]).read_text(encoding='utf-8'))
    prior = json.loads((PROJECT / refs[1]).read_text(encoding='utf-8'))
    identities = p.identities()
    assert identities == prior['source_identities']
    source = json.loads((PROJECT / refs[3]).read_text(encoding='utf-8'))['41605']
    assert source['targets'] == [dict(index=0, kind='QRT_ACTIVITY_START', target=2854, second=0, instance=0)]
    assert 'terminal_done' not in source and old['decision']['required_behavior'] == 'keep_locked'
    route = inspect_dispatch()
    evidence = []
    for name, va, size, description, decode in RANGES:
        item = p.evidence(va, size, decode=decode)
        item.update(id=name, description=description)
        evidence.append(item)
    report = dict(
        schema='activity2854-quest-dispatch-audit', version=1, date='2026-11-25',
        workspace=str(ROOT), canonical=PROJECT.relative_to(ROOT).as_posix(),
        path_convention='file为workspace根相对路径；offset为对应原始文件的零基字节偏移；VA按历史map/磁盘PE记录。',
        scope='只读已有PE、历史dump/map、既有审计和当前万象源码；仅本JSON及focused脚本为本轮新增交付。',
        method=dict(skill='C:/Users/ADMIN/.agents/skills/reverse-engineer-anything/SKILL.md',
                    route='offline byte/Capstone analysis',
                    provenance=prior['method']['provenance_boundary'],
                    code_boundaries='反汇编从已验证指令地址起始；两级跳表按数据解码，不将其作为函数指令。'),
        source_identities=identities,
        consulted_files=[dict(file=(PROJECT / name).relative_to(ROOT).as_posix(), sha256=digest)
                         for name, digest in preserved.items()],
        target=dict(quest_id=41605, goal='QRT_ACTIVITY_START', enum_value='0x84', activity_id=2854),
        dispatch=dict(function='0x2453e10', request_vector='QuestTable row+0x18',
                      enum_field='QuestRequest+4 -> copied buffer[rsp+0x54]',
                      activity_id_field='QuestRequest+8 -> copied buffer[rsp+0x58]',
                      index_formula='map[enumGoal-1] -> RVA table[index] + imagebase', route=route,
                      evidence=['goal_enum', 'quest_request_vector', 'goal_field', 'parameter_field',
                                'request_copy', 'quest_model_binding', 'model_row_source',
                                'goal_dispatch', 'goal_remap', 'goal_jump_table']),
        consumed_state=dict(
            selected_table='0x67f0dc8所指对象+0x29非零：全局0x6ee5058对象+0xd60测试表；否则+0xd58正式表。',
            activity_row='0x1fb70a0以dwGoalParam1查ID；缺表或缺行时本分支count=0。',
            predicate='0x1e69e10',
            start_array='ActivityConfig行+0x38，元素为16字节字符串；取下标0/1/2/4/5和可选6，下标3未读。',
            time_fields=dict(year='array[0]-1900', month='array[1]-1', day='array[2]',
                             hour='array[4]', minute='array[5]', second='array[6] if count>=7 else 0'),
            adjusted_now='indirect slot0x4eb2538返回值 + (*(pointer at0x67efa28)+0xf8)',
            result='adjusted_now >= convert_tm_via_slot0x4eb2588(parsed_start) - 0x7080',
            conversion_boundary='数值解析slot0x4eb1c88和时间转换slot0x4eb2588的导入符号未恢复；未以本地时区/本地日期替代原函数，也未计算2854有效epoch。',
            reads_end_time=False, reads_runtime_interval_tree=False,
            reads_activity_config_role_or_level_fields=False,
            runtime_live_selector_or_clock_observed=False,
            evidence=['activity_start_case', 'selector', 'table_getters', 'activity_row_lookup',
                      'start_array_field', 'start_time_predicate']),
        produced_goal_state=dict(
            writer='0x2440140', instance_vector='quest instance+0x40/+0x48/+0x50',
            ordinal='非空request的顺序号r15d；41605当前唯一目标对应序号0。',
            fields={'record+0': 'count: 本次开始时刻谓词的0/1', 'record+4': 'required: 1',
                    'record+0x14': 'enumGoal: 0x84', 'record+0x18': 'dwGoalParam1: 2854'},
            reader='0x24407f0比较count>=required，表示客户端目标计数已满足。',
            completion_boundary='此分支写客户端任务实例目标记录；没有证明服务端接受、完成或提交41605。分派循环本身返回0。',
            evidence=['activity_start_case', 'goal_record_writer', 'goal_record_reader', 'dispatch_loop_exit']),
        prior_inference_correction=dict(
            finding='真实0x84客户端目标分支是配置开始时刻判定，不能等同于Lua IsActivityOpen的运行时闭区间判定。',
            previous_is_activity_open_link='既有审计本就标记quest_goal_dispatch_confirmed=false；本JSON补上真实边，不修改旧审计。',
            producer_relation='0x51A6/type1写入活动区间树仍是独立已证实事实；本轮分派不消费该树。',
            excluded_candidate='0x245e3f0的RTTI为AxNPCFuncActivityStateCond，不能当作任务目标处理器。',
            evidence=['excluded_npc_predicate', 'npc_vtable', 'npc_rtti', 'npc_rtti_name']),
        current_source_observation=dict(
            quest_target=source['targets'][0], terminal_done_present=False,
            behavior='当前story_wanxiang_main.py的poll没有QRT_ACTIVITY_START求值分支；handle还要求目标位满足且终点配置terminal_done存在。保持原锁。',
            production_modified=False),
        decision=dict(
            exact_client_quest_dispatch_recovered=True, actual_consumed_state_recovered=True,
            observed_client_counter_algorithm_reproducible_with_table_selector_and_time_dependencies=True,
            can_faithfully_enable_authoritative_41605_now=False,
            activity_2854_actual_state_confirmed=False, required_behavior='keep_locked',
            reason='已恢复客户端分派及开始时刻计数算法，但缺少目标环境的2854实际权威状态和原服务端任务完成依据；不能据配置日期、通用协议或客户端目标计数擅自放行41605。'),
        remaining_gaps=[
            '目标环境正式/测试选择值、校正时钟与时间转换函数的确切契约/实际值。',
            '2854实际权威状态；本次没有实包、活动树快照或服务端任务求值/提交结果。',
            '客户端目标记录到原服务端41605完成/提交的权威路径未建立；本轮停在任务分派和状态消费边界。'],
        next_concrete_evidence='用目标环境已确认的活动表选择与服务器校正时间复核本分支输入，并取得2854权威状态/服务端任务目标结果；保留41605锁定直到权威条件成立。',
        bounded_search=dict(
            xrefs='仅指定dump的E8/E9与常见RIP形式，以及指定PE文件后备节的指针；只用于已知消费者/字段/分派函数。',
            switch_candidate_windows=[dict(start='0x243d000', end_exclusive='0x2481000'),
                                      dict(start='0x2f72b00', end_exclusive='0x2f7c800')],
            stop='找到0x84真实分支即停止扩展；没有重新调查客户端producer。'),
        evidence=evidence,
        validation=dict(source_range_count=len(evidence), byte_hashes_verified=False,
                        native_route_and_write_assertions_passed=True, preserved_files_verified=False,
                        runtime_or_gameplay_executed=False, ida_or_rea_connected=False, installed_tools=False))
    for name, digest in preserved.items():
        assert file_hash(PROJECT / name) == digest, name
    for item in evidence:
        with (ROOT / item['file']).open('rb') as stream:
            stream.seek(item['offset'])
            raw = stream.read(item['length'])
        assert raw.hex() == item['bytes'] and hashlib.sha256(raw).hexdigest() == item['sha256'], item['id']
    report['validation'].update(byte_hashes_verified=True, preserved_files_verified=True, json_read_back_verified=True)
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    assert json.loads(OUTPUT.read_text(encoding='utf-8')) == report
    return report


def verify():
    report = json.loads(OUTPUT.read_text(encoding='utf-8'))
    assert report['dispatch']['route'] == inspect_dispatch()
    assert report['decision']['required_behavior'] == 'keep_locked'
    assert not report['decision']['activity_2854_actual_state_confirmed']
    for item in report['evidence']:
        with (ROOT / item['file']).open('rb') as stream:
            stream.seek(item['offset'])
            raw = stream.read(item['length'])
        assert raw.hex() == item['bytes'] and hashlib.sha256(raw).hexdigest() == item['sha256'], item['id']
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['build', 'verify', 'inspect'])
    args = parser.parse_args()
    result = inspect_dispatch() if args.operation == 'inspect' else build() if args.operation == 'build' else verify()
    print(json.dumps(result if args.operation == 'inspect' else dict(
        file=str(OUTPUT), evidence_ranges=len(result['evidence']),
        dispatch=result['dispatch']['route'], decision=result['decision'],
        validation=result['validation']), ensure_ascii=False, indent=2))
