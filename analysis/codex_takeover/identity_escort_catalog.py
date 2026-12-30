"""Detached24 original ordinary escort routes with original numbered points."""
from pathlib import Path
from copy import deepcopy
from functools import lru_cache
import json
PATH=Path(__file__).resolve().parent/'static/identity/escort_catalog.json'

class EscortCatalog:
    def __init__(self,path=PATH):
        self.data=json.loads(Path(path).read_text('utf8'))
        if self.data.get('schema')!='original-ordinary-escort-path-catalog-v1':raise ValueError('Original escort catalog schema')
        self._rows={r['key']:r for r in self.data['routes']}
        if len(self._rows)!=24:raise ValueError('Original24 ordinary escort row coverage')
    def options(self,map_id,level):
        if type(map_id)is not int or type(level)is not int:raise ValueError('Escort original map/level scalars')
        return tuple(deepcopy(r)for r in self._rows.values()if r['map_id']==map_id and int(r['original']['mLevelRequest'])<=level
                     and int(r['original']['mMinMultiEscortNum'])<=1<=int(r['original']['mMaxMultiEscortNum']))
    def route(self,key):
        try:return deepcopy(self._rows[key])
        except KeyError:raise ValueError('Unknown original ordinary escort route')from None
    def point(self,key,index):
        r=self.route(key)
        if type(index)is not int or not 1<=index<=len(r['points']):raise ValueError('Original escort point index')
        return deepcopy(r['points'][index-1])

@lru_cache(maxsize=1)
def catalog():return EscortCatalog()
