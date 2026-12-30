"""Resolve saved receiver assignments; hash the pinned carrier without new code windows."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
TRACE = PREFIX.parent / 'house_build_material_consumer_trace_20261127.json'
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
EXPECTED_TRACE = 'fb3426115ca1bfdbe10fa8f995b044db23b0fa2a2a463d9ab42eb0dae71bf980'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'


def main():
    output, note = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.md')
    if output.exists() or note.exists():
        raise FileExistsError('Preserve phase13 output; do not repeat identity acquisition')
    trace_bytes = TRACE.read_bytes()
    assert sha256(trace_bytes).hexdigest() == EXPECTED_TRACE
    trace = json.loads(trace_bytes)
    map_bytes = MAP.read_bytes()
    assert sha256(map_bytes).hexdigest() == EXPECTED_MAP
    layout = json.loads(map_bytes)
    digest = sha256()
    dump_size = 0
    with DUMP.open('rb') as f:
        while chunk := f.read(1024 * 1024):
            digest.update(chunk)
            dump_size += len(chunk)
    assert digest.hexdigest() == EXPECTED_DUMP
    assert dump_size == 78626816
    saved = []
    for label in ('lucky_slot_method_6', 'lucky_slot_method_13'):
        window, = [r for r in trace['ranges'] if r['label'] == label]
        cursor = int(window['start'], 16)
        raw = bytearray()
        for instruction in window['instructions']:
            assert int(instruction['address'], 16) == cursor
            b = bytes.fromhex(instruction['bytes'])
            raw.extend(b)
            cursor += len(b)
        assert cursor == int(window['end'], 16)
        assert len(raw) == window['length'] <= 0x300
        assert sha256(raw).hexdigest() == window['sha256']
        region, = [r for r in layout['regions']
                   if r['va'] <= int(window['start'], 16) and cursor <= r['va'] + r['size']]
        assert window['offset'] == region['off'] + int(window['start'], 16) - region['va']
        saved.append(dict(label=label, start=window['start'], end_exclusive=window['end'],
                          bytes=raw.hex(), length=len(raw), sha256=window['sha256'],
                          instructions=window['instructions'], provenance='existing saved instructions; not a new decode'))
    instructions = {int(i['address'], 16): i for w in saved for i in w['instructions']}
    global_refs = []
    for address in (0x1930779, 0x193084D):
        b = bytes.fromhex(instructions[address]['bytes'])
        assert b[:3] == bytes.fromhex('488b05') and len(b) == 7
        target = address + len(b) + int.from_bytes(b[3:], 'little', signed=True)
        assert target == 0x67EF868
        global_refs.append(dict(instruction=instructions[address], target=hex(target)))
    call_sites = []
    for table_load, compare, select, spill, reload, vptr, call in (
        (0x1930780, 0x193078A, 0x19307AA, 0x19307B1, 0x19307E4, 0x19307E9, 0x19307F4),
        (0x1930854, 0x1930863, 0x1930883, 0x193088A, 0x19308BD, 0x19308C2, 0x19308CD),
    ):
        assert instructions[table_load]['bytes'] == '4c8b5048'
        assert instructions[compare]['bytes'] == '4c394860'
        assert instructions[select]['bytes'] == '498b0cc2'
        assert instructions[vptr]['bytes'] == '488b01'
        assert instructions[call]['bytes'] == 'ff90d8000000'
        call_sites.append(dict(call_site=hex(call), assignment_anchors=[instructions[a]
                               for a in (table_load, compare, select, spill, reload, vptr, call)],
                               receiver='p = (*( *(0x67ef868) + 0x48 ))[matched_index]',
                               match='qword[p+0x60] == qword[this+0x60]',
                               dispatch='rcx=p; rax=qword[p]; call qword[rax+0xd8]',
                               other_arguments=dict(edx=0, r8d='0x100'),
                               dynamic_vptr_value=None, resolved_callee=None))
    covering = [r for r in layout['regions'] if r['va'] <= 0x67EF868 and 0x67EF870 <= r['va'] + r['size']]
    assert not covering
    report = dict(
        schema='phase13-house-receiver-saved-dataflow-v1', recorded_at_local=datetime.now().astimezone().isoformat(),
        conclusion='The +0xd8 receiver source is the matched entry in a table at G+0x48, G=*(0x67ef868); dynamic type remains unresolved. No new code address seed exists in these saved call sites.',
        inputs=dict(trace=TRACE.as_posix(), trace_sha256=EXPECTED_TRACE,
                    dump=DUMP.as_posix(), dump_bytes=dump_size, dump_sha256=digest.hexdigest(),
                    map=MAP.as_posix(), map_bytes=len(map_bytes), map_sha256=sha256(map_bytes).hexdigest(),
                    map_regions=layout['regions'], current_pe_read=False,
                    producer=Path(__file__).as_posix(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        evidence=saved, receiver_global_references=global_refs, receiver_calls=call_sites,
        data_flow=[
            dict(step=1, expression='G = qword[0x67ef868]', source_sites=['0x1930779', '0x193084d']),
            dict(step=2, expression='T = qword[G+0x48]', source_sites=['0x1930780', '0x1930854']),
            dict(step=3, expression='p = qword[T+i*8], first qword[p+0x60] == qword[this+0x60]', source_sites=['0x1930787..0x19307aa', '0x1930860..0x1930883']),
            dict(step=4, expression='save p on stack; later rcx = saved p', source_sites=['0x19307b1 / 0x19307e4', '0x193088a / 0x19308bd']),
            dict(step=5, expression='vptr = qword[p]; target = qword[vptr+0xd8]', source_sites=['0x19307e9 / 0x19307f4', '0x19308c2 / 0x19308cd']),
        ],
        facts=[
            'Both call sites derive the global slot address 0x67ef868 by exact RIP-relative arithmetic.',
            'The receiver is the matched table-entry pointer itself; no further object field is dereferenced to form rcx.',
            'The saved code does not test p != this. Calling it another receiver does not prove distinct runtime identity or a different class.',
            'The loop bound 0x2fc limits the pointer-table search, and r8d=0x100 is a call argument; neither is an established material quantity boundary.',
            'Atomic operations at p+8 in these call sites do not assign a vptr or establish a concrete class.',
        ],
        coverage=dict(new_native_windows=0, new_instruction_decodes=0, reused_saved_windows=2,
                      saved_window_lengths=[w['length'] for w in saved], new_code_address_edge_found=False,
                      concrete_data_slot='0x67ef868', global_qword_covered_by_pinned_map=False,
                      data_slot_read=False, mapped_data_regions_probed=False,
                      dynamic_type_proven=False, virtual_target_resolved=False),
        missing_seeds=[
            dict(kind='global owner', exact='qword[0x67ef868]', missing='No coverage for this address in the pinned historical dump/map; no constructor/initializer code address supplied by the saved sites.'),
            dict(kind='table population', exact='qword[G+0x48] and qword[T+i*8]', missing='A concrete writer or registration/constructor address for entries. The callers contain reads and matching, not the writer.'),
            dict(kind='receiver type', exact='qword[p] and qword[qword[p]+0xd8]', missing='The entry object vptr value, or a statically connected constructor vptr assignment. Do not substitute LuckySlot index27 without this link.'),
        ],
        boundary=dict(acceptance_rule_proven=False, material_metadata_or_quantity_rule_proven=False,
                      production_defect_reproduced=False, consumer_support_added=0, pending_changed=False,
                      arbitrary_material_acceptance_inferred=False),
        checks=dict(complete_dump_sha_matched=True, complete_map_sha_matched=True, saved_trace_sha_matched=True,
                    saved_window_bytes_contiguous_and_sha_matched=True, saved_offsets_match_map=True,
                    rip_targets_derived_from_recorded_bytes=True, new_provider_or_function_analysis=False),
        execution=dict(command="& 'E:/Python315/python.exe' -B -X utf8 'static/mall/phase13_house_receiver_20261128.py'",
                       workdir=ROOT.as_posix(), purpose='fixed identity verification and saved instruction dataflow report, not a business test'),
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0, rea_mcp_calls=0,
                     game_or_service_started=False, game_attached=False, current_pe_read=False,
                     agents_created_or_closed=0, pending_changed=False),
    )
    regions = '\n'.join('- [' + hex(r['va']) + ', ' + hex(r['va'] + r['size']) + '), dump offset ' + str(r['off']) + '。' for r in layout['regions'])
    text = '''# 家园槽+d8接收对象：来源已收窄，动态类型缺少种子

两处调用现场均可由已存指令精确追到同一来源：G=qword[0x67ef868]，T=qword[G+0x48]，p为表内首个满足qword[p+0x60]==qword[this+0x60]的表项。接收对象rcx=p，最终调用qword[qword[p]+0xd8]。仍没有p的动态虚表值或其构造写入地址，不能解析具体callee，不能套用LuckySlot第27项。

本轮没有新原生指令或新的代码地址边。已有调用现场正文足够完成上述赋值链，因此未为凑窗口重取相同正文或猜相邻函数；新窗口0（额度最多2个、每个<=0x300）。

## 具体赋值证据

| 数据流 | 第一调用现场 | 第二调用现场 |
|---|---|---|
| RIP读全局指针，目标均为0x67ef868 | 0x1930779，488b05e8f0eb04 | 0x193084d，488b0514f0eb04 |
| 读G+0x48得到表T | 0x1930780 | 0x1930854 |
| 比较候选p+0x60与源槽GUID字段 | 0x193078a | 0x1930863 |
| 选中T[index]到rcx | 0x19307aa | 0x1930883 |
| 保存p到栈 | 0x19307b1 | 0x193088a |
| 栈中p重新装入rcx | 0x19307e4 | 0x19308bd |
| 读取qword[p]作为虚表 | 0x19307e9 | 0x19308c2 |
| edx=0、r8d=0x100，调用虚表+d8 | 0x19307f4 | 0x19308cd |

这里没有再从p的某字段取另一个接收对象。代码也没有判断p!=this；此前称“另一接收对象”只是指查表来源，不能据此断言运行时必然不同对象或不同类。表搜索上界0x2fc和调用参数0x100仍不提供材料数量语义。p+8的原子操作也不是vptr赋值或动态类型证据。

## 历史身份与实际边界

完整dump实际校验SHA256：f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061，78626816字节。路径D:/天涯明月刀/analysis/protect/out/client_text_nr2.bin。

map实际校验SHA256：b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638，318字节。路径D:/天涯明月刀/analysis/protect/out/client_text_nr2.map.json。其覆盖范围只有：

''' + regions + '''

0x67ef868的8字节不属于任何已映射区间，因此没有从该dump读取、补零或猜测此指针。未读取当前PE，不声称其身份或运行时指针状态。

复用的两个已存窗口分别为[0x1930750,0x1930811)的193字节及[0x1930820,0x19308ea)的202字节；本轮只核对保存指令的连续字节、SHA及map偏移，不重新解码。原trace完整SHA fb3426115ca1bfdbe10fa8f995b044db23b0fa2a2a463d9ab42eb0dae71bf980匹配。完整已存字节、指令及赋值锚点随本轮JSON保留。

## 缺少的最小种子

1. qword[0x67ef868]所属对象的静态初始化/构造代码地址，或同身份已存且覆盖此地址的数据证据。
2. G+0x48指针表的具体填充者/注册者代码地址；当前现场只有读取、匹配及接收对象赋值。
3. p的vptr值，或与表项可直接连接的构造函数vptr赋值；有此证据后才可解析vtable+d8。

这些现场没有产生上述代码地址，故本轮止于缺失种子，没有转追0x1af8b60、任意邻接函数或扫描整个镜像。

## 实际执行与结果

工作目录D:/天涯明月刀/analysis/codex_takeover，执行：

~~~powershell
& 'E:/Python315/python.exe' -B -X utf8 'static/mall/phase13_house_receiver_20261128.py'
~~~

此命令校验固定历史身份、复用已存指令并生成本报告；进程退出结果见实际工具输出。它不属于业务测试或原生provider分析。产物仅phase13_house_receiver_20261128.py/.json/.md，报告写入后回读核对。

动态类型、具体+d8目标与材料接受规则仍未证；没有复现真实生产缺陷，新增支持0、pending不变。生产和现有测试零写入，测试0，游戏/服务启动及附加0，挂起MCP调用0；没有新增或关闭智能体。
'''
    with output.open('x', encoding='utf-8', newline=chr(10)) as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write(chr(10))
    with note.open('x', encoding='utf-8', newline=chr(10)) as f:
        f.write(text)
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert note.read_text(encoding='utf-8') == text
    print(json.dumps(dict(identity_verified=True, readback_verified=True, coverage=report['coverage'],
                          checks=report['checks'], outputs=[dict(path=p.as_posix(), bytes=p.stat().st_size,
                          sha256=sha256(p.read_bytes()).hexdigest()) for p in (output, note)]), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
