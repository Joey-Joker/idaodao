from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM,X86_REG_RIP

def rows(start,size,prefix):
    out=[];instructions=list(n.MD.disasm(n.rd(start,size),start))
    for index,ins in enumerate(instructions):
        if ins.mnemonic!='lea' or not ins.op_str.startswith('r8, '):continue
        op=ins.operands[1]
        if op.type!=X86_OP_MEM or op.mem.base!=X86_REG_RIP:continue
        target=ins.address+ins.size+op.mem.disp;name=n.string(target)
        if not name or not name.startswith(prefix):continue
        value=None
        for next_ins in instructions[index+1:index+5]:
            if next_ins.mnemonic=='xor' and next_ins.op_str=='edx, edx':value=0;break
            if next_ins.mnemonic=='mov' and next_ins.op_str.startswith('edx, '):value=int(next_ins.op_str.split(', ')[1],0);break
        if value is None:raise ValueError('Enum registration value unresolved')
        out.append(dict(name=name,value=value,registration=hex(ins.address),name_va=hex(target)))
    return out

def main():
    out=dict(life_damage_type=rows(0x49eaf6d,0x280,'HTT_'),
      behavior_hit_type=rows(0x49ff9b0,0xd0,'HT_'),
      limitation='SkillBehavior EHitType is not yet linked to stEffectDamage.iHitType; keep domains separate.')
    (HERE/'combat_enums.json').write_text(json.dumps(out,indent=2),encoding='utf-8');print(out)
if __name__=='__main__':main()
