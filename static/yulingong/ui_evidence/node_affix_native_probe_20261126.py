from pathlib import Path
import hashlib, json, struct
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_GRP_JUMP
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
REPO = ROOT.parents[1]
IMAGE_PATH = ROOT / 'tmp/ylg_runtime_image.bin'
IMAGE_META_PATH = ROOT / 'tmp/ylg_runtime_image.json'
DUMP_PATH = REPO / 'analysis/protect/out/client_text_nr2.bin'
MAP_PATH = DUMP_PATH.with_suffix('.map.json')
EXE_PATH = REPO / 'XVersion/WuXia_Client_dx12.exe'
OUT_PATH = HERE.with_name('node_affix_refresh_disassembly_20261126.txt')
TARGET_VA = 0x31bbe30  # 候选 VA 来自既有节点构造证据；不由全镜像 VA-base 推导
KNOWN_IMAGE_FILEOFF = 0x2dbbe30  # 既有桥接报告标记的构造器字节位置
FIELD_NAMES = {'refreshNeedItemCount', 'refreshCurItemCount', 'refreshItemName', 'refreshItemIcon', 'iQuality', 'AffixNum', 'iImprintCost'}
TABLE_NAMES = {'YulingongCommTable', 'YulingongMapQualityTable'}

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def mapped_read(dump, mapping, va, size):
    for region in mapping['regions']:
        base, off, span = int(region['va']), int(region['off']), int(region['size'])
        delta = va - base
        if 0 <= delta and delta + size <= span:
            return dump[off + delta:off + delta + size]
    rva = va - int(mapping['base'])
    if rva >= 0:
        for section in PE.sections:
            delta = rva - section.VirtualAddress
            if 0 <= delta and delta + size <= section.SizeOfRawData:
                return PE.get_data(rva, size)
    return b''

def ascii_string(dump, mapping, va):
    raw = mapped_read(dump, mapping, va, 160).split(b'\0')[0]
    if len(raw) >= 2 and all(32 <= b < 127 for b in raw):
        return raw.decode('ascii')
    return ''

image_meta = json.loads(IMAGE_META_PATH.read_text(encoding='utf-8'))
image = IMAGE_PATH.read_bytes()
assert len(image) == image_meta['length']
assert hashlib.sha256(image).hexdigest() == image_meta['image_sha256']
dump = DUMP_PATH.read_bytes()
mapping = json.loads(MAP_PATH.read_text(encoding='utf-8'))
PE = pefile.PE(str(EXE_PATH), fast_load=False)
image_base = PE.OPTIONAL_HEADER.ImageBase
assert image_base == 0x400000
rva = TARGET_VA - image_base
entries = [e for e in PE.DIRECTORY_ENTRY_EXCEPTION if e.struct.BeginAddress == rva]
assert len(entries) == 1, [(hex(e.struct.BeginAddress), hex(e.struct.EndAddress)) for e in entries[:5]]
entry = entries[0].struct
start_va, end_va = image_base + entry.BeginAddress, image_base + entry.EndAddress
assert start_va == TARGET_VA and end_va > start_va
code = mapped_read(dump, mapping, start_va, end_va - start_va)
assert len(code) == end_va - start_va, (hex(start_va), hex(end_va), len(code))
old_code = image[KNOWN_IMAGE_FILEOFF:KNOWN_IMAGE_FILEOFF + len(code)]
assert len(old_code) == len(code)
prefix_match = 0
for a, b in zip(code, old_code):
    if a != b:
        break
    prefix_match += 1
assert prefix_match >= 32, prefix_match
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
insns = list(md.disasm(code, start_va))
assert insns and insns[0].address == start_va
assert insns[-1].address + insns[-1].size == end_va
boundaries = {i.address for i in insns}
branch_errors = []
for i in insns:
    if i.group(CS_GRP_JUMP) and i.operands and i.operands[0].type == X86_OP_IMM:
        target = i.operands[0].imm
        if start_va <= target < end_va and target not in boundaries:
            branch_errors.append((i.address, target))
assert not branch_errors, branch_errors

lines = [
    '详情构造器定向离线反汇编；不是运行时跟踪或服务端执行证据。',
    f'目标 VA: {start_va:#x}..{end_va:#x}（边界来自当前 PE .pdata，唯一匹配）',
    f'当前 PE: {EXE_PATH.name}; sha256={sha(EXE_PATH)}; ImageBase={image_base:#x}; timestamp={PE.FILE_HEADER.TimeDateStamp:#x}',
    f'当前 PE function RVA: {entry.BeginAddress:#x}..{entry.EndAddress:#x}; unwind={entry.UnwindData:#x}',
    f'当前 PE .text dump map: {MAP_PATH}; dump sha256={sha(DUMP_PATH)}',
    f'历史混合镜像: {IMAGE_PATH}; sha256={image_meta["image_sha256"]}; profile={image_meta["profile"]}',
    f'既有报告字节锚点 image fileoff={KNOWN_IMAGE_FILEOFF:#x}; 与按 VA map 读取的 dump 函数前缀逐字节相同={prefix_match} bytes；全函数相同字节数={sum(a == b for a, b in zip(code, old_code))}/{len(code)}。',
    f'边界校验: {len(insns)} 条指令；函数内直接跳转目标均落在已解码指令边界；不把当前 PE 边界描述成历史镜像原始边界。',
    '', '完整函数反汇编（当前 PE .pdata 界限，指令字节来自已有离线 runtime dump）：'
]
refs = []
for idx, i in enumerate(insns):
    notes = []
    if i.mnemonic == 'lea' and len(i.operands) == 2 and i.operands[1].type == X86_OP_MEM and i.operands[1].mem.base == X86_REG_RIP:
        target = i.address + i.size + i.operands[1].mem.disp
        string = ascii_string(dump, mapping, target)
        if string:
            notes.append(f'rip_target={target:#x} {string!r}')
        if string in FIELD_NAMES | TABLE_NAMES:
            refs.append((idx, string, target))
    lines.append(f'{i.address:#010x} {i.bytes.hex():24s} {i.mnemonic:8s} {i.op_str}' + ((' ; ' + '; '.join(notes)) if notes else ''))
lines.extend(['', '字段/表名 RIP-LEA 的指令前后片段（便于核对目标槽与写入值来源）：'])
for idx, name, target in refs:
    lines.append(f'--- {name} target={target:#x} at {insns[idx].address:#x} ---')
    for j in range(max(0, idx - 12), min(len(insns), idx + 10)):
        i = insns[j]
        lines.append(f'{i.address:#010x} {i.bytes.hex():24s} {i.mnemonic:8s} {i.op_str}')
OUT_PATH.write_text('\n'.join(lines) + '\n', encoding='utf-8')

print(json.dumps({
    'function_va': [hex(start_va), hex(end_va)],
    'function_rva': [hex(entry.BeginAddress), hex(entry.EndAddress)],
    'unwind_rva': hex(entry.UnwindData),
    'instructions': len(insns),
    'branch_errors': len(branch_errors),
    'historical_prefix_match_bytes': prefix_match,
    'whole_function_equal_bytes': sum(a == b for a, b in zip(code, old_code)),
    'whole_function_size': len(code),
    'references': [{'field_or_table': name, 'site': hex(insns[idx].address), 'target': hex(target)} for idx, name, target in refs],
    'disassembly': str(OUT_PATH),
    'image_sha256': image_meta['image_sha256'],
    'dump_sha256': sha(DUMP_PATH),
    'exe_sha256': sha(EXE_PATH)
}, ensure_ascii=False, indent=2))
