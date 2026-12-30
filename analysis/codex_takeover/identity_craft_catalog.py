"""Read-only original craft resources with explicit unsupported material gaps."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json

try:
    from td_native_rs import clone_plain as _rs_clone_plain
except ImportError:
    _rs_clone_plain = None

CATALOG_PATH=Path(__file__).resolve().parent/'static/identity/craft_catalog.json'

class CraftCatalogError(ValueError):pass

def _clone(v):
    return _rs_clone_plain(v) if _rs_clone_plain is not None else deepcopy(v)

def _ints(raw,field):
    if field not in raw:raise CraftCatalogError('missing_'+field)
    try:return [int(v)for v in raw[field].split(';')if v!='']
    except (ValueError,AttributeError):raise CraftCatalogError('invalid_'+field)

class CraftCatalog:
    def __init__(self,data=None):
        self.data=_clone(data) if data is not None else json.loads(CATALOG_PATH.read_text(encoding='utf8'))
        if self.data.get('schema')!='original-craft-resource-catalog-v1':raise CraftCatalogError('craft_catalog_schema')
        self.enums=dict(self.data['skill_enums']);self.enum_names={v:k for k,v in self.enums.items()}
        self.skills={};self.levels={}
        for row in self.data['skills'].values():
            key=(self.enums[row['enSkillType']],int(row['iLevel']))
            if key in self.skills:raise CraftCatalogError('duplicate_skill_level')
            self.skills[key]=dict(row)
        for row in self.data['levels'].values():
            key=(self.enums[row['enSkillType']],int(row['iLevel']))
            if key in self.levels:raise CraftCatalogError('duplicate_proficiency_level')
            self.levels[key]=dict(row)
        self._supported_ids=None
    def _raw_ref(self,recipe_id):
        try:return self.data['recipes'][str(recipe_id)]['raw']
        except KeyError:raise CraftCatalogError('unknown_original_recipe')
    def raw_recipe(self,recipe_id):
        return dict(self._raw_ref(recipe_id))
    def recipe_skill_type(self,recipe_id):
        raw=self._raw_ref(recipe_id)
        if raw['enSkillType']not in self.enums:raise CraftCatalogError('unknown_original_skill_type')
        return self.enums[raw['enSkillType']]
    def material_requirements(self,recipe_id):
        row=self._raw_ref(recipe_id)
        if 'nItemID'not in row or 'nItemNum'not in row:raise CraftCatalogError('unsupported_missing_material_definition')
        ids=_ints(row,'nItemID');counts=_ints(row,'nItemNum')
        if not ids or len(ids)!=len(counts)or any(t<=0 or n<=0 for t,n in zip(ids,counts)):raise CraftCatalogError('unsupported_material_definition')
        result={}
        for t,n in zip(ids,counts):result[t]=result.get(t,0)+n
        return [{'template_id':k,'amount':v}for k,v in sorted(result.items())]
    def products(self,recipe_id):
        row=self._raw_ref(recipe_id);ids=_ints(row,'nProductId');nums=_ints(row,'nProductNum');weights=_ints(row,'nProductWeight')
        if not ids or len(ids)!=len(nums)or len(ids)!=len(weights)or any(w<0 for w in weights):raise CraftCatalogError('unsupported_original_product_layout')
        out=[]
        item_refs=self.data['item_refs']
        for t,n,w in zip(ids,nums,weights):
            if w==0:continue
            ref=item_refs.get(str(t),{})
            if t<=0 or n<=0 or not ref.get('known')or ref.get('kind')not in ('normal','equipment'):raise CraftCatalogError('unsupported_original_product')
            out.append({'template_id':t,'amount':n,'weight':w})
        if not out:raise CraftCatalogError('empty_original_product_weights')
        return out
    def recipe(self,recipe_id):
        entry=self.data['recipes'].get(str(recipe_id))
        if entry is None:raise CraftCatalogError('unknown_original_recipe')
        raw=entry['raw']
        if raw['enSkillType']not in self.enums:raise CraftCatalogError('unknown_original_skill_type')
        return {'recipe_id':int(raw['nRecipeID']),'skill_type':self.enums[raw['enSkillType']],
          'required_skill_level':int(raw['nSkillLevel']),'raw':dict(raw),'source':_clone(entry['source'])}
    def skill(self,skill_type,level):
        row=self.skills.get((skill_type,level))
        if row is None:raise CraftCatalogError('unknown_original_skill_level')
        return dict(row)
    def proficiency(self,skill_type,level):
        row=self.levels.get((skill_type,level))
        if row is None:raise CraftCatalogError('unknown_original_proficiency_level')
        return dict(row)
    def supported_recipe_ids(self):
        if self._supported_ids is not None:
            return list(self._supported_ids)
        result=[]
        for rid,entry in self.data['recipes'].items():
            if entry['raw'].get('bEnable')!='TRUE':continue
            try:
                rid_int=int(rid)
                self.material_requirements(rid_int);self.products(rid_int)
            except CraftCatalogError:continue
            result.append(rid_int)
        result.sort()
        self._supported_ids=tuple(result)
        return list(self._supported_ids)

@lru_cache(maxsize=1)
def catalog():return CraftCatalog()
