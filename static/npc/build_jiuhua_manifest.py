"""Canonical original Jiuhua markers and DesignerStats instance joins.

No approximate name matching. Unknown height, heading and template validity
remain explicit instead of silently turning into zero/default values.
"""
from pathlib import Path
import json,hashlib,collections
HERE=Path(__file__).resolve().parent
d=json.loads((HERE/'jiuhua_designer_candidates.json').read_text(encoding='utf8'))
selected=d['files'][0];source=HERE/selected['file']
byid={int(r['InstanceID']):r for r in selected['items']}
rows=[];unresolved=[]
for marker in d['map_ui_markers']:
 instance=int(marker['dwInstanceID']);placement=byid.get(instance)
 if placement is None:
  unresolved.append({'instance_id':instance,'marker':marker,'reason':'not_in_selected_original_designer_stats'});continue
 rows.append({'instance_id':instance,'template_id':int(placement['NPCID']) if 'NPCID' in placement else None,
  'display_name':marker.get('szName'),'function':marker.get('szDesc'),'icon':marker.get('szIcon'),
  'map_ui_type':int(marker['iType']) if marker.get('iType','').isdigit() else marker.get('iType'),
  'position':{'x':float(placement['PosX']),'y':float(placement['PosY']),'z':None},
  'heading':None,'object_type':placement['ObjectType'],'native_template_verified':False,
  'original_marker':marker,'original_placement':placement})
all_npcs=[{'instance_id':int(r['InstanceID']),'template_id':int(r['NPCID']),
           'position':{'x':float(r['PosX']),'y':float(r['PosY']),'z':None},'heading':None,
           'original_placement':r} for r in selected['items'] if 'NPCID' in r]
doc={'schema':'tianya-original-jiuhua-npc-resource-manifest','version':1,'map_id':10001,
 'sources':{'designer_stats':{'archive':selected['source'],'frame':selected['frame'],
    'extracted_file':selected['file'],'sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
    'original_rows':selected['rows'],'original_npc_rows':selected['npc_rows']},
    'map_ui':{'file':'original_tables/MapUiInstNewTable_0.xml','sha256':hashlib.sha256((HERE/'original_tables/MapUiInstNewTable_0.xml').read_bytes()).hexdigest()}},
 'selection_evidence':{'method':'exact_map_and_instance_id_join','map_ui_matches':selected['map_ui_matches'],'map_ui_total':len(d['map_ui_markers']),'next_candidate_map_ui_matches':d['files'][1]['map_ui_matches']},
 'limitations':['DesignerStats contains no height or heading attributes.',
  'NPCID identifies the original requested template but has not yet been verified against the current loaded native NpcTable.',
  'The full DesignerStats includes story and encounter instances; no quest/phase or automatic-spawn eligibility is inferred.',
  'Display names and functions come from the original MapUiInstNewTable, linked by InstanceID, never by approximate name.'],
 'service_npcs':rows,'unresolved_service_markers':unresolved}
(HERE/'jiuhua_service_npcs.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
(HERE/'jiuhua_all_designer_npcs.json').write_text(json.dumps({'schema':'tianya-original-designer-npc-points','map_id':10001,'source':doc['sources']['designer_stats'],'automatic_spawn_eligibility':'unresolved','rows':all_npcs},ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'service_npcs':len(rows),'unresolved':len(unresolved),'all_designer_npcs':len(all_npcs),'template_ids':sorted({r['template_id'] for r in rows if r['template_id'] is not None})},ensure_ascii=False))
