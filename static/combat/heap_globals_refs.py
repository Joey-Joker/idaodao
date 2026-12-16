"""Two known original owners only: record direct global references/writes."""
from pathlib import Path
import re,struct,json,sys,contextlib
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import current_listen_static as n
from capstone.x86 import X86_OP_MEM,X86_REG_RIP
TARGETS={0x67ef848:'shared_expression_context',0x67ed4b8:'candidate_weight_resource_manager'}
rows=[]
for r in n.MAP['regions']:
    code=n.DUMP[r['off']:r['off']+r['size']]
    for m in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
        i=m.start()
        if i+7>len(code):continue
        pc=r['va']+i;target=pc+7+struct.unpack_from('<i',code,i+3)[0]
        if target not in TARGETS:continue
        ins=next(n.MD.disasm(n.rd(pc,16),pc));write=bool(ins.operands and ins.operands[0].type==X86_OP_MEM and ins.operands[0].mem.base==X86_REG_RIP)
        rows.append({'at':hex(pc),'global':hex(target),'owner':TARGETS[target],'instruction':ins.mnemonic+' '+ins.op_str,'write':write})
(HERE/'heap_globals_refs.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
with (HERE/'heap_globals_init_native.txt').open('w',encoding='utf-8') as fp,contextlib.redirect_stdout(fp):
    for r in rows:
        if r['write']:print(r);n.dis(int(r['at'],16)-0x60,0x120)
print('global refs',len(rows));print(json.dumps([r for r in rows if r['write']],indent=2))
