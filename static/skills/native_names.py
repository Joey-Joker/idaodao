"""Read-only interpreter for the native constant opcode-to-name decision tree.

Handles only the enumerated pure lookup instructions, never executes client code.
"""
from pathlib import Path
import sys,json
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_REG,X86_OP_IMM,X86_OP_MEM

@lru_cache(None)
def instruction(at):
    return next(m.MD.disasm(m.rd(at,15),at,count=1))

def lookup(mid):
    regs={'rcx':mid,'rdx':0,'rax':0}
    def root(name):return 'r'+name[1:] if name.startswith('e') else name
    def getreg(n):return regs.get(root(n),0)&(0xffffffff if n.startswith('e') else 0xffffffffffffffff)
    def setreg(n,v):regs[root(n)]=v&(0xffffffff if n.startswith('e') else 0xffffffffffffffff)
    def read(op,ins,address=False):
        if op.type==X86_OP_REG:return getreg(ins.reg_name(op.reg))
        if op.type==X86_OP_IMM:return op.imm
        if op.type==X86_OP_MEM:
            a=op.mem.disp
            if op.mem.base:a+=ins.address+ins.size if ins.reg_name(op.mem.base)=='rip' else getreg(ins.reg_name(op.mem.base))
            if op.mem.index:a+=getreg(ins.reg_name(op.mem.index))*op.mem.scale
            return a if address else int.from_bytes(m.rd(a,op.size),'little')
        raise ValueError('operand')
    at=0x3d1f0b0; cmp=(0,0,32)
    for _ in range(100):
        ins=instruction(at); ops=ins.operands; at+=ins.size; s=ins.mnemonic
        if s=='ret':return m.string(regs['rax'])
        if s=='cmp':cmp=(read(ops[0],ins),read(ops[1],ins),ops[0].size*8)
        elif s in ('mov','movzx','movsxd','lea'):
            v=read(ops[1],ins,s=='lea')
            if s=='movsxd':v=v-(1<<32) if v&(1<<31) else v
            setreg(ins.reg_name(ops[0].reg),v)
        elif s in ('add','sub'):
            n=ins.reg_name(ops[0].reg);setreg(n,getreg(n)+(1 if s=='add' else -1)*read(ops[1],ins))
        elif s=='jmp':at=read(ops[0],ins)
        elif s in ('jg','je','ja','jbe','jle','jb','jne'):
            a,b,w=cmp;mask=(1<<w)-1;a&=mask;b&=mask
            sa=a-(1<<w) if a>>(w-1) else a;sb=b-(1<<w) if b>>(w-1) else b
            take={'jg':sa>sb,'je':a==b,'ja':a>b,'jbe':a<=b,'jle':sa<=sb,'jb':a<b,'jne':a!=b}[s]
            if take:at=read(ops[0],ins)
        else:raise ValueError(f'{ins.address:x} {s} {ins.op_str}')
    raise ValueError('step limit')

if __name__=='__main__':
    names={hex(i):lookup(i) for i in range(1,0x1800)}
    names={k:v for k,v in names.items() if v!='UNKNOWN'}
    Path(__file__).with_name('native_message_names.json').write_text(json.dumps(names,indent=2),encoding='utf-8')
    print('\n'.join(f'{k} {v}' for k,v in names.items() if any(x in v for x in ('SKILL','SPELL','CAST'))))
