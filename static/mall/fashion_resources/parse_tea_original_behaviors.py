"""固定茶戏原行为记录；仅解析已留解密字节，不加载或执行客户端。"""
from pathlib import Path
import hashlib,json,struct
import parse_cylinder_serialized_behaviors as base
from parse_youyu_fixed_original_behaviors import YouyuReader
import extract_cylinder_binary_schemas as reflection

HERE=Path(__file__).resolve().parent
REQUESTS=(('cylinder_Data_Table_SkillBehavior_SkillBehavior_Fashion.decrypted.bin','skill',
           (20201491,),'cb9fb654d7d96c59c7eb55912da9c9dee91f5d685a4fdc15425c52e2f704ee36'),
          ('cylinder_Data_Table_BuffBehavior_BuffBehaviorWaiZhuang.decrypted.bin','buff_element',
           (402237,402238,402239,402240),'a643b093f5be1709307e11f3459fc0f5d913e3332245b51d0a71df6ea5c06cd2'))


def main():
    native=reflection.s;start=0x4a19030;end=0x4a196ca
    fields=reflection.schema(start,end)
    if len(fields)!=7:raise ValueError('Exact original MorphemeMessage seven fields required')
    code=native.rd(start,end-start)
    if hashlib.sha256(code).hexdigest()!='c2e53d4fe939d30b82b0b685f01702f1edf1601c18df5b7744c95b7d2473d90e':
        raise ValueError('Original MorphemeMessage reflection code changed')
    schema=dict(name='MorphemeMessageBehaviorTemplate',native_va=hex(start),native_end=hex(end),
        native_sha256=hashlib.sha256(code).hexdigest(),fields=fields,
        reference=dict(field='m_kMorphemeMessageBehaviorSet',field_va='0x48cdcb0',
            constructor='0x8d9110',registration_va='0x48cdd07'),
        string_xrefs=dict(mMessage='0x5233a60 -> 0x4a19594',template='0x5233a88 -> 0x4a190aa'))
    schema_path=HERE/'tea_morpheme_message_reflection_20261112.json'
    schema_path.write_text(json.dumps(schema,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    schema_path.with_suffix('.bin').write_bytes(code)
    schema_path.with_suffix('.asm.txt').write_text('\n'.join(
        f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic:8} {i.op_str}'
        for i in native.MD.disasm(code,start))+'\n',encoding='utf8')
    base.SCHEMAS['tea_morpheme_message']=base.normalize('tea_morpheme_message',fields)
    base.ATOM_TYPES['m_kMorphemeMessageBehaviorSet']='tea_morpheme_message'
    rows=[];errors=[];blob=bytearray()
    for name,kind,ids,expected in REQUESTS:
        raw=(HERE/name).read_bytes();sha=hashlib.sha256(raw).hexdigest()
        if sha!=expected:raise ValueError('Original tea carrier changed: '+name)
        for bid in ids:
            needle=struct.pack('<I',bid);at=0;valid=[];failures=[]
            while(at:=raw.find(needle,at))>=0:
                reader=YouyuReader(raw,at-2)
                try:
                    row=reader.record(kind)
                    if row['mID']!=bid:raise ValueError('Original tea ID differs')
                    tag=struct.pack('<H',len(base.SCHEMAS[kind]))
                    if raw[reader.offset:reader.offset+2]!=tag:raise ValueError('Original next-row field-count boundary differs')
                    record=raw[at-2:reader.offset]
                    valid.append(dict(id=bid,kind=kind,row=row,source_file=name,source_sha256=sha,
                        source_offset=at-2,length=len(record),sha256=hashlib.sha256(record).hexdigest(),
                        next_offset=reader.offset,next_bytes=raw[reader.offset:reader.offset+8].hex()))
                except(ValueError,UnicodeError,struct.error)as error:
                    failures.append(dict(id=bid,kind=kind,offset=at-2,error=str(error),
                        trace=[(k,a,b)for k,a,b,r in reader.trace[-3:]]))
                at+=4
            if len(valid)!=1:errors.append(dict(id=bid,valid_candidates=len(valid),failures=failures));continue
            row=valid[0];row['blob_offset']=len(blob)
            blob.extend(raw[row['source_offset']:row['next_offset']]);rows.append(row)
    out=HERE/'tea_original_behavior_records_20261112.json'
    out.write_text(json.dumps(dict(rows=rows,errors=errors),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    out.with_suffix('.bin').write_bytes(blob)
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
        rows=[{k:r[k]for k in('id','kind','source_offset','length','next_bytes')}for r in rows],errors=errors),ensure_ascii=False))


if __name__=='__main__':main()
