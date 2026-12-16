"""Build exact nine-medicine facts from retained pure RPM; atomically replace catalog."""
from pathlib import Path
import argparse,hashlib,json,os,re,struct
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'static/identity'
SOURCE=HERE/'activity_resources_20261101_083330.json'
def find(node,schema):
 if isinstance(node,dict):
  if node.get('schema')==schema:return node
  for value in node.values():
   found=find(value,schema)
   if found is not None:return found
 elif isinstance(node,list):
  for value in node:
   found=find(value,schema)
   if found is not None:return found
 return None

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--supplement',type=Path);args=ap.parse_args()
 capture=json.loads(SOURCE.read_text(encoding='utf-8'));source=find(capture,'original-vitality-item-resource-rpm-v1')
 if source is None or not source['read_only']or source['missing']:raise ValueError('Complete original vitality medicines required')
 sources=[dict(file=str(SOURCE.relative_to(ROOT)),sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest())];detail={};limits={}
 if args.supplement:
  sub=json.loads(args.supplement.read_text(encoding='utf-8'));d=find(sub,'original-vitality-item-details-rpm-v1');l=find(sub,'original-vitality-item-count-limits-rpm-v1')
  if d:
   if not d['read_only']:raise ValueError('Original read-only detail capture required')
   detail={r['template_id']:r for r in d['rows']}
  if l:
   if not l['read_only']or l['missing']:raise ValueError('Complete original medicine limits required')
   limits={str(r['id']):dict(r,week_minute=struct.unpack_from('<i',bytes.fromhex(r['raw']),0x1c)[0],native_verified=True)for r in l['rows']}
  sources.append(dict(file=str(args.supplement.resolve()),sha256=hashlib.sha256(args.supplement.read_bytes()).hexdigest()))
 items={}
 for r in source['rows']:
  m=re.fullmatch(r'ActorAddVitality\((\d+)\)',r['other_effect'].strip())
  cond=re.fullmatch(r'return\s+ActorCanAddVitality\((\d+)\)',r['use_condition'].strip())
  if not m or not cond or m[1]!=cond[1]or r['use_num']!=1 or r['skill_effect']or r['preprocess_type']or r['extra_effect_type']or r['ext_param_type']:raise ValueError('Unsupported original vitality medicine effect')
  tid=r['template_id'];d=detail.get(tid)
  raw=bytes.fromhex(r['raw']);row=dict(template_id=tid,name=r['name'],restore_amount=int(m[1]),level_min=r['level_min'],level_max=r['level_max'],
   count_limit_id=r['count_limit_id'],fCDLength=r['cooldown'],gcd_vectors=r['cooldown_vectors'],use_condition=r['use_condition'],other_effect=r['other_effect'],
   qualifications_verified=bool(d),martial_art_demand=d['martial_art_demand']if d else None,job_demand=d['job_demand']if d else None,sex_demand=d['sex_demand']if d else None,
   other_client_effect=d['other_client_effect']if d else None,other_batch_effect=d['other_batch_effect']if d else None,
   source=dict(capture=sources[0],row_sha256=r['raw_sha256'],detail_capture=sources[-1]if d else None))
  if d and(d['other_client_effect']or d['other_batch_effect']or d['batch_use_num_max']!=1 or d['gcd_group_ids']):raise ValueError('Unsupported extra native medicine effects')
  items[str(tid)]=row
 out=dict(schema='original-vitality-medicine-catalog-v1',version=1,sources=sources,items=items,count_limits=limits,
  native_condition='Registry5327790 ActorCanAddVitality→217F910,0arg/current<max after1D9FBB0. Exact9 resource strings carry one amount argument; client compatibility must remove that argument only.',
  cooldown_evidence='fCDLength+150 reflection4B51A99; native CD manager1B275F5..1B27611 converts internal duration by0.001 for seconds. Direct resource→instance assignment is server-side and absent here. Coordinator must explicitly choose cd_unit_ms=1.',
  local_boundary='period_keys uses exact native UTC+8 offset and week_day0→Monday1 from2478200; no implicit system timezone or reset guesses.')
 dest=HERE/'identity_vitality_items_catalog.json';temp=dest.with_suffix('.tmp');temp.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,dest)
 print(json.dumps(dict(rows=len(items),qualifications=sum(r['qualifications_verified']for r in items.values()),limits=len(limits))))
if __name__=='__main__':main()
