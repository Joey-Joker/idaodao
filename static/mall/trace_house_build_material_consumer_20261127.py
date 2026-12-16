"""仅重放已定位的房屋提交构造链；不扫描表、不执行客户端或修改存档。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

import capstone
import pefile

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT.parent.parent / 'XVersion/WuXia_Client_dx12.exe'
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')


def evidence():
    raw, code = CLIENT.read_bytes(), DUMP.read_bytes()
    layout = json.loads(MAP.read_bytes())
    if sha256(MAP.read_bytes()).hexdigest() != 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638':
        raise ValueError('历史代码映射与既有证据不一致')
    image = pefile.PE(data=raw, fast_load=True)
    base = image.OPTIONAL_HEADER.ImageBase
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    windows = [
        ('class_registration', 0x5eed50, 0x5eee77),
        ('panel_factory', 0x2329ce0, 0x2329d24),
        ('panel_constructor', 0x2329d80, 0x232a13d),
        ('panel_slot_bind_dispatch', 0x232a670, 0x232a691),
        ('movie_registration_window', 0x330a5b4, 0x330a5f7),
        ('request_dispatch', 0x232a6a0, 0x232b202),
        ('panel_material_slot_bind', 0x232be10, 0x232bffa),
        ('lucky_slot_method_6', 0x1930750, 0x1930811),
        ('lucky_slot_method_13', 0x1930820, 0x19308ea),
        ('guid_lookup_leaf_including_miss_return', 0x2477050, 0x24770cf),
    ]
    ranges = []
    for label, start, end in windows:
        region, = [r for r in layout['regions'] if r['va'] <= start and end <= r['va'] + r['size']]
        offset = region['off'] + start - region['va']
        chunk = code[offset:offset + end - start]
        instructions, strings = [], []
        for instruction in md.disasm(chunk, start):
            row = dict(address=hex(instruction.address), bytes=instruction.bytes.hex(),
                       mnemonic=instruction.mnemonic, operands=instruction.op_str)
            for op in instruction.operands:
                if op.type != capstone.x86.X86_OP_MEM or op.mem.base != capstone.x86.X86_REG_RIP:
                    continue
                target = instruction.address + instruction.size + op.mem.disp
                if not base <= target < base + image.OPTIONAL_HEADER.SizeOfImage:
                    continue
                disk_offset = image.get_offset_from_rva(target - base)
                text = raw[disk_offset:disk_offset + 160].split(bytes(1))[0]
                if not text or any(value < 32 or value > 126 for value in text):
                    continue
                strings.append(dict(instruction=hex(instruction.address), address=hex(target),
                                    file_offset=disk_offset, text=text.decode('ascii'),
                                    bytes_sha256=sha256(text + bytes(1)).hexdigest()))
            instructions.append(row)
        if not instructions or int(instructions[-1]['address'], 16) + len(bytes.fromhex(instructions[-1]['bytes'])) != end:
            raise ValueError(f'已选代码窗口未完整解码：{label}')
        ranges.append(dict(label=label, start=hex(start), end=hex(end), offset=offset,
                           length=len(chunk), sha256=sha256(chunk).hexdigest(),
                           instructions=instructions, string_refs=strings))
    metadata = []
    for label, address, length in [('panel_vtable', 0x55bea48, 76 * 8),
                                    ('lucky_slot_type_descriptor', 0x64e54f8, 48),
                                    ('lucky_slot_complete_object_locator', 0x5b28c28, 24),
                                    ('lucky_slot_vtable', 0x549ac10, 62 * 8)]:
        offset = image.get_offset_from_rva(address - base)
        chunk = raw[offset:offset + length]
        row = dict(label=label, address=hex(address), file_offset=offset, length=length,
                   sha256=sha256(chunk).hexdigest(), bytes=chunk.hex())
        if label.endswith('vtable'):
            row['methods'] = {str(i): hex(struct.unpack_from('<Q', chunk, i * 8)[0])
                              for i in range(length // 8)}
        metadata.append(row)
    report = dict(
        schema='house-build-material-client-consumer-trace-20261127-v1',
        scope='一次有界静态消费者追踪：只重放已定位的HouseBuildPanel和风水材料选择构造；未重新扫描原表。',
        provenance='历史客户端代码片段配合磁盘PE元数据及字符串；不是当前运行内存、动态调用记录或原服务端算法。',
        source_files=[dict(path=str(path), bytes=len(data), sha256=sha256(data).hexdigest())
                      for path, data in ((CLIENT, raw), (DUMP, code), (MAP, MAP.read_bytes()))],
        disassembler_version=capstone.__version__, ranges=ranges, pe_metadata=metadata,
        edges=[
            dict(at='0x5eede9', kind='factory_pointer_registration', target='0x2329ce0'),
            dict(at='0x2329d12', kind='direct_call', target='0x2329d80'),
            dict(at='0x2329db5', kind='constructor_vtable_assignment', target='0x55bea48'),
            dict(at='0x55bec68', kind='vtable_slot_68', target='0x232a6a0'),
            dict(at='0x232aa07', kind='action_name_reference', target='A2C_REQUEST_BUILD'),
            dict(at='0x232a68c', kind='direct_tail_jump_from_vtable_slot_70', target='0x232be10'),
            dict(at='0x232be65', kind='material_slot_path', target='%s.materialView.luckyItem.itemSlot'),
            dict(at='0x232aed6', kind='selected_guid_lookup_call', target='0x2477050'),
            dict(at='0x232afd1', kind='direct_send_call', opcode='0x6c57', target='0x1d4f150'),
            dict(at='0x232b042', kind='direct_send_call', opcode='0x6c59', target='0x1d4f150'),
        ],
        confirmed=[
            '0x330a5b4将QSUIHouseBuildPanel、HouseBuildPanel.swf和house_build_panel_area放入同一面板记录。',
            '0x232be10将材料槽绑定到%s.materialView.luckyItem.itemSlot，并在0x232bf8c写入槽类型0x2f。',
            'A2C_REQUEST_BUILD分支以所选槽+0x60中的GUID经0x2477050查物品，0x232aef9读取物品+0x20作为提交item_id；0x232af3c读取槽+0x78作为quantity。',
            '0x232ac19..0x232ac4b把85字节风水材料结构置零；有效选择仅覆盖use、item_id和quantity，标签数、16个标签、品质和值等级在这条路径保持零。',
            '阶段字段+0x13c小于1走0x6c57，否则走0x6c59；两个分支复制同一份风水材料选择结构。',
        ],
        implementable_contract=[
            '服务端必须保留并传递item_id和quantity；tags/quality/value_level为零是这条原请求构造路径的合法输出，不能要求客户端伪填品质或标签。',
            '材料品质、分类及库存数量须从服务端真实物品元数据与库存核验；礼包ID与实际575003/575004摆件继续区分。',
            '该证据不提供成功消费后应采用的风水概率，因此只能据此修正未来解析/校验契约，不能现在放开购买或提交扣料。',
        ],
        unresolved=[
            'QSHouseBuildLuckyItemSlot的0x2f槽类型已定位，但共享槽类型分发的材料接受规则尚未沿实际目标解析。',
            '这条请求构造链没有提供规则23/24或25/26的选择、优先级或数量阈值执行依据。',
            '原服务端跨轮权重累计、概率转移顺序、概率不足处理及最终随机抽取仍未定位。',
        ],
        stop_reason='有界追踪止于已证实的客户端选择构造和请求发送；没有把UI构造链冒称为原服务端概率消费者。',
        runtime_execution=False, production_sources_changed=False, role_saves_written=False,
    )
    return report


if __name__ == '__main__':
    if sys.argv[1:] != ['--report']:
        raise SystemExit('使用 --report 输出有界取证JSON；脚本只读原资源。')
    print(json.dumps(evidence(), ensure_ascii=False, indent=2))
