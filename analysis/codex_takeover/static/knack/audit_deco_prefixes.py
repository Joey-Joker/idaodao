"""Audit the252 original Knack SkillDeco prefixes without executing the client."""
from pathlib import Path
import hashlib,json,struct,sys,math
HERE=Path(__file__).resolve().parent
SHEN=HERE.parent/'shenbing';sys.path.insert(0,str(SHEN))
from parse_deco_binary_headers import Reader
def main():
 cat=json.loads((HERE/'catalog.json').read_text(encoding='utf-8'))
 opts=[r for r in cat['tables']['KnackCfgTable'] if r['iSkillDecoID']]
 wanted={r['iSkillDecoID'] for r in opts}
 inv=json.loads((SHEN/'deco_binary_inventory.json').read_text(encoding='utf-8'))
 enums=json.loads((SHEN/'deco_enums.json').read_text(encoding='utf-8'))
 fn={v:k for k,v in enums.items() if k.startswith('DF_')}
 out=[]
 for src in inv['binary_records']:
  raw=(SHEN/src['slice_file']).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=src['sha256']:raise ValueError('source changed')
  for did in sorted(wanted):
   pos=0
   while (at:=raw.find(struct.pack('<I',did),pos))>=0:
    pos=at+4
    if raw[at-2:at]!=b'\x1f\0':continue
    rd=Reader(raw,at)
    try:
     r=dict(id=rd.number(),group_id=rd.number(),categories=rd.integers(),priority=rd.number(),fields=rd.integers(),type=rd.number(),scope=rd.number(),level_group_ids=rd.strings(),level_group_tip_ids=rd.strings(),skill_categories=rd.integers())
     if r['id']!=did or r['type'] not in range(4) or r['scope'] not in range(2) or any(f not in fn for f in r['fields']):raise ValueError('invalid prefix')
     vals=struct.unpack_from('<fffffif',raw,rd.offset)
     if not all(math.isfinite(v) for v in vals):raise ValueError('nonfinite')
     r['numeric_prefix']=dict(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param','cast_group_param','select_method','select_range'),vals))
     r['field_names']=[fn[f] for f in r['fields']]
     r.update(source_resource=src['split_resource_name'],source_offset=src['offset']+at,slice=src['slice_file'],slice_offset=at,prefix_length=rd.offset-at+28,sha256=hashlib.sha256(raw[at:rd.offset+28]).hexdigest())
     out.append(r)
    except (ValueError,struct.error,UnicodeError):pass
 groups={str(d):[r for r in out if r['id']==d] for d in wanted}
 missing=[d for d in wanted if not groups[str(d)]]
 report=dict(schema='read-only-knack-deco-prefix-audit',count=len(wanted),missing=missing,by_id=groups,options=opts,limits='Fixed prefix only; trailing compiled statements not yet parsed. No live loaded row equivalence proven.')
 (HERE/'DECO_PREFIX_AUDIT.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print('wanted',len(wanted),'found',len(wanted)-len(missing),'records',len(out),'missing',missing)
 for d in (19001100,19001200,19001300):print(json.dumps(groups.get(str(d)),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
