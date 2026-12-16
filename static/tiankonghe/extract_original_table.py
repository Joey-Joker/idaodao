"""从已保存客户端表流提取天地世相配置，并保存原注册字段证据。"""
from pathlib import Path
import hashlib,json,mmap,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE));sys.path.insert(0,str(CORE/'static/mall/fashion_resources'))
from native_knack_semantics import Reader
import extract_cylinder_binary_schemas as reflection


def main():
    native=reflection.s;start,end=0x4d41440,0x4d42567
    registration=reflection.schema(start,end);fields=registration[2:]
    if len(fields)!=17:raise ValueError('Original TiankongCfg 17 fields required')
    instructions=list(native.MD.disasm(native.rd(start,end-start),start));last=int(registration[1]['registration_va'],16)
    types={'0x70bf50':'integer','0x70c440':'string','0x70bb60':'number'}
    for f in fields:
        name_at=int(f['field_va'],16)
        adds=[i for i in instructions if last<=i.address<name_at and i.mnemonic=='add'and i.op_str.startswith('rcx,')]
        f['runtime_offset']=int(adds[-1].op_str.split(', ')[1],0)if adds else 0
        f['type']=types[f['constructor']];last=int(f['registration_va'],16)
    path=CORE.parents[1]/'analysis/server_build/out/tablebin_decomp.bin'
    prefix=b'\x10TiankongCfgTable\x10TiankongCfgTable\x01\x00'
    with path.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        offset=data.find(prefix)
        if offset<0 or data.find(prefix,offset+1)>=0:raise ValueError('Exactly one original TiankongCfg table expected')
        rd=Reader(data[offset:offset+16384]);rd.expect(prefix);count=rd.integer()
        if count!=7:raise ValueError('Original TiankongCfg row count')
        rows=[]
        for _ in range(count):
            begin=rd.offset;rd.expect(b'\x11\x00')
            row={f['field']:getattr(rd,f['type'])()for f in fields}
            row['source_offset']=offset+begin;row['source_length']=rd.offset-begin
            row['sha256']=hashlib.sha256(rd.raw[begin:rd.offset]).hexdigest();rows.append(row)
        rd.expect(b'\x07GameObj\x02\x00');obj_name=rd.string();flags=rd.integer()
        if obj_name!='Data.Table.Tiankong.TiankongCfgTable'or flags!=1024:raise ValueError('Original TiankongCfg complete object tail')
        raw=rd.raw[:rd.offset]
    listing=[]
    for i in instructions:
        notes=[]
        for op in i.operands:
            if op.type==native.X86_OP_MEM and op.mem.base==native.X86_REG_RIP:
                target=i.address+i.size+op.mem.disp;st=native.string(target)
                if st:notes.append(hex(target)+' '+st)
        listing.append(f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str:42} '+ '; '.join(notes))
    (HERE/'tiankong_table_registration.txt').write_text('\n'.join(listing)+'\n',encoding='utf8')
    (HERE/'TiankongCfgTable.bin').write_bytes(raw)
    out=dict(schema='original-tiankong-config-table-v1',source=dict(path=str(path),offset=offset,length=len(raw),sha256=hashlib.sha256(raw).hexdigest()),
        registration=dict(va=hex(start),end=hex(end),sha256=hashlib.sha256(native.rd(start,end-start)).hexdigest(),fields=fields),rows=rows)
    (HERE/'TiankongCfgTable.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
