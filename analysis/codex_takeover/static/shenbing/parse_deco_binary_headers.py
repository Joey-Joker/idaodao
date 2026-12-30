"""Parse the audited prefix of original0x001F SkillDeco binary row records.

Leaves trailing statement/function data unparsed; no claims about full runtime
combat support. Uses extracted original bytes, never generated XML.
"""
from pathlib import Path
import hashlib,json,math,struct

HERE=Path(__file__).resolve().parent


class Reader:
    def __init__(self,raw,offset):self.raw=raw;self.offset=offset
    def number(self):
        value=struct.unpack_from('<i',self.raw,self.offset)[0];self.offset+=4;return value
    def integers(self):
        count=self.number()
        if not 0<=count<=256:raise ValueError('binary integer-vector count')
        return [self.number() for _ in range(count)]
    def strings(self):
        count=self.number()
        if not 0<=count<=256:raise ValueError('binary string-vector count')
        result=[]
        for _ in range(count):
            tag=self.raw[self.offset];self.offset+=1
            if not 0xc0<=tag<=0xdf:raise ValueError('unsupported binary short-string tag')
            length=tag&0x3f
            result.append(self.raw[self.offset:self.offset+length].decode('ascii'));self.offset+=length
        return result


def build():
    inventory=json.loads((HERE/'deco_binary_inventory.json').read_text(encoding='utf-8'))
    wanted=json.loads((HERE/'deco_requirements.json').read_text(encoding='utf-8'))['deco_ids']
    enums=json.loads((HERE/'deco_enums.json').read_text(encoding='utf-8'))
    fields={value:name for name,value in enums.items() if name.startswith('DF_')}
    records=[]
    for source in inventory['binary_records']:
        raw=(HERE/source['slice_file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('original slice hash mismatch')
        for deco in wanted:
            cursor=0;term=struct.pack('<I',deco)
            while (start:=raw.find(term,cursor))>=0:
                cursor=start+4
                if raw[start-2:start]!=b'\x1f\0':continue
                reader=Reader(raw,start)
                row={'id':reader.number(),'group_id':reader.number(),'categories':reader.integers(),
                     'priority':reader.number(),'fields':reader.integers(),'type':reader.number(),
                     'scope':reader.number(),'level_group_ids':reader.strings(),
                     'level_group_tip_ids':reader.strings(),'skill_categories':reader.integers()}
                if row['id']!=deco or row['type'] not in range(4) or row['scope'] not in range(2) or any(f not in fields for f in row['fields']):
                    raise ValueError('binary decorator header range/enum')
                row['field_names']=[fields[f] for f in row['fields']]
                numeric=struct.unpack_from('<fffffif',raw,reader.offset)
                if not all(math.isfinite(x) for x in numeric):raise ValueError('binary float prefix nonfinite')
                row['numeric_prefix']=dict(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param','cast_group_param','select_method','select_range'),numeric))
                row.update(source_offset=source['offset']+start,source_resource=source['split_resource_name'],header_length=reader.offset-start,
                           prefix_sha256=hashlib.sha256(raw[start:reader.offset+28]).hexdigest())
                records.append(row)
    by_id={}
    for row in records:
        normalized={key:value for key,value in row.items() if not key.startswith('source_') and key!='prefix_sha256'}
        key=str(row['id'])
        if key in by_id and by_id[key]!=normalized:raise ValueError('original binary split copies differ '+key)
        by_id[key]=normalized
    if set(map(int,by_id))!=set(wanted):raise ValueError('required decorator binary rows missing')
    result={'source':'Original0x001F-prefixed binary SkillDeco rows; not XML',
      'limits':'Only fixed header, short-string vectors and first numeric scalar prefix are parsed. Trailing statement/function data remains unsupported, pending native capture crosscheck.',
      'by_id':by_id,'records':records}
    (HERE/'deco_binary_headers.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    result=build();print(json.dumps({'original_rows':len(result['records']),'unique_ids':len(result['by_id'])}))
