"""Durable identity progress and native response receipts on the shared store.

Resource-dependent sections are initialized by their owning original gameplay
adapter. Empty sections are uninitialized, never an implicit unlocked/max role.
"""
import re
from functools import lru_cache
from cultivation_state import validate_json

VERSION=1
SECTIONS=('core','vitality','craft','cooking','activities')
MAX_HISTORY=4096

@lru_cache(maxsize=1)
def _catalog():
    from identity_catalog import IdentityCatalog
    return IdentityCatalog()

def default_progress():
    return dict(version=VERSION,**{name:{} for name in SECTIONS},history={})

def remaining_receipt_capacity(progress):
    """扣除提案中活动的剩余步骤，返回本次提交前可用的回执位。"""
    propagation=progress['activities'].get('pet_propagation')
    reserved=0 if propagation is None else sum(
        ticket['status']=='pending' for ticket in propagation['tickets'].values())
    atlas=progress['activities'].get('atlas')
    if atlas is not None and atlas['pending'] is not None:reserved+=1
    capture=progress['activities'].get('capture')
    if capture is not None:reserved+=len(capture['traps'])
    fishing=progress['activities'].get('fishing')
    if fishing is not None:
        reserved+={'waiting':3,'bitten':2,'pulling':1}.get(fishing['session'].get('phase'),0)
    contracts=progress['activities'].get('contracts')
    if contracts is not None:
        if contracts['runtime']:
            reserved+=len(contracts['arrest']['active']['stages'])-contracts['runtime']['stage']+1
        elif contracts['escort']['active']:reserved+=1
    assassination=progress['activities'].get('assassination')
    if assassination is not None and assassination['active']:
        reserved+=1 if assassination['active']['mode'] else 2
    city=progress['activities'].get('city')
    if city is not None:
        for key,role in city['roles'].items():
            if role['job']:
                reserved+=1
                if role['job']['status']=='running' or key.split(':')[1]!=str(city['selected']):reserved+=1
    merchant=progress['activities'].get('merchant')
    if merchant is not None and merchant['batch']:
        batch=merchant['batch'];reserved+=1
        if not batch['refunded']:
            reserved+=1
            if not any(any(row) for row in batch['allocation']):reserved+=1
    music_gain=progress['activities'].get('music_local_gain')
    if music_gain:reserved+=len(music_gain['leases'])
    pets=progress['activities'].get('pets')
    if pets is not None and pets['following']:reserved+=1
    return MAX_HISTORY-len(progress['history'])-reserved

def validate_progress(value):
    if type(value)is not dict or set(value)!={'version',*SECTIONS,'history'} or type(value['version'])is not int or value['version']!=VERSION:
        raise ValueError('Unsupported identity progress schema')
    if any(type(value[name])is not dict for name in (*SECTIONS,'history')):
        raise ValueError('Identity sections must be maps')
    validate_json({name:value[name] for name in ('version',*SECTIONS)})
    if value['core']:
        from identity_core import validate_core
        validate_core(value['core'],_catalog())
    if value['vitality']:
        from vitality_state import validate
        validate(value['vitality'])
    if value['cooking']:
        from identity_cooking import validate_cooking
        validate_cooking(value['cooking'])
    if value['craft']:
        from identity_crafting import validate_crafting
        validate_crafting(value['craft'])
    if 'fybattle' in value['activities']:
        from native_fybattle_backend import validate_state as validate_fybattle
        validate_fybattle(value['activities']['fybattle'])
    if 'offline_consumable_buffs' in value['activities']:
        from native_consumable_buffs import validate_state
        validate_state(value['activities']['offline_consumable_buffs'])
    if 'offline_social_item_effects' in value['activities']:
        from native_social_item_effects import validate_state
        validate_state(value['activities']['offline_social_item_effects'])
    if 'qinglong_milestones' in value['activities']:
        from native_qinglong_milestones import validate_state
        validate_state(value['activities']['qinglong_milestones'])
    if 'mentor_gift' in value['activities']:
        from mentor_gift import validate as validate_mentor_gift
        validate_mentor_gift(value['activities']['mentor_gift'])
    if 'practice' in value['activities']:
        from identity_practice import validate_practice
        validate_practice(value['activities']['practice'])
    if 'fishing' in value['activities']:
        from identity_fishing_runtime import validate_state
        validate_state(value['activities']['fishing'])
    if 'fishing_waters' in value['activities']:
        from identity_fishing_waters import validate
        validate(value['activities']['fishing_waters'])
    if 'vitality_items' in value['activities']:
        from identity_vitality_items import validate_state
        validate_state(value['activities']['vitality_items'])
    if 'atlas' in value['activities']:
        from identity_performance_atlas_runtime import validate_state
        validate_state(value['activities']['atlas'])
    if 'contracts' in value['activities']:
        from native_identity_contracts import validate_state
        validate_state(value['activities']['contracts'])
    if 'member_benefits' in value['activities']:
        from identity_member_benefits import validate
        validate(value['activities']['member_benefits'])
    if 'treasure' in value['activities']:
        from native_identity_treasure import validate_state
        validate_state(value['activities']['treasure'])
    if 'assassination' in value['activities']:
        from identity_assassination import validate_state
        validate_state(value['activities']['assassination'])
    if 'capture' in value['activities']:
        from identity_hunting_capture import validate_state
        validate_state(value['activities']['capture'])
    if 'pets' in value['activities']:
        from native_identity_pets import validate_state
        validate_state(value['activities']['pets'])
    if 'pet_show_ready_at_ms' in value['activities']:
        ready = value['activities']['pet_show_ready_at_ms']
        if type(ready)is not int or not 0<ready<2**63:
            raise ValueError('Invalid saved pet show cooldown')
    if 'supplies' in value['activities']:
        from native_identity_supplies import validate_state
        validate_state(value['activities']['supplies'])
    if 'city' in value['activities']:
        from identity_city import validate_state
        validate_state(value['activities']['city'])
    if 'merchant' in value['activities']:
        from identity_merchant import validate_state
        validate_state(value['activities']['merchant'])
    if 'vitality_recovery_policy' in value['activities']:
        from identity_vitality_policy import metadata
        if value['activities']['vitality_recovery_policy']!=metadata():raise ValueError('Unknown approved vitality recovery policy')
    if 'identity_credits' in value['activities']:
        from identity_reset import validate_ledger
        validate_ledger(value['activities']['identity_credits'],value['core'])
    if 'hunting' in value['activities']:
        from native_identity_hunting import validate_state
        validate_state(value['activities']['hunting'])
    if 'hunting_detection' in value['activities']:
        from native_identity_hunting_detection import validate_state
        validate_state(value['activities']['hunting_detection'])
    if 'music_local_gain' in value['activities']:
        from identity_music_local_gain import validate_state
        gain=value['activities']['music_local_gain']
        if type(gain)is not dict or 'actor' not in gain:raise ValueError('Music gain requires explicit role ownership')
        validate_state(gain,actor=gain['actor'])
    if 'pet_propagation' in value['activities']:
        from native_identity_pet_propagation import validate_state
        validate_state(value['activities']['pet_propagation'])
    if 'escort_local_supply' in value['activities']:
        from identity_escort_local_supply import validate_state
        validate_state(value['activities']['escort_local_supply'])
    history=value['history']
    if len(history)>MAX_HISTORY:raise ValueError('Identity receipt capacity exceeded')
    for token,row in history.items():
        if re.fullmatch('id_[0-9a-f]{64}',token) is None:raise ValueError('Invalid identity receipt token')
        if type(row)is not dict or set(row)!={'operation','command','response'}:
            raise ValueError('Invalid identity receipt fields')
        if type(row['operation'])is not str or re.fullmatch('[a-z][a-z0-9_]{0,63}',row['operation']) is None:
            raise ValueError('Invalid identity operation')
        if type(row['command'])is not dict or type(row['response'])is not list or len(row['response'])>16:
            raise ValueError('Invalid identity receipt contents')
        validate_json(row['command'])
        for raw in row['response']:
            if type(raw)is not str or not 24<=len(raw)<=131072 or len(raw)%2 or re.fullmatch('[0-9a-f]+',raw) is None:
                raise ValueError('Invalid identity response encoding')
            packet=bytes.fromhex(raw)
            if int.from_bytes(packet[:4],'big')!=len(packet) or packet[4:8]!=packet[8:12]:
                raise ValueError('Invalid identity response envelope')
    return value
