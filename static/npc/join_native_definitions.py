"""Join exact live original NpcTable IDs to the static Jiuhua placements.

Only writes resource manifests. Does not touch game/server code or role state.
"""
from pathlib import Path
import sys,json,hashlib,collections
HERE=Path(__file__).resolve().parent

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def join(snapshot):
 snapshot=Path(snapshot).resolve();definitions={};table=None;done=None
 for line in snapshot.read_text(encoding='utf8').splitlines():
  p=json.loads(line).get('payload',{})
  if p.get('kind')=='npc_definition_table':table=p
  elif p.get('kind')=='npc_definition_done':done=p
  elif p.get('kind')=='npc_definition_batch':
   for row in p['rows']:
    key=row['id']
    if key in definitions:raise ValueError('Duplicate native NPC template ID')
    definitions[key]=row
 if table is None or done is None or done['count']!=len(definitions):raise ValueError('Incomplete native NPC capture')
 path=HERE/'jiuhua_service_npcs.json';doc=json.loads(path.read_text(encoding='utf8'))
 wanted={r['template_id'] for r in doc['service_npcs']}
 missing=sorted(wanted-definitions.keys())
 if missing:raise ValueError('Missing exact native NPC definitions: '+str(missing))
 identity=snapshot.with_name('identity.json')
 source={'raw_snapshot':str(snapshot.relative_to(HERE)),'sha256':sha(snapshot),
  'table_count':table['total_count'],'row_stride':table['stride'],'captured_template_count':len(definitions),
  'layout_evidence':'world+2F8 NpcTable; vector78/80; stride288; fields4937284..493E448'}
 if identity.exists():source.update(identity_file=str(identity.relative_to(HERE)),identity_sha256=sha(identity))
 doc['sources']['native_definitions']=source
 doc['limitations']=[x for x in doc['limitations'] if 'not yet been verified' not in x]
 note='Exact template IDs and full native definitions are verified from the captured native table; this does not verify absent height, heading, or service interaction handlers.'
 if note not in doc['limitations']:doc['limitations'].append(note)
 eligible=[];excluded=[];differences=[]
 for row in doc['service_npcs']:
  definition=definitions[row['template_id']]
  row.update(native_template_verified=True,verified=True,native_definition=definition,
             name=definition['name'],entity_name=definition['name'])
  row['map_ui']={'display_name':row['original_marker'].get('szName'),'function':row.get('function'),
                 'icon':row.get('icon'),'type':row.get('map_ui_type')}
  assert row['position']['z'] is None and row['heading'] is None,'Terrain/heading must remain unresolved in this resource stage'
  if definition['name']!=row['map_ui']['display_name']:
   differences.append({'instance_id':row['instance_id'],'template_id':row['template_id'],
                       'map_ui_name':row['map_ui']['display_name'],'native_name':definition['name']})
  if definition['type']!=1:
   row['world_npc_load_eligible']=False
   row['load_exclusion_reason']='original_marker_conflicts_with_current_nonservice_native_type'
   excluded.append({'instance_id':row['instance_id'],'template_id':row['template_id'],
     'map_ui_name':row['map_ui']['display_name'],'native_name':definition['name'],
     'native_type':definition['type'],'reason':row['load_exclusion_reason']})
  else:
   row['world_npc_load_eligible']=True
   row.pop('load_exclusion_reason',None)
   eligible.append({'instance_id':row['instance_id'],'template_id':row['template_id'],
     'name':definition['name'],'title':definition['title'],'position':dict(row['position']),
     'heading':None,'map_ui':row['map_ui']})
 doc['verification']={'exact_template_count':len(wanted),'exact_template_matches':len(wanted),
  'placement_count':len(doc['service_npcs']),'eligible_world_npcs':len(eligible),
  'excluded_current_nonservice_templates':excluded,'name_differences':differences}
 path.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
 ids={row['template_id'] for row in eligible}
 minimal={'schema':'tianya-local-world-npc-resource-load','version':1,'map_id':10001,
  'source_manifest':path.name,'source_manifest_sha256':sha(path),
  'native_definition_source':source,'height_policy':'unresolved_requires_native_terrain_query',
  'heading_policy':'unresolved_no_original_heading_source',
  'npcs':eligible,'definitions':{str(key):definitions[key] for key in sorted(ids)},
  'excluded':excluded,'unresolved_service_markers':doc['unresolved_service_markers']}
 target=HERE/'jiuhua_world_npcs.json';target.write_text(json.dumps(minimal,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({'native_templates':len(wanted),'verified_placements':len(doc['service_npcs']),
   'load_eligible':len(eligible),'excluded':len(excluded),'name_differences':len(differences),
   'minimal_manifest':target.name},ensure_ascii=False))
if __name__=='__main__':join(sys.argv[1])
