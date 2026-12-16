"""Material policies copied from the running client's original dye tables."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import json

SOURCE=Path(__file__).resolve().parent/'static/mall/dye_resources/original_dye_catalog.json'

@lru_cache(maxsize=1)
def catalog():
    data=json.loads(SOURCE.read_bytes())
    return dict(basic={(r['fashion_id'],r['gender']):r for r in data['rows']},
        **{name:{r['id']:r for r in rows}for name,rows in data['extra'].items()})

def basic_cost(fashion_id,gender,dye,*,save=False,resources=None):
    resources=catalog()if resources is None else resources
    row=resources['basic'].get((fashion_id,gender))
    if dye['type']in(1,2)and row is None:raise ValueError('fashion_dye_resource_missing')
    cost=Counter()
    if dye['type']==1:
        if not row['hue_items'] and not row['sat_items']:raise ValueError('basic_dye_not_supported_for_fashion')
        bits=dye['bits'];hue,sat,lum,spec=dye['values']
        if bits&~15:raise ValueError('basic_dye_bits')
        if bits&1 and(not row['need_hue']or not 0<=hue<=1):raise ValueError('basic_dye_hue')
        for bit,value,lo,hi in zip((2,4,8),(sat,lum,spec),row['limits'][::3],row['limits'][1::3]):
            if bits&bit and not lo-0.000001<=value<=hi+0.000001:raise ValueError('basic_dye_range')
        for bit,prefix in ((1,'hue'),(2,'sat'),(4,'lum'),(8,'spec')):
            if not bits&bit:continue
            items=row[prefix+'_items'];counts=row[prefix+'_counts']
            if not items and not counts:continue
            if len(items)!=1 or len(counts)!=1 or items[0]<=0 or counts[0]<=0:raise ValueError('basic_dye_material_resource')
            cost[items[0]]+=counts[0]*(100+row['add_percent']if save else 100)
    elif dye['type']==2:
        if dye['config']not in row['configs']:raise ValueError('dye_config_not_for_fashion')
        config=resources['colors'].get(dye['config'])
        if config is None:raise ValueError('dye_config_missing')
        if any(dye['bling']):raise ValueError('bling_material_policy_pending')
        from role_fashion_projection import _definitions
        slots=_definitions(None)[str(fashion_id)]['allowed_set_slots']
        # Original2704A50 maps head/body/wrist/leg/hair to the five costs.
        positions={0:0,2:1,3:2,6:3,17:4}
        types={positions[i]for i in slots if i in positions}
        if len(types)!=1:raise ValueError('dye_config_fashion_position')
        part=types.pop()
        if not config['enabled'][part]:raise ValueError('dye_config_disabled_part')
        cost[config['item']]+=config['counts'][part]*(100+config['add_percent']if save else 100)
    elif dye['type']==3:
        prefab=resources['prefabs'].get(dye['prefab'])
        scheme=resources['schemes'].get(dye['scheme'])
        if prefab is None or prefab['fashion_id']!=fashion_id or not prefab['genders'][gender]:raise ValueError('freely_dye_prefab')
        if scheme is None or (scheme['fashion_id'],scheme['gender'])!=(fashion_id,gender):raise ValueError('freely_dye_scheme')
        areas=dye['areas'];values=dye['values']
        # Original350A358 always sends twelve bytes, indexed by the scheme's areas.
        if len(set(areas))!=len(areas) or not set(areas)<=set(scheme['areas']):raise ValueError('freely_dye_areas')
        if len(values)!=12 or any(v>100 for v in values):raise ValueError('freely_dye_values')
        groups={}
        for index,area_id in enumerate(scheme['areas']):
            area=resources['areas'][area_id];active=any(values[index*4:index*4+4])
            if active!=(area_id in areas):raise ValueError('freely_dye_active_area')
            if not active:continue
            if area['fashion_id']!=fashion_id:raise ValueError('freely_dye_area_fashion')
            # AS3 UpdateCostItem/GetCostItem: one charge per part and forceCost.
            group=area['force'];fee=(area['item'],area['count'])
            if group in groups and groups[group]!=fee:raise ValueError('freely_dye_material_resource')
            groups[group]=fee
        if any(values[4*len(scheme['areas']):]):raise ValueError('freely_dye_unused_values')
        for item,count in groups.values():cost[item]+=count*100
    else:raise ValueError('fashion_dye_mode_unsupported')
    return cost

def material_counts(scaled):
    #270543C..2705459 sums each material first, then rounds upward /100.
    return {item:(count+99)//100 for item,count in scaled.items()if count>0}
