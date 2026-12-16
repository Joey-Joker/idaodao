"""Normalize original AreaCfg rows using native OneArea96-byte field semantics."""
from pathlib import Path
from decimal import Decimal
import hashlib,json,os,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent

def parse(path):return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',path.read_bytes()))
def i32(raw):
    n=int(Decimal(raw))
    if not -2**31<=n<=2**31-1:raise ValueError('Original OneArea i32 bounds')
    return n

def main():
    source_path=HERE/'fishing_region_sources.json';source=json.loads(source_path.read_text(encoding='utf-8'))
    maps={};sources=[]
    for s in source['rows']:
        if not s['path'].endswith('AreaCfg.xml'):continue
        # Only the exact runtime loader root/sub path is authoritative. The
        # discovery probe also tried root-only editor files; those are excluded.
        if len(s['path'].split('\\'))!=5:continue
        file=HERE/s['file']
        if hashlib.sha256(file.read_bytes()).hexdigest()!=s['sha256']:raise ValueError('AreaCfg source changed')
        root=parse(file)
        if root.tag!='ResAreaCfg':raise ValueError('Original AreaCfg root')
        rows=[]
        for e in root.iter():
            if 'AreaID'not in e.attrib:continue
            a=dict(e.attrib)
            if a['AreaType']not in ('AREA_SHAPE_CIRCLE','AREA_SHAPE_RECTANGLE')or a.get('TemplateFlag')!='None':raise ValueError('Unsupported original area geometry')
            rows.append(dict(area_id=i32(a['AreaID']),instance_id=i32(a['InstanceID']),shape=a['AreaType'],
                             x=i32(a['PosX']),y=i32(a['PosY']),z=i32(a['PosZ']),
                             radius=i32(a['LRange']),half_x=i32(a['LHeight']),half_y=i32(a['LWidth']),
                             raw=a))
        key=str(s['map_id'])
        if key in maps:raise ValueError('Ambiguous original map AreaCfg')
        maps[key]=dict(map_id=s['map_id'],name=s['map_name'],source_sha256=s['sha256'],rows=rows)
        sources.append(s)
    refresh_path=next((HERE/'resource_tables').glob('*FishGroupRefresh*xml'));refresh=[];missing=[]
    for e in parse(refresh_path).iter():
        if 'nMapId'not in e.attrib:continue
        a=dict(e.attrib);mid=i32(a['nMapId']);ids=[i32(v)for v in a['RegionId'].split(';')]
        counts={rid:sum(row['area_id']==rid for row in maps.get(str(mid),{}).get('rows',[]))for rid in ids}
        row=dict(refresh_id=i32(a['nId']),map_id=mid,region_ids=ids,instance_counts={str(k):v for k,v in counts.items()},geometry_complete=all(counts.values()),raw=a)
        refresh.append(row)
        if not row['geometry_complete']:missing.append(dict(refresh_id=row['refresh_id'],map_id=mid,missing_region_ids=[rid for rid,n in counts.items()if not n]))
    doc=dict(schema='original-map-area-geometry',version=1,maps=maps,sources=sources,fish_refresh=refresh,
             fish_refresh_source_sha256=hashlib.sha256(refresh_path.read_bytes()).hexdigest(),missing_fishing_geometry=missing,
             native=dict(loader='2F22AF0→2F22B7E Data.server.%s.%s→2F22BB5 .AreaCfg→2F22C29 load',
                         reflection='3087DE1..30880E4 OneArea ID0/type4/XY8,C/Z10/EnableRH14/RH18,RH2_1C/Width20/Height24/Range28; i32 scalar reflection',
                         contains='1F78E00..1F78FA8: XY union, CIRCLE radius²>dx²+dy²;RECT abs(dx)<=LHeight and abs(dy)<=LWidth; float32 arithmetic',
                         dimensions='LRange is radius; LHeight/LWidth are already half extents. Do not divide by2.',
                         boundary='Circle excludes circumference; rectangle includes edge.',
                         plane_policy='1F78E66..1F78EA1 gates active area group plane using local player+898 and group+4; not part of XY row geometry.',
                         height_policy='Native XY contains does not read Z,EnableRH,RegionHeight fields. Fishing on-land/float-water are separate prerequisites.'),
             scope=['Each AreaID may have multiple original InstanceID rows; containment is their union.',
                    'This catalog supplies original geometric membership only, not fishing-time/bait/plane/water eligibility.',
                    'Original fractional XML lengths are retained in raw; native scalar reflection is signed i32. Normalization truncates toward zero.',
                    'No guessed radius, polygon or random fishing location is generated.'])
    target=HERE/'fishing_geometry_catalog.json';tmp=target.with_suffix('.json.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,target)
    print(json.dumps(dict(maps=len(maps),instances=sum(len(v['rows'])for v in maps.values()),refresh_rows=len(refresh),complete_refresh=sum(v['geometry_complete']for v in refresh),missing_maps=sorted({r['map_id']for r in missing}))))
if __name__=='__main__':main()
