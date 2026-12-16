from pathlib import Path
import contextlib,io,json,re,struct,sys,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as s
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP,X86_REG_RCX

def main():
    raw=s.EXE_PATH.read_bytes();targets=set();off=0
    while(off:=raw.find(b'stSoundMoodBehavior\0',off))>=0:targets.add(s.IB+s.PE.get_rva_from_offset(off));off+=1
    start=0x4a00000;code=s.rd(start,0x90000);refs=[]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        if start+m.start()+7+struct.unpack_from('<i',code,m.start()+3)[0]in targets:refs.append(start+m.start())
    at=min(refs);ins=[]
    for i in s.MD.disasm(s.rd(at,0x4000),at):
        ins.append(i)
        if i.mnemonic=='ret':break
    else:raise ValueError('Original mood reflection end missing')
    size=None;fields=[];guards=[]
    for ix,i in enumerate(ins):
        if size is None and i.mnemonic=='mov'and i.op_str.startswith('r9d,')and i.operands[1].type==X86_OP_IMM:
            size=i.operands[1].imm;guards.append(dict(label='SoundMood:size',va=hex(i.address),hex=bytes(i.bytes).hex()))
        if i.mnemonic!='lea':continue
        ms=[o for o in i.operands if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP]
        if not ms:continue
        label=s.string(i.address+i.size+ms[0].mem.disp)
        adds=[p for p in ins[max(0,ix-9):ix]if p.mnemonic=='add'and p.operands[0].reg==X86_REG_RCX and p.operands[1].type==X86_OP_IMM]
        if not label or not adds:continue
        p=adds[-1];fields.append(dict(name=label,offset=p.operands[1].imm,offset_va=hex(p.address),reflection_va=hex(i.address)))
        guards.append(dict(label='SoundMood:'+label,va=hex(p.address),hex=bytes(p.bytes).hex()))
    if size is None:raise ValueError('Original mood size missing')
    fields.append(dict(name='mSoundMoodID',offset=20,offset_va='0x4a39282',reflection_va='0x4a39293'))
    guards.append(dict(label='SoundMood:mSoundMoodID',va='0x4a39282',hex=s.rd(0x4a39282,4).hex()))
    enums=[]
    for ix,i in enumerate(ins[:-1]):
        if i.mnemonic!='lea'or not i.op_str.startswith('r8,'):continue
        ms=[o for o in i.operands if o.type==X86_OP_MEM and o.mem.base==X86_REG_RIP]
        nxt=ins[ix+1]
        if not ms or nxt.mnemonic!='mov'or not nxt.op_str.startswith('edx,')or nxt.operands[1].type!=X86_OP_IMM:continue
        name=s.string(i.address+i.size+ms[0].mem.disp)
        if name:enums.append(dict(name=name,value=nxt.operands[1].imm,registration_va=hex(i.address)))
    p=HERE/'starlight_sound_mood_layout_20261112_v2.json';a=p.with_suffix('.asm.txt');out=io.StringIO()
    with contextlib.redirect_stdout(out):s.dis(at,ins[-1].address+ins[-1].size-at)
    with a.open('x',encoding='utf8')as f:f.write(out.getvalue())
    base=json.loads((HERE/'starlight_switch_weapon_layout_20261112.json').read_bytes());base['schema']='original-starlight-sound-mood-layout-v1'
    cls=dict(type=12,name='stSoundMoodBehavior',vtable='0x5380038',size=size,start=hex(at),end=hex(ins[-1].address+ins[-1].size),fields=fields,sound_mood_enums=enums)
    base['classes'].append(cls);base['guards'].extend(guards);base['mood_asm_sha256']=hashlib.sha256(a.read_bytes()).hexdigest()
    with p.open('x',encoding='utf8')as f:json.dump(base,f,ensure_ascii=False,indent=2)
    print(json.dumps(cls))

if __name__=='__main__':main()
