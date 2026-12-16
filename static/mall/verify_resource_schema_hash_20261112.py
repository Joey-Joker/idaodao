"""从保留原生指令读取奖励字段类型散列；仅解释静态数据，不执行目标。"""
from pathlib import Path
import hashlib
import json
import math
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as native
from capstone.x86 import X86_OP_MEM, X86_OP_IMM, X86_REG_RIP
from decode_common_reward_ptt_20261112 import FIELDS

HERE = Path(__file__).resolve().parent / 'medal_resources'


if __name__ == '__main__':
    # 原6ddd26..6ddeaf按元类型返回整数标记。
    instructions = [ins for ins in native.MD.disasm(native.rd(0x6ddd26, 0x18a), 0x6ddd26) if ins.mnemonic != 'nop']
    markers = {}
    for index, ins in enumerate(instructions[:-2]):
        if ins.mnemonic != 'lea' or ins.op_str.split(',')[0] != 'rcx':
            continue
        operand = ins.operands[1]
        if operand.type != X86_OP_MEM or operand.mem.base != X86_REG_RIP:
            continue
        compare, branch = instructions[index+1:index+3]
        if compare.mnemonic != 'cmp' or compare.op_str != 'rax, rcx' or branch.mnemonic != 'je':
            continue
        target = branch.operands[0].imm
        result = next(native.MD.disasm(native.rd(target, 5), target, count=1))
        assert result.mnemonic == 'mov' and result.op_str.split(',')[0] == 'eax'
        assert result.operands[1].type == X86_OP_IMM
        markers[ins.address + ins.size + operand.mem.disp] = result.operands[1].imm
    types = {}
    for name, vtable in [('int', 0x535f728), ('enum', 0x535dfd0),
                         ('qstring', 0x535e268), ('bool', 0x535ecc8)]:
        getter = struct.unpack('<Q', native.rd(vtable, 8))[0]
        code = native.rd(getter, 8)
        assert code[:3] == b'\x48\x8d\x05' and code[7] == 0xc3
        descriptor = getter + 7 + struct.unpack_from('<i', code, 3)[0]
        types[name] = dict(vtable=hex(vtable), getter=hex(getter), descriptor=hex(descriptor), marker=markers[descriptor])
    assert {name: row['marker'] for name, row in types.items()} == dict(int=61, enum=612, qstring=97, bool=613)
    fields = []
    for name, kind in FIELDS:
        if name in ('m_eFriendlyValueOpType', 'm_nScoreTypeArray'):
            type_name = 'enum'
        else:
            type_name = 'int' if kind in ('i32', 'vector') else kind
        fields.append(dict(name=name, type=type_name, marker=types[type_name]['marker']))
    value = math.prod(field['marker'] for field in fields) & 0x3fffffff
    assert value == 387521360
    iv = (str(value) + 'CommonRewardPttTable').encode('ascii')[:16]
    assert iv == b'387521360CommonR'
    proof = dict(schema='original-common-reward-schema-hash-v1', process_access=False,
                 target_execution=False, hash_function='0x6ddc40', iv_function='0x6ddeb0',
                 metadata_initializer='0x4ad27f0', types=types, fields=fields,
                 product_mask='0x3fffffff', schema_hash=value, iv_ascii=iv.decode('ascii'),
                 retained_code_sha256=hashlib.sha256(native.DUMP).hexdigest())
    (HERE/'common_reward_schema_hash_20261112.json').write_text(json.dumps(proof, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(schema_hash=value, iv=iv.decode('ascii'), native_type_markers=types)))
