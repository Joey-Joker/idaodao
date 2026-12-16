"""Original AreaCfg geometric membership, shared by fishing and other activities.

Geometry follows native1F78E00's XY arithmetic and union semantics.
Callers can filter by the AreaCfg aligned layer. Plane, activity and water
checks still belong to the caller.
It does not replace them with arbitrary Z bounds or a distance-to-center guess.
"""
from pathlib import Path
import copy,hashlib,json,math,struct
PATH=Path(__file__).resolve().parent/'static/identity/fishing_geometry_catalog.json'

def _f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]

def plane_eligible(group_plane,current_plane,*,bypass=False):
    """1F78E66..1F78F16, when original self cache is present.

    The caller must supply both original values; there is no guessed plane0.
    Native group's byte+90 bypasses this gate when nonzero.
    """
    if type(bypass)is not bool or any(type(v)is not int or not -2**31<=v<2**31 for v in (group_plane,current_plane)):raise ValueError('Original area plane scalars')
    return bypass or (group_plane==0 if current_plane<=0 else group_plane!=0 and group_plane==current_plane)

def contains_row(row,position):
    if not isinstance(position,(tuple,list))or len(position)not in (2,3):raise ValueError('Area XY/XYZ position required')
    if any(type(x)not in (int,float)or not math.isfinite(x)for x in position):raise ValueError('Finite area position required')
    try:
        dx=_f32(_f32(position[0])-_f32(row['x']));dy=_f32(_f32(position[1])-_f32(row['y']))
        if row['shape']=='AREA_SHAPE_CIRCLE':
            radius=_f32(row['radius'])
            if radius<0:return False
            return _f32(radius*radius)>_f32(_f32(dx*dx)+_f32(dy*dy))
        if row['shape']=='AREA_SHAPE_RECTANGLE':return abs(dx)<=_f32(row['half_x'])and abs(dy)<=_f32(row['half_y'])
    except (OverflowError,struct.error):raise ValueError('Area float32 bounds')from None
    raise ValueError('Unknown original area shape')

class RegionCatalog:
    def __init__(self,path=PATH):
        self.document=json.loads(Path(path).read_text(encoding='utf-8'))
        if self.document.get('schema')!='original-map-area-geometry':raise ValueError('Original geometry catalog schema')
        self._maps={int(k):v for k,v in self.document['maps'].items()};self._by_id={}
        for mid,m in self._maps.items():
            for row in m['rows']:self._by_id.setdefault((mid,row['area_id']),[]).append(row)
        self._verified={}
        verification_path=Path(path).with_name('fishing_geometry_native_verification.json')
        if verification_path.exists():
            v=json.loads(verification_path.read_text(encoding='utf-8'))
            if v.get('geometry_catalog_sha256')==hashlib.sha256(Path(path).read_bytes()).hexdigest():
                self._verified[int(v['map_id'])]=v

    def regions(self,map_id,area_id):return tuple(copy.deepcopy(self._by_id.get((map_id,area_id),[])))
    def map_ids(self):return tuple(sorted(self._maps))

    def native_plane_context(self,map_id,area_id):
        """Retained original group metadata, None when no native proof exists."""
        v=self._verified.get(map_id);r=v.get('groups',{}).get(str(area_id))if v else None
        if r is None:return None
        return dict(group_plane=r['plane'],plane_bypass=r['plane_bypass'],verification_source_sha256=v['source']['sha256'])

    def contains(self, map_id, area_id, position, *, layer=None):
        """Original XY membership, optionally restricted to the area's aligned layer."""
        return any(
            (layer is None or int(row['raw']['AlignedLayer']) == layer) and contains_row(row, position)
            for row in self._by_id.get((map_id, area_id), ())
        )

    def fishing_refreshes(self,map_id):
        return tuple(copy.deepcopy(r)for r in self.document['fish_refresh']if r['map_id']==map_id)

    def nearby_fishing_regions(self,map_id,position,limit=10):
        """Diagnostic ordering of original centers; not a distance eligibility test."""
        if type(limit)is not int or not 0<=limit<=100:raise ValueError('Area diagnostic limit')
        allowed={i for r in self.document['fish_refresh']if r['map_id']==map_id for i in r['region_ids']}
        out=[]
        for aid in allowed:
            for row in self._by_id.get((map_id,aid),[]):
                out.append(dict(area_id=aid,instance_id=row['instance_id'],x=row['x'],y=row['y'],z=row['z'],shape=row['shape'],radius=row['radius'],half_x=row['half_x'],half_y=row['half_y'],distance=math.hypot(position[0]-row['x'],position[1]-row['y'])))
        return tuple(sorted(out,key=lambda r:(r['distance'],r['area_id'],r['instance_id']))[:limit])
