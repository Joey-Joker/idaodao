"""Bounded Python interpretation of retained original encoder bytes; no native execution."""
from pathlib import Path
import hashlib,json,struct,sys
from capstone.x86 import X86_OP_REG,X86_OP_MEM,X86_OP_IMM
sys.path.insert(0,str(Path(__file__).parent/'static'))
import current_listen_static as s
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
class Machine:
    def __init__(self,image):
        self.reg={};self.reg['rsp']=0x4000f0008;self.pc=0x3aee340;self.zf=self.cf=self.sf=self.of=False;self.steps=0;self.trace=[];self.instructions={};self.calls=set()
        self.reg.update(rcx=0x100000000,rdx=0x300000000,r8=3)
        self.regions={0x100000000:bytearray(image),0x200000000:bytearray(0x10000),0x300000000:bytearray(struct.pack('<QQQ',0x200000000,0,0x10000)),0x400000000:bytearray(0x100000)}
        self.write(self.reg['rsp'],8,0xdead0000)
    def readbytes(self,p,n):
        for start,b in self.regions.items():
            if start<=p and p+n<=start+len(b):return bytes(b[p-start:p-start+n])
        b=s.rd(p,n)
        if len(b)!=n:raise ValueError('Unmapped interpreted read '+hex(p)+'/'+str(n))
        return b
    def read(self,p,n):return int.from_bytes(self.readbytes(p,n),'little')
    def writebytes(self,p,raw):
        for start,b in self.regions.items():
            if start<=p and p+len(raw)<=start+len(b):b[p-start:p-start+len(raw)]=raw;return
        raise ValueError('Write outside offline scratch '+hex(p))
    def write(self,p,n,value):self.writebytes(p,(value&((1<<(8*n))-1)).to_bytes(n,'little'))
    def alias(self,name):
        if name.startswith('xmm'):return name,128,0
        family={'rax':('rax','eax','ax','al','ah'),'rbx':('rbx','ebx','bx','bl','bh'),'rcx':('rcx','ecx','cx','cl','ch'),'rdx':('rdx','edx','dx','dl','dh'),'rsi':('rsi','esi','si','sil'),'rdi':('rdi','edi','di','dil'),'rbp':('rbp','ebp','bp','bpl'),'rsp':('rsp','esp','sp','spl')}
        for root,names in family.items():
            if name in names:
                index=names.index(name);return root,(64,32,16,8,8)[index],8 if index==4 else 0
        for i in range(8,16):
            root='r'+str(i)
            if name in(root,root+'d',root+'w',root+'b'):return root,{'':64,'d':32,'w':16,'b':8}[name[len(root):]],0
        raise ValueError('Unknown interpreted register '+name)
    def getreg(self,name):
        root,bits,shift=self.alias(name);return(self.reg.get(root,0)>>shift)&((1<<bits)-1)
    def setreg(self,name,v):
        root,bits,shift=self.alias(name);mask=(1<<bits)-1;v&=mask
        self.reg[root]=v if bits in(32,64,128)else(self.reg.get(root,0)&~(mask<<shift))|(v<<shift)
    def address(self,op,ins):
        m=op.mem
        if m.segment:raise ValueError('Unexpected native segment read')
        base=ins.address+ins.size if m.base and ins.reg_name(m.base)=='rip'else self.getreg(ins.reg_name(m.base))if m.base else 0
        index=self.getreg(ins.reg_name(m.index))if m.index else 0
        return(base+index*m.scale+m.disp)&0xffffffffffffffff
    def val(self,o,i):
        if o.type==X86_OP_REG:return self.getreg(i.reg_name(o.reg))
        if o.type==X86_OP_IMM:return o.imm
        if o.type==X86_OP_MEM:return self.read(self.address(o,i),o.size)
        raise ValueError('Unsupported operand')
    def put(self,o,i,v):
        if o.type==X86_OP_REG:self.setreg(i.reg_name(o.reg),v)
        elif o.type==X86_OP_MEM:self.write(self.address(o,i),o.size,v)
        else:raise ValueError('Unsupported destination')
    def flags(self,a,b,result,bits,sub=False):
        mask=(1<<bits)-1;a&=mask;b&=mask;r=result&mask;sign=1<<(bits-1)
        self.zf=r==0;self.sf=bool(r&sign);self.cf=a<b if sub else result>mask
        self.of=bool(((a^b)&(a^r)if sub else~(a^b)&(a^r))&sign)
    def cond(self,c):
        return {'e':self.zf,'z':self.zf,'ne':not self.zf,'nz':not self.zf,'a':not self.cf and not self.zf,'ae':not self.cf,'nb':not self.cf,'b':self.cf,'c':self.cf,'be':self.cf or self.zf,'g':not self.zf and self.sf==self.of,'ge':self.sf==self.of,'l':self.sf!=self.of,'le':self.zf or self.sf!=self.of,'s':self.sf,'ns':not self.sf,'o':self.of,'no':not self.of}[c]
    def run(self):
        while self.pc!=0xdead0000:
            self.steps+=1
            if self.steps>500000:raise ValueError('Offline instruction bound')
            pc=self.pc
            if pc not in self.instructions:
                ins=next(s.MD.disasm(s.rd(pc,16),pc,count=1),None)
                if not ins:raise ValueError('Original opcode unavailable '+hex(pc))
                self.instructions[pc]=ins
            i=self.instructions[pc];op=i.mnemonic;args=i.operands;self.pc=pc+i.size
            if op in('mov','movabs','movups','movaps','movdqu','movdqa','movss','movd','movq'):
                self.put(args[0],i,self.val(args[1],i))
            elif op in('movzx','movsx','movsxd'):
                v=self.val(args[1],i)
                if op!='movzx'and v&(1<<(args[1].size*8-1)):v-=1<<(args[1].size*8)
                self.put(args[0],i,v)
            elif op=='lea':self.put(args[0],i,self.address(args[1],i))
            elif op=='push':self.reg['rsp']-=8;self.write(self.reg['rsp'],8,self.val(args[0],i))
            elif op=='pop':self.put(args[0],i,self.read(self.reg['rsp'],8));self.reg['rsp']+=8
            elif op=='ret':self.pc=self.read(self.reg['rsp'],8);self.reg['rsp']+=8
            elif op=='call':
                target=self.val(args[0],i);self.calls.add(target)
                if target in(0x40b0642,0x40b0648):
                    dest=self.reg['rcx'];self.writebytes(dest,self.readbytes(self.reg['rdx'],self.reg['r8']));self.reg['rax']=dest
                else:
                    if not 0x38e0000<=target<0x3d10000:raise ValueError('Non-codec call rejected '+hex(target))
                    if target in(0x38e81a0,0x38e8200,0x38e82b0,0x38e7ff0,0x38e8310):self.trace.append(dict(call=hex(pc),target=hex(target),cursor=self.read(0x300000008,8),rdx=hex(self.reg.get('rdx',0)),r8=hex(self.reg.get('r8',0))))
                    self.reg['rsp']-=8;self.write(self.reg['rsp'],8,self.pc);self.pc=target
            elif op=='jmp':self.pc=self.val(args[0],i)
            elif op.startswith('j'):
                if self.cond(op[1:]):self.pc=self.val(args[0],i)
            elif op.startswith('cmov'):
                if self.cond(op[4:]):self.put(args[0],i,self.val(args[1],i))
            elif op.startswith('set'):self.put(args[0],i,int(self.cond(op[3:])))
            elif op in('cmp','test','xor','and','or','add','sub','inc','dec','neg','not','xorps','pxor'):
                a=self.val(args[0],i);b=self.val(args[1],i)if len(args)>1 else 1;bits=args[0].size*8
                if op in('cmp','sub'):r=a-b;self.flags(a,b,r,bits,True)
                elif op in('add','inc'):r=a+b;self.flags(a,b,r,bits)
                elif op=='dec':r=a-1;self.flags(a,1,r,bits,True)
                elif op=='neg':r=-a;self.flags(0,a,r,bits,True)
                elif op=='not':r=~a
                else:
                    r=a&b if op in('test','and')else a|b if op=='or'else a^b
                    self.cf=self.of=False;self.zf=(r&((1<<bits)-1))==0;self.sf=bool(r&(1<<(bits-1)))
                if op not in('cmp','test'):self.put(args[0],i,r)
            elif op in('shl','sal','shr','sar','rol','ror'):
                a=self.val(args[0],i);count=self.val(args[1],i)&63;bits=args[0].size*8;mask=(1<<bits)-1
                if op in('shl','sal'):r=a<<count
                elif op=='shr':r=a>>count
                elif op=='sar':r=(a-(1<<bits)if a&(1<<(bits-1))else a)>>count
                elif op=='rol':r=((a<<count)|(a>>(bits-count)))&mask
                else:r=((a>>count)|(a<<(bits-count)))&mask
                self.put(args[0],i,r);self.zf=(r&mask)==0;self.sf=bool(r&(1<<(bits-1)))
            elif op=='bswap':self.put(args[0],i,int.from_bytes(self.val(args[0],i).to_bytes(args[0].size,'little'),'big'))
            elif op=='imul':
                a=self.val(args[-2],i)if len(args)==3 else self.val(args[0],i);b=self.val(args[-1],i);self.put(args[0],i,a*b)
            elif op in('nop','int3'): 
                if op=='int3':raise ValueError('Unexpected interpreted int3 '+hex(pc))
            else:raise ValueError(f'Unsupported instruction {pc:x}: {op} {i.op_str}')
        n=self.read(0x300000008,8);return self.readbytes(0x200000000,n)
def main():
    image=(HERE/'static/npc/spawn_native_fixture.bin').read_bytes();expected=(HERE/'static/npc/spawn_encoded_fixture.bin').read_bytes();machine=Machine(image)
    try:wire=machine.run()
    except Exception:
        print('LAST',hex(machine.pc),'steps',machine.steps,'cursor',machine.read(0x300000008,8),'trace',machine.trace[-5:]);raise
    if wire!=expected:raise ValueError('Offline interpretation does not match original known fixture: '+str((len(wire),len(expected),next((i for i,(a,b)in enumerate(zip(wire,expected))if a!=b),None))))
    lord=0x200000000012345;changed=bytearray(image);struct.pack_into('<Q',changed,0x53d6,lord);variant=Machine(changed);result=variant.run();diff=[i for i,(a,b)in enumerate(zip(wire,result))if a!=b]
    record=dict(schema='offline-interpreted-original-npc-codec-v1',native_execution=False,process_access=False,fixture_exact_match=True,length=len(wire),steps=machine.steps,lord_sentinel=hex(lord),changed_offsets=diff,lord_trace=[r for r in variant.trace if r['call']=='0x3aee785'],trace=machine.trace,sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in(Path(__file__),HERE/'static/npc/spawn_native_fixture.bin',HERE/'static/npc/spawn_encoded_fixture.bin',s.EXE_PATH,s.DUMP_PATH)},executed_code=[dict(va=hex(va),raw_hex=i.bytes.hex())for va,i in machine.instructions.items()])
    path=OUT/'npc_lord_wire_interpreted_20261112.json'
    with path.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),length=len(wire),steps=machine.steps,diff=diff,lord=record['lord_trace'])))
if __name__=='__main__':main()
