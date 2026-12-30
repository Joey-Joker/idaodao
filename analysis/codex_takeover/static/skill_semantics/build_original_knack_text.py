"""Human-authorized21-row original-form text and gameplay gap manifest."""
from pathlib import Path
import ast,json,hashlib
from native_knack_semantics import resources
from native_knack_catalog import KnackCatalog
HERE=Path(__file__).resolve().parents[2];OUT=HERE/'static/skill_semantics'
def sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def build():
 data=resources();catalog=data['catalog'];knack=KnackCatalog();rows=[]
 for gid,meta in sorted(catalog['server_meta'].items(),key=lambda item:int(item[0])):
  if not(meta['career']==13 or int(gid)in(11241006,11241007,11241008)):continue
  group=int(gid);current=knack.row(meta['knack_option_id']);definition=catalog['definitions'][gid];tail=data['tails'][gid]
  if definition['id']!=group or not tail['tips']:raise ValueError('Canonical exact group physical row/tips required')
  variants=[]
  for physical in catalog['groups'][gid]:
   text=data['tails'][str(physical)]['tips']
   if text and text!=tail['tips']:variants.append(dict(physical_id=physical,text=text,definition_sha256=sha(catalog['definitions'][str(physical)]),tail_sha256=sha(data['tails'][str(physical)])))
  module='native_xueyi_mechanics.py'if meta['career']==11 else'native_wanxiang_mechanics.py';code=(HERE/module).read_text('utf8');lines=code.splitlines();locations=[]
  for n in ast.walk(ast.parse(code)):
   if isinstance(n,ast.FunctionDef)and str(group)in'\n'.join(lines[n.lineno-1:n.end_lineno]):locations.append(dict(function=n.name,line=n.lineno))
  rows.append(dict(career=meta['career'],knack_id=current['iKnackID'],group=group,name=current['szKnackName'],
   old_current_text=current['szKnackTips'],text=tail['tips'],canonical_physical_id=group,
   canonical_definition_sha256=sha(definition),canonical_tail_sha256=sha(tail),source_rows=definition['sources'],
   target_groups=definition['level_group_ids'],tip_roots=definition['level_group_tip_ids'],fields=definition['fields'],
   variant_texts_not_merged=variants,render_source=dict(module='QSConfig.AcupointTips',function='SetKnackTips',fields=['Name','Tips'],
    path='static/knack/support_Common_169412251.bin',sha256=hashlib.sha256((HERE/'static/knack/support_Common_169412251.bin').read_bytes()).hexdigest()),
   current_code_module=module,current_code_locations=locations,gameplay_status='pending_source_specific_owner_and_actual_production_tests',
   needed=['Implement canonical text contract at actual cast/hit/incoming/tick owners','Keep shared scalar/callback owners single;do not double original numeric fields','Original field72/73 payload unknown is not implementation proof;missing numeric parameters explicitly LOCAL','Native tooltip publication must use exact original Name+old text guard;INFO1966 contains no description body']))
 if len(rows)!=21 or len({r['name']for r in rows})!=21:raise ValueError('Exact21 unique original authorized text rows required')
 return dict(schema='authorized-original-knack-text-and-gameplay-v1',human_authorized=True,canonical_policy='Exact main physical row id==group;retain other physical text variants separately,never contradictory merged prose',
  rows=rows,source_files=[dict(path='static/knack/catalog.json',sha256=hashlib.sha256((HERE/'static/knack/catalog.json').read_bytes()).hexdigest())],
  gameplay_complete=False,client_started=False,client_render_verified=False)
if __name__=='__main__':
 x=build();p=OUT/'original_knack_text_contracts.json';p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(rows=len(x['rows']),sha256=hashlib.sha256(p.read_bytes()).hexdigest())))
