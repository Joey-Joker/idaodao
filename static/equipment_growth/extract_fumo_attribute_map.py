from pathlib import Path
import hashlib,json,sys,struct,mmap
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'static'));sys.path.insert(0,str(ROOT/'static/mall'))
import current_listen_static as n
from emulate_empty_actor import CPU,OUTPUT
from capstone.x86 import X86_OP_MEM,X86_OP_IMM,X86_REG_RIP
enums=[];name=None;value=None;at=None
for ins in n.MD.disasm(n.rd(0x4abd2a8,0x5000),0x4abd2a8):
    if ins.mnemonic=='lea'and ins.op_str.startswith('r8,')and ins.operands[1].type==X86_OP_MEM and ins.operands[1].mem.base==X86_REG_RIP:
        text=n.string(ins.address+ins.size+ins.operands[1].mem.disp)
        name=text if text and text.startswith('EF_ATTR_')else None;at=ins.address
    if ins.mnemonic=='mov'and ins.op_str.startswith('edx,')and ins.operands[1].type==X86_OP_IMM:value=ins.operands[1].imm
    if ins.mnemonic=='xor'and ins.op_str=='edx, edx':value=0
    if ins.mnemonic=='call'and ins.op_str=='0x70f390'and name:
        enums.append(dict(name=name,id=value,registration=hex(at)));name=None
mapping=[]
for index in range(169):
    cpu=CPU(b'');cpu.put('edx',index);ret,used=cpu.run(0x1e65a40)
    if ret==0:mapping.append(dict(resource_enum=index,fumo_type=cpu.read(OUTPUT,4)))
doc=dict(schema='original-fumo-attribute-enums',source='retained native4ABD2A8 registry and1E65A40 CPU switch',
    enum_code_sha256=hashlib.sha256(n.rd(0x4abd2a8,0x5000)).hexdigest(),enums=enums,resource_to_fumo=mapping)
(HERE/'fumo_attribute_map.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
print('enums',len(enums),'mapping',len(mapping));print([r for r in enums if r['id']in (91,95,99,132)])
print('different indices',sum(r['resource_enum']!=r['fumo_type']for r in mapping))

# 完整原评分记录早已由项目owned只读采集，保留其未命名的默认系数，不能补0猜测。
verified=json.loads((ROOT/'static/ratings/verified_coefficients.json').read_bytes())
event_path=Path(verified['runtime_source']);raw_events=event_path.read_bytes()
if hashlib.sha256(raw_events).hexdigest()!=verified['runtime_sha256']:raise ValueError('Original rating snapshot changed')
snapshots=[json.loads(line)['payload']['snapshot']for line in raw_events.splitlines()if json.loads(line).get('payload',{}).get('kind')=='rating_tables_snapshot']
if len(snapshots)!=1:raise ValueError('Original rating snapshot count')
assignments=json.loads((ROOT/'static/ratings/native_coefficient_map.json').read_bytes())['assignments']
coefficients={}
for equip_type,branch in ((1,'other_flag'),(2,'flag2')):
    careers={}
    for career in range(14):
        primary={};fight={}
        for assignment in assignments:
            if assignment['branch']!=branch:continue
            table='zhanli'if assignment['source']=='ZhanliTrans'else'jianxin'
            row=next(r for r in snapshots[0]['tables'][table]['rows']if r['career']==career)
            offset=int(assignment['row_offset'],16)
            value=struct.unpack('<f',struct.pack('<I',row['raw_words'][offset//4]))[0]
            (primary if offset<=0x18 else fight)[assignment['key']]=value
        careers[career]=dict(primary=primary,fight=fight)
    coefficients[equip_type]=careers

# 1E663E0使用当前UnitAttrDef的原resource enum查precision，再转EF enum。
sys.path.insert(0,str(ROOT/'static/npc'))
from extract_npc_functions import Reader
table_name='UNIT_ATTR_RES_DEFINITION_TABLE';token=bytes([len(table_name)])+table_name.encode()
source=ROOT.parent/'server_build/out/tablebin_decomp.bin'
with source.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
    start=mm.find(token+token)
    if start<0:raise ValueError('UnitAttrDef source missing')
    r=Reader(mm[start:start+10000]);r.short_string();r.short_string()
    if r.number('H')!=1 or r.number('I')!=169:raise ValueError('UnitAttrDef header')
    definitions=[]
    for _ in range(169):
        if r.number('H')!=5:raise ValueError('UnitAttrDef fields')
        definitions.append(dict(resource_enum=r.number('i'),format=r.number('i'),upper=r.number('i'),lower=r.number('i'),precision=r.number('f')))
    if r.short_string()!='GameObj'or r.number('H')!=2 or r.string()!='Data.Table.UnitAttrDefTable'or r.number('I')!=1024:raise ValueError('UnitAttrDef trailer')
    unit_source=dict(source=str(source),offset=start,length=r.pos,sha256=hashlib.sha256(mm[start:start+r.pos]).hexdigest())
map_by_native={row['resource_enum']:row['fumo_type']for row in mapping}
precision={map_by_native[row['resource_enum']]:row['precision']for row in definitions if row['resource_enum']in map_by_native}
from additional_attributes import definitions as wire_definitions
wire_defs=wire_definitions();attributes={}
for row in enums:
    name=row['name'].replace('EF_ATTR_','E_RES_ATTR_');definition=wire_defs[name]
    attributes[row['id']]=dict(name=name,wire_index=int(definition['Id'])-1,precision=precision[row['id']])
result=dict(schema='original-fumo-inverse-attribute-budget',coefficients=coefficients,attributes=attributes,
    sources=dict(rating_snapshot=str(event_path),rating_snapshot_sha256=verified['runtime_sha256'],unit=unit_source),
    native=dict(map='1E634D0',budget='1E66490',enum_switch='1E65A40',precision_lookup='1E663E0'))
(HERE/'fumo_attribute_coefficients.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('coefficient types',len(coefficients),'mapped active attributes',len(attributes))
