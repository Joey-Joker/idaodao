"""Original Longzhu shared-slot initialization and atomic cultivation adapter.

Only known heart rows are owned progress. Preserve every other shared-slot
field; level0 is the original unactivated heart, not a free cosmetic grant.
"""
import copy
from functools import lru_cache
from types import SimpleNamespace
import longzhu_protocol as p
from native_longzhu_catalog import LongzhuCatalog,LongzhuError

@lru_cache(maxsize=1)
def catalog():return LongzhuCatalog()

def normalize(progress,career):
    if type(progress)is not dict:raise LongzhuError('Invalid Longzhu progress')
    raw=copy.deepcopy(progress)
    has_legacy='legacy'in raw
    legacy=raw.pop('legacy',{})
    if has_legacy:
        from legacy_longzhu import normalize as normalize_legacy
        legacy=normalize_legacy(legacy)
    state=raw.pop('switch_state',0)
    has_langwen='langwen'in raw
    langwen=raw.pop('langwen',None)
    has_fumo_learned='fumo_learned'in raw
    fumo_learned=raw.pop('fumo_learned',None)
    if has_langwen and type(langwen)is not dict:raise LongzhuError('Invalid saved Langwen management state')
    if type(state)is not int or state not in (0,1):raise LongzhuError('Invalid Longzhu effect state')
    if not raw:
        slots=[{} for _ in range(p.SLOT_COUNT)]
        for row in catalog().defaults(career):slots[row['position']].update(teji_id=row['current'],teji_exp=row['exp'])
        raw={'slots':slots}
    if len(raw.get('slots',[]))!=p.SLOT_COUNT:raise LongzhuError('Longzhu requires all preserved shared slots')
    # Native-codec normalization retains Langwen/Fumo/Jinggong/Zhuomo and flags.
    result=p.read_slot_info(p.slot_info(**raw)[12:])
    owned={r['nPosition'] for r in catalog().slots(career)}
    records=[dict(position=i,current=row['teji_id'],exp=row['teji_exp']) for i,row in enumerate(result['slots']) if i in owned]
    catalog().normalize(records,career)
    if any(row['teji_id'] or row['teji_exp'] for i,row in enumerate(result['slots']) if i not in owned):
        raise LongzhuError('Unexpected Longzhu on non-heart shared slot')
    result['switch_state']=state
    if has_legacy:result['legacy']=legacy
    if has_langwen:
        result['langwen']=langwen
        from native_langwen import state as validate_langwen
        validate_langwen(result)
    if has_fumo_learned:
        result['fumo_learned']=fumo_learned
        from native_fumo import state as validate_fumo
        validate_fumo(result)
    return result

def records(progress,career):
    value=normalize(progress,career);owned={r['nPosition'] for r in catalog().slots(career)}
    return [dict(position=i,current=r['teji_id'],exp=r['teji_exp']) for i,r in enumerate(value['slots']) if i in owned]

def effects(progress,career):
    from legacy_longzhu import selected_mode
    from legacy_longzhu_effects import effects as legacy_effects
    value=normalize(progress,career);saved=value.get('legacy',{})
    hearts=[r for r in catalog().effects(records(value,career),career)
            if selected_mode(saved,career,r['position'])=='heart']
    return [*hearts,*legacy_effects(saved,career)]

def initial(actor,progress,*,career):
    normalized=normalize(progress,career);value=dict(normalized);state=value.pop('switch_state')
    value.pop('langwen',None)
    value.pop('fumo_learned',None)
    value.pop('legacy',None)
    selected=effects(normalized,career)
    from legacy_longzhu import records as legacy_records,selected_mode
    for row in legacy_records(normalized.get('legacy',{}),career):
        if selected_mode(normalized.get('legacy',{}),career,row['position'])=='legacy':
            value['slots'][row['position']].update(teji_id=row['current'],teji_exp=row['exp'])
    #1998 populates the manager. DA3/type40 then resolves owned main IDs to
    # original skill/behavior decorators and derives native switch readiness.
    from native_langwen import initial as langwen_initial
    from native_fumo import initial as fumo_initial
    return [*fumo_initial(actor,normalized),p.slot_info(**value),p.teji_sync(actor,state,[r['current'] for r in selected]),p.switch_response(state),
        *langwen_initial(actor,normalized)]

def quote(role,progress,command,now):
    career=role['career'];current=normalize(progress,career);action=command['action']
    if action in ('jinggong','zhuomo'):
        from native_equipment_growth import quote as growth_quote
        return growth_quote(role,current,command,now)
    if action in ('langwen_info','langwen_unlock','langwen_operation'):
        if action=='langwen_operation'and any(row['type']in (3,4)for row in command['operations']):
            from langwen_advanced import quote as advanced_quote
            return advanced_quote(role,current,command,now)
        from native_langwen import quote as langwen_quote
        return langwen_quote(role,current,command,now)
    if action in ('langwen_smelt','langwen_swap','langwen_scheme_switch','langwen_scheme_create','langwen_scheme_delete','langwen_scheme_rename'):
        from langwen_advanced import quote as advanced_quote
        return advanced_quote(role,current,command,now)
    if action in ('fumo_learn','fumo_reset','fumo_confirm','fumo_txz_pull','fumo_txz_confirm'):
        from native_fumo import quote as fumo_quote
        return fumo_quote(role,current,command,now)
    if action=='info':
        return dict(progress=copy.deepcopy(progress),response=initial(role['actor_id'],progress,career=career))
    if action=='switch_effect':
        current['switch_state']=command['state']
        return dict(progress=current,response=p.switch_response(command['state']))
    from legacy_longzhu import quote_select,quote_feed,selected_mode
    from legacy_longzhu_effects import ready_groups
    if action=='select':
        plan=quote_select(role,current.get('legacy',{}),command,now,ready_groups=ready_groups())
        current['legacy']=plan['progress']
        return dict(progress=current,response=[])
    if action!='upgrade':raise LongzhuError('Unsupported Longzhu operation')
    if 'material_guid'in command:
        matches=[item for item in role['inventory'] if item['container']==command['material_container'] and item['position']==command['material_position'] and str(item['guid'])==command['material_guid']]
        if len(matches)!=1:raise LongzhuError('珑铸材料已移动，请刷新后重新选择')
    if selected_mode(current.get('legacy',{}),career,command['slot'])=='legacy':
        plan=quote_feed(role,current.get('legacy',{}),command,now,ready_groups=ready_groups())
        current['legacy']=plan['progress']
        return dict(plan,progress=current,response=p.upgrade_response(command['slot']))
    plan=catalog().quote_upgrade(role,records(progress,career),command,now)
    if type(plan)is not dict or 'records' not in plan:raise LongzhuError('Invalid Longzhu upgrade plan')
    for row in catalog().normalize(plan['records'],career):
        current['slots'][row['position']].update(teji_id=row['current'],teji_exp=row['exp'])
    current=normalize(current,career)
    return dict(progress=current,costs=plan.get('costs',{}),materials=plan.get('materials',[]),
        consumes=plan.get('consumes',[]),response=p.upgrade_response(command['slot']))

def failure(command,error):
    if command['action']in ('jinggong','zhuomo'):
        from native_equipment_growth import failure as growth_failure
        return growth_failure(command,error)
    if command['action']in ('langwen_info','langwen_unlock','langwen_operation'):
        from native_langwen import failure as langwen_failure
        return langwen_failure(command,error)
    if command['action']in ('langwen_smelt','langwen_swap','langwen_scheme_switch','langwen_scheme_create','langwen_scheme_delete','langwen_scheme_rename'):
        from langwen_advanced import failure as advanced_failure
        return advanced_failure(command,error)
    if command['action']in ('fumo_learn','fumo_reset','fumo_confirm','fumo_txz_pull','fumo_txz_confirm'):
        from native_fumo import failure as fumo_failure
        return fumo_failure(command,error)
    if command['action']=='switch_effect':return p.switch_response(command['state'],-120008)
    if command['action']=='upgrade':return p.upgrade_response(command['slot'],-120008)
    return []

def adapter(role):
    # Capture this connection's actual role; never query another actor's save.
    career=role['career']
    import equipment_growth_protocol as growth
    import native_langwen as langwen
    import fumo_protocol as fumo
    import langwen_advanced_protocol as advanced
    def decode(raw,actor):
        mid=int.from_bytes(raw[4:8],'big')
        if mid in growth.REQUESTS:return growth.decode_request(mid,raw,actor)
        if mid in langwen.REQUESTS:return langwen.decode_request(raw,actor)
        if mid in fumo.REQUESTS:return fumo.decode_request(mid,raw,actor)
        if mid in advanced.REQUESTS:return advanced.decode_request(mid,raw,actor)
        return p.decode_request(mid,raw,actor)
    return SimpleNamespace(REQUESTS=p.REQUESTS|growth.REQUESTS|langwen.REQUESTS|fumo.REQUESTS|advanced.REQUESTS,
        initial=lambda actor,progress:initial(actor,progress,career=career),
        decode_request=decode,
        quote=quote,failure=failure)
