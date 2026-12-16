from pathlib import Path
import contextlib,hashlib,io,json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as s
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP,X86_REG_RCX
CLASSES={13:('stEffectBehavior',0x5380158),11:('stSoundBehavior',0x53801a0),
    75:('stAdjustPosBehavior',0x537f828),76:('stAdjustDirBehavior',0x537f900),
    20:('stDisappearBehavior',None),70:('stDynamicSkillBehavior',None),74:('stCustomEffectBehavior',None)}

def main():
    capture=json.loads((HERE/'73160853deca42f893023adfb675f924_agua_behaviors.json').read_bytes())
    for row in capture['conditions']['buffs']['rows']:
        for cs in row['cases']:
            for ph in cs['phases']:
                for e in ph['events']:
                    if e['type']in CLASSES:
                        name,vt=CLASSES[e['type']];CLASSES[e['type']]=(name,int(e['rtti']['vtable_va'],16))
    raw=s.EXE_PATH.read_bytes();targets={};xrefs={}
    for name,vt in CLASSES.values():
        start=0
        while(off:=raw.find(name.encode()+b'\0',start))>=0:
            targets[s.IB+s.PE.get_rva_from_offset(off)]=name;start=off+1
    start=0x49f0000;code=s.rd(start,0x90000)
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        target=start+m.start()+7+struct.unpack_from('<i',code,m.start()+3)[0]
        if target in targets:xrefs.setdefault(targets[target],start+m.start())
    print('xrefs',xrefs)
    classes=[];guards=[];asm=io.StringIO()
    for kind,(name,vt)in CLASSES.items():
        at=xrefs[name];ins=[]
        for i in s.MD.disasm(s.rd(at,0x8000),at):
            ins.append(i)
            if i.mnemonic=='ret':break
        else:raise ValueError('Original reflection function end missing '+name)
        size=None;fields=[]
        for ix,i in enumerate(ins):
            if i.mnemonic=='mov'and i.op_str.startswith('r9d,')and i.operands[1].type==X86_OP_IMM and size is None:
                size=i.operands[1].imm;guards.append(dict(label=name+':size',va=hex(i.address),hex=bytes(i.bytes).hex()))
            if i.mnemonic!='lea':continue
            mem=[o for o in i.operands if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP]
            if not mem:continue
            label=s.string(i.address+i.size+mem[0].mem.disp)
            if not label:continue
            adds=[p for p in ins[max(0,ix-9):ix]if p.mnemonic=='add'and p.operands[0].reg==X86_REG_RCX and p.operands[1].type==X86_OP_IMM]
            if not adds:continue
            p=adds[-1];fields.append(dict(name=label,offset=p.operands[1].imm,reflection_va=hex(i.address),offset_va=hex(p.address)))
            guards.append(dict(label=name+':'+label,va=hex(p.address),hex=bytes(p.bytes).hex()))
        if not size:raise ValueError('Original reflection size missing '+name)
        classes.append(dict(type=kind,name=name,vtable=hex(vt),size=size,start=hex(at),end=hex(ins[-1].address+ins[-1].size),fields=fields))
        with contextlib.redirect_stdout(asm):s.dis(at,ins[-1].address+ins[-1].size-at)
    p=HERE/'agua_event_layouts_20261112_v2.json';a=p.with_suffix('.asm.txt')
    with a.open('x',encoding='utf8')as f:f.write(asm.getvalue())
    other=json.loads((HERE/'pendant_behavior_69_94_98_layout.json').read_bytes())
    classes.extend(other['classes']);guards.extend(other['guards'])
    result=dict(schema='original-agua-seven-event-layouts-v2',exe_sha256=hashlib.sha256(s.EXE_PATH.read_bytes()).hexdigest(),
        dump_sha256=hashlib.sha256(s.DUMP).hexdigest(),asm_sha256=hashlib.sha256(a.read_bytes()).hexdigest(),classes=classes,guards=guards)
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(classes,ensure_ascii=False))

if __name__=='__main__':main()
