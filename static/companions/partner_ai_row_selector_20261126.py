"""从原FightAI表的具体取行接口追调用者，只读保留代码。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

from partner_effect_source_recovery_20261126 import Native, DUMP, EXE

STEM = Path(__file__).with_suffix('')
# 入口由原表归并调用确认，末端逐条解码至唯一ret；两段均无跳转。
LEAVES = {0x781600: 0x1a, 0x7815d0: 0x24}


def references(native, targets):
    patterns = [(re.compile(b'['+re.escape(bytes([0xe8, 0xe9]))+b']....', re.S), 5),
                (re.compile(b'[HL]['+re.escape(bytes([0x8d, 0x8b]))+b']['+
                            re.escape(bytes([5, 13, 21, 29, 37, 45, 53, 61]))+b']....', re.S), 7)]
    hits = []
    for region in native.regions:
        for pattern, width in patterns:
            for match in pattern.finditer(native.dump, region['off'], region['off']+region['size']):
                at = match.start()
                va = region['va']+at-region['off']
                target = va+width+struct.unpack_from('<i', native.dump, at+width-4)[0]
                if target not in targets:
                    continue
                try:
                    start, end = native.owner(va)
                except ValueError:
                    hits.append(dict(va=hex(va), target=hex(target), aligned=False,
                                     reason='No unwind owner; not adopted as code evidence'))
                    continue
                instructions = native.instructions(start, end)
                hit = next((i for i in instructions if i.address == va and i.size == width), None)
                hits.append(dict(va=hex(va), target=hex(target), owner=[hex(start), hex(end)],
                                 aligned=hit is not None,
                                 instruction=None if hit is None else f'{hit.mnemonic} {hit.op_str}'))
    return hits


def identity(path):
    with path.open('rb') as stream:
        return dict(path=str(path), bytes=path.stat().st_size,
                    sha256=hashlib.file_digest(stream, 'sha256').hexdigest())


def verify(native):
    entries = (0x4945f50, 0x4945290, 0x9f90d0, 0x4945db0, 0x49450f0,
               0x9fffb0, 0xa058e0, 0xa00cf0, 0xa0f370, 0xa0f200, 0x786ef0)
    spans = [native.span('owner_'+hex(a), a, b)
             for a, b in (native.owner(va) for va in entries)]
    spans += [native.span('shared_stride_'+hex(a), a, a+length) for a, length in LEAVES.items()]
    data = []
    name = b'.?AV?$ContainerHelper@V?$vector@UstFightAI@@Vallocator@EAStlCustomAllocator@@@eastl@@@@'
    for label, va, size in (('row_helper_type_descriptor', 0x645b510, 17+len(name)),
                            ('row_helper_COL', 0x5a63248, 24),
                            ('row_helper_vtable_pointer', 0x538c178, 120)):
        raw = native.rd(va, size)
        _, path, off = native.location(va, size)
        data.append(dict(label=label, va=hex(va), carrier=str(path), file_offset=off,
                         bytes=size, raw_hex=raw.hex(), sha256=hashlib.sha256(raw).hexdigest()))
    assert native.rd(0x645b520, len(name)+1) == name+bytes([0])
    col = native.rd(0x5a63248, 24)
    def check_col(raw):
        signature, offset, cd, type_rva, hierarchy_rva, self_rva = struct.unpack('<6I', raw)
        assert signature == 1 and offset == 0 and cd == 0
        assert native.ib+type_rva == 0x645b510
        assert native.ib+self_rva == 0x5a63248
        return hierarchy_rva
    check_col(col)
    assert struct.unpack('<Q', native.rd(0x538c178, 8))[0] == 0x5a63248
    vtable = struct.unpack('<14Q', native.rd(0x538c180, 112))
    assert vtable[3] == 0x786ef0 and vtable[6] == 0xa0f200
    lea = next(i for i in native.instructions(*native.owner(0xa0f370)) if i.address == 0xa0f388)
    assert lea.mnemonic == 'lea' and lea.address+lea.size+lea.operands[1].mem.disp == 0x538c180
    anchors = {0x4946000: '4883c078', 0x4946746: '4883c038',
               0x494679a: 'e891a60bfc', 0x49468b9: '4883c050',
               0x494690d: 'e85ea60bfc', 0x78160d: '486bc068',
               0x4945f1f: 'e8dcb6e3fb', 0x4945f30: 'e87ba00bfc',
               0x494525f: 'e89cc3e3fb', 0x4945270: 'e83bad0bfc'}
    for va, expected in anchors.items():
        assert native.rd(va, len(bytes.fromhex(expected))).hex() == expected, hex(va)
        assert any(int(line.split()[0], 16) == va for span in spans for line in span['instructions'])
    typed_refs = references(native, {0x9fffb0, 0xa0f370, 0x52189e0, 0x5218a10})
    assert all(r['aligned'] for r in typed_refs)
    assert {r['va'] for r in typed_refs if r['target'] == '0x9fffb0'} == {
        '0xa0f231', '0x4945270', '0x4945f30'}
    changed = bytearray(col)
    struct.pack_into('<I', changed, 12, 0x645b9a0-native.ib)
    try:
        check_col(changed)
    except AssertionError:
        negative_rejected = True
    else:
        raise AssertionError('A condition-vector type was accepted as the FightAI-row type')
    check_col(col)
    for item in [*spans, *data]:
        with Path(item['carrier']).open('rb') as stream:
            stream.seek(item['file_offset'])
            raw = stream.read(item['bytes'])
        assert raw.hex() == item['raw_hex'] and hashlib.sha256(raw).hexdigest() == item['sha256']
    result = dict(
        scope='Original FightAI row metadata and typed storage boundaries; no live process or AI evaluation',
        sources=[identity(DUMP), identity(EXE)], code_ranges=spans, data_ranges=data,
        typed_references=typed_refs, instruction_anchors={hex(k): v for k,v in anchors.items()},
        verification=dict(code_ranges=len(spans), code_bytes=sum(s['bytes'] for s in spans),
            data_ranges=len(data), byte_ranges_verified=True, complete_range_decodes=True,
            wrong_type_binding_rejected=negative_rejected, original_binding_restored=True,
            proven_condition_predicates=0),
        observed=[
            'FightAITable registers m_vecFightAI at +0x78; stFightAI has astStates+0x38 and astMsgMap+0x50.',
            'StandByAITable registers the same stFightAI element shape and shares its vector-copy path.',
            'The original row-vector ContainerHelper RTTI binds vtable 0x538c180; slot+0x18 is 0x786ef0 and slot+0x30 is 0xa0f200.',
            '0xa00cf0 creates this typed helper through 0xa0f370; 0xa0f200 appends a default row and returns its address.',
            'The shared 0x781600 getter returns begin+unsigned32(index)*0x68, without reading any row field or checking end.',
            'Typed append 0x9fffb0 has three checked direct callers: reflective default append and the FightAI/StandByAI table-merge functions.'],
        next_step='Need a new original FightAI row-selection/runtime alias reaching astStates and a condition predicate; shared getter or reflection outputs alone are insufficient.',
        limits=['References cover saved direct E8/E9 and selected RIP forms, not every indirect or inlined access.',
                'Disk RTTI metadata and historical code are separate carriers; no claim of current live byte identity.',
                'The row helper may be generic in machine code; do not assign business meaning from the stride alone.'])
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = [
        '原FightAI取行路径补查（2026-11-26）',
        '结论：恢复了stFightAI行与容器的确切类型来源，尚未找到条件求值入口，不新增生产AI语义。',
        '',
        'FightAITable登记m_vecFightAI于+78，stFightAI的astStates位于+38、astMsgMap位于+50；均为十六进制偏移。',
        '0x4945f50和0x4945290分别登记FightAITable及StandByAITable，两者共用同一行结构，不能把共享结构当作战斗分派。',
        '原行容器RTTI经COL/self/type核验绑定0x538c180；+18=0x786ef0，+30=0xa0f200。',
        '0xa00cf0经0xa0f370建立该helper；0xa0f200追加默认行后返回地址，属于可写反射，不是条件真假。',
        '0x781600实际仅返回begin+unsigned32(index)*68，不检查end、不读行内容；其代码被多种相同大小元素共用。',
        '0x9fffb0三个已对齐E8调用来自反射默认追加、FightAI归并和StandByAI归并；未出现原条件谓词消费。',
        '',
        '验证：'+json.dumps(result['verification'], ensure_ascii=False),
        'COL故意改绑条件向量type的内存副本被拒绝，恢复原始字节后通过；代码/数据均按原文件偏移重读及SHA复核。',
        '最小剩余仍是从实际FightAI行到astStates及stAIConditionItem求值器的调用/别名边；不能沿共享68步长任意扩展。',
        '仅新增partner_ai_row_selector_20261126前缀；未启动游戏、服务、GM、Ghidra，未改生产AI，也未把本检查计入功能回归。',
        '初探未认定781600具有unwind，后续逐条解码至唯一ret补齐叶函数；任意长度截片失败未纳入最终证据。',
    ]
    STEM.with_suffix('.txt').write_text(chr(10).join(lines)+chr(10), encoding='utf-8')
    print(json.dumps(result['verification'], ensure_ascii=False))


def main():
    sys.stdout.reconfigure(line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--functions', nargs='*', type=lambda v: int(v, 0))
    parser.add_argument('--leaf', nargs=2, type=lambda v: int(v, 0))
    parser.add_argument('--refs', nargs='*', type=lambda v: int(v, 0))
    parser.add_argument('--label', default='probe')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    native = Native()
    try:
        if args.verify:
            verify(native)
            return
        spans = []
        for va in args.functions or []:
            a, b = (va, va+LEAVES[va]) if va in LEAVES else native.owner(va)
            spans.append(native.span('owner_'+hex(a), a, b))
        if args.leaf:
            a, b = args.leaf
            spans.append(native.span('explicit_range', a, b))
        refs = references(native, set(args.refs or [])) if args.refs else []
        output = STEM.with_name(STEM.name+'_'+args.label+'.json')
        output.write_text(json.dumps(dict(
            scope='Historical saved code and disk metadata; no target execution',
            sources=[identity(DUMP), identity(EXE)], spans=spans, references=refs),
            ensure_ascii=False, indent=2), encoding='utf-8')
        print('EVIDENCE', str(output))
        for span in spans:
            print('FUNCTION', span['va'], span['end'])
            if span['bytes'] <= 1000:
                for row in span['instructions']:
                    print(row)
            else:
                print('BYTES', span['bytes'], 'STRINGS',
                      [(s['instruction'], s['text']) for s in span['rip_strings']])
        for hit in refs:
            print('REF', json.dumps(hit))
    finally:
        native.close()


if __name__ == '__main__':
    main()
