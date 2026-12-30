"""Evaluate pure opcode-name dispatch offline, never execute target code."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'protocol'))
from inspect_native import m
from capstone.x86 import X86_OP_REG,X86_OP_IMM,X86_OP_MEM
cache={}
def name(mid,pc=0x3d1f0b0,route=False):
 regs={'rax':0,'rcx':mid if not route else 0,'rdx':mid if route else 0,'r9':3,'r8':0,'rsp':0x100000};left=right=0
 def reg(n):return 'r'+n[1:] if n and n.startswith('e') else n[:-1] if n and n.startswith('r') and n.endswith('d') else n
 def get(o,ins):
  if o.type==X86_OP_IMM:return o.imm
  if o.type==X86_OP_REG:return regs.get(reg(ins.reg_name(o.reg)),0)
  if o.type==X86_OP_MEM:
   p=o.mem;return int.from_bytes(m.rd((pc+ins.size if ins.reg_name(p.base)=='rip' else regs.get(reg(ins.reg_name(p.base)),0))+regs.get(reg(ins.reg_name(p.index)),0)*p.scale+p.disp,o.size),'little')
  raise ValueError(o)
 for _ in range(100):
  if pc not in cache:cache[pc]=next(m.MD.disasm(m.rd(pc,15),pc))
  ins=cache[pc];ops=ins.operands;mn=ins.mnemonic;dest=None;v=None;nextpc=pc+ins.size
  if mn=='ret':return None if route else m.string(regs['rax'])
  if mn=='call' and route:return get(ops[0],ins)
  if mn in ('mov','movzx','movsxd'):dest=ops[0];v=get(ops[1],ins)
  elif mn=='lea':
   dest=ops[0];p=ops[1].mem;v=(pc+ins.size if ins.reg_name(p.base)=='rip' else regs.get(reg(ins.reg_name(p.base)),0))+regs.get(reg(ins.reg_name(p.index)),0)*p.scale+p.disp
  elif mn in ('add','sub','and','xor'):
   dest=ops[0];a=get(dest,ins);b=get(ops[1],ins);v=a+b if mn=='add' else a-b if mn=='sub' else a^b if mn=='xor' else a&b
  elif mn=='cmp':left=get(ops[0],ins)&0xffffffff;right=get(ops[1],ins)&0xffffffff
  elif mn=='test':left=get(ops[0],ins)&get(ops[1],ins);right=0
  elif mn in ('push','pop','nop'):pass
  elif mn.startswith('j'):
   signed=lambda x:x-(1<<32) if x&(1<<31) else x
   take={'jmp':True,'je':left==right,'jne':left!=right,'jg':signed(left)>signed(right),'jl':signed(left)<signed(right),'jge':signed(left)>=signed(right),'jle':signed(left)<=signed(right),'ja':left>right,'jb':left<right,'jae':left>=right,'jbe':left<=right}.get(mn)
   if take is None:raise ValueError(mn)
   if take:nextpc=get(ops[0],ins)
  else:raise ValueError((hex(pc),mn))
  if dest is not None and dest.type==X86_OP_REG:
   regs[reg(ins.reg_name(dest.reg))]=v&((1<<(dest.size*8))-1)
  pc=nextpc
 raise ValueError('step bound')
if __name__=='__main__':
 rows=[]
 for mid in range(1,0x9000):
  label=name(mid)
  if label and any(w in label for w in ('LINGSHI','CHESS')):rows.append(dict(mid=mid,hex=hex(mid),name=label))
 (Path(__file__).parent/'all_opcodes.json').write_text(json.dumps(rows,indent=2))
 print(json.dumps(rows,indent=2))
