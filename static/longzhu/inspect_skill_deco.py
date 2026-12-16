"""One requested Longzhu decorator: original binary prefix, no process access."""
from pathlib import Path
import hashlib,json,sys,struct,math
HERE=Path(__file__).resolve().parent
SHEN=HERE.parent/'shenbing'
sys.path.insert(0,str(SHEN))
from parse_deco_binary_headers import Reader

def main():
    wanted=16200357
    inventory=json.loads((SHEN/'deco_binary_inventory.json').read_text(encoding='utf-8'))
    enums=json.loads((SHEN/'deco_enums.json').read_text(encoding='utf-8'))
    fields={v:k for k,v in enums.items() if k.startswith('DF_')}
    rows=[];all_occurrences=[]
    for source in inventory['binary_records']:
        raw=(SHEN/source['slice_file']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('Original slice changed')
        cursor=0
        while (start:=raw.find(struct.pack('<I',wanted),cursor))>=0:
            cursor=start+4;all_occurrences.append(dict(resource=source['split_resource_name'],offset=source['offset']+start))
            if raw[start-2:start]!=b'\x1f\0':continue
            rd=Reader(raw,start)
            row=dict(id=rd.number(),group_id=rd.number(),categories=rd.integers(),priority=rd.number(),fields=rd.integers(),
                type=rd.number(),scope=rd.number(),level_group_ids=rd.strings(),level_group_tip_ids=rd.strings(),skill_categories=rd.integers())
            if row['id']!=wanted or row['type'] not in range(4) or row['scope'] not in range(2) or any(f not in fields for f in row['fields']):raise ValueError('Invalid requested row prefix')
            row['field_names']=[fields[f] for f in row['fields']]
            numeric=struct.unpack_from('<fffffif',raw,rd.offset)
            if not all(math.isfinite(v) for v in numeric):raise ValueError('Nonfinite numeric prefix')
            row['numeric_prefix']=dict(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param','cast_group_param','select_method','select_range'),numeric))
            row.update(source_resource=source['split_resource_name'],source_offset=source['offset']+start,prefix_length=rd.offset-start+28,
                prefix_sha256=hashlib.sha256(raw[start:rd.offset+28]).hexdigest(),source_slice_sha256=source['sha256'])
            rows.append(row)
    out=dict(schema='original-longzhu-skill-deco-binary-prefix',version=1,id=wanted,rows=rows,occurrences=all_occurrences,
        limitation='Original fixed prefix only; trailing statements and runtime-loaded row equivalence require independent verification.')
    (HERE/'skill_deco_binary.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
