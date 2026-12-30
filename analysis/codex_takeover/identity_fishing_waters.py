"""Strict persisted finite original fish-group availability, public local policy."""
from functools import lru_cache
from collections import Counter
from identity_fishing_regions import RegionCatalog

@lru_cache(maxsize=1)
def catalog():return RegionCatalog()

def validate(value):
    if type(value)is not dict or len(value)>len(catalog().map_ids()):raise ValueError('Fishing water map bounds')
    for key,water in value.items():
        if type(key)is not str or not key.isascii() or not key.isdecimal() or str(int(key))!=key or int(key) not in catalog().map_ids():raise ValueError('Fishing water map ID')
        if type(water)is not dict or set(water)!={'groups'} or type(water['groups'])is not list or len(water['groups'])>1000:raise ValueError('Fishing water state')
        configured={r['refresh_id']:r for r in catalog().fishing_refreshes(int(key)) if r['geometry_complete'] and not r['raw'].get('szShowConditionScript')}
        seen=set();counts=Counter()
        for g in water['groups']:
            if type(g)is not dict or set(g)!={'refresh_id','slot','region_id','remaining','refill_at','serial'}:raise ValueError('Fishing group fields')
            if any(type(v)is not int or not 0<=v<2**31 for v in g.values()):raise ValueError('Fishing group scalar bounds')
            row=configured.get(g['refresh_id'])
            if row is None or g['region_id']not in row['region_ids']:raise ValueError('Fishing group original region')
            loc=(g['refresh_id'],g['slot'])
            if loc in seen:raise ValueError('Duplicate original fishing group')
            seen.add(loc);counts[g['refresh_id']]+=1
            if g['slot']>=int(row['raw']['nRefreshMax']) or g['remaining']>int(row['raw']['nFishCount']):raise ValueError('Fishing group original maximum')
            if (g['remaining']>0 and g['refill_at']!=0) or (g['remaining']==0 and g['refill_at']==0):raise ValueError('Fishing group depletion deadline')
        for rid,row in configured.items():
            if not int(row['raw']['nRefreshMin'])<=counts[rid]<=int(row['raw']['nRefreshMax']):raise ValueError('Fishing original refresh count')
    return value
