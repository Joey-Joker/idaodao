"""Exact original Wanted NPC level bases and detached property coefficients.

Does not invent a missing official merge formula or execute/attach to a game.
The local selected level is explicit and bounded by original arrest tier caps.
Runtime may apply a separately named, approved composition policy to ingredients.
"""
from copy import deepcopy
from decimal import Decimal,InvalidOperation
from functools import lru_cache
from pathlib import Path
import hashlib,json,math,struct
from identity_contract import catalog as contract_catalog,ContractRuleError

HERE=Path(__file__).resolve().parent/'static/identity'

class TemplateCatalog:
    def __init__(self,path=None):
        self.path=Path(path or HERE/'contract_npc_all_template_catalog.json')
        self.data=json.loads(self.path.read_text('utf8'))
        if self.data.get('schema')!='original-wanted-npc-template-levels-v1':raise ContractRuleError('npc_template_catalog_schema')
        self.raw=(self.path.parent/self.data['source']['file']).read_bytes()
        if hashlib.sha256(self.raw).hexdigest()!=self.data['source']['sha256']:raise ContractRuleError('npc_template_original_blob_changed')
        fields=self.data['fields']
        if len(fields)!=77 or any(f['offset']!=i*4 or f['type']not in('int32','float32')for i,f in enumerate(fields)):
            raise ContractRuleError('npc_template_original_field_schema')
        self._rows=self.data['rows']
        for key,row in self._rows.items():
            off=row['source_offset']-self.data['source']['source_stream_offset']
            raw=self.raw[off:off+310]
            if len(raw)!=310 or struct.unpack_from('<H',raw)[0]!=77 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:
                raise ContractRuleError('npc_template_original_row_changed')
            attrs={f['name']:struct.unpack_from('<f'if f['type']=='float32'else'<i',raw,2+f['offset'])[0]for f in fields}
            if attrs!=row['attributes']or key!=f'{attrs["iTmplID"]}:{attrs["iLevel"]}'or attrs['nMAX_HP']<=0:
                raise ContractRuleError('npc_template_original_row_values')
    def row(self,template_id,level):
        if type(template_id)is not int or type(level)is not int:raise ContractRuleError('npc_template_identity_required')
        try:return deepcopy(self._rows[f'{template_id}:{level}'])
        except KeyError:raise ContractRuleError('original_npc_template_level_missing')from None

@lru_cache(maxsize=1)
def templates():return TemplateCatalog()
@lru_cache(maxsize=1)
def _npcs():
    doc=json.loads((HERE/'contract_npc_sources.json').read_text('utf8'));rows={}
    for row in doc['rows']:
        if row['id']in rows:raise ContractRuleError('ambiguous_original_arrest_npc')
        rows[row['id']]=row
    return rows

def original_npc(npc_id):
    if type(npc_id)is not int:raise ContractRuleError('original_npc_id_required')
    try:return deepcopy(_npcs()[npc_id])
    except KeyError:raise ContractRuleError('not_original_arrest_battle_npc')from None

def select_level(actor_level,arrest_type):
    """Explicit local level: min(server actor level, original tier max40/60/80)."""
    if type(actor_level)is not int or not 31<=actor_level<=200:raise ContractRuleError('unsupported_arrest_actor_level')
    if arrest_type not in('AT_LOW','AT_MEDIUM','AT_HIGH'):raise ContractRuleError('unknown_original_arrest_tier')
    cap=contract_catalog().config({'AT_LOW':'ACT_LOW_ARREST_MAX_MONSTER_LEVEL','AT_MEDIUM':'ACT_MEDIUM_ARREST_MAX_MONSTER_LEVEL',
        'AT_HIGH':'ACT_HIGH_ARREST_MAX_MONSTER_LEVEL'}[arrest_type])
    return min(actor_level,cap)

def ingredients(npc_id,actor_level,arrest_type):
    npc=original_npc(npc_id);raw=npc['attributes'];tid=int(raw.get('nTmplID','0'))
    if tid not in(5,6,7)or raw.get('nLevel')!='-1':raise ContractRuleError('not_original_dynamic_arrest_template')
    level=select_level(actor_level,arrest_type);base=templates().row(tid,level);coefficients={}
    for key in base['attributes']:
        if key in('iTmplID','iLevel')or key not in raw:continue
        try:v=Decimal(raw[key])
        except InvalidOperation:raise ContractRuleError('invalid_original_npc_coefficient')from None
        if not v.is_finite()or v< -1:raise ContractRuleError('invalid_original_npc_coefficient')
        coefficients[key]=raw[key]
    return dict(npc_id=npc_id,template_id=tid,selected_level=level,
        level_policy='offline-actor-level-capped-by-original-arrest-tier-v1',
        original_npc=deepcopy(npc),base=base,property_coefficients=coefficients,
        composition_resolved=False,source=dict(template_blob_sha256=templates().data['source']['sha256'],npc_property_sha256=npc['sha256']),
        limitation='Exact original level base plus original dynamic property literals. A separate explicitly named local merge policy is required before claiming final combat stats.')

COMPOSITION_POLICY='offline-wanted-base-times-five-original-coefficients-v1'
SCALED_FIELDS=('nMAX_HP','nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX')

def compose(npc_id,actor_level,arrest_type):
    """Approved local five-field merge; NOT an official recovered formula.

    Only HP and four attack bounds use nonnegative property multipliers.
    -1 (and an absent coefficient) inherits the exact original level base.
    All other combat fields remain the base, including defenses and rates.
    The immutable original definition is retained separately from materialized
    attributes; nTmplID0 tells consumers this particular local merge is done.
    """
    source=ingredients(npc_id,actor_level,arrest_type)
    attrs=deepcopy(source['base']['attributes'])
    for key in SCALED_FIELDS:
        coefficient=Decimal(source['property_coefficients'].get(key,'-1'))
        if coefficient>=0:attrs[key]=int(Decimal(str(attrs[key]))*coefficient)
        if not 0<=attrs[key]<2**31:raise ContractRuleError('local_npc_composition_overflow')
    if attrs['nMAX_HP']<=0:raise ContractRuleError('local_npc_composition_zero_hp')
    attrs.update(dwNpcID=npc_id,nTmplID=0,nLevel=source['selected_level'],nINIT_HP=attrs['nMAX_HP'])
    original=source['original_npc']['attributes']
    return dict(npc_id=npc_id,level=source['selected_level'],hp=attrs['nMAX_HP'],attributes=attrs,
        name=original.get('szName',''),camp=int(original.get('dwGang','0')),nature=int(original.get('dwAttitude','0')),
        original_definition=deepcopy(source['original_npc']),source=source['source'],
        composition_policy=COMPOSITION_POLICY,official_formula_recovered=False,
        scaled_fields=list(SCALED_FIELDS),unchanged_fields='All remaining original Wanted level-base combat fields')
