"""Source-backed hunter math: explicit candidate and user-approved150% wrapper.

Pure calculator only. No host imports, request handler, gate registration or state
mutation. Candidate has no default; approved wrapper fixes the user's choice.
The caller must still validate ray/charge/scene,
freeze the original core with its pending shot, and atomically settle ammo/HP.
Original server critical arithmetic has NOT been recovered.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,math
from identity_catalog import IdentityCatalog
from identity_core import validate_core
import identity_hunting_catalog as original

POLICY='offline-hunting-flat-atk-crit-additive-points-candidate-v1'
APPROVED_POLICY='offline-user-selected-hunting-base150-additive-native-talent-v1'
I32_MAX=2**31-1
ROOT=Path(__file__).resolve().parent
SOURCE_HASHES={
 'static/identity/resource_tables/Anonymous.IdentityTalentTable_1575789174.xml':'645baebf6ec23f5bbb3aaea7a23232abaaffae67b3defa87e57be736ce1a16ee',
 'static/identity/resource_tables/Anonymous.IdentityAttrTable_1671528709.xml':'dd705d4d3bd7861fae8ec9d23a89f5baf07545054226f1fefd709429504c5b15',
 'static/identity/attr_effect_enum.json':'f46ba7b3a73008ee06d6085639ac3207e34467c465b1f8b7efc714e9f638948b',
 'static/identity/resource_tables/Anonymous.AnimalTable_602744683.xml':'1b7117bc42adbc826f44ee1bc69ff139d8f72726a919184a4c5da0848bc8dad5',
 'static/identity/resource_tables/Data.Table.AnimalTable.HuntingDamageEffectTable_1030794498.xml':'d07241c373ceb5ac2a2a2a9097934b73df8ca04588d419ce94e72a7cf7bd29b5',
}
TRAITS={
 'ITAE_ARCHER_ATK':dict(index=14,node=101,values=(50,100,200,400,600),maximum=36000,unit='flat HP points at full draw'),
 'ITAE_ARCHER_CRIT':dict(index=25,node=15,values=(4,8,12,16,20),maximum=100,unit='percentage points of precision probability'),
 'ITAE_ARCHER_CRIT_ATK':dict(index=26,node=16,values=(6,12,18,24,30),maximum=1000,unit='percentage bonus; additive composition is LOCAL'),
}

def _integer(value,lo,hi,name):
    if type(value)is not int or not lo<=value<=hi:raise ValueError('hunting talent '+name+' bounds/type')
    return value

@lru_cache(maxsize=1)
def _sources():
    for filename,sha in SOURCE_HASHES.items():
        if hashlib.sha256((ROOT/filename).read_bytes()).hexdigest()!=sha:raise ValueError('original hunting talent source SHA changed: '+filename)
    c=IdentityCatalog()
    for name,definition in TRAITS.items():
        if c.attribute_indices[name]!=definition['index']:raise ValueError('original hunter C63 index changed')
        rule=c.attribute_rules[name]
        if rule.get('enCalType','IACT_ADD')!='IACT_ADD'or int(rule['iLowerBound'])!=0 or int(rule['iUpperBound'])!=definition['maximum']:raise ValueError('original hunter ADD/bounds changed')
        for level,value in enumerate(definition['values'],1):
            r=c.talent(7,definition['node'],level)
            if r.get('m_bIsValid')!='1'or r.get('enAttrEffect1')!=name or int(r.get('iAttrEffect1Param1',0))!=value:raise ValueError('original hunter talent value changed')
    bands=sorted(original.catalog()['damage_effects'].values(),key=lambda r:int(r['iGongliMaxPercent']))
    if[(int(r['iGongliMaxPercent']),int(r['iDamagePercent']))for r in bands]!=[(0,20),(20,30),(40,40),(60,50),(80,60),(100,70)]:raise ValueError('original six damage bands changed')
    return c,bands

def talent_values(core):
    """Recompute exact C63 values from original selected talent rows, never input stats."""
    c,_=_sources();validate_core(core,c)
    hunter=next((r for r in core.get('identities',[])if r['identity_id']==7 and r['identity_state']==2),None)
    if hunter is None:raise ValueError('selected original hunter identity required')
    attrs=c.attributes(core['identities']);levels={r['talent_id']:r['talent_level']for r in hunter['talents']};out={}
    for name,d in TRAITS.items():
        level=levels.get(d['node'],0);expected=d['values'][level-1]if level else 0
        if attrs[d['index']]!=expected:raise ValueError('hunter C63 differs from exact learned original rank')
        out[name]=dict(index=d['index'],value=expected,talent_id=d['node'],talent_level=level,unit=d['unit'])
    return out

def require_original_effect(effect):
    """Exact source qualification for the three now-consumed paid attributes."""
    c,_=_sources()
    if type(effect)is not dict or effect.get('type')not in TRAITS or type(effect.get('original'))is not dict:raise ValueError('exact original hunter damage effect required')
    row=effect['original'];definition=TRAITS[effect['type']]
    try:level=int(row['iTalentLevel'])
    except(KeyError,TypeError,ValueError)as error:raise ValueError('original hunter effect rank')from error
    if not 1<=level<=5 or c.talent(7,definition['node'],level)!=row:raise ValueError('original hunter damage effect differs')
    return dict(source_sha256s=copy.deepcopy(SOURCE_HASHES),policy=APPROVED_POLICY)

def frozen_roll(*,actor,shot_id,target,generation):
    """Server-owned shot identity only; no client outcome/probability argument."""
    _integer(actor,1,2**64-1,'actor');_integer(target,1,2**64-1,'target');_integer(generation,1,I32_MAX,'generation')
    if type(shot_id)is not str or not 1<=len(shot_id)<=128 or len(shot_id.encode('utf8'))>512 or '\0'in shot_id:raise ValueError('server-owned bounded shot ID required')
    # Length prefix prevents delimiter ambiguity. Choice150/200 and current
    # probability do not reroll an already frozen original shot identity.
    token=shot_id.encode('utf8');raw=POLICY.encode()+b'\0'+actor.to_bytes(8,'big')+target.to_bytes(8,'big')+generation.to_bytes(4,'big')+len(token).to_bytes(2,'big')+token
    digest=hashlib.sha256(raw).hexdigest()
    return dict(value=int(digest,16)%100,sha256=digest)

def precision_hit(chance_percent,roll):
    """Bounded percent primitive; gameplay chance still comes only from original C63."""
    _integer(chance_percent,0,100,'precision probability');_integer(roll,0,99,'frozen precision roll')
    return roll<chance_percent

def calculate(core,*,actor,shot_id,target,generation,animal_id,gongli,max_hp,current_hp,
              draw_ms,full_draw_ms,critical_base_percent,policy_id):
    """Propose damage/crit only; neither presence nor a result activates a feature.

    critical_base_percent has NO default and accepts only explicitly selected
    candidate150 or200. The additive C63[26] rule is an explicit local candidate.
    Caller freezes core/config with the pending server shot; receipts remain
    authoritative. Same token/config/snapshot deterministically returns same result.
    """
    if policy_id!=POLICY:raise ValueError('explicit candidate hunting talent policy required')
    if type(critical_base_percent)is not int or critical_base_percent not in(150,200):raise ValueError('explicit precision base150/200 required; no default')
    _integer(max_hp,1,I32_MAX,'maximum HP');_integer(current_hp,1,max_hp,'current HP')
    _integer(gongli,0,I32_MAX,'gongli');_integer(draw_ms,1,60000,'validated draw milliseconds');_integer(full_draw_ms,1,60000,'full draw milliseconds')
    _integer(animal_id,1,2**32-1,'animal ID')
    values=talent_values(core);_,bands=_sources();animal=original.animal(animal_id)
    if animal.get('bCanBeShot')!='1':raise ValueError('original animal is not shootable')
    low,high=int(animal['nMinStandardGongli']),int(animal['nMaxStandardGongli'])
    if high<=low:raise ValueError('original animal gongli range')
    # Exactly the existing LOCAL NativeHunting gongli-band/charge arithmetic.
    percent=max(0,min(100,100*(gongli-low)/(high-low)))
    band=next(int(r['iDamagePercent'])for r in bands if percent<=int(r['iGongliMaxPercent']))
    strength=min(1,draw_ms/full_draw_ms);flat=values['ITAE_ARCHER_ATK']['value']
    normal=max(1,math.floor((max_hp*band/100+flat)*strength))
    _integer(normal,1,I32_MAX,'normal damage')
    roll=frozen_roll(actor=actor,shot_id=shot_id,target=target,generation=generation)
    chance=values['ITAE_ARCHER_CRIT']['value'];crit=precision_hit(chance,roll['value'])
    multiplier=critical_base_percent+values['ITAE_ARCHER_CRIT_ATK']['value']
    nominal=normal*multiplier//100 if crit else normal
    _integer(nominal,1,I32_MAX,'precision damage') # Do not hide overflow by HP-clamping.
    return dict(damage=min(current_hp,nominal),nominal_damage=nominal,normal_damage=normal,crit=crit,
        roll=roll,original_traits=copy.deepcopy(values),c63_values={str(v['index']):v['value']for v in values.values()},
        original_band_percent=band,charge_strength=strength,
        policy=dict(id=POLICY,candidate_only=True,activated=False,official_formula_recovered=False,
            critical_base_percent=critical_base_percent,critical_bonus_mode='add_percentage_points_to_base',
            flat_rule='full_draw_flat_points_scaled_with_existing_server_charge',
            roll_rule='SHA256 server shot/actor/target/generation modulo100; strict roll<chance',
            snapshot_rule='caller freezes core and selected policy with accepted pending shot; commit receipt owns replay',
            source_sha256s=copy.deepcopy(SOURCE_HASHES)))

def calculate_approved(core,**arguments):
    """Explicit user decision:150% base, original bonus added as percentage points.

    Called only by NativeHunting after its original owned ray/charge validation.
    Callers cannot override the reviewed choice through packet/config arguments.
    """
    if {'critical_base_percent','policy_id'}&arguments.keys():raise ValueError('approved hunting choice is fixed150%; request cannot override it')
    out=calculate(core,critical_base_percent=150,policy_id=POLICY,**arguments)
    out['policy'].update(id=APPROVED_POLICY,candidate_only=False,activated=True,
        approval='explicit user choice:150% precision base; original6..30 added as percentage points')
    return out
