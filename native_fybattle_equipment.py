"""原61件馥郁装备的专用44栏、局部属性和原子穿脱。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
from decimal import Decimal
import json

from native_items import decode_transfer, build_result
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat

PATH = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/equipment61.json'
SHA256 = 'f56807521b0ffd9235b1eb2d250b14e02b434ca449938946d52d5b53f1bb1636'


@cache
def resources():
    raw = PATH.read_bytes()
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError('馥郁61件装备原始资源改变')
    data=json.loads(raw)
    from native_fybattle_crafting import resources as craft_resources
    data['equipment'].update(craft_resources()['equipment'])
    return data


def validate_equipped(rows):
    for item in rows:
        entry = resources()['equipment'].get(str(item['template_id']))
        if (entry is None or item['kind'] != 'equipment' or item['count'] != 1
                or item['slot'] not in entry['row']['allowed_slots']):
            raise PurchaseError('馥郁装备与原专用部位不匹配')


def active_signature(state):
    from native_fybattle_lifecycle import is_context
    context = state.travel['instance']
    local = state.identity['activities'].get('fybattle')
    if (not is_context(context) or context['phase'] != 'active' or state.travel['pending'] is not None
            or local is None or local['phase'] == 'ended'):
        return None
    if (local['instance_id'], local['plane_id'], local['map_id']) != (context['id'], context['plane_id'], context['map_id']):
        raise PurchaseError('馥郁装备来源与当前实例不符')
    from native_fybattle_talents import learned
    return context['id'], local['containers'].get('equipment', []), tuple(learned(local)), tuple(local.get('imprints', {'selected':[]})['selected'])


def project(profile, state, *, now, sex):
    """原属性独立计算；58条未闭合技能仅作原始证据，不伪装已生效。"""
    signature = active_signature(state)
    if signature is None:
        return profile
    from native_fybattle_packets import inventory
    from native_equipment_catalog import catalog, EquipmentError
    from equipment_attributes import base_source
    from additional_attributes import normalize
    from native_growth_profile import apply_sources
    local = state.identity['activities']['fybattle']
    items = [i for (cid, _), i in inventory(local['containers']).items() if cid == 44]
    sources, effective, pending_skills = [], [], set()
    for item in items:
        if item.expire_time and now >= item.expire_time:
            continue
        entry = resources()['equipment'][str(item.template_id)]
        row = entry['row']
        # 保存时已验证原门槛；当前职业/等级发生变更后重新核对。
        try:
            catalog().require_eligible(item.template_id, item.position, level=profile['level'], career=profile['id'], sex=sex)
        except EquipmentError:
            continue
        key = 'fybattle_equipment:' + str(item.guid)
        fixed = base_source(row, source_key=key + ':fixed')
        fixed['explicit_rating'] = fixed['explicit_pve_rating'] = 0
        sources.append(fixed)
        additions = ([row['property1']] if row['property1'] else []) + list(item.affix_additions)
        for index, aid in enumerate(additions):
            source = normalize(aid, source_kind='fybattle_equipment')
            if source['unresolved_nonzero']:
                raise ValueError('馥郁装备附加属性未恢复: ' + str(aid))
            source.update(source_key=key + ':addition:' + str(index), explicit_rating=0, explicit_pve_rating=0)
            sources.append(source)
        effective.append(item.guid)
        pending_skills.update(entry['effect']['spells'])
    from native_fybattle_talents import attribute_sources
    talent_sources=attribute_sources(local)
    from native_fybattle_talents import damage_effects as talent_damage_effects
    talent_damage=talent_damage_effects(local)
    from native_fybattle_imprints import property_sources
    imprints=local.get('imprints',{'version':1,'selected':[]})
    imprint_sources,imprint_multipliers,imprint_pending=property_sources(imprints)
    from native_fybattle_imprints import damage_bonus as imprint_damage_bonus
    imprint_damage=imprint_damage_bonus(imprints)
    from native_fybattle_imprints import resonance_effects
    resonance=resonance_effects(imprints)
    result = apply_sources(profile, [*sources,*talent_sources,*imprint_sources])
    for index,rate in imprint_multipliers.items():
        result['fight'][index]=int(result['fight'][index]*(1+rate))
    result['powers'][0]=result['fight'][0]
    from native_fybattle_skill_resources import project as project_skill_resources, resources as skill_resources
    result = project_skill_resources(result, pending_skills & set(map(int,skill_resources()['rows'])))
    damage_modifiers=dict(outgoing_npc=float(Decimal(1)+talent_damage['outgoing_npc']+imprint_damage),
        outgoing_player=float(Decimal(1)+talent_damage['outgoing_player']+imprint_damage+resonance['outgoing_player']),
        incoming_npc=float(Decimal(1)-talent_damage['incoming_npc']),
        incoming_player=float(Decimal(1)-talent_damage['incoming_player']-resonance['incoming_player']))
    result['_fybattle_local'] = dict(instance=signature[0], equipment_guids=effective, sources=sources,
        original_skill_ids_pending=sorted(pending_skills),talent_sources=talent_sources,damage_modifiers=damage_modifiers,
        imprints=imprints['selected'],imprint_pending=imprint_pending,imprint_multipliers={str(k):str(v)for k,v in imprint_multipliers.items()},
        resonance_effects=resonance)
    return result


def validate_receipt(command, response):
    fields = {'action', 'source', 'source_slot', 'destination', 'destination_slot', 'count', 'callback'}
    request = command.get('request')
    if (set(command) != {'operation', 'instance_id', 'request'} or type(request) is not dict
            or set(request) != fields or any(type(v) is not int for v in request.values())
            or request['action'] != 1 or {request['source'], request['destination']} != {42, 44}
            or not 0 <= request['source_slot'] < (40 if request['source'] == 42 else 15)
            or not 0 <= request['destination_slot'] < (40 if request['destination'] == 42 else 15)
            or request['count'] not in (0, 1) or not -2**31 <= request['callback'] < 2**31
            or set(response) != {'source_id', 'operation'}
            or str(response['source_id']) not in resources()['equipment'] or response['operation'] not in ('move', 'swap')):
        raise PurchaseError('馥郁装备穿脱回执无效')


class Equipment:
    def __init__(self, service):
        self.service = service
        self.backend = service.backend

    def handle_request(self, mid, inner, *, command_id=None):
        if mid != 0x3e80 or len(inner) < 33 or inner[28] != 1 or 44 not in (inner[29], inner[32]):
            return None
        request = decode_transfer(inner)
        store = self.backend.store
        if int.from_bytes(inner[16:24], 'big') != store.actor:
            raise ValueError('foreign fybattle equipment owner')
        source_id = 0
        try:
            with transaction_lock(store):
                store.assert_current_save()
                original = self.backend._state()
                if {request['source'], request['destination']} != {42, 44}:
                    raise PurchaseError('馥郁装备仅可在行囊和专用装备栏间穿脱')
                if request['count'] not in (0, 1):
                    raise PurchaseError('馥郁装备每次穿脱一件')
                from native_fybattle_backend import CAPACITIES, MAX_RECEIPTS, validate_state
                from native_fybattle_packets import inventory, initial
                names = {42: 'bag', 44: 'equipment'}
                for prefix in ('source', 'destination'):
                    if not 0 <= request[prefix + '_slot'] < CAPACITIES[names[request[prefix]]]:
                        raise PurchaseError('馥郁装备槽位无效')
                token = sha256(b'fybattle.equipment\0' + self.service.c.session_nonce.encode()
                    + original['instance_id'].to_bytes(8, 'big') + inner
                    + (b'' if command_id is None else command_id.encode('ascii'))).hexdigest()
                command = dict(operation='equip', instance_id=original['instance_id'], request=request)
                previous = original['receipts'].get(token)
                if previous is not None:
                    if previous['command'] != command:
                        raise PurchaseError('馥郁装备穿脱回执冲突')
                    source_id = previous['response']['source_id']
                    return [*initial(original['containers']), build_result(1, 0, source_id, request['callback'])]
                if len(original['receipts']) >= MAX_RECEIPTS:
                    raise PurchaseError('馥郁回执已满')
                current = inventory(original['containers'])
                source_key = request['source'], request['source_slot']
                target_key = request['destination'], request['destination_slot']
                source, target = current.get(source_key), current.get(target_key)
                if source is None or str(source.template_id) not in resources()['equipment']:
                    raise PurchaseError('源格不是本批馥郁装备')
                source_id = source.template_id
                from native_equipment_catalog import catalog
                for item, destination in ((source, target_key), (target, source_key)):
                    if item is None:
                        continue
                    if str(item.template_id) not in resources()['equipment']:
                        raise PurchaseError('馥郁装备不能与行囊普通物品交换')
                    if item.expire_time and int(store.wall_clock()) >= item.expire_time:
                        raise PurchaseError('馥郁装备已到期')
                    if destination[0] == 44:
                        catalog().require_eligible(item.template_id, destination[1], level=self.service.c.role['level'],
                            career=self.service.c.role['career'], sex=self.service.c.role['sex'])
                proposed = deepcopy(store.state)
                containers = proposed.identity['activities']['fybattle']['containers']
                containers.setdefault('equipment', [])
                def take(key):
                    rows = containers[names[key[0]]]
                    row = next(r for r in rows if r['slot'] == key[1])
                    rows.remove(row)
                    return row
                moved = take(source_key)
                displaced = take(target_key) if target is not None else None
                moved['slot'] = target_key[1]
                containers[names[target_key[0]]].append(moved)
                if displaced is not None:
                    displaced['slot'] = source_key[1]
                    containers[names[source_key[0]]].append(displaced)
                state = proposed.identity['activities']['fybattle']
                state['receipts'][token] = dict(command=command,
                    response=dict(source_id=source_id, operation='swap' if target is not None else 'move'))
                validate_state(state)
                prepared = self.service.prepare_profile(proposed)
                self.backend._commit(proposed, extra_packets=() if prepared is None else prepared[1])
        except (PurchaseError, ValueError, OSError) as error:
            self.service.emit('fybattle_equipment_rejected', actor=store.actor, reason=str(error))
            return [build_system_chat(str(error), server_time=int(store.wall_clock())),
                    build_result(1, -120008, source_id, request['callback'])]
        self.service.install_profile(prepared)
        self.service.emit('fybattle_equipment_saved', actor=store.actor, source_id=source_id)
        return [*self.backend.last_packets, build_result(1, 0, source_id, request['callback'])]
