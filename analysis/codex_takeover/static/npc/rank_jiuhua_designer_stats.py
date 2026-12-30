"""Link original map UI instance IDs to original DesignerStats, without fuzzy names."""
from pathlib import Path
import re,json,xml.etree.ElementTree as ET,collections
HERE=Path(__file__).resolve().parent
text=(HERE/'original_tables/MapUiInstNewTable_0.xml').read_text(encoding='utf8')
text=re.sub(r'\[XlsProp\]="[^"]*"','',text)
root=ET.fromstring(text);markers=[]
for p in root.iter('mItems'):
 if p.get('nMapID')=='10001':markers.append(dict(p.attrib))
byid={int(p['dwInstanceID']):p for p in markers if 'dwInstanceID' in p}
index=json.loads((HERE/'designer_archive_hits.json').read_text(encoding='utf8'))
rows=[]
for source in index:
 for hit in source['hits']:
  path=HERE/hit['file']
  try:r=ET.fromstring(path.read_bytes())
  except Exception:continue
  items=[dict(p.attrib) for p in r.iter('DesignerItem') if p.get('MapID')=='10001']
  if not items:continue
  matched=[x for x in items if int(x.get('InstanceID',-1)) in byid]
  rows.append({'source':source['source'],'frame':hit['frame'],'file':hit['file'],'rows':len(items),'npc_rows':sum('NPCID' in x for x in items),'map_ui_matches':len(matched),'matched':matched,'items':items})
rows.sort(key=lambda x:(x['map_ui_matches'],x['npc_rows'],x['rows']),reverse=True)
(HERE/'jiuhua_designer_candidates.json').write_text(json.dumps({'map_ui_markers':markers,'files':rows},ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'markers':len(markers),'files':len(rows),'top':[{k:v for k,v in r.items() if k not in ('items','matched')} for r in rows[:12]]},ensure_ascii=False))
