from pathlib import Path
import contextlib,hashlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as s
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP,X86_REG_RCX

def main():
    raw=s.EXE_PATH.read_bytes();term=b'stSwitchWeaponMountBehavior\0';start=0;targets=set()
    while(off:=raw.find(term,start))>=0:targets.add(s.IB+s.PE.get_rva_from_offset(off));start=off+1
    at=0x4a00000;code=s.rd(at,0x90000);refs=[]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        if at+m.start()+7+struct.unpack_from('<i',code,m.start()+3)[0]in targets:refs.append(at+m.start())
    print('xrefs',list(map(hex,refs)))
    start=min(refs);ins=[]
    for i in s.MD.disasm(s.rd(start,0x5000),start):
        ins.append(i)
        if i.mnemonic=='ret':break
    else:raise ValueError('Original reflection end not found')
    size=None;fields=[];guards=[]
    for ix,i in enumerate(ins):
        if size is None and i.mnemonic=='mov'and i.op_str.startswith('r9d,')and i.operands[1].type==X86_OP_IMM:
            size=i.operands[1].imm;guards.append(dict(label='SwitchWeaponMount:size',va=hex(i.address),hex=bytes(i.bytes).hex()))
        if i.mnemonic!='lea':continue
        mem=[o for o in i.operands if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP]
        if not mem:continue
        label=s.string(i.address+i.size+mem[0].mem.disp)
        adds=[p for p in ins[max(0,ix-9):ix]if p.mnemonic=='add'and p.operands[0].reg==X86_REG_RCX and p.operands[1].type==X86_OP_IMM]
        if not label or not adds:continue
        p=adds[-1];fields.append(dict(name=label,offset=p.operands[1].imm,offset_va=hex(p.address),reflection_va=hex(i.address)))
        guards.append(dict(label='SwitchWeaponMount:'+label,va=hex(p.address),hex=bytes(p.bytes).hex()))
    if size is None:raise ValueError('Original size missing')
    out=io.StringIO()
    with contextlib.redirect_stdout(out):s.dis(start,ins[-1].address+ins[-1].size-start)
    p=HERE/'starlight_switch_weapon_layout_20261112.json';a=p.with_suffix('.asm.txt')
    with a.open('x',encoding='utf8')as f:f.write(out.getvalue())
    base=json.loads((HERE/'agua_event_layouts_20261112_v2.json').read_bytes())
    base['schema']='original-starlight-switch-weapon-layout-v1'
    base['classes'].append(dict(type=24,name='stSwitchWeaponMountBehavior',vtable='0x537ffc0',size=size,start=hex(start),end=hex(ins[-1].address+ins[-1].size),fields=fields))
    base['guards'].extend(guards);base['switch_weapon_asm_sha256']=hashlib.sha256(a.read_bytes()).hexdigest()
    with p.open('x',encoding='utf8')as f:json.dump(base,f,ensure_ascii=False,indent=2)
    print(json.dumps(base['classes'][-1],ensure_ascii=False))

if __name__=='__main__':main()
