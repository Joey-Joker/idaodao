"""只补查既有索引未给正文的一个入口，生成三类抽奖权威来源清单。"""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

ENTRY = 0x2bee1b0
ENTRY_SHA256 = '10975cee793f1491812c7976b22b646816cf2c16a97f6361758cdd183d9d3efe'


def inspect_one_entry():
    from static.mall.emulate_empty_actor import CPU, OUTPUT, m

    pending, instructions = [ENTRY], {}
    while pending:
        address = pending.pop()
        if address in instructions:
            continue
        assert ENTRY <= address < ENTRY + 0x100
        ins = next(m.MD.disasm(m.rd(address, 15), address, count=1))
        instructions[address] = dict(va=hex(address), bytes=ins.bytes.hex(),
                                     mnemonic=ins.mnemonic, operands=ins.op_str)
        if ins.mnemonic == 'ret':
            continue
        if ins.mnemonic.startswith('j'):
            pending.append(int(ins.op_str, 16))
            if ins.mnemonic == 'jmp':
                continue
        assert ins.mnemonic != 'call'
        pending.append(address + ins.size)
    end = max(address + len(bytes.fromhex(row['bytes']))
              for address, row in instructions.items())
    assert end == 0x2bee204
    code = m.rd(ENTRY, end - ENTRY)
    assert hashlib.sha256(code).hexdigest() == ENTRY_SHA256
    assert any(region['va'] <= ENTRY and end <= region['va'] + region['size']
               for region in m.MAP['regions'])
    rows = [instructions[address] for address in sorted(instructions)]
    assert all(not (row['mnemonic'] in ('mov', 'inc', 'add', 'imul') and
                    'ptr [' in row['operands'].split(',')[0]) for row in rows)

    cases = []
    for label, count, matches, expected_index in (
        ('empty', 0, (), None), ('missing', 2, (), None),
        ('first_match', 2, (0,), 0), ('last_supported_slot', 32, (31,), 31),
        ('duplicate_returns_first', 2, (0, 1), 0),
        ('slot_32_outside_bound', 33, (32,), None),
    ):
        cpu = CPU(b'')
        manager, key = OUTPUT, OUTPUT + 0x20000
        cpu.put('rcx', manager)
        cpu.put('rdx', key)
        cpu.write(manager + 0xa0, count, 4)
        cpu.write(key, 15, 4)
        for index in range(count):
            cpu.write(manager + 0xa4 + index * 0x830, 1000 + index, 4)
        for index in matches:
            cpu.write(manager + 0xa4 + index * 0x830, 15, 4)
        before = dict(cpu.mem)
        cpu.run(ENTRY)
        expected = 0 if expected_index is None else manager + 0xa4 + expected_index * 0x830
        assert cpu.get('rax') == expected, label
        assert cpu.mem == before, label
        cases.append(dict(name=label, count=count, matching_slots=list(matches),
                          returned_pointer=hex(cpu.get('rax')), expected_pointer=hex(expected),
                          memory_unchanged=True, steps=cpu.steps))
    return dict(
        address=hex(ENTRY), end=hex(end), byte_count=len(code), sha256=ENTRY_SHA256,
        source_path=str(m.DUMP_PATH), source_map_path=str(m.MAP_PATH),
        hash_scope='selected historical instruction range only',
        novelty=dict(index='static/fitting_lottery/pool_counter_uses.txt',
                     anchor='FUNCTION_MATCH 0x2bee1b0 []',
                     scope='该既有索引只列调用与失败匹配；本轮补齐正文及全部可达分支。'),
        semantic='cached SSR pool-record lookup by requested pool id',
        layout=dict(count_offset='0xa0', first_row_offset='0xa4', stride='0x830', max_rows=32),
        outcome='read_only_lookup_not_fee_or_guarantee_settlement',
        calls=[], instructions=rows, offline_instruction_cases=cases,
        interpretation='缓存查找无命中返回0，有命中返回首个匹配行地址；无扣费、抽数递增或保底状态写入。',
        provenance='保存的原指令离线解释；合成内存只验证查询边界，不是生产状态、原服务器抽奖或实机采样。',
        follow_callees_or_scan_more=False,
    )


def collect_report():
    qizhen_path = HERE / 'qizhen_token_original_draw_20261119.json'
    paint_path = HERE / 'paint_lottery_original_activity14_20261120.json'
    qinglong_path = HERE / 'qinglong_activity_status_and_ticket_verification_20261121.json'
    qizhen, paint, qinglong = [json.loads(path.read_bytes())
                             for path in (qizhen_path, paint_path, qinglong_path)]
    index = ROOT / 'static/fitting_lottery/pool_counter_uses.txt'
    assert 'FUNCTION_MATCH 0x2bee1b0 []' in index.read_text('utf-8')
    groups = [qizhen['groups'][str(gid)] for gid in qizhen['configs']['29']['nOutputGroupArray']]
    assert len(groups) == 18 and all(row['nWeight'] == 0 for row in groups)
    assert qizhen['configs']['29']['nItemId'] == 3000392
    assert (paint['configs']['28']['nItemNum'], paint['configs']['28']['nOutputNum']) == (5, 5)
    assert len(paint['groups']) == 143 and all(row['nWeight'] == 0 for row in paint['groups'].values())
    assert qinglong['observed_original_status_responses'] == 0
    entry = inspect_one_entry()
    authorities = [
        dict(
            domain='qizhen', name='奇珍令', template_id=3000392,
            first_required_authority=dict(
                source_type='同版本原服务器SSR活动15的结算规则源',
                must_resolve=['首次150/后续350的触发与重置', '免费次数/物理令/自动补购的扣费顺序',
                              '奖组权重及条件81间隔语义'],
                exact_server_function_name=None,
            ),
            exact_search_anchors=['Cache/Data/Table/SSR/LuckyDrawTable.bin',
                                  'Cache/Data/Table/SSR/SSRCfgTable.bin',
                                  'nInitGuarantee', 'nGuaranteeArray', 'nFreeDay', 'nItemShopId',
                                  '3000392', '9807', '琳琅奇珍2024间隔次数'],
            selectors=dict(activity_id=15, ssr_config_ids=[29, 30], pool_id=15,
                           initial_guarantee=150, later_guarantee=[350],
                           condition_id=81, condition_params=[15, 126, 515]),
            native_or_protocol_anchors=['0x68B2 -> 0x68B3', '0x68B0 -> 0x68B1',
                                        '0x2BE8790', '0x2BEE1B0'],
            current_evidence=str(qizhen_path), evidence_pointers=[
                '/configs/29', '/configs/30', '/conditions/81', '/unresolved'],
            established='里程碑claim(15)已有确定性终端；可信count仍须真实成功draw落账产生。',
            not_a_substitute=['18个顶层组的零权重客户端记录', '公示综合概率',
                              '缓存查询结果或人工count', '本地等权策略'],
        ),
        dict(
            domain='paint', name='绘彩宝匣', template_id=3000511,
            first_required_authority=dict(
                source_type='同版本原服务器青丝绘彩活动14的完整结算规则源',
                must_resolve=['条件82/83/84与初始185及10/80/200保底联动',
                              '默认641的组/奖励解析、661与晶尘差额',
                              '原权重及已拥有绘板/颜色对的重复奖结算'],
                exact_server_function_name=None,
            ),
            exact_search_anchors=['Cache/Data/Table/SSR/SSRCfgTable.bin',
                                  'Cache/Data/Table/SSR/SSRGroupTable.bin',
                                  'Cache/Data/Table/Condition/ConditionRewardTable.bin',
                                  'nInitGuarantee', 'nDefaultReward', 'nCondition',
                                  '3000511', '10506', '青丝绘彩', '焕彩染发'],
            selectors=dict(activity_id=14, ssr_config_ids=[27, 28], pool_id=14,
                           draws=[1, 5], initial_guarantee=185, guarantee=[10, 80, 200],
                           conditional_groups={'645': 83, '646': 82, '647': 84},
                           default_reference=641, default_group_reward=661),
            native_or_protocol_anchors=['0x68B2 -> 0x68B3', 'DRAW rewardType=4, two i32 colors'],
            current_evidence=str(paint_path), evidence_pointers=[
                '/configs/27', '/configs/28', '/groups/641', '/observations', '/pending'],
            established='配置28是五连，不是十连；保留143条奖组，但其nWeight全部为0。',
            not_a_substitute=['143条候选/零权重记录', '默认奖励字段字面值',
                              '已有兑换/染色/拆解实现', '单包结果推断概率或本地等权'],
        ),
        dict(
            domain='tianzi', name='天字令', template_id=1002385, product_id=11491,
            first_required_authority=dict(
                source_type='可归属同版本原服务器的非空0x811C活动状态响应',
                must_resolve=['真实非零活动config_id', '权威iStart_time/iEnd_time',
                              '把所选期次与已有Qinglong各表关联'],
                exact_server_function_name=None,
            ),
            exact_search_anchors=['0x811B', '0x811C', '0x3CC80F0', '0x2D48E30',
                                  '0x2D4C280', '0x2D4C2EB', '0x2D4C2F4',
                                  'QinglongCfgTable', 'QinglongRoundTable', 'QinglongGradeTable',
                                  'QinglongRandomTable', 'QinglongBonusTable',
                                  'iStart_time', 'iEnd_time', '1002385', '11491'],
            selectors=dict(status_request='0x811B', status_response='0x811C',
                           spin_request='0x811F', spin_response='0x8120', original_config_rows=20),
            native_or_protocol_anchors=['0x3CC80F0 decoder', '0x2D48E30 status reader',
                                        '0x2D4EBD0 spin feedback'],
            current_evidence=str(qinglong_path), evidence_pointers=[
                '/status', '/observed_original_status_responses', '/original_tables', '/spin'],
            established='既有索引观察到的原状态响应数为0；20条配置和refresh/bonus计数不能指定活动期次。',
            not_a_substitute=['本地全0关闭状态', '从20条配置任意选择一期',
                              '用refresh_time/bonus_time充当日期', '500绑点回收价格当活动已结束证据'],
            after_first_authority='先确定真实期次，再核验round/grade/random/bonus顺序；取得状态包本身不等于抽奖结算闭环。',
        ),
    ]
    paths = [Path(__file__), qizhen_path, paint_path, qinglong_path, index,
             ROOT / 'static/fitting_lottery/pool_mutation_refs.txt',
             ROOT / 'static/fitting_lottery/pool_misc_consumers.txt',
             ROOT / 'static/fitting_lottery/pool_quality_consumers.txt',
             ROOT / 'static/fitting_lottery/ssr_consumers.txt',
             ROOT / 'static/fitting_lottery/PROTOCOL_FINDINGS.txt',
             ROOT / 'static/fitting_lottery/RESOURCE_FINDINGS.txt',
             HERE / 'emulate_empty_actor.py', ROOT / 'static/current_listen_static.py',
             Path(entry['source_map_path'])]
    return dict(
        schema='lottery-authority-phase7-v1', task_date='2026-11-27',
        status='one_indexed_entry_resolved_no_new_settlement_branch',
        new_entry=entry, authority_source_checklist=authorities,
        decision=dict(new_deterministic_consumer_branch=False, newly_supported_products=[],
                      production_changes=[], pending_removed=[], recheck_tengxin=False,
                      rationale='唯一补查入口是只读缓存查询，不能补齐费用/保底或真实draw来源；三类消费者保持原pending边界。'),
        source_hashes={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths},
        validation=dict(offline_instruction_cases=len(entry['offline_instruction_cases']),
                        source_contract_checks=3, original_server_draw_successes=0,
                        frozen_tests_run=0, full_suite_run=False, real_game_sampled=False,
                        source_scan_scope='既有三份领域索引及其定点原指令文本；未扫描归档/进程/整个仓库。',
                        exit_code=0),
    )


if __name__ == '__main__':
    started = time.perf_counter()
    report = collect_report()
    report['validation'].update(
        command="& 'E:/Python315/python.exe' -B static/mall/lottery_authority_phase7_20261127.py",
        working_directory=str(ROOT), duration_seconds=round(time.perf_counter() - started, 6),
    )
    base = Path(__file__)
    report_path = base.with_suffix('.json')
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# 抽奖权威来源清单：第七阶段', '',
        '本轮只补查一个既有索引未给正文的入口，不新增消费支持，不移除pending。', '',
        '## 定点结果', '',
        '`0x2BEE1B0..0x2BEE204` 共84字节，完整可达分支为按ID查询SSR缓存行：',
        'count位于manager+0xA0，首行+0xA4，步长0x830，上限32，返回首个命中行或0。',
        '没有call或内存写入，不负责扣费、抽数递增、保底推进。原索引的FUNCTION_MATCH为空。',
        '保存指令离线解释的6个合成内存边界均通过，不能当作生产角色或原服务器抽奖状态。',
        f'原指令范围SHA256：`{ENTRY_SHA256}`。', '',
    ]
    for row in report['authority_source_checklist']:
        authority = row['first_required_authority']
        lines += [f"## {row['name']}（{row['template_id']}）", '',
                  '首个缺失权威来源类型：' + authority['source_type'] + '。',
                  '须解决：' + '；'.join(authority['must_resolve']) + '。',
                  '精确搜索锚点：' + '、'.join('`' + value + '`' for value in row['exact_search_anchors']) + '。',
                  '选择器：`' + json.dumps(row['selectors'], ensure_ascii=False) + '`。',
                  row['established'],
                  '原服务端函数名尚未知，未编造名称；客户端入口/表名只作为定位锚点。', '']
    lines += ['## 验证与边界', '',
              '6项保存原指令边界：空、未命中、首项、32槽末项、重复取首项、第33槽越界拒绝。',
              '每项均核对返回地址与内存不变。另核对3类既有来源合同；未运行冻结测试。',
              '完整来源SHA256、全部23条可达指令、机器可读选择器和实际命令见同名JSON。',
              '奇珍count仍无真实成功draw来源；不得凭缓存查询或人工里程碑状态放行奇珍令。', '']
    base.with_suffix('.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps(dict(report=str(report_path), entry=report['new_entry']['address'],
                          instruction_cases=report['validation']['offline_instruction_cases'],
                          sources=len(report['source_hashes']), status=report['status']), ensure_ascii=False))
