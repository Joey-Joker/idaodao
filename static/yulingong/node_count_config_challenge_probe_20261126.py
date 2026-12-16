import hashlib
import json
import pathlib
import re
import sys


root = pathlib.Path(sys.argv[1]).resolve()
ui = json.loads((root / 'static/yulingong/ui_evidence/UI_337161743.abc.json').read_text(encoding='utf-8'))[0]['abc']

awake = ui['methods'][36]
awake_body = next(body for body in ui['bodies'] if body['method'] == 36)
assert awake['name'] == 'quicksilver.YuLinGong:FortressDetail_ButtonArea/Awake'
assert (awake_body['offset'], awake_body['length']) == (43883, 341)
awake_code = bytes.fromhex(awake_body['code'])
tooltip_call = bytes.fromhex('2ce305469903014fb70302')
assert awake_code[0x69:0x69 + len(tooltip_call)] == tooltip_call
assert ui['strings'][739] == 'STR_YLG_CHALLANGE_TIME_TIPS'
assert ui['multinames'][409] == '::GetLocGameString'
assert ui['multinames'][439] == '::create'

set_data = ui['methods'][37]
set_data_body = next(body for body in ui['bodies'] if body['method'] == 37)
assert set_data['name'] == 'quicksilver.YuLinGong:FortressDetail_ButtonArea/SetData'
assert (set_data_body['offset'], set_data_body['length']) == (44233, 970)
set_data_code = bytes.fromhex(set_data_body['code'])
display_counts = bytes.fromhex('66d403d166d50346ca0303')
assert set_data_code.find(display_counts) >= 0
assert ui['multinames'][468:470] == ['curChallangeCount', 'maxChallangeCount']
assert ui['strings'][775] == 'STR_YLG_DETAIL_CHALLANGE_TIME_STR'

source = root.parent / 'server_build/out/tablebin_decomp.bin'
tooltip_offset, tooltip_size = 1657338757, 379
with source.open('rb') as stream:
    stream.seek(tooltip_offset)
    tooltip_row = stream.read(tooltip_size)
tooltip_sha256 = hashlib.sha256(tooltip_row).hexdigest()
assert tooltip_sha256 == '5421ad6bc677ef1e2737d70775d9f7a0e6a5679dde9785c73b8615d409642faa'
match = re.fullmatch(
    rb'<mItems key="STR_YLG_CHALLANGE_TIME_TIPS" Value="(.*?)"\s*/>',
    tooltip_row,
    re.S,
)
assert match
tooltip_text = match[1].decode('utf-8')
assert tooltip_text == (
    '大统领在激活后，有三次挑战机会：<br><br>在三次内挑战成功，即可通关当前难度，'
    '并在下一难度开启时解锁下一难度；<br><br>消耗完三次仍然未能击败大统领，则会重新取消'
    '本难度5个小统领的通关状态，需要重新击败5个小统领后再行挑战大统领。'
)

tutorial = json.loads((root / 'static/yulingong/tutorial_strings_20261126.json').read_text(encoding='utf-8'))
battle = next(row for row in tutorial['rows'] if row['key'] == 'YLG_ILLUSTATE_BATTLE_TEXT_5')
assert '挑战大统领失败超过3次时' in battle['value']
assert '重新解锁中央山峰大统领挑战' in battle['value']

schema = json.loads((root / 'tmp/ylg_scripts/ylg_wire_schema.json').read_text(encoding='utf-8'))
messages = {row['op']: row for row in schema}
challenge_fields = messages['0x439a']['handlers'][0]['fields']
finish_fields = messages['0x439b']['handlers'][0]['fields']
assert challenge_fields == ['iLevel', 'iCamp_pos', 'iNode_pos', 'iRet', 'ullMember_rid']
assert finish_fields == [
    'iLevel', 'iCamp_pos', 'iNode_pos', 'iResult', 'iCost_time',
    'iKill_npc_count', 'iMulti_drop', 'bTraining_mode',
]
assert 'iChallenge_cnt' not in challenge_fields + finish_fields

map_init = (root / 'static/yulingong/map_initialization_contract_20261126.txt').read_text(encoding='utf-8')
assert '[manager+0x24, manager+0x194a)' in map_init
assert 'map:       [manager+0x7c, manager+0x1900)  长度0x1884' in map_init
cache = (root / 'static/yulingong/native_node_cache_contract_20261126.txt').read_text(encoding='utf-8')
assert '把解码 body 按整体块传递到与 manager 偏移一致的缓存区' in cache
assert '逐字节搬运完整 0xb8 节点记录' in cache

report = root / 'static/yulingong/node_count_config_challenge_direction_20261126.txt'
report.write_text(
    f'''羽林宫大统领挑战次数方向核验（2026-11-26）

结论
证据已证明大统领激活后共有三次挑战机会，并且三次耗尽仍未击败会重新取消本难度五个小统领的通关状态。UI 的“挑战次数：{{0}}/{{1}}”只是显示原始当前值与最大值；无法由这段文案或 UI 逻辑确定当前值是已挑战次数还是剩余次数。manager 初始化时节点缓存内存为零，但这是接收有效地图数据之前的缓存初态，不足以证明激活后的业务 iChallenge_cnt 初值为0或3。失败/胜利扣次的提交时点仍未知。

一、详情提示 tooltip 的真实 UI 消费者
- 资源：static/yulingong/ui_evidence/UI_337161743.abc.json；ABC method #36 为 quicksilver.YuLinGong:FortressDetail_ButtonArea/Awake，body 文件偏移43883、长度341。
- body 相对偏移0x69处原始指令字节 2c e3 05 46 99 03 01 4f b7 03 02：pushstring 索引739，随后调用 ::GetLocGameString（multiname 409）并以 ::create（multiname 439）构造 helpBtn tooltip。常量池索引739解析为 STR_YLG_CHALLANGE_TIME_TIPS；这是实际消费者指令链。
- 同文件 method #37 FortressDetail_ButtonArea/SetData（body偏移44233、长度970）读取 multiname curChallangeCount、maxChallangeCount，将两值交给 UtilString.substitute 后显示。该段没有 max-current、加减、阈值比较或零值分支。

二、原始 GameString 与教程
- 源文件：analysis/server_build/out/tablebin_decomp.bin。GameString XML 行物理偏移{tooltip_offset}，长度{tooltip_size}，SHA-256 {tooltip_sha256}。
- STR_YLG_CHALLANGE_TIME_TIPS 原文：
  {tooltip_text}
- 这说明激活后有三次机会以及三次耗尽且未击败后的重锁效果；没有说明详情当前值如何计数、初值为何或何时减少。
- STR_YLG_DETAIL_CHALLANGE_TIME_STR 的原文为“挑战次数：{{0}}/{{1}}”，没有“已挑战/剩余”限定词。教程 YLG_ILLUSTATE_BATTLE_TEXT_5另写“大统领失败超过3次”时重锁，但仍未定义当前字段映射或增计时点。

三、缓存初始化和挑战/结算消息
- static/yulingong/map_initialization_contract_20261126.txt 记录 manager 初始化时将 [manager+0x24, manager+0x194a) 零填充，完整覆盖 map 缓存 [manager+0x7c, manager+0x1900)。因此新初始化的缓存槽 iChallenge_cnt（节点+4）初始内存字节为0。随后 0x4396 地图响应会整体替换该区域；不能把初始化内存值当作激活后的有效地图计数。
- static/yulingong/native_node_cache_contract_20261126.txt 记录 0x4398 recon handler 在成功返回时整块复制0xb8字节节点记录；iChallenge_cnt 随源记录写入，没有在该复制段加减。0x4396 handler 的记录是整块 map 缓存搬运；最终间接跳板符号与 parser 到 handler 的直接交接仍有报告所述边界。
- tmp/ylg_scripts/ylg_wire_schema.json 将 0x439a challenge response 定义为 iLevel、iCamp_pos、iNode_pos、iRet、ullMember_rid；0x439b finish notification 定义为 iLevel、iCamp_pos、iNode_pos、iResult、iCost_time、iKill_npc_count、iMulti_drop、bTraining_mode。两条消息结构都没有 iChallenge_cnt。此项只说明消息字段本身不携带次数，不能排除未核实的其他缓存刷新/同步路径。

四、闭合状态
- 配置最大次数：已由 node_count_config_layout_20261126.txt 闭合，YulingongMapNodeTable.Cnt -> 配置行+0x18 -> maxChallangeCount。
- tooltip与详情UI：已闭合到真实 tooltip 构造及只显示 cur/max 的消费者。
- 当前次数方向、激活后的字段初值（0或3）、失败或胜利时是否/何时扣次、刷新或重置时点：未闭合。缓存冷启动为0、原文“有三次机会”、节点查询/侦察原样搬运都不能单独决定这些业务语义。

核验脚本：static/yulingong/node_count_config_challenge_probe_20261126.py。执行命令：E:/Python315/python.exe -B static/yulingong/node_count_config_challenge_probe_20261126.py .。该脚本校验 ABC method 与关键指令/常量池、GameString 原始行偏移/长度/hash/全文、教程文本、0x439a/0x439b字段表及缓存范围报告。未执行测试、客户端或真实存档操作。
''',
    encoding='utf-8',
)
print(f'PASS: UI tooltip consumer, exact GameString row, cache initialization bounds, and challenge/finish schemas verified -> {report}')
