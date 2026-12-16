"""Pure instruction walk of constant opcode dispatcher, stopping before leaf call."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_REG,X86_OP_IMM,X86_OP_MEM
def resolve(mid,mode=3):
 regs={'rcx':0,'rdx':mid,'r8':0,'r9':mode};cmp=(0,0,64)
 def root(n):return 'r'+n[1:] if n.startswith('e') else n[:-1] if n.endswith('d') and n.startswith('r') else n
 def get(n):return regs.get(root(n),0)&(0xffffffff if n.startswith('e') or n.endswith('d') else 0xffffffffffffffff)
 def put(n,v):regs[root(n)]=v&(0xffffffff if n.startswith('e') or n.endswith('d') else 0xffffffffffffffff)
 def read(op,ins,addr=False):
  if op.type==X86_OP_REG:return get(ins.reg_name(op.reg))
  if op.type==X86_OP_IMM:return op.imm
  if op.type==X86_OP_MEM:
   a=op.mem.disp
   if op.mem.base:a+=ins.address+ins.size if ins.reg_name(op.mem.base)=='rip' else get(ins.reg_name(op.mem.base))
   if op.mem.index:a+=get(ins.reg_name(op.mem.index))*op.mem.scale
   return a if addr else int.from_bytes(m.rd(a,op.size),'little')
  raise ValueError('operand')
 at=0x3c32070
 for _ in range(250):
  ins=next(m.MD.disasm(m.rd(at,15),at,count=1));ops=ins.operands;s=ins.mnemonic;at+=ins.size
  if s=='call':return ins.address,read(ops[0],ins)
  if s in ('push','nop') or ops and ops[0].type==X86_OP_MEM and s=='mov':continue
  if s=='cmp':cmp=(read(ops[0],ins),read(ops[1],ins),ops[0].size*8)
  elif s in ('mov','movzx','movsxd','lea'):
   v=read(ops[1],ins,s=='lea')
   if s=='movsxd':v=v-(1<<32) if v&(1<<31) else v
   put(ins.reg_name(ops[0].reg),v)
  elif s in ('add','sub','xor'):
   n=ins.reg_name(ops[0].reg);b=read(ops[1],ins);a=get(n);put(n,a+b if s=='add' else a-b if s=='sub' else a^b)
  elif s=='jmp':at=read(ops[0],ins)
  elif s in ('jg','je','ja','jbe','jle','jb','jne','jae','jl','cmovne'):
   a,b,w=cmp;mask=(1<<w)-1;a&=mask;b&=mask;sa=a-(1<<w) if a>>(w-1) else a;sb=b-(1<<w) if b>>(w-1) else b
   take={'jg':sa>sb,'je':a==b,'ja':a>b,'jbe':a<=b,'jle':sa<=sb,'jb':a<b,'jne':a!=b,'jae':a>=b,'jl':sa<sb,'cmovne':a!=b}[s]
   if take:
    if s=='cmovne':put(ins.reg_name(ops[0].reg),read(ops[1],ins))
    else:at=read(ops[0],ins)
  else:raise ValueError(f'{ins.address:x} {s} {ins.op_str}')
 raise ValueError('step limit')
if __name__=='__main__':
 for mid in map(lambda s:int(s,0),sys.argv[1:]):
  call,leaf=resolve(mid);print(hex(mid),'call',hex(call),'codec',hex(leaf));m.dis(leaf,0x90)
