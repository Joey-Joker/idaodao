"""1753 客户端链的离线定点读取；不连接游戏，不导入业务模块。"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import struct
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('mechanism1753_native', HERE / 'current_listen_static.py')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
pdata = native.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
FUNCTIONS = [(native.IB + start, native.IB + end)
             for start, end, unwind in struct.iter_unpack(
                 '<III', native.PE.get_data(pdata.VirtualAddress, pdata.Size))]


def containing(address):
    for start, end in FUNCTIONS:
        if start <= address < end:
            return start, end
    return None


def reference_candidates(targets):
    results = {hex(t): [] for t in targets}
    pattern = re.compile(rb'\xe8|[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in native.MAP['regions']:
        code = native.DUMP[region['off']:region['off'] + region['size']]
        for match in pattern.finditer(code):
            offset = match.start()
            size = 5 if code[offset] == 0xe8 else 7
            if offset + size > len(code):
                continue
            address = region['va'] + offset
            target = address + size + struct.unpack_from('<i', code, offset + size - 4)[0]
            if target in targets:
                row = dict(address=hex(address), target=hex(target),
                           bytes=code[offset:offset + size].hex(),
                           containing_pdata=containing(address))
                results[hex(target)].append(row)
    return results


def evidence_range(identifier, address, size, description, decode=True):
    raw = native.rd(address, size)
    if len(raw) != size:
        raise ValueError(f'原始区间未完整读取：{address:#x}/{size:#x}')
    for region in native.MAP['regions']:
        if region['va'] <= address and address + size <= region['va'] + region['size']:
            source = 'historical_client_text'
            offset = region['off'] + address - region['va']
            break
    else:
        source = 'current_disk_client'
        offset = native.PE.get_offset_from_rva(address - native.IB)
    result = dict(id=identifier, source=source, source_offset=offset,
                va=hex(address), size=size, sha256=hashlib.sha256(raw).hexdigest(),
                description=description, bytes=raw.hex())
    if decode:
        result['instructions'] = [dict(va=hex(i.address), bytes=i.bytes.hex(),
                                       instruction=i.mnemonic + ' ' + i.op_str)
                                  for i in native.MD.disasm(raw, address)]
    return result


def build_evidence():
    prior_path = HERE / 'cloud_mechanism_protocol_evidence.json'
    prior = json.loads(prior_path.read_text('utf-8'))
    sources = {}
    for key, path in [('current_disk_client', native.EXE_PATH),
                      ('historical_client_text', native.DUMP_PATH),
                      ('historical_client_map', native.MAP_PATH)]:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        expected = prior['sources'][key]['sha256']
        if digest != expected:
            raise ValueError(f'与上轮证据原件身份不符：{path}')
        sources[key] = dict(path=path.as_posix(), size=path.stat().st_size, sha256=digest)
    sources['historical_client_text']['address_mapping'] = native.MAP
    sources['previous_protocol_evidence'] = dict(
        path=prior_path.as_posix(), sha256=hashlib.sha256(prior_path.read_bytes()).hexdigest())
    runtime_path = HERE / 'cloud_mechanism_runtime_evidence.json'
    sources['related_runtime_binding_evidence'] = dict(
        path=runtime_path.as_posix(), sha256=hashlib.sha256(runtime_path.read_bytes()).hexdigest(),
        scope='引用另一调查的loader/finishcallback命名规则；本轮不重复资源路径搜索。')
    ranges = [
        ('lua_pick_registry', 0x532ecd0, 16, 'RegisterBPEntityPick -> 0x2227e40', False),
        ('lua_create_registry', 0x532eec0, 16, 'CreateDynamicEntity -> 0x222b3e0', False),
        ('lua_pick_name', 0x5599840, 21, 'RegisterBPEntityPick 原字符串', False),
        ('lua_create_name', 0x559a080, 20, 'CreateDynamicEntity 原字符串', False),
        ('lua_pick_binding', 0x2227e40, 0x289, '四参数检查、转换、构造及按类型登记回调'),
        ('pick_callback_constructor', 0x2698880, 0xb4, '参数1存+0xc；参数2/3字符串存+0x10/+0x20'),
        ('pick_callback_vtable', 0x5602598, 48, 'BPEntityPickCB 虚表六项', False),
        ('pick_callback_type', 0x171c3a0, 6, '回调类型常量12'),
        ('pick_callback_flag_set', 0x2698db0, 4, '成功标记写入监听器+8'),
        ('pick_callback_flag_get', 0x736340, 5, '监听器就绪标记读取'),
        ('pick_callback_execute', 0x2699040, 0x104, '从监听器+0x20构造回调文本并调用0x19a2350'),
        ('callback_text_dedup', 0x2746cc0, 0x166, '登记前用参数3文本查找已有回调'),
        ('callback_dispatch', 0x2745eb0, 0x1f8, '就绪、父蓝图及活动检查后调用虚表+0x28并清标记'),
        ('callback_log_name', 0x5611de0, 21, '[BP] BPCallBack, %s', False),
        ('create_entity_binding', 0x222b3e0, 0xb5, '单数字参数按子对象编号查找类型7后进入实体创建'),
        ('blueprint_subitem_lookup', 0x27434e0, 0x90, '遍历父对象的子对象列表，比较子对象+0x28'),
        ('create_entity_queue', 0x2699f50, 0xc6, '构造40字节本机记录；serial1由对象+0x24/+0x28组合'),
        ('create_entity_queue_drain', 0x274101a, 0x137, '管理器+0xa8队列按最多100个分批交0x2697cf0'),
        ('create_entity_sender', 0x2697cf0, 0xe5, '0x3464实体创建请求：最多100个40字节本机记录'),
        ('create_entity_response_registration', 0x1d5df7f, 0x14, '0x3465 -> 0x2697de0'),
        ('create_entity_response_handler', 0x2697de0, 0x196, '总/单条返回值检查，serial1低32位查子对象，RID写+0x38'),
        ('create_entity_ready_notification', 0x2746980, 0x14a, '创建通知只查类型22；按监听器+0x30匹配子编号，虚表+8置ready'),
        ('create_entity_request_dump_case', 0x3b970af, 0x50, 'stYc_entity_batch_create_req 打印分支'),
        ('create_entity_response_dump_case', 0x3b970ff, 0x50, 'stYc_entity_batch_create_rsp 打印分支'),
        ('create_entity_request_record_fields', 0x3b930b0, 0x17e, '请求单条结构打印字段，非线协议编码器'),
        ('create_entity_request_batch_fields', 0x3b934a0, 0x10c, '请求iCount及40字节astArr记录'),
        ('create_entity_response_record_fields', 0x3b948e0, 0xea, '响应单条iRet/serial1/serial2/ullEntity_rid'),
        ('create_entity_response_batch_fields', 0x3b949d0, 0x119, '响应总iRet/iCount及28字节astArr记录'),
        ('activation_pick_success', 0x1d1aa5c, 0x14b, '实体关联值非零、类型7标记，以及类型12回调按子编号匹配'),
        ('callback_text_executor', 0x19a2350, 0x98, '构造后文本经Lua栈检查/执行路径消费'),
        ('wire_blueprint_send_entry', 0x2696c90, 0x5a, '将消息号、本机body指针和本机大小交0x1d4f150；失败另有本地分支'),
        ('wire_manager_send_entry', 0x1d4f150, 0x67, '选择工作socket并把消息号/body指针/本机大小交0x38e1cf0'),
        ('wire_manager_primary_socket', 0x1d4f2cb, 0x28, '另一socket分支也调用0x38e1cf0'),
        ('wire_socket_send_entry', 0x38e1cf0, 0x187, 'socket状态检查后将实参交0x38e08c0'),
        ('wire_native_body_copy', 0x38e08c0, 0xf7, '按本机大小复制到消息暂存区+0x1c，再进入0x38e09c0'),
        ('wire_packet_serialize_call', 0x38e09c0, 0x65, '暂存区作为输入调用生成编码器0x3cf19f0'),
        ('wire_packet_encoder', 0x3cf19f0, 0x24e, '逐字段编码消息头，再按消息号经0x3ce67e0编码消息体；不是整块原样发送'),
        ('wire_encode_dispatch_entry', 0x3ce67e0, 0xe, '编码分派保留cursor至r10'),
        ('wire_encode_group_route', 0x3ce6e8e, 0x2d, '0x3458..0x351f分组进入0x3b97db0'),
        ('wire_group_encoder', 0x3b97db0, 0x30, '先大端编码4字节selector，再按selector编码body'),
        ('wire_encode_union_dispatch', 0x3b95fc0, 0x34, 'selector-0x3458后索引RVA跳转表0x3b96350'),
        ('wire_decode_dispatch_entry', 0x3ce90c0, 0x1b, '解码分派保留cursor至r10、目标至r11'),
        ('wire_decode_group_route', 0x3ce976a, 0x2c, '0x3458..0x351f分组进入0x3b97de0'),
        ('wire_group_decoder', 0x3b97de0, 0x6d, '读取大端4字节selector，目标+4交0x3b96420'),
        ('wire_decode_union_dispatch', 0x3b96420, 0x3b, 'selector-0x3458后索引RVA跳转表0x3b96be4'),
        ('wire_request_batch_encoder', 0x3b93330, 0x8a, '大端iCount，校验0..100，仅编码iCount条40字节记录'),
        ('wire_request_batch_decoder', 0x3b933c0, 0xd8, '大端iCount，校验0..100，按40字节本机步长解码'),
        ('wire_response_batch_encoder', 0x3b935b0, 0xa3, '大端iRet/iCount，校验0..100，仅编码iCount条28字节记录'),
        ('wire_response_batch_decoder', 0x3b93660, 0x130, '大端iRet/iCount，校验0..100，按28字节本机步长解码'),
        ('wire_request_record_encoder', 0x3b92df0, 0x8d, '六个32位字段依次编码，随后两个64位字段'),
        ('wire_request_record_decoder', 0x3b92e80, 0x22f, '六个大端32位字段，随后两个大端64位字段'),
        ('wire_response_record_encoder', 0x38f7730, 0x4d, '一个32位字段，随后三个64位字段；字段名以创建响应打印器为准'),
        ('wire_response_record_decoder', 0x38f7780, 0x96, '一个大端32位字段，随后三个大端64位字段'),
        ('wire_write32', 0x38e81a0, 0x5f, '32位从高字节到低字节写，cursor增加4'),
        ('wire_write64', 0x38e8200, 0xaa, '64位从高字节到低字节写，cursor增加8'),
        ('wire_read64', 0x38e8430, 0x94, '8字节逆序写入x64本机整数，cursor增加8'),
    ]
    evidence = [evidence_range(*row) for row in ranges]
    messages = []
    for mid in (0x3464, 0x3465):
        selector_va = 0x3d2d5d9 + mid - 0x345a
        selector = native.rd(selector_va, 1)[0]
        slot = 0x3d2d4d4 + selector * 4
        stub = native.IB + struct.unpack('<I', native.rd(slot, 4))[0]
        ins = next(native.MD.disasm(native.rd(stub, 8), stub))
        string_va = ins.address + ins.size + ins.operands[1].mem.disp
        name = native.string(string_va)
        expected = 'CS_MSGID_YC_ENTITY_CREATE_' + ('REQ' if mid == 0x3464 else 'RSP')
        if name != expected:
            raise ValueError(f'消息名跳转表不符：{mid:#x} {name}')
        identifier = f'name_{mid:#x}'
        messages.append(dict(message_id=mid, message_id_hex=hex(mid), name=name,
                             selector_va=hex(selector_va), selector=selector,
                             slot_va=hex(slot), stub_va=hex(stub), string_va=hex(string_va)))
        evidence.extend([
            evidence_range(identifier + '_selector', selector_va, 1, '消息名跳转选择字节', False),
            evidence_range(identifier + '_slot', slot, 4, '消息名跳转RVA', False),
            evidence_range(identifier + '_stub', stub, 8, '返回消息名字符串地址'),
            evidence_range(identifier, string_va, len(name) + 1, name, False)])
    codec_mappings = []
    for direction, table_va, cases, codecs in [
            ('encode', 0x3b96350, (0x3b96148, 0x3b96166), (0x3b93330, 0x3b935b0)),
            ('decode', 0x3b96be4, (0x3b9664c, 0x3b96671), (0x3b933c0, 0x3b93660))]:
        for mid, case, codec in zip((0x3464, 0x3465), cases, codecs):
            slot = table_va + (mid - 0x3458) * 4
            actual_case = native.IB + struct.unpack('<I', native.rd(slot, 4))[0]
            calls = [ins.operands[0].imm for ins in native.MD.disasm(native.rd(actual_case, 0x18), actual_case)
                     if ins.mnemonic == 'call']
            if actual_case != case or calls != [codec]:
                raise ValueError(f'消息生成编解码路由不符：{direction}/{mid:#x}')
            identifier = f'wire_{direction}_{mid:#x}'
            evidence.extend([
                evidence_range(identifier + '_slot', slot, 4, '原RVA跳转项', False),
                evidence_range(identifier + '_case', case, 0x1e if direction == 'encode' else 0x25,
                               f'{mid:#x} -> {codec:#x}')])
            codec_mappings.append(dict(direction=direction, message_id=hex(mid), selector=hex(mid),
                                       table_va=hex(table_va), slot_va=hex(slot), case_va=hex(case),
                                       body_codec_va=hex(codec), evidence=[identifier + '_slot', identifier + '_case']))
    for row in evidence:
        if row['id'].startswith('wire_') and 'instructions' in row:
            decoded = sum(len(bytes.fromhex(ins['bytes'])) for ins in row['instructions'])
            if decoded != row['size']:
                raise ValueError(f'wire证据截断指令：{row["id"]}/{decoded}/{row["size"]}')
    # 将原字段标签的字节也留证；不能只留下反汇编打印的分析者注释。
    seen = set()
    for row in tuple(evidence):
        for ins in native.MD.disasm(bytes.fromhex(row['bytes']), int(row['va'], 0)) if 'instructions' in row else []:
            for op in ins.operands:
                if op.type == native.X86_OP_MEM and op.mem.base == native.X86_REG_RIP:
                    target = ins.address + ins.size + op.mem.disp
                    value = native.string(target)
                    if value and value.startswith('[') and value.endswith(']') and target not in seen:
                        seen.add(target)
                        evidence.append(evidence_range('field_label_' + hex(target), target, len(value) + 1, value, False))
    table = Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
    marker_offsets = [4751699, 18996581, 38101691, 68575845, 1551103362, 2301229123, 2488930442]
    table_carriers = []
    with table.open('rb') as stream:
        for offset in marker_offsets:
            stream.seek(offset - 1)
            raw = stream.read(54)
            if not raw.startswith(b'\x15BluePrintRuntimeTable'):
                raise ValueError(f'蓝图原始载体标记不符：{offset}')
            table_carriers.append(dict(offset=offset - 1, size=len(raw), bytes=raw.hex(),
                                       sha256=hashlib.sha256(raw).hexdigest()))
    sources['tablebin'] = dict(path=table.as_posix(), size=table.stat().st_size,
                               mtime_ns=table.stat().st_mtime_ns, hash_scope='仅所列载体区间；未计算整文件哈希')
    return dict(
        schema_version=1, date='2026-11-25',
        subject=dict(opening_checkpoint=16502, quest_id=2801, mechanism_id=1753, map_id=10046),
        scope='客户端离线只读证据；仅新增本JSON及同名focused提取脚本。不改生产、存档，不连接/重启游戏，不派生智能体。',
        conclusion=dict(
            status='generic_entity_registration_and_pick_callback_extended_1753_callsite_unresolved',
            summary='确认0x3464/0x3465动态实体登记及生成编解码；创建通知类型22、交互成功监听类型12互异。1753实参调用者仍未取得。',
            can_complete_16502_from_this_evidence=False,
            actual_1753_invocation=None, actual_1753_arguments=None,
            actual_1753_registration=None, actual_1753_success_callback=None),
        sources=sources, message_name_mappings=messages, wire_codec_mappings=codec_mappings,
        native_layout_convention='以下offset均为已解码本机结构/对象偏移；handler对象头另有4字节，body=handler+4。不是线协议偏移或包长。',
        actionable_generic_contract=dict(
            relation_to_1753='未证实；只有找到1753的实际调用及回调文本后才能应用该通用契约。',
            request=dict(message='0x3464', name='CS_MSGID_YC_ENTITY_CREATE_REQ',
                body_fields=[dict(offset=0, name='iCount', type='int32'),
                             dict(offset=4, name='astArr', stride=40, maximum_processed=100)],
                record_fields=[dict(offset=o, name=n, type=t) for o,n,t in [
                    (0,'iType_id','int32'),(4,'iPos_x','int32'),(8,'iPos_y','int32'),
                    (12,'iPos_z','int32'),(16,'iLayer','int32'),(20,'iDirection','int32'),
                    (24,'ullSerial_id1','uint64'),(32,'ullSerial_id2','uint64')]],
                mapping=['iType_id <- 类型7对象+0x2c',
                         'iPos_x/y/z <- 对象+8/+0xc/+0x10的float截断转int32',
                         '该创建函数iLayer=0；iDirection由对象+0x1c经0x17d1940转换',
                         'ullSerial_id1 <- sign_extend32(对象+0x24)<<32 OR sign_extend32(对象+0x28)',
                         '对非负编号可写为(对象+0x24编号<<32)|子对象编号；高32位的具体语义及其与RegisterBPEntityPick参数1的同一性未单独核实',
                         '该创建函数ullSerial_id2=0'],
                evidence=['create_entity_binding','create_entity_queue','create_entity_queue_drain',
                          'create_entity_sender','create_entity_request_record_fields','create_entity_request_batch_fields']),
            response=dict(message='0x3465', name='CS_MSGID_YC_ENTITY_CREATE_RSP',
                body_fields=[dict(offset=0,name='iRet',type='int32'),dict(offset=4,name='iCount',type='int32'),
                             dict(offset=8,name='astArr',stride=28)],
                record_fields=[dict(offset=o,name=n,type=t) for o,n,t in [
                    (0,'iRet','int32'),(4,'ullSerial_id1','uint64'),(12,'ullSerial_id2','uint64'),(20,'ullEntity_rid','uint64')]],
                consumption=['总iRet!=0走0x2660440；总iRet=0才遍历，最多处理100条',
                             '单条iRet!=0走错误分支；单条iRet=0时取ullSerial_id1低32位查0x27434e0',
                             '找到且虚表类型为7才把ullEntity_rid写子对象+0x38，再调用0x2746980',
                             '0x2746980只选择类型22监听器，按监听器+0x30匹配该子编号，再经虚表+8置ready；与交互成功类型12不是同一事件'],
                evidence=['create_entity_response_registration','create_entity_response_handler',
                          'create_entity_response_record_fields','create_entity_response_batch_fields',
                          'create_entity_ready_notification']),
            pick_callback=dict(api='RegisterBPEntityPick', arity=4,
                arguments=[dict(index=1,type='number -> int32',stored_at='+0xc',role='父蓝图上下文编号；分发时与父对象+0x20匹配'),
                           dict(index=2,type='string',stored_at='+0x10',role='保存的第二字符串；具体语义未追定'),
                           dict(index=3,type='string',stored_at='+0x20',role='回调文本；也是登记前去重查找键'),
                           dict(index=4,type='number -> int32',stored_at='+0x30',role='待匹配的蓝图子对象编号')],
                registration='监听器类型=12；按该类型进入0x1a12cd0管理器的map/vector。',
                success=['沿上轮已证实0xBD7普通分支，事件值为0且本地角色匹配后继续；本轮未重做旧43断言',
                         '实体+0xdf5的64位关联值高/低32位均非零；低32位查蓝图子对象，类型7时置子对象+0x41=1',
                         '类型12监听器+0x30等于该低32位时，虚表+8写监听器+8=1',
                         '0x2745eb0检查就绪标记、父蓝图编号、0x2744a30以及父蓝图+0x40/+0x41后，执行虚表+0x28',
                         '虚表+0x28=0x2699040；将+0x20文本交0x19a2350，执行后清监听器+8',
                         '已读成功分支只负责标记并调度回调；最终是否发SetFinish/SetPlotStatus或其他消息由未取得的具体回调文本决定'],
                evidence=['lua_pick_registry','lua_pick_binding','pick_callback_constructor','pick_callback_vtable',
                          'pick_callback_type','activation_pick_success','callback_dispatch','pick_callback_execute']),
        ),
        generated_wire_contract=dict(
            authority='历史原代码的静态生成编解码分支；未执行目标、未采集实际报文。',
            relation_to_1753='仍未建立；这是动态实体登记协议，不是已验证的1753结算协议。',
            send_path=['0x2697cf0构造0xfa4字节本机请求缓冲并交0x2696c90',
                       '0x2696c90 -> 0x1d4f150 -> 0x38e1cf0 -> 0x38e08c0',
                       '0x38e08c0按本机大小复制到消息暂存区；0x38e09c0随后调用0x3cf19f0逐字段编码',
                       '0x3cf19f0 -> 0x3ce67e0，0x3458..0x351f分组进入0x3b97db0',
                       '0x3b97db0先写大端selector，再经0x3b95fc0按selector选择实际body编码器'],
            decode_path=['0x3ce90c0按外层消息号进入0x3b97de0',
                         '0x3b97de0先读大端selector，再经0x3b96420按selector选择实际body解码器'],
            distinction='外层消息号路由与内层selector均有原代码依据；以下body长度不含selector、外层消息头或传输封装。',
            byte_order='32位及64位整数均为大端；由原写函数和原读函数逐字节操作确认。',
            integer_helpers=dict(write32='0x38e81a0', write64='0x38e8200', read64='0x38e8430'),
            request=dict(message_id='0x3464', selector='0x3464', count_range=[0,100],
                body_prefix=[dict(name='iCount',width=4)],
                record=[dict(name=n,width=w) for n,w in [('iType_id',4),('iPos_x',4),('iPos_y',4),
                    ('iPos_z',4),('iLayer',4),('iDirection',4),('ullSerial_id1',8),('ullSerial_id2',8)]],
                record_wire_size=40, body_wire_size='4 + 40 * iCount',
                group_wire_size='4字节selector + body，即8 + 40 * iCount',
                count_errors=dict(negative=-6, above100=-7),
                evidence=['wire_request_batch_encoder','wire_request_batch_decoder',
                          'wire_request_record_encoder','wire_request_record_decoder']),
            response=dict(message_id='0x3465', selector='0x3465', count_range=[0,100],
                body_prefix=[dict(name='iRet',width=4),dict(name='iCount',width=4)],
                record=[dict(name=n,width=w) for n,w in [('iRet',4),('ullSerial_id1',8),
                    ('ullSerial_id2',8),('ullEntity_rid',8)]],
                record_wire_size=28, body_wire_size='8 + 28 * iCount',
                group_wire_size='4字节selector + body，即12 + 28 * iCount',
                count_errors=dict(negative=-6, above100=-7),
                evidence=['wire_response_batch_encoder','wire_response_batch_decoder',
                          'wire_response_record_encoder','wire_response_record_decoder']),
            limits=['长度由已读编解码器字段宽度和实际记录数推得；未将本机容量直接当包长。',
                    '本轮不定义完整外层封装或构造可发送数据包，也未验证raw/tdr配置切换与当前在线连接设置。',
                    '0x3465只确认登记及创建监听器就绪；0xBD7普通分支只激活交互监听器。二者不能代替1753的实际成功回调。']),
        blueprint_save_wire_contract=blueprint_save_wire_evidence(),
        related_binding_findings=dict(
            source='related_runtime_binding_evidence',
            loader='0x27425f0按MapConfig+0x18/+0x28拼Data.BluePrintArea.%s.%s.BluePrintRuntimeTable',
            finish_callback='0x2745300按蓝图对象+0x28脚本名/+0x20编号拼GamePlay.BluePrint.%s.OnGBPFinish_%d',
            gap='另一调查仍未取得1753对象行；命名规则不能补出该行或具体交互回调文本。'),
        original_table_carriers=table_carriers, evidence=evidence,
        unresolved=[
            dict(question='1753的实际客户端调用与实参', gap='既有common_logic导出未找到1753或RegisterBPEntityPick，不能从通用绑定填造实参。',
                 next='另一调查已完成loader/finishcallback规则核实，仍缺1753对象行；取得该行及实际调用后再判断是否属于动态实体路径。'),
            dict(question='mechanism1753对象登记', gap='0x3464/3465链只证明通用动态实体登记；未证明1753使用它，也未证明实体+0xdf5与请求serial1的赋值连通边。',
                 next='取得实际配置后核实父蓝图编号、子对象编号、iType_id及场景对象创建事件。'),
            dict(question='成功回调如何发回服务器', gap='通用BPEntityPick成功只置位，再执行已登记文本；1753具体文本缺失，最终发包入口未知。',
                 next='只沿1753回调里的真实API追发送函数；不得把0xBD7/0x3465/0x3480/0x345b替代任务成功。'),
            dict(question='实际运行线协议和1753结算', gap='新增3464/3465生成编解码原字节只证明登记格式；未观察在线连接所用封装、1753实际请求或最终结算消息。',
                 next='对象及回调确定后只核查其真实调用所用消息；本轮不以通用登记codec补造1753完成包。')],
        investigation_limits=[
            '历史转储与当前磁盘PE身份均已复核，但未观察当前运行客户端，静态可达不等于实际运行。',
            '原表存在七个BluePrintRuntimeTable名字载体，未找到同名明文XML根；保留原字节，不假称已解密。',
            'REA binary_session实际返回open=false、无绑定原生provider；复用既有Capstone/PE定点读取，未启动全量原生分析。',
            'focused xref仅覆盖常见E8相对调用及48/4c的RIP寻址候选；不是完整间接调用图。',
            '部分.pdata条目只覆盖函数的一个片段；编解码器证据已从入口顺序读取并覆盖已见跳转续段，不将首条.pdata范围冒充完整函数。',
            '普通Python/Capstone定点读取不是REA认证Evidence；保留实际原件身份、原字节、地址和区间哈希。',
            '未采集真实交互流量，未验证1753距离、耗时、层、重登或任务结算。'],
        actual_failed_attempts=[
            dict(operation='stdin中的1753属性regex试探', result='Python SyntaxError：单双引号字符类闭合错误；未执行扫描、未改原文件。', resolution='改为固定字节查找。'),
            dict(operation='短字符串iBp原EXE试探', result='二进制随机命中且未找到局部NUL时切片越界到大区间，输出过大被截断；该结果未作证据。', resolution='改用已知地址、严格有界ASCII字符串读取和字段打印器定点追踪。'),
            dict(operation='任意地址反汇编试探0x1d1aa50/0x2699dd0/0x2699b20', result='部分起点在指令中间，出现伪指令；这些错位区间未纳入证据。', resolution='改从已确认指令边界或.pdata起点读取。'),
            dict(operation='首次长JSON/工具描述预览', result='客户端输出截断，不能视为完整阅读。', resolution='随后按JSON键、工具名和地址缩小读取。'),
            dict(operation='续轮functions.exec调用包装', result='JavaScript字符串含未转义换行，工具报SyntaxError；shell和复制命令尚未执行。', resolution='使用命令数组join换行，随后复制及读取成功。'),
            dict(operation='查找static/protocol/serialize_body.txt', result='该文件不存在，rg返回1；地址文本中的3464/3465相似串不作消息证据。', resolution='沿已知发送函数和生成编解码跳转表定点读取。'),
            dict(operation='编码器局部起点试探0x3cf1b76/0x3b97d70', result='非独立函数起点，后者无可解码指令；未使用这些局部输出作为证据。', resolution='从0x3cf19f0完整入口及实际调用0x3b97db0读取。'),
            dict(operation='wire原字节区间完整指令审计', result='首版wire_manager_send_entry区间0x65截在末尾条件跳转中间，已解码0x61；原字节重建检查本身通过但不足以发现该边界问题。', resolution='保留首版备份，将区间扩为0x67覆盖完整跳转，并把所有wire区间完整解码检查纳入write/verify。')],
        validation=dict(mode='仅离线证据完整性复核；未运行游戏测试或旧43断言',
                        source_identity_count=3, raw_native_ranges=len(evidence), table_carrier_ranges=len(table_carriers),
                        generated_codec_routes=len(codec_mappings), wire_instruction_ranges_complete=True,
                        claim_scope='通用登记及回调链；1753专属路径未验证'))


def blueprint_save_wire_evidence():
    prior = json.loads((HERE / 'cloud_mechanism_protocol_evidence.json').read_bytes())
    sources = {}
    for name, path in [('current_disk_client', native.EXE_PATH),
                       ('historical_client_text', native.DUMP_PATH),
                       ('historical_client_map', native.MAP_PATH)]:
        with path.open('rb') as stream:
            sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        if sha != prior['sources'][name]['sha256']:
            raise ValueError('蓝图保存协议原件身份变化：' + str(path))
        sources[name] = dict(path=path.as_posix(), size=path.stat().st_size, sha256=sha)
    ranges = [
        ('save_encode_slots', 0x3b96358, 8, False),
        ('save_decode_slots', 0x3b96bec, 8, False),
        ('save_request_encode_case', 0x3b9604c, 0x35, True),
        ('save_response_encode_case', 0x3b9602f, 0x1d, True),
        ('save_request_decode_case', 0x3b964c5, 0x3a, True),
        ('save_response_decode_case', 0x3b964ff, 0x25, True),
        ('save_plane_group_encoder', 0x3912690, 0x95, True),
        ('save_plane_group_decoder', 0x3912730, 0xe5, True),
        ('save_plane_record_encoder', 0x39123a0, 0xa3, True),
        ('save_plane_record_decoder', 0x3912450, 0x111, True),
        ('save_instance_record_encoder', 0x3912230, 0x49, True),
        ('save_instance_record_decoder', 0x38f4dd0, 0x7e, True),
        ('save_rid_group_encoder', 0x3912930, 0xa7, True),
        ('save_rid_group_decoder', 0x39129e0, 0xde, True),
        ('save_response_ret_decoder', 0x38f24d0, 0x61, True),
        ('save_instance_field_printer', 0x3912280, 0x83, True),
        ('save_plane_field_printer', 0x3912570, 0x11a, True),
        ('save_plane_group_field_printer', 0x3912820, 0x10b, True),
        ('save_rid_field_printer', 0x3912310, 0x82, True),
        ('save_rid_group_field_printer', 0x3912ac0, 0x108, True),
        ('save_write32', 0x38e81a0, 95, True),
        ('save_write64', 0x38e8200, 170, True),
        ('save_read64', 0x38e8430, 148, True),
    ]
    evidence = [evidence_range(name, va, size, name, code)
                for name, va, size, code in ranges]
    for row in evidence:
        if 'instructions' in row and sum(len(bytes.fromhex(i['bytes']))
                                        for i in row['instructions']) != row['size']:
            raise ValueError('蓝图保存协议指令区间不完整：' + row['id'])
    labels = {}
    for name, va in [('iInst_id', 0x57b2c38), ('bFlag', 0x57b2c48),
                     ('iPlane_id', 0x57b2ad0), ('iNum', 0x57af2d8),
                     ('astData', 0x57af8f8), ('iSave_num', 0x57b2ae0),
                     ('astSave_info', 0x57b2af0), ('bType', 0x57b0498),
                     ('ullRid', 0x57b2c50)]:
        text = '[' + name + ']'
        raw = native.rd(va, len(text) + 1)
        if raw != text.encode('ascii') + bytes([0]):
            raise ValueError('蓝图保存字段打印器字符串不符：' + name)
        row = evidence_range('save_field_' + name, va, len(raw), text, False)
        evidence.append(row)
        labels[name] = dict(va=hex(va), evidence=row['id'])
    return dict(
        authority='历史原代码生成编解码器与当前PE字段字符串；只读静态证据，未执行目标。',
        sources=sources, native_evidence=evidence, field_labels=labels,
        upstream_reference_reconciliation=dict(
            path=(HERE / 'cloud_mechanism_runtime_evidence.json').as_posix(),
            previous_sha256='fe50c768adbe26e5cb6b75252921cb1742336733b2c25378a2144aa624b87d38',
            current_sha256=hashlib.sha256((HERE / 'cloud_mechanism_runtime_evidence.json').read_bytes()).hexdigest(),
            reason='旧JSON对该来源的摘要落后于既有资源恢复；完整重建唯一差异为此引用摘要，保留旧值并只更新当前引用。'),
        routes=[dict(direction=direction, message_id=hex(mid), slot_va=hex(slot),
                     case_va=hex(native.IB + struct.unpack('<I', native.rd(slot, 4))[0]))
                for direction, mid, slot in [('encode', 0x345a, 0x3b96358),
                    ('encode', 0x345b, 0x3b9635c), ('decode', 0x345a, 0x3b96bec),
                    ('decode', 0x345b, 0x3b96bf0)]],
        shared_routes=dict(
            source='本JSON既有generated_wire_contract及evidence，不重复发包路径调查。',
            evidence_ids=['wire_encode_dispatch_entry', 'wire_group_encoder',
                'wire_encode_union_dispatch', 'wire_decode_dispatch_entry',
                'wire_group_decoder', 'wire_decode_union_dispatch'],
            selector_width=4, integer_byte_order='big'),
        request=dict(message_id='0x345a', selector='0x345a',
            first_group=dict(name='astData', count='iNum', count_width=4, count_range=[0, 2],
                native_offset=0, native_record_stride=0x1408,
                plane_record=dict(fields=[dict(name='iPlane_id', width=4),
                                         dict(name='iNum', width=4)],
                    count_range=[0, 1024], native_record_offset=8, native_record_stride=5,
                    items=[dict(name='iInst_id', width=4), dict(name='bFlag', width=1)])),
            second_group=dict(count='iSave_num', count_width=4, count_range=[0, 1024],
                name='astSave_info', native_offset=0x2814, native_record_offset=4,
                native_record_stride=9,
                items=[dict(name='bType', width=1), dict(name='ullRid', width=8)]),
            body_size_formula='8 + sum(8 + 5 * n for each plane) + 9 * iSave_num',
            body_size_range=[8, 19480], selector_plus_body_size_range=[12, 19484],
            native_capacity=0x4c18,
            length_boundary='0x4c18是本机容量，恰等于两数组取满时的最大body；实际body按计数变化，另有4字节selector，外层封装未计入。'),
        response=dict(message_id='0x345b', selector='0x345b',
            fields=[dict(name='iRet', width=4)], body_size=4, selector_plus_body_size=8,
            boundary='只确认数据保存返回码字段；不是16502完成或奖励响应。'),
        count_errors=dict(negative=-6, above_capacity=-7),
        relation_to_1753=dict(
            confirmed='原Lua SetFinish(1753)至保存入口的关联由callback_resolution.native_finish_contract归档。',
            actual_plane_id=None, actual_instance_entry=None, actual_flag=None,
            actual_rid_entries=None, actual_request_bytes=None, observed_response=None),
        implementation_boundary='字段宽度及容量不是运行值、服务器验证或任务持久化契约；不据此补造1753完成。',
        can_complete_16502=False, completion_lock_preserved=True,
        target_executed=False, production_modified=False)


class SaveBlueprintWireEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = blueprint_save_wire_evidence()

    def test_saved_wire_section_and_original_ranges(self):
        saved = json.loads((HERE / 'cloud_mechanism1753_client_evidence.json').read_bytes())
        self.assertEqual(saved['blueprint_save_wire_contract'], self.evidence)
        for row in self.evidence['native_evidence']:
            with Path(self.evidence['sources'][row['source']]['path']).open('rb') as stream:
                stream.seek(row['source_offset'])
                raw = stream.read(row['size'])
            self.assertEqual(raw.hex(), row['bytes'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])

    def test_selector_routes_and_counted_record_widths(self):
        self.assertEqual([r['case_va'] for r in self.evidence['routes']],
            ['0x3b9604c', '0x3b9602f', '0x3b964c5', '0x3b964ff'])
        rows = {r['id']: r for r in self.evidence['native_evidence']}
        for key, instruction in [
            ('save_plane_group_encoder', 'cmp eax, 2'),
            ('save_plane_group_decoder', 'cmp eax, 2'),
            ('save_plane_record_encoder', 'cmp eax, 0x400'),
            ('save_plane_record_decoder', 'cmp eax, 0x400'),
            ('save_rid_group_encoder', 'cmp eax, 0x400'),
            ('save_rid_group_decoder', 'cmp eax, 0x400')]:
            self.assertIn(instruction, [r['instruction'].strip() for r in rows[key]['instructions']])
        self.assertIn('call 0x38e81a0', [r['instruction'].strip()
            for r in rows['save_instance_record_encoder']['instructions']])
        self.assertIn('call 0x38e8200', [r['instruction'].strip()
            for r in rows['save_rid_group_encoder']['instructions']])
        request = self.evidence['request']
        self.assertEqual(8 + 2 * (8 + 5 * 1024) + 9 * 1024, request['body_size_range'][1])
        self.assertEqual(request['body_size_range'][1], request['native_capacity'])
        self.assertEqual(request['selector_plus_body_size_range'], [12, 19484])
        self.assertEqual(self.evidence['response']['body_size'], 4)

    def test_wire_fields_do_not_supply_runtime_success(self):
        for value in self.evidence['relation_to_1753'].values():
            if not isinstance(value, str):
                self.assertIsNone(value)
        self.assertFalse(self.evidence['can_complete_16502'])
        self.assertTrue(self.evidence['completion_lock_preserved'])
        self.assertFalse(self.evidence['target_executed'])
        self.assertFalse(self.evidence['production_modified'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['dis', 'xref', 'function', 'write', 'verify'])
    parser.add_argument('selectors', nargs='*')
    args = parser.parse_args()
    if args.mode in ('write', 'verify'):
        path = HERE / 'cloud_mechanism1753_client_evidence.json'
        result = build_evidence()
        if args.mode == 'write':
            if path.exists():
                raise FileExistsError('输出已存在；先在任务备份目录保留后再显式移除，避免覆盖已有证据。')
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', 'utf-8')
        else:
            saved = json.loads(path.read_text('utf-8'))
            if saved != result:
                raise ValueError('保存证据与原字节重建结果不符')
        print(json.dumps(dict(mode=args.mode, path=path.as_posix(),
                              native_ranges=len(result['evidence']),
                              table_carriers=len(result['original_table_carriers']),
                              can_complete_16502=False), ensure_ascii=False))
    elif args.mode == 'xref':
        print(json.dumps(reference_candidates({int(v, 0) for v in args.selectors}), indent=2))
    elif args.mode == 'function':
        for value in args.selectors:
            address = int(value, 0)
            print(value, containing(address))
    else:
        for value in args.selectors:
            address, size = (int(v, 0) for v in value.split(':'))
            native.dis(address, size)


if __name__ == '__main__':
    main()
