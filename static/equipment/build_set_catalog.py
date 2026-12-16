"""Decode retained original EquipSetTable fixed records and member arrays."""
from pathlib import Path
import json,hashlib,struct,collections
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'feature_resources/runtime_20261101_015816/items.jsonl'
def main():
 payloads=[json.loads(l).get('payload',{}) for l in SOURCE.read_text(encoding='utf-8').splitlines()]
 snap=next(p['snapshot'] for p in payloads if p.get('kind')=='equipment_set_snapshot')
 if snap['stride']!=0x148 or snap['size']!=len(bytes.fromhex(snap['vector_hex'])):raise ValueError('set capture shape')
 rows={};groups=collections.defaultdict(list)
 for row in snap['rows']:
  raw=bytes.fromhex(row['raw_hex']);sid=struct.unpack_from('<I',raw)[0]
  if len(raw)!=0x148 or sid!=row['id'] or str(sid) in rows:raise ValueError('set resource identity')
  group=struct.unpack_from('<I',raw,4)[0];level=raw[8]
  members=[]
  for v in row['vectors']:
   if v.get('error') or v['size']%4:raise ValueError('set member vector')
   b=bytes.fromhex(v['hex']);members.append(dict(offset=v['offset'],item_ids=list(struct.unpack('<'+str(len(b)//4)+'I',b))))
  effects=[dict(required_count=struct.unpack_from('<H',raw,off)[0],property_id=struct.unpack_from('<i',raw,off+4)[0],skill_id=struct.unpack_from('<i',raw,off+8)[0]) for off in range(0x108,0x144,12)]
  rows[str(sid)]=dict(id=sid,group_id=group,level=level,members=members,effects=effects,raw_sha256=hashlib.sha256(raw).hexdigest())
  groups[str(group)].append(sid)
 out=dict(schema='original-equipment-set-resources',version=1,source=dict(path=str(SOURCE),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),count=len(rows),stride=0x148,table_offset=0x2a8,vector_offset=0x20),sets=rows,groups={k:sorted(v,key=lambda x:rows[str(x)]['level']) for k,v in groups.items()})
 (HERE/'sets.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print('set rows',len(rows),'groups',len(groups),'skill effects',sum(bool(e['skill_id']) for r in rows.values() for e in r['effects']))
if __name__=='__main__':main()
