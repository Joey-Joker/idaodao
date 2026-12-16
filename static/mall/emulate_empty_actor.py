"""Offline, bounded interpreter for generated packet decoders, never native execution.

Build a zero-optional profile by interpreting the actual decoder instructions.
The only synthesized changes are required C-string lengths (one terminal NUL).
Unknown instructions fail closed. Live decoder validation is still required.
"""
from pathlib import Path
import sys,struct,json
from functools import lru_cache
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as m
from capstone.x86 import X86_OP_REG,X86_OP_IMM,X86_OP_MEM
INPUT=0x1000000000;OUTPUT=0x2000000000;STACK=0x3000000000;STREAM=0x4000000000
class NeedString(Exception):pass
class CPU:
 def __init__(self,wire):
  self.reg={'rsp':STACK+0x80000,'rcx':OUTPUT,'rdx':STREAM};self.vec={};self.mem={};self.wire=wire;self.steps=0;self.calls=[];self.frames=[];self.reads=[];self.last_cmp=None;self.tail=[]
  self.write(STREAM,INPUT,8);self.write(STREAM+8,0,8);self.write(STREAM+16,len(wire),8)
  self.write(self.reg['rsp'],0,8)
 def addr(self,op,ins):
  a=op.mem.disp
  if op.mem.base:
   n=ins.reg_name(op.mem.base);a+=ins.address+ins.size if n=='rip' else self.get(n)
  if op.mem.index:a+=self.get(ins.reg_name(op.mem.index))*op.mem.scale
  return a&0xffffffffffffffff
 def bytes(self,a,n):
  if n==0:return b''
  if INPUT<=a<INPUT+len(self.wire):return bytes(self.wire[a-INPUT:a-INPUT+n])
  if 0x400000<=a<0x9000000:return m.rd(a,n)
  if not OUTPUT<=a<OUTPUT+0x200000 and not STACK<=a<STACK+0x100000 and not STREAM<=a<STREAM+24:raise ValueError(('read range',hex(a),n))
  return bytes(self.mem.get(a+i,0) for i in range(n))
 def read(self,a,n):return int.from_bytes(self.bytes(a,n),'little')
 def write(self,a,v,n):
  if not OUTPUT<=a<OUTPUT+0x200000 and not STACK<=a<STACK+0x100000 and not STREAM<=a<STREAM+24:raise ValueError(('write range',hex(a),n))
  b=(v&((1<<(n*8))-1)).to_bytes(n,'little')
  for i,x in enumerate(b):self.mem[a+i]=x
 def alias(self,n):
  aliases={'eax':('rax',32,0),'ax':('rax',16,0),'al':('rax',8,0),'ah':('rax',8,8),'ebx':('rbx',32,0),'bx':('rbx',16,0),'bl':('rbx',8,0),'bh':('rbx',8,8),'ecx':('rcx',32,0),'cx':('rcx',16,0),'cl':('rcx',8,0),'ch':('rcx',8,8),'edx':('rdx',32,0),'dx':('rdx',16,0),'dl':('rdx',8,0),'dh':('rdx',8,8)}
  if n in aliases:return aliases[n]
  for root in ['rsi','rdi','rbp','rsp']:
   if n=='e'+root[1:]:return root,32,0
   if n==root[1:]+'l':return root,8,0
   if n==root[1:]:return root,16,0
  if n.startswith('r') and n[-1] in 'dwb' and n[1:-1].isdigit():return n[:-1],{'d':32,'w':16,'b':8}[n[-1]],0
  return n,64,0
 def get(self,n):
  if n.startswith('xmm'):return self.vec.get(n,0)
  root,bits,shift=self.alias(n);return (self.reg.get(root,0)>>shift)&((1<<bits)-1)
 def put(self,n,v):
  if n.startswith('xmm'):self.vec[n]=v;return
  root,bits,shift=self.alias(n);v&=(1<<bits)-1
  if bits in (64,32):self.reg[root]=v
  else:self.reg[root]=(self.reg.get(root,0)&~(((1<<bits)-1)<<shift))|(v<<shift)
 def value(self,op,ins):
  if op.type==X86_OP_REG:return self.get(ins.reg_name(op.reg))
  if op.type==X86_OP_IMM:return op.imm
  if op.type==X86_OP_MEM:return self.read(self.addr(op,ins),op.size)
  raise ValueError('operand')
 def store(self,op,ins,v):
  if op.type==X86_OP_REG:self.put(ins.reg_name(op.reg),v)
  elif op.type==X86_OP_MEM:
   a=self.addr(op,ins);self.write(a,v,op.size)
  else:raise ValueError('destination')
 def flags(self,a,b,w,result=None):
  mask=(1<<w)-1;a&=mask;b&=mask;r=(a-b)&mask if result is None else result&mask
  self.f={'z':r==0,'s':bool(r&(1<<(w-1))),'c':a<b if result is None else False,'o':bool(((a^b)&(a^r))&(1<<(w-1))) if result is None else False}
  self.last_cmp=(a,b,w)
 def cond(self,c):
  f=self.f;return {'e':f['z'],'z':f['z'],'ne':not f['z'],'nz':not f['z'],'b':f['c'],'c':f['c'],'ae':not f['c'],'nb':not f['c'],'a':not f['c'] and not f['z'],'be':f['c'] or f['z'],'g':not f['z'] and f['s']==f['o'],'ge':f['s']==f['o'],'l':f['s']!=f['o'],'le':f['z'] or f['s']!=f['o'],'s':f['s'],'ns':not f['s'],'o':f['o'],'no':not f['o']}[c]
 def run(self,start):
  at=start;self.f={'z':False,'s':False,'c':False,'o':False}
  while at:
   self.steps+=1
   if self.steps>300000:raise ValueError('step limit')
   ins=instruction(at);ops=ins.operands;s=ins.mnemonic;at+=ins.size
   self.tail.append((hex(ins.address),s,ins.op_str,self.last_cmp));self.tail=self.tail[-50:]
   if s in ('mov','movzx','movsx','movsxd','movq','movd','movsd','movss','movups','movaps','movdqu','movdqa'):
    v=self.value(ops[1],ins)
    if s=='mov' and ops[0].type==X86_OP_REG and ins.reg_name(ops[0].reg)=='eax' and v==0xfffffffc and self.last_cmp and self.last_cmp[:2]==(0,1):raise NeedString(self.read(STREAM+8,8)-4)
    if s in ('movsx','movsxd') and v>>(ops[1].size*8-1):v-=1<<(ops[1].size*8)
    self.store(ops[0],ins,v)
   elif s=='lea':self.store(ops[0],ins,self.addr(ops[1],ins))
   elif s in ('cmp','test'):
    a,b=self.value(ops[0],ins),self.value(ops[1],ins);self.flags(a,b,ops[0].size*8,None if s=='cmp' else a&b)
   elif s in ('add','sub','xor','and','or','shl','shr','sar','imul'):
    dst=ops[0];a=self.value(ops[0] if len(ops)<3 else ops[1],ins);b=self.value(ops[1] if len(ops)<3 else ops[2],ins);w=dst.size*8
    if s=='sar' and a>>(w-1):a-=1<<w
    if s=='add':v=a+b
    elif s=='sub':v=a-b
    elif s=='xor':v=a^b
    elif s=='and':v=a&b
    elif s=='or':v=a|b
    elif s=='shl':v=a<<b
    elif s in ('shr','sar'):v=a>>b
    else:v=a*b
    self.store(dst,ins,v);self.flags(a,b,w,None if s=='sub' else v)
   elif s in ('inc','dec','neg','not'):
    a=self.value(ops[0],ins);v=a+1 if s=='inc' else a-1 if s=='dec' else -a if s=='neg' else ~a;self.store(ops[0],ins,v)
    if s!='not':self.flags(a,1,ops[0].size*8,v)
   elif s=='jmp':at=self.value(ops[0],ins)
   elif s.startswith('j'):
    if self.cond(s[1:]):
     target=self.value(ops[0],ins)
     # Generated C-string decoder rejects length zero. Supply its mandatory NUL.
     if s=='jb' and self.last_cmp and self.last_cmp[:2]==(0,1):
      dst=instruction(target)
      if dst.mnemonic=='mov' and dst.op_str.startswith(('eax, 0xfffffffa','eax, 0xfffffffc')):
       cursor=self.read(STREAM+8,8);raise NeedString(cursor-4)
     at=target
   elif s.startswith('cmov'):
    if self.cond(s[4:]):self.store(ops[0],ins,self.value(ops[1],ins))
   elif s.startswith('set'):self.store(ops[0],ins,int(self.cond(s[3:])))
   elif s=='push':self.reg['rsp']-=8;self.write(self.reg['rsp'],self.value(ops[0],ins),8)
   elif s=='pop':v=self.read(self.reg['rsp'],8);self.reg['rsp']+=8;self.store(ops[0],ins,v)
   elif s=='call':
    target=self.value(ops[0],ins)
    if target in (0x40b0648,0x40b0642):
     dest,src,n=self.get('rcx'),self.get('rdx'),self.get('r8');b=self.bytes(src,n)
     for i,v in enumerate(b):self.write(dest+i,v,1)
     self.put('rax',dest)
    elif target==0x40b064e:
     dest,v,n=self.get('rcx'),self.get('rdx'),self.get('r8')
     for i in range(n):self.write(dest+i,v,1)
     self.put('rax',dest)
    else:
     self.calls.append((hex(ins.address),hex(target),hex(self.get('rcx')),hex(self.get('rdx')),self.read(STREAM+8,8)))
     self.reg['rsp']-=8;self.write(self.reg['rsp'],at,8);at=target
   elif s=='ret':at=self.read(self.reg['rsp'],8);self.reg['rsp']+=8
   elif s in ('nop','int3'):pass
   elif s in ('pxor','xorps','xorpd'):self.store(ops[0],ins,0)
   else:raise ValueError(('unknown',hex(ins.address),s,ins.op_str,self.read(STREAM+8,8)))
  return self.get('eax'),self.read(STREAM+8,8)
@lru_cache(None)
def instruction(va):return next(m.MD.disasm(m.rd(va,15),va,count=1))
def generate(start,label,out):
 wire=bytearray(200000);fixes=[]
 for _ in range(100):
  cpu=CPU(wire)
  try:
   result,n=cpu.run(start)
   print(label,hex(result),n,cpu.steps)
   if result:raise ValueError(('decode error',hex(result),n,cpu.calls[-8:],cpu.tail))
   body=bytes(wire[:n]);(out/(label+'.bin')).write_bytes(body)
   (out/(label+'_calls.json')).write_text(json.dumps(cpu.calls,indent=2),encoding='utf8')
   break
  except NeedString as e:
   p=e.args[0];wire[p:p+4]=struct.pack('>I',1);fixes.append(p)
 else:raise ValueError('too many string repairs')
 (out/(label+'_fixups.json')).write_text(json.dumps(fixes),encoding='utf8')
 print('fixes',fixes)
def main():
 out=Path(__file__).with_name('empty_actor_codec');out.mkdir(exist_ok=True)
 generate(0x3aca450,'basic',out);generate(0x3acc160,'extended',out)
if __name__=='__main__':main()
