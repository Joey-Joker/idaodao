"""Export exact retained rating XML literals, retaining old/new variants."""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
scan=json.loads((HERE/'resource_scan.json').read_text(encoding='utf-8'))
result=[]
for entry in scan['tables']:
    if not (entry['name'].startswith('stUnitAttr') or entry['name']=='UNIT_PRIME_ATTR_LEVEL_RES_TABLE'
      or entry['name'].endswith(('XinFa2ChengwuGongliTable','XinFa2NingxinQualityGongliTable'))):continue
    raw=(HERE/entry['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=entry['sha256']:raise ValueError('Evidence changed')
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',raw.decode('utf-8-sig'))
    root=ET.fromstring(text)
    rows=[dict(e.attrib) for e in root.iter() if ('m_nCareer' in e.attrib or 'level' in e.attrib
       or 'm_nGongliFixed' in e.attrib or any(k.endswith('TransRatio')for k in e.attrib))]
    result.append(dict(entry,rows=rows))
doc={'schema':'native-rating-resource-evidence','version':1,'tables':result,
 'native_evidence':{
   'ZhanliTrans_world':'18F8 (load1CA9DAC/store1CA9DDF; pointer reflection1CD0977)',
   'JianxinTrans_world':'1900, next load after Data.Table.UnitAttrJianxinTrans',
   'PrimeGrowth_world':'440 (m_spUnitPrimeAttrLevelTable offset registration1CB2435)',
   'coefficient_preview':'1E621E0,1E670E0: career*10C reads; 1E61780 calls1E634D0 to map coefficient fields; this is an equipment/preview path, not proven full-player total formula',
   'PrimeGrowth_gongli_row_field':'24 (reflection4C224AC/4C224CE)',
   'original_resource_enum':'E_RES_ATTR_ZHANLI enum93; do not use this as515 wire index',
   'wire_domain':'Parent protocol audit establishes515 wire91=Gongli and99=PVE Zhanli; different domain from resource enum93 and XML Id92.',
   'total_sync':'Retained protocol/actor_attr_apply.txt 2F922EC explicitly logs server current gongli/oldGongli/zhanli/oldZhanli',
 },
 'limitations':[
  'Raw original decimal strings retained; no fabricated normalization or missing coefficient values.',
  'PrimeGrowth has2800 rows but onlyprime_attr_renjin andprime_attr_gongli serialized; no recovered nonzero five-core defaults.',
  'No consumer was proved summingPrimeGrowth1..level. Neither row130=48 nor cumulative4331 may be asserted as official total.',
  'TwoJianxin XML variants are kept: anonymous legacy1row and career-keyed14row. Runtime row-count/current selection needs separate verification.',
  'Server stat aggregation, rounding/stacking and affects_zhanli exclusions have not been recovered end-to-end.',
  'Do not derive a rating from attr_zhanli_restore, ZhanliMax resource bars, or HighestGongliScoreTable threshold bonus.',
  'ShenbingNotAffectZhanli ops may change actual stats while excluded from rating; a naive score of final fight stats would wrongly include them.'
 ]}
(HERE/'rating_resources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print([(t['name'],t['offset'],len(t['rows']))for t in result])
