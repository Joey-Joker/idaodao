"""Recover XML NPC opening attributes without relying on the old lossy parser.

Binary serialized tables are deliberately not interpreted by this extractor.
Source offsets, exact raw attributes and legacy-ID mismatches are retained.
"""
from pathlib import Path
import collections, json, mmap, re, xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SOURCE=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
OPEN=re.compile(rb'<mNpcProperty\s+(?:[^>"\']|"[^"]*"|\'[^\']*\')*>')
FIELDS=('dwNpcID','dwNpcIDName','szName','szTitle','mGender','nLevel','enumNpcType',
        'iAvatarID','iAvatarIDName','nTmplID','dwClickEvent','dwClickEventName',
        'fOffsetZ','fScaleXY','fScaleZ','eInteractiveType','bNpcSelectable',
        'm_bUsePositionDirectly','bUseNpcCustomFace','iNpcCustomCareer','iNpcCustomGender',
        'iNpcCustomFashionSetId','bShowNamePanel','nMAX_HP','Remark')

def main():
 rows=[]
 with SOURCE.open('rb') as source,mmap.mmap(source.fileno(),0,access=mmap.ACCESS_READ) as mm:
  for match in OPEN.finditer(mm):
   raw=match.group();raw=raw[:-1].rstrip(b'/')+b'/>'
   a=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).attrib
   if 'dwNpcID' not in a:continue
   rows.append({'source_offset':match.start(),'attributes':{k:a[k] for k in FIELDS if k in a}})
 byid=collections.defaultdict(list)
 for row in rows:byid[row['attributes']['dwNpcID']].append(row)
 old=json.loads((ROOT/'analysis/server_build/out/map_npcs.json').read_text('utf8'))['10001']['npcs']
 checks=[]
 for row in old:
  matches=byid.get(row.get('npc_id'),[])
  checks.append({'old':row,'id_matches':[{'source_offset':r['source_offset'],'attributes':r['attributes']} for r in matches],
                 'exact_name_matches':[r for r in rows if r['attributes'].get('szName')==row['name']]})
 result={'source':str(SOURCE),'source_bytes':SOURCE.stat().st_size,'coverage':'XML mNpcProperty opening attributes only; binary tables need runtime resource snapshot',
         'count':len(rows),'unique_ids':len(byid),'duplicate_ids':[k for k,v in byid.items() if len(v)>1],'rows':rows}
 (HERE/'npc_xml_definitions.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 (HERE/'legacy_jiuhua_id_check.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps({k:v for k,v in result.items() if k not in ('rows','duplicate_ids')},ensure_ascii=False))
 print(json.dumps({'legacy_rows':len(checks),'with_id':sum('npc_id' in c['old'] for c in checks),'with_exact_xml_name':sum(bool(c['exact_name_matches']) for c in checks)},ensure_ascii=False))

if __name__=='__main__':main()
