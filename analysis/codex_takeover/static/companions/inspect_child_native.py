"""精简输出历史解密代码的字段名与序列化调用。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import current_listen_static as native
from capstone.x86 import X86_OP_MEM, X86_REG_RIP


def inspect(address, size):
    previous = []
    for ins in native.MD.disasm(native.rd(address, size), address):
        line = f'{ins.address:#x} {ins.mnemonic} {ins.op_str}'
        labels = []
        for op in ins.operands:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                text = native.string(ins.address + ins.size + op.mem.disp)
                if text and text.startswith('['):
                    labels.append(text)
        if labels or ins.mnemonic in ('call', 'ret'):
            print('\n'.join(previous[-3:] + [line + ' ' + ' '.join(labels)]))
        previous.append(line)


if __name__ == '__main__':
    inspect(int(sys.argv[1], 0), int(sys.argv[2], 0))
