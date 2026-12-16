"""只读核对LuaRandomInt(99)与限定客户端random注册候选；不执行原游戏。"""
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import struct
import sys

import capstone
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
import pefile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from decode_common_reward_ptt_20261112 import Reader

EXE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
BASE_DLL = EXE.with_name('wuxia_client_dx12Base.dll')
DUMP = ROOT.parents[1] / 'analysis/protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
OUT = Path(__file__).with_suffix('.json')
LOG = Path(__file__).with_suffix('.log')
INPUTS = [EXE, BASE_DLL, DUMP, MAP, Path(__file__),
    ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin',
    ROOT / 'static/mall/general_item_resources_20261112/normal_item_policy_rows.json',
    ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json',
    ROOT / 'static/mall/decode_common_reward_ptt_20261112.py',
    ROOT / 'static/mall/special_offer_original_rule_evidence_20261126.json',
    ROOT / 'static/mall/special_offer_native_consumers_20261126.json',
    ROOT / 'tmp/ylg_runtime_image.json']


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    if OUT.exists() or LOG.exists():
        raise FileExistsError('专项输出已存在，保留既有报告：' + str(OUT))
    before = {str(path): dict(sha256=sha(path), size=path.stat().st_size) for path in INPUTS}
    disk, historical = EXE.read_bytes(), DUMP.read_bytes()
    mapping = json.loads(MAP.read_text(encoding='utf-8'))
    pe = pefile.PE(data=disk, fast_load=True)
    image_base = pe.OPTIONAL_HEADER.ImageBase
    md = Cs(CS_ARCH_X86, CS_MODE_64)

    def historical_bytes(va, size):
        for region in mapping['regions']:
            if region['va'] <= va and va + size <= region['va'] + region['size']:
                offset = region['off'] + va - region['va']
                return historical[offset:offset + size]
        return None

    def disk_bytes(va, size):
        return pe.get_data(va - image_base, size)

    def cstring(va):
        if not image_base <= va < image_base + pe.OPTIONAL_HEADER.SizeOfImage:
            return None
        data = disk_bytes(va, 128).split(b'\0', 1)[0]
        return data.decode('ascii') if data and all(32 <= x < 127 for x in data) else None

    def disassemble(label, start, end, complete_body):
        old, current = historical_bytes(start, end - start), disk_bytes(start, end - start)
        assert old is not None and len(old) == len(current) == end - start
        instructions = [dict(address=hex(i.address), bytes=i.bytes.hex(), mnemonic=i.mnemonic, operands=i.op_str)
                        for i in md.disasm(old, start)]
        return dict(label=label, start=hex(start), end_exclusive=hex(end),
            historical_sha256=hashlib.sha256(old).hexdigest(), disk_sha256=hashlib.sha256(current).hexdigest(),
            historical_equals_disk=old == current, complete_body=complete_body,
            instruction_count=len(instructions), instructions=instructions)

    terms = ['LuaRandomInt', 'LuaRandom', 'LuaActorUseRandomBox', 'RandomInt',
             'random', 'randomseed', 'luaL_checkinteger', 'lua_pushinteger']
    searches = []
    for path, data in ((EXE, disk), (DUMP, historical), (BASE_DLL, BASE_DLL.read_bytes())):
        for term in terms:
            for encoding in ('ascii', 'utf-16le'):
                token = (term + '\0').encode(encoding)
                offsets, at = [], data.find(token)
                while at >= 0:
                    offsets.append(at)
                    at = data.find(token, at + 1)
                searches.append(dict(path=str(path), term=term, encoding=encoding, offsets=offsets,
                    qualification='精确NUL结尾字面量；零命中不排除编码/动态注册或另一原服务端模块。'))
    false_hit = disk.find(b'RandomInt')
    start = disk.rfind(b'\0', max(0, false_hit - 120), false_hit) + 1
    end = disk.find(b'\0', false_hit)
    rejected = dict(substring='RandomInt', enclosing_string=disk[start:end].decode(), file_offset=start,
                    va=hex(image_base + pe.get_rva_from_offset(start)),
                    conclusion='mRandomInteval为字段字面量，不是LuaRandomInt实现或函数名。')

    name_va = 0x57a330c
    pointer_sites, at = [], disk.find(struct.pack('<Q', name_va))
    while at >= 0:
        site_va = image_base + pe.get_rva_from_offset(at)
        nearby = []
        for delta in range(-48, 81, 16):
            name, function = struct.unpack_from('<QQ', disk, at + delta)
            nearby.append(dict(va=hex(site_va + delta), name_pointer=hex(name),
                               decoded_disk_string=cstring(name), next_qword=hex(function)))
        pointer_sites.append(dict(file_offset=at, va=hex(site_va), next_qword=hex(struct.unpack_from('<Q', disk, at + 8)[0]),
                                  historical_table_bytes_available=historical_bytes(site_va, 16) is not None, neighbors=nearby))
        at = disk.find(struct.pack('<Q', name_va), at + 1)

    slices = [disassemble('random候选A，邻接round/max/min/pow', 0x41c1620, 0x41c167c, True),
              disassemble('random候选B，包含0/1/2参数分支的限定连续体', 0x37a5660, 0x37a57d9, True),
              disassemble('候选B参数1读取及double到有符号整数转换前缀', 0x3790b00, 0x3790b62, False),
              disassemble('候选B数值调用的间接跳板', 0x40b0744, 0x40b074a, True)]
    pd = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    unwind_entries = [dict(begin=hex(image_base + a), end_exclusive=hex(image_base + b), unwind_rva=hex(u))
                      for a, b, u in struct.iter_unpack('<III', pe.get_data(pd.VirtualAddress, pd.Size))
                      if image_base + a < 0x37a57d9 and image_base + b > 0x37a5660]
    data_sites = []
    for label, va in [('candidateB_rng_indirect_slot', 0x4eb25c8),
                      ('candidateB_numeric_indirect_slot', 0x4eb1e90),
                      ('candidateB_divisor', 0x582f9b0), ('candidateB_addend', 0x582ed48),
                      ('candidateA_divisor', 0x582fb78)]:
        data = disk_bytes(va, 8)
        data_sites.append(dict(label=label, va=hex(va), disk_hex=data.hex(),
                               disk_u64=hex(struct.unpack('<Q', data)[0]), disk_double=struct.unpack('<d', data)[0],
                               historical_bytes_available=historical_bytes(va, 8) is not None,
                               historical_runtime_target=None))

    resource = ROOT / 'static/mall/general_item_resources_20261112'
    raw = (resource / 'ItemTable_Retail_plain.bin').read_bytes()
    policy = json.loads((resource / 'normal_item_policy_rows.json').read_bytes())['2491102']
    fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
    reader = Reader(raw)
    reader.pos = policy['source_offset']
    assert reader.number('<H') == len(fields) == 233
    row, spans = {}, {}
    for field in fields:
        key, pos = field['name'], reader.pos
        if key in ('ExpireCronArray', 'ExpireCron2Array'):
            value = [reader.field('qstring') for _ in range(reader.number('<I'))]
        elif field['kind'] == 'f32':
            value = reader.number('<f')
        elif field['kind'] == 'fvector':
            value = [reader.number('<f') for _ in range(reader.number('<I'))]
        else:
            value = reader.field(field['kind'])
        row[key] = value
        spans[key] = dict(offset=pos, size=reader.pos - pos, hex=raw[pos:reader.pos].hex())
    assert row['dwStringID'] == 2491102
    assert reader.pos == policy['source_offset'] + policy['source_size']
    assert row['OtherEffect'] == 'local a = LuaRandomInt(99) if a>=66 then AddGoods(20200964,1,true) elseif a>=33 then AddGoods(20200965,1,true) else AddGoods(20200966,1,true) end'

    after = {str(path): dict(sha256=sha(path), size=path.stat().st_size) for path in INPUTS}
    report = dict(schema='special-offer-luarandomint99-endpoint-20261126-v1',
        checked_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),
        status='blocked_original_LuaRandomInt_binding_and_same_build_runtime_data',
        production_changed=False, probabilities_changed=False, game_executed=False, native_function_executed=False,
        old_3324_instruction_scan_repeated=False, original_server_endpoint_confirmed=False,
        conclusion='原表2491102确实调用单参数LuaRandomInt(99)。新增找到两个random注册候选并核对历史单参数分支，但未接通LuaRandomInt名称；函数体与当前磁盘不匹配，历史数据段/间接槽缺失，不能确认原端点。',
        tools=dict(python=sys.version, pefile=pefile.__version__, capstone=capstone.__version__,
                   method='离线PE字段读取、精确字面量/64位指针查找、限定代码段Capstone；未连接或运行目标进程。'),
        inputs_before=before, inputs_after=after, inputs_stable=before == after,
        original_item=dict(template_id=2491102, source_row_offset=policy['source_offset'], source_row_size=policy['source_size'],
            OtherEffect=row['OtherEffect'], field_span=spans['OtherEffect'],
            proven='全局名字LuaRandomInt，实参字面量99；返回值参与>=66与>=33两个分支。',
            unknown='全局函数定义/原注册目标、端点、分布和转换；不从阈值倒推。'),
        historical_mapping=mapping, disk_image_base=hex(image_base),
        literal_searches=searches, rejected_substring_hit=rejected,
        random_name_pointer=dict(va=hex(name_va), disk_name=cstring(name_va), sites=pointer_sites,
            qualification='磁盘name/function相邻记录仅是注册候选；历史转储未覆盖这些表与字符串，不能认证为同一时点绑定。'),
        function_slices=slices, new_instruction_count=sum(s['instruction_count'] for s in slices),
        candidateB_unwind_entries=unwind_entries,
        unwind_boundary_note='同一控制流体横跨多个.pdata条目；未把首条目的0x37a56f0当逻辑函数终点。0x37a57d8为实际ret。',
        disk_only_data_sites=data_sites,
        provable_edges=[
            dict(from_='2491102原OtherEffect', to='Lua全局LuaRandomInt，参数99', evidence='原表233字段按格式读取；字段原字节和SHA已保留。', status='proven_literal_call_only'),
            dict(from_='磁盘0x5332d00的random/函数相邻记录', to='磁盘指针0x37a5660', status='proven_disk_record; not_LuaRandomInt_binding'),
            dict(from_='历史0x37a5660', to='0x4eb25c8间接随机输入槽', callsite='0x37a5677', status='proven_historical_indirect_call; target_unresolved'),
            dict(from_='历史候选B的一个VM实参分支', to='0x3790b00参数读取/转换前缀', callsite='0x37a5764', status='proven_historical_direct_call'),
            dict(from_='历史候选B的数值处理', to='0x40b0744→0x4eb1e90间接槽', callsite='0x37a5795', status='proven_historical_calls; numeric_function_identity_unresolved')],
        calling_convention_observations=[
            '候选B入口以RCX保存不透明VM上下文到RDI；([RDI+0x10]-[RDI+0x18])算术右移4计算实参数量。',
            '一个实参走0x37a575c：EDX=1、RCX=上下文调用0x3790b00；其数值路径0x3790b58执行cvttsd2si rbx,[rax]。',
            '0x37a576c比较EAX与1，随后将ESI有符号32位转double，再与XMM6相乘；99仍只是候选分支输入，不证明礼包绑定。',
            '0x37a5680..0x37a56a2有以0x7fff为除数特征的有符号整数约减；底层间接输入的范围未恢复。',
            '0x37a5795调用未命名的数值跳板；不能仅凭模式将其命名为floor。',
            '结果数值写入[RDI+0x10所指栈位置]，类型字段置3，栈顶推进16；0x37a57bf的EAX=1不能当随机结果或随机下界。',
            '候选A从自身上下文链取得数值并归一化；所读限定体没有读取单个99实参的证据，且邻接round，不能同名替换。'],
        endpoint_assessment=dict(LuaRandomInt99_minimum=None, LuaRandomInt99_maximum=None,
            zero_reachable=None, ninety_nine_reachable=None, probabilities=None,
            reason='缺LuaRandomInt绑定；数据表与代码采样时点未认证；底层随机输入槽和数值函数槽未解析。未将磁盘32767.0/1.0或其他random函数套给原礼包。'),
        minimum_missing_evidence=[
            dict(id='alias_or_original_wrapper', required='同版本LuaRandomInt的Lua定义或原Lua名字→C闭包注册记录，并给出单参数99实际到达的代码入口。',
                 why='当前只知道脚本查该全局名字；random注册候选没有与它相连。若服务端专有，最小需要注册该名字的原服务端模块及SHA，不需要全服务器。'),
            dict(id='matching_snapshot', required='与历史f7659d…e061代码同次采集的注册/数据片段，或能验证相同代码字节的原分析库。',
                 exact_ranges=['0x5332cf0..0x5332d20注册候选','0x57a3300..0x57a3314名称',
                     '0x582f9b0..0x582f9b8除数','0x582ed48..0x582ed50加数'],
                 why='当前EXE和历史候选函数体字节均不相同；版本标签、同地址或mixed诊断镜像均不能补足身份。'),
            dict(id='resolved_primitives', required='与已绑定包装器同版本的随机原语、区间映射、转换函数，及其有效输入范围。',
                 exact_slots=['0x4eb25c8','0x4eb1e90'],
                 why='上述槽仅是候选B的最小静态追踪点，不是已证明的LuaRandomInt底层目标。须确认槽指向与直接被调体；磁盘槽值不当作运行指针。')],
        excluded_methods=['未重跑schema_native旧3324条指令','未随机采样以推断端点','未用通用Lua版本文档或函数名替代本版绑定',
                          '未重跑礼包消费组测试','未修改native_gifts/gift规则/购买核心或正式角色',
                          '未重试既有无信息增益的IDA fetch failed或被拒绝的Ghidra操作'],
        actual_modified_paths=[str(Path(__file__)), str(OUT), str(LOG)])
    assert report['inputs_stable']
    text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    log = ['LuaRandomInt(99)限定原始实现追踪', report['conclusion'],
           '输入manifest：' + json.dumps(before, ensure_ascii=False, indent=2),
           '原物品脚本：' + row['OtherEffect'],
           '新反汇编指令总数：' + str(report['new_instruction_count'])]
    for section in slices:
        log.append('\n' + json.dumps({k: v for k, v in section.items() if k != 'instructions'}, ensure_ascii=False))
        log.extend(i['address'] + ' ' + i['bytes'] + ' ' + i['mnemonic'] + ' ' + i['operands']
                   for i in section['instructions'])
    log.append('\n注册候选：' + json.dumps(report['random_name_pointer'], ensure_ascii=False, indent=2))
    log.append('\n未解端点：' + json.dumps(report['endpoint_assessment'], ensure_ascii=False, indent=2))
    log.append('\n最小缺证：' + json.dumps(report['minimum_missing_evidence'], ensure_ascii=False, indent=2))
    with OUT.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    with LOG.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(log) + '\n')
    print(json.dumps(dict(report=str(OUT), log=str(LOG), report_sha256=sha(OUT), log_sha256=sha(LOG),
        new_instruction_count=report['new_instruction_count'], inputs_stable=report['inputs_stable'],
        endpoint=report['endpoint_assessment']), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
