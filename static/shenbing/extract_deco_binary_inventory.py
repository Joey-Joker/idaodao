"""Reproduce clear-XML absence and inventory original binary SkillDeco records.

Exports bounded forensic slices, not fabricated XML or loader-ready objects.
No original resource/core/save mutation and no live process access.
"""
from pathlib import Path
import hashlib,json,mmap,struct

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
PREFIX=b'\x10stSkillDecoTable\x10stSkillDecoTable'
CLASS=b'Data.Table.SkillLogical.SkillDecorator.SkillDecoTable'


def positions(data,term):
    cursor=0;found=[]
    while (cursor:=data.find(term,cursor))>=0:
        found.append(cursor);cursor+=len(term)
    return found


def extract():
    target=HERE/'deco_binary_slices';target.mkdir(exist_ok=True)
    with SOURCE.open('rb') as handle,mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
        checks={term.decode():len(positions(data,term)) for term in
          (b'<stSkillDecoTable',b'<m_vecSkillDecoPtts',b'm_nSkillDecoID="251021110"',b'SkillDecoTable0')}
        records=[]
        for index,start in enumerate(positions(data,PREFIX)):
            name_start=data.find(CLASS,start,min(len(data),start+16*1024*1024))
            if name_start<0:raise ValueError('binary SkillDeco resource name not located')
            name_end=data.find(b'\0',name_start,name_start+256)
            if name_end<0:raise ValueError('binary SkillDeco name unterminated')
            # Original class metadata follows the binary table payload. Include
            # its name as a source boundary anchor; do not claim final tail bytes.
            raw=bytes(data[start:name_end+1])
            name=bytes(data[name_start:name_end]).decode('ascii')
            path=target/f'{index:02}_{start}.bin';path.write_bytes(raw)
            records.append({'offset':start,'length':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
              'split_resource_name':name,'split_name_offset':name_start,'slice_file':str(path.relative_to(HERE)),
              'version_u16_le':struct.unpack_from('<H',raw,len(PREFIX))[0],
              'candidate_row_count_u32_le':struct.unpack_from('<I',raw,len(PREFIX)+2)[0],
              'head_hex':raw[:64].hex(),'loader_ready_object':False})
        result={'source':str(SOURCE.resolve()),'source_size':len(data),'clear_xml_occurrence_counts':checks,
          'binary_records':records,'limits':'Binary slices preserve original table bytes and trailing split-resource-name anchor, not a complete parsed schema. Native pure reader is still authoritative for row values. No XML table was reconstructed or invented.'}
    (HERE/'deco_binary_inventory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'clear_xml_counts':checks,'binary_records':len(records),'slice_bytes':sum(r['length'] for r in records)}))


if __name__=='__main__':extract()
