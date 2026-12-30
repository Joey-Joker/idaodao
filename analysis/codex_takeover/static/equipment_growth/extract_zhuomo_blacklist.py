from pathlib import Path
import contextlib,hashlib,json,mmap,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'static'));sys.path.insert(0,str(ROOT/'static/npc'))
import current_listen_static as n
from extract_npc_functions import Reader
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP
source=ROOT.parent/'server_build/out/tablebin_decomp.bin';name='EquipJiangXinBlackListTable';token=bytes([len(name)])+name.encode()
with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
    start=mm.find(token+token)
    if start<0:raise ValueError('Original Zhuomo blacklist missing')
    r=Reader(mm[start:start+10000])
    if(r.short_string(),r.short_string(),r.number('H'))!=(name,name,1):raise ValueError('Zhuomo blacklist header')
    count=r.number('I');rows=[]
    if count!=2:raise ValueError('Original Zhuomo blacklist count changed')
    for _ in range(count):
        if r.number('H')!=2:raise ValueError('Original Zhuomo blacklist fields')
        rows.append(dict(nID=r.number('i'),nAttrType=r.number('i')))
    if r.short_string()!='GameObj'or r.number('H')!=2 or r.string()!='Data.Table.EquipEnhance.EquipJiangXinBlackListTable'or r.number('I')!=1024:raise ValueError('Zhuomo blacklist trailer')
    exact=mm[start:start+r.pos]
enums=[];label=None;value=None
for ins in n.MD.disasm(n.rd(0x4ab83a8,0x700),0x4ab83a8):
    if ins.mnemonic=='lea'and ins.op_str.startswith('r8,')and ins.operands[1].type==X86_OP_MEM and ins.operands[1].mem.base==X86_REG_RIP:
        label=n.string(ins.address+ins.size+ins.operands[1].mem.disp);registration=hex(ins.address)
    if ins.mnemonic=='mov'and ins.op_str.startswith('edx,')and ins.operands[1].type==X86_OP_IMM:value=ins.operands[1].imm
    if ins.mnemonic=='xor'and ins.op_str=='edx, edx':value=0
    if ins.mnemonic=='call'and ins.op_str=='0x70f390'and label and label.startswith('EJE_'):
        enums.append(dict(name=label,value=value,registration=registration))
result=dict(source=str(source),offset=start,length=len(exact),sha256=hashlib.sha256(exact).hexdigest(),rows=rows,enums=enums,
    fields=dict(nID=0,nAttrType=4),metadata='4AB81AF nAttrType+4;4AB83A8 enum registrations',
    scope='Original blacklist and enum membership only; not proof which equipment property collections the missing server multiplies')
(HERE/'zhuomo_blacklist.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
with (HERE/'zhuomo_blacklist_native.txt').open('w',encoding='utf8')as f,contextlib.redirect_stdout(f):
    for va,size in ((0x4ab8180,0x1a0),(0x4ab83a8,0x700),(0x1ca9e30,0x36)):n.dis(va,size)
print(json.dumps(result,ensure_ascii=False))
