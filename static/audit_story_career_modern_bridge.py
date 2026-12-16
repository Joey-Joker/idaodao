"""定向核查旧职业进入现代公共主线的原表前置；不导入游戏或存档模块。"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'
AUDIT = ROOT / 'static/story_terminal_source_audit.json'
OUTPUT = ROOT / 'static/story_career_modern_bridge_evidence.json'
BACKUP = ROOT / 'backups/story_continue63_20261125/career_modern_bridge'
ATTR = re.compile(rb'''([A-Za-z_][A-Za-z_0-9]*)=(?:"([^"]*)"|'([^']*)')''')
TAG_END = rb'''(?:[^'">]|"[^"]*"|'[^']*')*>'''
ROW = re.compile(rb'<mQuests\s+(?=[^<>]*\bdwQuestID=)' + TAG_END + rb'.*?</mQuests>', re.S)
GROUP = re.compile(rb'<mQuestGroups\s+(?=[^<>]*\bdwQuestGroupId=)' + TAG_END)
HEADER = re.compile(rb'<mQuests\s+' + TAG_END)
REQUEST_HEADER = re.compile(rb'<request\s+requestIndex=' + TAG_END)
CHILD = re.compile(rb'<vecQiaoduan\s+nID=' + TAG_END + rb'.*?</vecQiaoduan>', re.S)
FORWARD = re.compile(rb'<(dw(?:Any)?Forward(?:Accept(?:NoCommit)?|UnAccept)?QuestsIdArray)\b[^>]*>(.*?)</\1>', re.S)


def attrs(raw):
    return {m[1].decode(): (m[2] if m[2] is not None else m[3]).decode('utf8')
            for m in ATTR.finditer(raw)}


class OriginalQuests:
    def __init__(self, mapped, prior):
        self.mapped = mapped
        self.prior = dict(prior['source_evidence']['quests'])
        self.rows = {}
        self.groups = {}
        self.lookups = []
        self.read_regions = []
        probe_log = BACKUP / 'ancestor_probe.log'
        if probe_log.exists():
            lines = probe_log.read_text('utf8').splitlines()
            summary_start = lines.index('{')
            saved = json.loads('\n'.join(lines[summary_start:]))
            for region in saved['read_regions']:
                identity = region['trigger_quest']
                needle = f'<mQuests dwQuestID="{identity}"'.encode()
                anchor = mapped.find(needle, region['offset'], region['end_offset'])
                if anchor >= 0:
                    self.prior.setdefault(str(identity), {'offset': anchor})

    def quest(self, qid):
        if qid in self.rows:
            return self.rows[qid]
        if str(qid) in self.prior:
            anchor = self.prior[str(qid)]['offset']
            method = 'prior_audit_exact_offset'
        else:
            anchors = []
            for quote in ('"', "'"):
                needle = f'dwQuestID={quote}{qid}{quote}'.encode()
                found = self.mapped.find(needle)
                while found >= 0:
                    candidate = self.mapped.rfind(b'<mQuests ', max(0, found - 16384), found + 1)
                    header = HEADER.match(self.mapped, candidate) if candidate >= 0 else None
                    if header is not None and candidate <= found < header.end():
                        anchors.append((candidate, needle))
                        break
                    found = self.mapped.find(needle, found + len(needle))
            if not anchors:
                self.lookups.append({'quest': qid, 'offset': -1})
                raise LookupError(f'原表未找到精确任务表头 {qid}')
            anchor, needle = min(anchors)
            self.lookups.append({'quest': qid, 'literal': needle.decode(), 'offset': anchor})
            method = 'exact_header_literal_lookup'
        start = self.mapped.rfind(b'<NewObj ', 0, anchor)
        end = self.mapped.find(b'</NewObj>', anchor) + len(b'</NewObj>')
        if start < 0 or end < anchor:
            raise ValueError(f'任务 {qid} 的原对象边界未闭合')
        raw = self.mapped[start:end]
        header_match = GROUP.search(raw)
        header = attrs(header_match[0])
        gid = int(header['dwQuestGroupId'])
        self.groups[gid] = dict(offset=start, end_offset=end,
            sha256=hashlib.sha256(raw).hexdigest(), attributes=header,
            header_offset=start + header_match.start(),
            header_end_offset=start + header_match.end(),
            header_sha256=hashlib.sha256(header_match[0]).hexdigest())
        self.read_regions.append(dict(offset=start, end_offset=end,
            group=gid, trigger_quest=qid, method=method))
        for m in ROW.finditer(raw):
            row = m[0]
            header_end = HEADER.match(row).end()
            row_attrs = attrs(row[:header_end])
            identity = int(row_attrs['dwQuestID'])
            prerequisites = [dict(field=f[1].decode(), quest=int(v[1]))
                for f in FORWARD.finditer(row)
                for v in re.finditer(rb'\bv=["\']([0-9]+)["\']', f[2]) if int(v[1])]
            request_rows = []
            for r in REQUEST_HEADER.finditer(row):
                rend = r.end() if r[0].endswith(b'/>') else row.index(b'</request>', r.end()) + 10
                request_raw = row[r.start():rend]
                arrays = {name[1].decode(): [int(v[1]) for v in re.finditer(rb'\bv=["\']([0-9]+)["\']', name[2])]
                    for name in re.finditer(rb'<([A-Za-z0-9_]+Array)\b[^>]*>(.*?)</\1>', request_raw, re.S)}
                request_rows.append(dict(attributes=attrs(r[0]), arrays=arrays,
                    offset=start + m.start() + r.start(), end_offset=start + m.start() + rend,
                    xml=request_raw.decode('utf8')))
            children = []
            for child in CHILD.finditer(row):
                child_attrs = attrs(re.match(rb'<vecQiaoduan\s+' + TAG_END, child[0])[0])
                indices = [int(v[1]) for v in re.finditer(rb'<vecRequestIndex v=["\']([0-9]+)["\']', child[0])]
                children.append(dict(quest=int(child_attrs['nID']), attributes=child_attrs,
                    request_indices=indices, offset=start + m.start() + child.start(),
                    end_offset=start + m.start() + child.end(),
                    sha256=hashlib.sha256(child[0]).hexdigest(), xml=child[0].decode('utf8')))
            self.rows[identity] = dict(quest=identity, name=row_attrs['szStepName'],
                group_id=gid, group_name=header['szQuestGroupName'],
                offset=start + m.start(), end_offset=start + m.end(),
                sha256=hashlib.sha256(row).hexdigest(), attributes=row_attrs,
                prerequisites=prerequisites, requests=request_rows, children=children)
        return self.rows[qid]

    def ancestors(self, qid, stop_definitions):
        visited = set()
        pending = [qid]
        trace = []
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            matched = current in stop_definitions and current != qid
            if matched:
                trace.append(dict(quest=current, name=stop_definitions[current]['name'],
                    boundary='current_runtime_definition', overlaps_current_route=True))
                continue
            row = self.quest(current)
            trace.append(dict(quest=current, name=row['name'], group=row['group_id'],
                group_name=row['group_name'], prerequisites=row['prerequisites'],
                requests=[r['attributes'] for r in row['requests']],
                overlaps_current_route=matched))
            if not matched:
                pending.extend(p['quest'] for p in reversed(row['prerequisites'])
                               if p['field'] != 'dwForwardUnAcceptQuestsIdArray')
        return trace


def probe(quest_ids, trace):
    prior = json.loads(AUDIT.read_text('utf8'))
    schools = json.loads((ROOT / 'static/story_school_openings.json').read_text('utf8'))
    current = {int(q): row for s in schools.values() for q, row in s['stages'].items()}
    for name in ('story_hangzhou.json', 'story_jiangnan.json', 'story_shaolin.json'):
        current.update({int(q): row for q, row in json.loads((ROOT / 'static' / name).read_text('utf8')).items()})
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        source = OriginalQuests(mapped, prior)
        if trace:
            result = source.ancestors(23931, current)
            for row in result:
                print(json.dumps(row, ensure_ascii=False))
        for qid in quest_ids:
            print(json.dumps(source.quest(qid), ensure_ascii=False, indent=2))
        print(json.dumps(dict(exact_header_lookups=source.lookups,
            read_regions=source.read_regions, loaded_quest_rows=len(source.rows)),
            ensure_ascii=False, indent=2))


def build_evidence():
    names = ['static/story_school_openings.json', 'static/story_jiangnan.json',
             'static/story_hangzhou.json', 'static/story_shaolin.json',
             'story_opening.py', 'story_wanxiang_main.py', 'native_purchase_store.py',
             'static/npc/npc_functions.json', 'static/npc/npc_function_entries.json',
             'static/calendar/protocol_quest_contract.json',
             'static/calendar/protocol_quest_entry_modes_code.txt',
             'static/calendar/protocol_quest_entry_modes_contract.json',
             'static/calendar/protocol_quest_dialog_compiled_contract.json']
    snapshots = {name: (ROOT / name).read_bytes() for name in names}
    schools = json.loads(snapshots[names[0]])
    shared = {}
    for name in names[1:4]:
        shared.update(json.loads(snapshots[name]))
    definitions = {int(q): row for school in schools.values() for q, row in school['stages'].items()}
    definitions.update({int(q): row for q, row in shared.items()})
    prior = json.loads(AUDIT.read_text('utf8'))
    source_stat = SOURCE.stat()
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
        source = OriginalQuests(mapped, prior)
        trace = source.ancestors(23931, definitions)
        modern_ids = {r['quest'] for r in trace if not r['overlaps_current_route']}
        bridge_ids = {r['source_modern_bridge'] for r in prior['runtime']['career_routes']}
        selected = modern_ids | bridge_ids | {2053, 2160, 2200, 2240, 25093, 2646}
        for qid in sorted(selected):
            source.quest(qid)
        routes = []
        for old in prior['runtime']['career_routes']:
            career = old['career']
            school = schools.get(str(career))
            path = []
            if school is not None:
                shared_parents = (*school.get('hangzhou', ()), *school.get('jiangnan', ()),
                                  *school.get('shaolin', ()))
                parents = (school['quest'], school['first'], *school.get('following', ()), *shared_parents)
                for parent in parents:
                    stage = shared[str(parent)] if parent in shared_parents else school['stages'][str(parent)]
                    path.extend((*stage['children'], parent))
            bridge = source.quest(old['source_modern_bridge'])
            routes.append(dict(career=career, name=old['name'], enum=old['enum'],
                source_bridge=bridge['quest'], source_bridge_career=bridge['attributes']['enCareer'],
                source_bridge_prerequisites=bridge['prerequisites'],
                current_path_length=len(path), current_endpoint=path[-1] if path else None,
                has_2053=2053 in path, has_27201=27201 in path, has_23931=23931 in path,
                has_bridge=bridge['quest'] in path, has_2646=2646 in path,
                modern_entry_after_2053_missing=2053 in path and 27201 not in path,
                legacy_terminal_checkpoint=(dict(quest=2240, route=career, terminal_bits=[0, 1],
                    committed_2053=True, migration_action='新增modern分支，从27201首桥段27211开始；保留旧quest/bits/receipt')
                    if 2053 in path and path[-1] == 2240 else None)))
        xml_functions = {}
        function_region_start, function_region_end = 1883074091, 1883082500
        raw = mapped[function_region_start:function_region_end]
        pattern = re.compile(rb'<m_NPCFunctionVector\s+iId=' + TAG_END + rb'.*?</m_NPCFunctionVector>', re.S)
        for match in pattern.finditer(raw):
            header = re.match(rb'<m_NPCFunctionVector\s+' + TAG_END, match[0])[0]
            values = attrs(header)
            fid = int(values['iId'])
            xml_functions[str(fid)] = dict(attributes=values,
                child_ids=[int(v[1]) for v in re.finditer(rb'<child_idx v="([0-9]+)"', match[0])],
                function_params=[int(v[1]) for v in re.finditer(rb'<func_params v="([0-9]+)"', match[0])],
                offset=function_region_start + match.start(), end_offset=function_region_start + match.end(),
                sha256=hashlib.sha256(match[0]).hexdigest(), xml=match[0].decode('utf8'))
        npc_cache = json.loads(snapshots['static/npc/npc_functions.json'])
        binary_functions = {}
        for i, row in enumerate(npc_cache['rows']):
            if row['id'] in (1011626502, 1011626504):
                start, end = row['source_offset'], npc_cache['rows'][i + 1]['source_offset']
                binary_functions[str(row['id'])] = dict(row=row, offset=start, end_offset=end,
                    sha256=hashlib.sha256(mapped[start:end]).hexdigest())
        npc_entries = json.loads(snapshots['static/npc/npc_function_entries.json'])
        entry = next(row for row in npc_entries['rows'] if row['id'] == 10116265)
        quick_start, quick_end = 2322555583, 2322693404
        quick_raw = mapped[quick_start:quick_end]
        quick_rows = []
        for match in re.finditer(rb'<m_Items\s+iId=' + TAG_END, quick_raw):
            values = attrs(match[0])
            if int(values['iQuestId']) in {2053, 2200, 2240, 27201, 27508, 27601, 27801, 23930, 23931, 25092, 25112, 2646}:
                quick_rows.append(dict(attributes=values, offset=quick_start + match.start(),
                    end_offset=quick_start + match.end(), xml=match[0].decode('utf8')))
        parent_groups = {}
        for qid in sorted(modern_ids):
            row = source.quest(qid)
            group = parent_groups.setdefault(str(row['group_id']), dict(name=row['group_name'], parents=[]))
            group['parents'].append(qid)
        goal_counts = Counter(r['attributes']['enumGoal'] for qid in modern_ids for r in source.quest(qid)['requests'])
        child_count = sum(len(source.quest(qid)['children']) for qid in modern_ids)
        refs = {kind: [dict(quest=qid, index=int(r['attributes']['requestIndex']),
                    target=int(r['attributes']['dwGoalParam1']), second=int(r['attributes']['nGoalParam2']),
                    original_request_offset=r['offset'])
                for qid in sorted(modern_ids) for r in source.quest(qid)['requests']
                if r['attributes']['enumGoal'] == kind]
            for kind in ('QRT_COMPLETE_EVENT', 'QRT_ENTER_AREA', 'QRT_NPC_TALK', 'QRT_KILL_MONSTER', 'QRT_ENTER_DUNGEON')}
        evidence = dict(schema_version=1, audited_at=datetime.now().astimezone().isoformat(),
            workspace=str(ROOT), scope='旧职业到现代公共主线的原表入口、接取方式和当前存档契约审计',
            written_runtime_modules=[], runtime_status='未实现或接入story_modern_entry；未运行游戏、未重启、未读取真实存档。',
            source=dict(path=str(SOURCE), size_bytes=source_stat.st_size, mtime_ns=source_stat.st_mtime_ns,
                offset_convention='零基原始字节偏移，end_offset为开区间；UTF8，保留CRLF。',
                hash_scope='每条父任务、桥段和选定源片段SHA256；不冒充2.5GB整文件哈希'),
            conclusions=[
                dict(id='entry', status='source_confirmed', statement='真正入口是2053交付后自动接取27201巴蜀之行，首桥段27211；23931不是入口。', quests=[2053, 27201]),
                dict(id='legacy', status='source_and_current_path_confirmed', statement='旧链完成角色的当前路径已经包含2053；保留原2240游标、完成位和奖励回执，从27201补做后续年代剧情。不能伪造23931交付。'),
                dict(id='parallel', status='static_acceptance_inference', statement='27201可与已有旧燕云进度并存：27201只要求2053，无旧线排斥；两组mutex均为0。2200原前置是2150，不是2053；2150未找到父任务表头，不据此补猜旧线边。未观察原客户端同时持有两线的运行快照。'),
                dict(id='choice', status='source_ui_confirmed', statement='27508通过QRT_ACCEPT_ANY_QUEST等待接取27601或27801；曲无忆原菜单保留潜入/不潜入两种选择，不能自动选默认分支。'),
                dict(id='modern_gate', status='source_confirmed', statement='完成23930的100级目标、23931的解封5目标，再按本职业入口接入25093。少林/从龙/长生有各自原门派前置，不应补灌23931。'),
            ],
            direct_edges=[dict(prerequisite=p['quest'], quest=qid, field=p['field'])
                for qid in sorted(selected) for p in source.quest(qid)['prerequisites']],
            ancestry_trace=trace, modern_segment=dict(boundary=2053, first_parent=27201, first_child=27211,
                merge=23401, merge_any=[27711, 27913], last_parent=23931,
                parent_records_including_both_alternatives=len(modern_ids), child_records_including_both_alternatives=child_count,
                groups=parent_groups, goal_counts=dict(sorted(goal_counts.items())),
                note='232是两条互斥选择分支的记录并集，不能把所有记录排成同一角色必须顺序完成的线。'),
            career_routes=routes,
            original_ui=dict(entry_auto=dict(quest=27201, bAutoAccept='true', npc_accept_id=0,
                    ordinary_request='1B64 / entry0；依据已保存native auto accept代码，不授予quick资格'),
                choice_parent=27508, npc_template=10116265, map_id=10005, instance_id=2761,
                npc_entry=entry, menu_path=[1011626500, [1011626501, 1011626503], [1011626502, 1011626504]],
                choice_targets={'1011626502':27601, '1011626504':27801},
                xml_functions=xml_functions, binary_functions=binary_functions,
                ui_gap='iFunc_type156的具体native发送分支尚未核实；不能把通用QuestManualAccept导出当作本按钮实际调用证据。'),
            original_quick_completion=dict(offset=quick_start, end_offset=quick_end,
                sha256=hashlib.sha256(quick_raw).hexdigest(), selected_rows=quick_rows,
                finding='原快进目录明确2053(iId576)后是27201(iId577)，并含23931(iId808)及职业入口。',
                limitation='目录不授予当前存档快进资格；未核实快进请求、资格和已授予quick快照，不实现跳过232条剧情。'),
            implementation_proposal=dict(status='入口与前置已证实；完整可玩桥接仍缺逐桥段执行资源和接取按钮发送确认',
                module='story_modern_entry.py', state_field='story_opening.modern',
                interface=['prepare(state, committed)->bool：2053已交付且本分支未创建/完成时初始化27211；幂等',
                    'validate(row)：独立校验原分支路径、桥段计数、已交付集合、奖励回执；保留27508待选态',
                    'snapshot(row, level)->(accepted, committed)：与旧线及万象快照合并，不能覆盖旧完成掩码',
                    'handle/tick/NPC场景与旅行入口：复用已有真实协议，进度读写指向modern；不能只让主游标驱动'],
                shared_changes_for_parent=[
                    'story_opening.py：prepare/validate/rows/quest_status/handle/tick合并modern；保留现有story_path和旧receipt计数契约',
                    'NPC/采集/战斗/场景/旅行的实际进度选择入口：支持modern当前桥段；当前代码普遍直接读取story_opening.quest',
                    'story_wanxiang_main.py：prepare及validate依据合并后的已交付2646判断，不再仅查旧primary路径前缀',
                    'native_purchase_store.py：现有story_opening子树会持久化；只在原校验入口接入新分支规则，不能在加载时改写真实存档或伪造回执'],
                migration_cases=[
                    dict(case='旧职业尚未交付2053', action='不创建modern；正常交付2053后才取得入口资格'),
                    dict(case='旧职业在2053后任意节点，包括2240 bits0或bits1', action='首次合法prepare新增modern=27211；旧游标、完成标记、since、route和receipt完整保留'),
                    dict(case='已有modern进度', action='仅续真实原位置；不从27201重新发奖励、不覆盖分支选择'),
                    dict(case='少林6/从龙10/长生12已在现代公共链', action='保留各自门派入口；不补23931或2053，不开第二份公共主线'),
                    dict(case='雪衣11', action='本次读取时学校路径仍缺；由父级按其独立入口处理，不能凭职业枚举套用2053条件')],
                do_not_implement=['2240→23931或2240→本职业少林入口', '把232条父任务一律标记完成',
                    '把27508的未接取数组当正向前置或自动挑一条分支', '只拼公共path却不兼容旧回执数量',
                    '因QuickMainQuestCompleteTable存在就给角色授予快进/完成资格']),
            precise_gaps=dict(first_parent=27201, first_children=[c['quest'] for c in source.quest(27201)['children']],
                first_area=dict(map_id=10005, area_id=80152, trace_waypoint_id=300699, source_request_offset=source.quest(27201)['requests'][0]['offset']),
                needed_source_resources=refs,
                first_steps=['先定向补10005/80152的AreaCfg区域、27211的实际进入区域回放；按六个原桥段编译索引实现27201',
                    '逐组实现904至817两条选择路径；先支持已有明确目标类型，未恢复的COMPLETE_EVENT保留真实阻碍',
                    '定位客户端NPC功能156的发送函数/保存native范围，确认1011626502和1011626504原请求后接27508选择',
                    '本职业25092/25100…→25093后复用现代公共机制时，先消除现有controller对primary.quest的耦合'],
                why_no_runtime_module='原入口可确定，但232条父任务及其桥段尚未成为可执行资源；只写接取壳会在27211停住，直接推到23931会伪造经历。'),
            source_evidence=dict(quests={str(q):source.quest(q) for q in sorted(selected)},
                groups={str(g):v for g,v in source.groups.items() if any(source.quest(q)['group_id']==g for q in selected)}),
            scan=dict(read_regions=source.read_regions, exact_header_lookups=source.lookups,
                method='复用原审计和本任务已定位表区间；只解析实际前置触及的QuestTable，不重新枚举全文件所有任务。',
                previous_discovery='前置链首次定位时对缺失锚点做精确ID字面查找；另对27601/27801做完整数字边界定向反引以定位原菜单/快进目录。',
                limitations=['原表静态条件不等于原客户端实际双线运行记录', '原服务器私有校验未恢复；不以本实现代替它',
                    '仅验证本文件所列原任务/表头/片段；未进行全局Lua、全版本或所有剧情审计']),
            native_evidence_reuse=dict(rea_server_version='6.7.0', rea_open_target=False, retained_records_observed=0,
                new_native_analysis=False, finding='会话无原目标/保留Evidence；复用已保存native导出和原表，不配置引擎、不重启游戏。',
                saved_paths=['static/calendar/protocol_quest_entry_modes_code.txt', 'static/calendar/protocol_quest_contract.json',
                    'static/calendar/protocol_quest_dialog_compiled_contract.json']),
            input_snapshots=[dict(path=str(ROOT/name), size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                for name,data in snapshots.items()],
            validation=dict(runtime_tests_run=0, real_save_access=False, game_restart=False,
                source_check_command='E:/Python315/python.exe -B -m unittest static.test_story_career_modern_bridge_source.ModernBridgeSourceTests -v',
                source_tests_status='尚待运行；结果由专项命令和备份日志记录',
                recorded_failures=[
                    dict(check='PowerShell传递未展开的文件glob给rg', result='os error123', resolution='后续使用明确路径或rg的-g过滤'),
                    dict(check='只沿committed数组追踪', result='错误地把27601/27801当根；原表另有accepted27508条件', resolution='加入所有前置数组，负向UnAccept不作为已完成祖先'),
                    dict(check='对不同年代任务强索引同一字段清单', result='KeyError: dwForwardUnAcceptQuestsId', resolution='证据展示保留原字段集合，不补虚构字段'),
                    dict(check='以mQuests表头定位14416', result='LookupError: 未找到14416', resolution='14416是14584的vecQiaoduan而非父任务；追踪以当前真实路径边界2053结束'),
                    dict(check='以mQuests表头定位旧线2200前置2150', result='LookupError: 未找到2150；当前静态剧情目录也无2150', resolution='保留原2200→2150条件作为未解析历史引用，不将当前2053后排列解释成原表2200前置'),
                    dict(check='仅扫描自闭合request', result='漏掉27508的QRT_ACCEPT_ANY_QUEST及nGoalParam5Array', resolution='同时解析自闭合和带子数组的request'),
                    dict(check='在旧功能表寻找1011626500/03/07', result='未找到', resolution='旧表保存末级02/04，完整根菜单在NpcFuncConfigTable；保留两份证据')]))
        evidence['validation']['recorded_failures'].append(dict(
            check='首轮专项测试菜单child_idx固定数组',
            result='8项中1项FAIL：原数组保留8个0占位，断言错误地要求仅有2项',
            resolution='原证据数组保持不变；断言仅比较非零菜单，并再次运行完整8项专项检查'))
        assert source_stat.st_size == SOURCE.stat().st_size and source_stat.st_mtime_ns == SOURCE.stat().st_mtime_ns
        assert all((ROOT/name).read_bytes() == data for name,data in snapshots.items()), '共享输入在生成过程中变化；重读后再生成'
    BACKUP.mkdir(parents=True, exist_ok=True)
    baseline = dict(evidence_existed_before=OUTPUT.exists(), written_files=[str(OUTPUT)],
        source_modified=False, shared_runtime_modified=False)
    if OUTPUT.exists():
        backup_path = BACKUP / ('evidence_before_' + datetime.now().strftime('%H%M%S_%f') + '.json')
        shutil.copy2(OUTPUT, backup_path)
        baseline['evidence_backup'] = str(backup_path)
    (BACKUP / 'last_build_baseline.json').write_text(json.dumps(baseline, ensure_ascii=False, indent=2) + '\n', 'utf8')
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', 'utf8')
    print(json.dumps(dict(output=str(OUTPUT), parent_records=len(modern_ids), child_records=child_count,
        old_careers=[r['career'] for r in routes if r['modern_entry_after_2053_missing']],
        exact_header_lookups=len(source.lookups), table_regions=len(source.read_regions)), ensure_ascii=False))


def verify_evidence():
    command = [sys.executable, '-B', '-m', 'unittest',
               'static.test_story_career_modern_bridge_source.ModernBridgeSourceTests', '-v']
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf8')
    output = result.stdout + result.stderr
    BACKUP.mkdir(parents=True, exist_ok=True)
    log_path = BACKUP / 'source_verification.log'
    log_path.write_text(output, 'utf8')
    evidence = json.loads(OUTPUT.read_text('utf8'))
    backup = BACKUP / ('evidence_before_verification_' + datetime.now().strftime('%H%M%S_%f') + '.json')
    shutil.copy2(OUTPUT, backup)
    count_match = re.search(r'Ran ([0-9]+) tests', output)
    evidence['validation'].update(source_tests_status='passed' if result.returncode == 0 else 'failed',
        source_test_count=int(count_match[1]) if count_match else 0,
        source_test_exit_code=result.returncode, source_test_command=command, source_test_log=str(log_path),
        verified_at=datetime.now().astimezone().isoformat(),
        input_drift_after_snapshot=[row['path'] for row in evidence['input_snapshots']
            if hashlib.sha256(Path(row['path']).read_bytes()).hexdigest() != row['sha256']])
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', 'utf8')
    print(output, end='')
    raise SystemExit(result.returncode)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--quest', type=int, action='append', default=[])
    parser.add_argument('--trace', action='store_true')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify:
        verify_evidence()
    elif args.write:
        build_evidence()
    else:
        probe(args.quest, args.trace)
