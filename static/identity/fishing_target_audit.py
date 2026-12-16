"""Retain exact native fishing target and refresh eligibility evidence; no client execution."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from identity_fishing_catalog import Catalog

def main():
 c=Catalog(); rows=c.rows('Data.Table.Fish.FishGroupRefreshTable','nId')
 paths=['fishing_target_native.txt','fishing_target_native_more.txt','fishing_target_type_native.txt','fishing_target_word0_native.txt','fishing_picker_class.txt','activity_resources_20261101_080013.json','resource_tables/compiler_1897184.xml']
 out=dict(schema='original-fishing-target-refresh-evidence',version=1,
  sources=[dict(file=n,sha256=hashlib.sha256((HERE/n).read_bytes()).hexdigest()) for n in paths],
  target_type2=dict(wire='>4i',fields=['terrain_layer','world_x','world_y','encoded_world_z'],
    signed=True,not_float=True,
    codec='396CA7D..396CAF3 reads four BE32;396CC89 labels targetPosition;396CCB0 prints each %d.',
    source='1A76915..1A76942: picker+20 -> ManPlayer+3A80; picker floatXYZ+14/+18/+1C trunc toward zero -> +3A84/+88/+8C. 1A76D18..1A76D27 copies16bytes to 172 union.',
    terrain_layer='1A76F70 calls1812650 and1A76F75..78 writes outlayer to first word. 18126C8 special provider225 mode gives0;1812917 normal ground0;1812962..1812A28 searches1..7;1812A23/1812AC9 write chosen layer. It is not actor plane or AreaCfg group plane.',
    xy_scale=1,
    z_encoding='1A76FB1..1A76FC7 uses divisor2 when provider67EF350+225 false,1 otherwise; signed integer division toward zero. Mode cannot be inferred from the request alone.',
    allowed_for_proxy='XY-only original area membership may use signed x/y directly; retain encoded_z and terrain_layer separately. Caller must not reinterpret terrain_layer as map/plane or automatically multiply Z without trusted mode.',
    original_skill97085_type='Unobserved actual outgoing request. Retained FullSkill+B8=2. Generic1A79CC4..1A79E51 maps method2 to type3(empty union), method3 to type2. 1A7AF4D can restore target type2 from current aim skill. Only actual received type2 proves explicit point; do not manufacture a point for type3.'),
  target_type4=dict(wire='>8i',name='targetLine',evidence='396CAFB..396CB71 eight BE32;396CD1F debug targetLine and eight %d. Not established as a97085 payload; reject for this point-only fishing adapter.'),
  refresh=dict(total=len(rows),condition_count=sum(bool(r.get('szShowConditionScript'))for r in rows.values()),
   has_time_of_day_columns=False,
   fields=sorted({k for r in rows.values()for k in r}),
   interval_semantics='Original compiler1897184: nRefreshInterv is seconds after fishing group is exhausted; not periodic epoch redistribution.',
   condition_rows=[dict(refresh_id=i,map_id=int(r['nMapId']),script=r['szShowConditionScript'])for i,r in rows.items()if r.get('szShowConditionScript')],
   supported_filter='Map must match, source geometry must exist, trusted native plane context must pass, script must be empty unless caller has a proven exact evaluator; required bait must match original nFishBaitId. Min/max/count constraints are original fields. Active chosen areas and exhaustion clock are explicit local server lifecycle reconstruction.',
   not_joined='AnonymousFishAppearInfo is a display/appearance table; no recovered consumer proves its schedule filters every FishGroupRefresh row. Do not impose it on ordinary unconditional groups.'))
 (HERE/'fishing_target_refresh_evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(dict(refresh_count=len(rows),conditional=out['refresh']['condition_count'],wire=out['target_type2']['wire'])))
if __name__=='__main__':main()
