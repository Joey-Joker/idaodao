"""Retained native code/resources only. No process calls or policy changes."""
from pathlib import Path
import sys,struct,json,re,io,contextlib,hashlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static'))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM,X86_OP_REG
from identity_catalog import IdentityCatalog
import identity_effects

def main():
    c=IdentityCatalog();wanted={101,15,16,17};rows=[]
    for(iid,tid,lv),r in c.talents.items():
        if iid==7 and tid in wanted:rows.append(dict(key=[iid,tid,lv],original=r))
    terms={'ITAE_ARCHER_ATK':14,'ITAE_ARCHER_CRIT':25,'ITAE_ARCHER_CRIT_ATK':26,'ITAE_HUNTING_ERCHONG':42}
    out=dict(rows=rows,attributes={k:dict(index=idx,rule=c.attribute_rules[k])for k,idx in terms.items()},
        skill910033=identity_effects.resources()['skills']['910033'],source=[])
    for p in(HERE/'resource_tables').glob('*IdentityTalentTable*'):
        out['source'].append(dict(file=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    consumers=[];getters=[];dynamic=[]
    for reg in n.MAP['regions']:
        b=n.DUMP[reg['off']:reg['off']+reg['size']];cursor=0
        while(hit:=b.find(b'\xe8',cursor))>=0:
            cursor=hit+1
            if hit+5>len(b):continue
            va=reg['va']+hit
            if va+5+struct.unpack_from('<i',b,hit+1)[0]!=0x18e9bb0:continue
            instructions=list(n.MD.disasm(n.rd(va,120),va));getters.append(hex(va));hits=[];pointers={'rax'}
            for ins in instructions[1:]:
                if ins.address>va+100:break
                for operand in ins.operands:
                    if operand.type!=X86_OP_MEM or ins.reg_name(operand.mem.base)not in pointers or operand.size!=4:continue
                    for key,index in terms.items():
                        if not operand.mem.index and operand.mem.disp==8+index*4:hits.append(dict(type=key,index=index,va=hex(ins.address),instruction=ins.mnemonic+' '+ins.op_str))
                    if operand.mem.index and operand.mem.scale==4:dynamic.append(dict(call=hex(va),va=hex(ins.address),instruction=ins.mnemonic+' '+ins.op_str))
                destination=None
                if ins.mnemonic=='mov'and len(ins.operands)==2 and all(o.type==X86_OP_REG for o in ins.operands):
                    if ins.reg_name(ins.operands[1].reg)in pointers:destination=ins.reg_name(ins.operands[0].reg)
                for regid in ins.regs_access()[1]:pointers.discard(ins.reg_name(regid))
                if ins.mnemonic=='call':pointers-={'rax','rcx','rdx','r8','r9','r10','r11'}
                if destination:pointers.add(destination)
                if ins.mnemonic=='ret':break
            if hits:consumers.append(dict(call=hex(va),hits=hits))
    out['getter_call_count']=len(getters);out['getter_calls']=getters;out['candidate_consumers']=consumers;out['dynamic_attribute_reads']=dynamic
    (HERE/'hunter_progression_evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    text=io.StringIO()
    with contextlib.redirect_stdout(text):
        for x in consumers:
            print(x['hits']);n.dis(int(x['call'],16),180)
        for x in dynamic:
            print('dynamic',x);n.dis(int(x['call'],16),180)
    (HERE/'hunter_progression_consumers_native.txt').write_text(text.getvalue(),encoding='utf8')
    print('getters',len(getters),'direct consumers',len(consumers),'dynamic',len(dynamic));print(json.dumps(consumers+dynamic,ensure_ascii=False))
if __name__=='__main__':main()
