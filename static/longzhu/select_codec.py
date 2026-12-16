"""Interpret only native pure branch/table dispatch to first codec call."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_REG,X86_OP_IMM,X86_OP_MEM,X86_REG_RIP

def select(mid,start=0x3c32070):
    registers={'rdx':mid,'r9':0x358};comparison=(0,0,64)
    def root(name):
        return 'r'+name[1:] if name.startswith('e') else name[:-1] if name.endswith('d') and name.startswith('r') else name
    def get(name):return registers.get(root(name),0)&((1<<32)-1 if name.startswith('e') or name.endswith('d') else (1<<64)-1)
    def put(name,value):registers[root(name)]=value&((1<<32)-1 if name.startswith('e') or name.endswith('d') else (1<<64)-1)
    def read(operand,instruction,address=False):
        if operand.type==X86_OP_IMM:return operand.imm
        if operand.type==X86_OP_REG:return get(instruction.reg_name(operand.reg))
        if operand.type==X86_OP_MEM:
            value=operand.mem.disp
            if operand.mem.base:value+=instruction.address+instruction.size if operand.mem.base==X86_REG_RIP else get(instruction.reg_name(operand.mem.base))
            if operand.mem.index:value+=get(instruction.reg_name(operand.mem.index))*operand.mem.scale
            return value if address else int.from_bytes(m.rd(value,operand.size),'little')
        raise ValueError('unsupported operand')
    pc=start
    for _ in range(1500):
        instruction=next(m.MD.disasm(m.rd(pc,15),pc,count=1));op=instruction.operands;name=instruction.mnemonic
        pc+=instruction.size
        if name=='call':return instruction.address,read(op[0],instruction)
        if name in ('push','pop','nop'):continue
        if name=='cmp':comparison=read(op[0],instruction),read(op[1],instruction),op[0].size*8
        elif name in ('mov','movzx','movsxd','lea'):
            if op[0].type==X86_OP_MEM:continue
            value=read(op[1],instruction,name=='lea')
            if name=='movsxd' and value&(1<<31):value-=1<<32
            put(instruction.reg_name(op[0].reg),value)
        elif name in ('cmovne','cmove','cmova'):
            a,b,_=comparison
            if (a!=b if name=='cmovne' else a>b if name=='cmova' else a==b):put(instruction.reg_name(op[0].reg),read(op[1],instruction))
        elif name in ('sub','add','xor'):
            reg=instruction.reg_name(op[0].reg)
            if reg=='rsp':continue
            value=read(op[1],instruction)
            put(reg, get(reg)^value if name=='xor' else get(reg)+(value if name=='add' else -value))
        elif name=='jmp':pc=read(op[0],instruction)
        elif name in ('jg','jge','je','ja','jae','jbe','jle','jb','jne','jl'):
            a,b,width=comparison;mask=(1<<width)-1;a&=mask;b&=mask
            sa=a-(1<<width) if a>>(width-1) else a;sb=b-(1<<width) if b>>(width-1) else b
            take={'jg':sa>sb,'jge':sa>=sb,'je':a==b,'ja':a>b,'jae':a>=b,'jbe':a<=b,'jle':sa<=sb,'jb':a<b,'jne':a!=b,'jl':sa<sb}[name]
            if take:pc=read(op[0],instruction)
        else:raise ValueError(f'{instruction.address:x} {name} {instruction.op_str}')
    raise ValueError('dispatch bound')

if __name__=='__main__':
    for mid in (0x3f0,0x3f1,0x56f,0x58d,0x597,0xdaf,0xcdc,0xce5,0xcef,0xcf0):
        print(hex(mid),[hex(x) for x in select(mid)])

