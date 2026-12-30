"""Read original fishing records without silently filling omitted schema fields."""
from pathlib import Path
import copy,json

PATH=Path(__file__).resolve().parent/'static/identity/fishing_catalog.json'

def _walk(node):
    yield node
    for child in node['children']:yield from _walk(child)

class Catalog:
    def __init__(self,path=PATH):
        self.document=json.loads(Path(path).read_text(encoding='utf-8'))
        if self.document.get('schema')!='original-fishing-resource-catalog':raise ValueError('Fishing catalog schema')
        self._indices={}

    def rows(self,table,key):
        cache_key=(table,key)
        if cache_key not in self._indices:
            found={}
            for node in _walk(self.document['tables'][table]):
                if key not in node['attributes']:continue
                value=int(node['attributes'][key])
                if value in found:raise ValueError('Duplicate original fishing ID')
                found[value]=node['attributes']
            self._indices[cache_key]=found
        return copy.deepcopy(self._indices[cache_key])

    def fish(self,fish_id):return self.rows('Data.Table.Fish.FishTable','nFishId')[fish_id]
    def refresh(self,refresh_id):return self.rows('Data.Table.Fish.FishGroupRefreshTable','nId')[refresh_id]
    def group(self,group_id):return self.rows('Data.Table.Fish.FishGroupTable','nFishGroupId')[group_id]

    def weighted_group(self,group_id):
        row=self.group(group_id)
        ids=[int(x)for x in row['FishId'].split(';')];weights=[int(x)for x in row['FishProb'].split(';')]
        if len(ids)!=len(weights)or not ids or any(w<0 for w in weights)or sum(weights)<=0:raise ValueError('Original fish group weights')
        for fish_id in ids:self.fish(fish_id)
        return tuple(zip(ids,weights))

    def choose(self,group_id,draw):
        """Caller supplies an authoritative integer draw in the original weight sum."""
        rows=self.weighted_group(group_id);total=sum(w for _,w in rows)
        if type(draw)is not int or not 0<=draw<total:raise ValueError('Fishing draw bounds')
        for fish_id,weight in rows:
            if draw<weight:return fish_id
            draw-=weight
        raise AssertionError('unreachable')

    def area_centers(self,map_id,region_id):
        return copy.deepcopy(self.document['area_centers'].get(str(map_id),{}).get(str(region_id),[]))

    def costs(self,fish_id):
        fish=self.fish(fish_id)
        basic=[n['attributes']for n in _walk(self.document['tables']['Data.Table.Fish.FishBasicTable']) if 'nBiteDelaySec'in n['attributes']]
        if len(basic)!=1:raise ValueError('Original fish basic row cardinality')
        return {source:{'success':int(row['nSuccHuoliCost']),'failure':int(row['nFailHuoliCost'])}
                for source,row in (('per_fish',fish),('basic',basic[0]))}

def catalog():return Catalog()
