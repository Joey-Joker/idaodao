"""Cross-check original XML geometry against the parent-owned retained RPM batch."""
from collections import Counter
from pathlib import Path
import hashlib,json,os
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'activity_resources_20261101_080013.json'

def main():
    geo_path=HERE/'fishing_geometry_catalog.json';geo=json.loads(geo_path.read_text(encoding='utf-8'));capture=json.loads(SOURCE.read_text(encoding='utf-8'))
    if capture.get('read_only')is not True or capture.get('method')!='ReadProcessMemory':raise ValueError('Pure original RPM provenance')
    observed=capture['snapshot']['fishing_regions']
    if observed['missing']:raise ValueError('Incomplete requested area groups')
    mid=observed['map_id'];rows=geo['maps'][str(mid)]['rows'];verified={};count=0
    keys=('area_id','x','y','z','radius','half_x','half_y')
    def signature(r):return tuple(r[k]for k in keys)+(0 if r['shape']in(0,'AREA_SHAPE_CIRCLE')else 1,)
    for group in observed['groups']:
        aid=group['area_id'];original=[r for r in rows if r['area_id']==aid]
        if Counter(signature(r)for r in original)!=Counter(signature(r)for r in group['rows']):raise ValueError('Original XML/native geometry mismatch: '+str(aid))
        raw=bytes.fromhex(group['raw_group'])
        verified[str(aid)]=dict(plane=group['plane'],plane_bypass=bool(raw[0x90]),instances=len(original))
        count+=len(original)
    doc=dict(schema='original-area-native-verification',version=1,map_id=mid,groups=verified,instances=count,
             source=dict(file=SOURCE.name,sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),session=capture['session'],exe_sha256=capture['exe_sha256']),
             geometry_catalog_sha256=hashlib.sha256(geo_path.read_bytes()).hexdigest(),
             evidence='Each requested native OneArea identity/shape/XY/Z/radius/half axes multiset equals original AreaCfg XML normalization. Group plane read directly; no default plane guessed.')
    target=HERE/'fishing_geometry_native_verification.json';tmp=target.with_suffix('.json.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,target)
    print(json.dumps(dict(map=mid,groups=len(verified),instances=count,planes=sorted({r['plane']for r in verified.values()}))))
if __name__=='__main__':main()
