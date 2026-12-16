"""Find all physical decorator rows in252 selected decorator groups, read-only."""
from audit_deco_prefixes import HERE,SHEN,Reader
import json,struct,hashlib,math,re
def main():
 cat=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'));wanted={r['iSkillDecoID'] for r in cat['tables']['KnackCfgTable'] if r['iSkillDecoID']}
 inv=json.loads((SHEN/'deco_binary_inventory.json').read_text(encoding='utf-8'));en=json.loads((SHEN/'deco_enums.json').read_text(encoding='utf-8'));fields={v:k for k,v in en.items() if k.startswith('DF_')};rows=[];counts=[]
 for src in inv['binary_records']:
  raw=(SHEN/src['slice_file']).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=src['sha256']:raise ValueError('hash')
  pos=0;parsed=[]
  while (at:=raw.find(b'\x1f\0',pos))>=0:
   at+=2;pos=at
   try:
    rd=Reader(raw,at);r=dict(id=rd.number(),group_id=rd.number(),categories=rd.integers(),priority=rd.number(),fields=rd.integers(),type=rd.number(),scope=rd.number(),level_group_ids=rd.strings(),level_group_tip_ids=rd.strings(),skill_categories=rd.integers())
    if r['id']<1 or r['group_id']<1 or r['type'] not in range(4) or r['scope'] not in range(2) or any(v not in fields for v in r['fields']):continue
    nums=struct.unpack_from('<fffffif',raw,rd.offset)
    if not all(math.isfinite(n) for n in nums):continue
    r.update(field_names=[fields[v] for v in r['fields']],numeric_prefix=dict(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param','cast_group_param','select_method','select_range'),nums)),slice=src['slice_file'],slice_offset=at,source_resource=src['split_resource_name'],source_offset=src['offset']+at,prefix_length=rd.offset-at+28)
    parsed.append(r)
   except (ValueError,struct.error,UnicodeError,IndexError):pass
  counts.append(dict(source=src['split_resource_name'],expected=src['candidate_row_count_u32_le'],parsed=len(parsed)))
  for i,r in enumerate(parsed):
   if r['group_id'] not in wanted:continue
   end=parsed[i+1]['slice_offset']-2 if i+1<len(parsed) else len(raw)
   blob=raw[r['slice_offset']:end];r.update(row_length=len(blob),row_sha256=hashlib.sha256(blob).hexdigest(),ascii_tokens=[dict(offset=m.start(),text=m.group().decode('ascii')) for m in re.finditer(rb'[A-Za-z_][A-Za-z0-9_]{2,}',blob)])
   rows.append(r)
 out=dict(schema='native-knack-decorator-group-audit',wanted_groups=len(wanted),rows=rows,source_counts=counts,limits='Prefix semantic fields and raw trailing token evidence only; grouped application and full statements need native proof.')
 (HERE/'DECO_GROUP_AUDIT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print('records',len(rows),'ids',len({r['id'] for r in rows}),'groups',len({r['group_id'] for r in rows}))
 print('source mismatches',[r for r in counts if r['parsed']!=r['expected']])
 for r in rows:
  if r['group_id'] in (19001100,19001200,19001300) and r['source_resource'].endswith('Retail'):print(r)
if __name__=='__main__':main()
