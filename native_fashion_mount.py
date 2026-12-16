"""衣柜保存后发布骑乘与穿戴限定姿态的速度变化。"""
import copy
from dataclasses import dataclass
from native_career_state_patch import make,apply
from native_buff_protocol import build_buff_remove
from role_fashion_projection import project_role_fashion
from fashion_held_props import ROOT as HOLD, wardrobe_effects
from fashion_shangwan import GROUND_EFFECTS, ROOT as SHANGWAN
from native_mount_status import FASHION_RIDE, reconcile_fashion_ride
import native_career_speed_owner as speed

@dataclass
class WardrobeSpeedChange:
    controller:object
    before:dict
    effects:object
    speed:object
    packets:list
    serial_before:int
    serial_after:int
    retired_skills: frozenset[int]

    def install(self):
        e=self.controller
        if e.state!=self.before or e.serial!=self.serial_before:raise ValueError('Wardrobe speed effects changed before install')
        e.serial=self.serial_after
        e.state=apply(e.state,self.effects)
        packets = list(self.packets)
        if self.speed is not None:
            result = speed.install_after_store(self.speed, committed_store=self.speed.owner.store.state)
            packets.extend(result['packets'])
        if e.pending and e.pending['plan']['spell'] in self.retired_skills:
            e.cancel('fashion_changed')
        return packets

def prepare(coordinator,store_draft):
    e=coordinator.active[0].entry_skills
    if e is None or e.state is None:return None
    owned = e.state.get('buffs', {}).get(str(e.actor), {})
    ride = owned.get('11017')
    marker = e.state.get('status', {}).get(speed.KEY, {})
    mounted = ride is not None or bool(marker.get('mount'))
    candidates = []
    held = wardrobe_effects()
    for row in owned.values():
        spell = row.get('literal_book_source')
        source = held.get((spell, row['id']))
        if source is not None and row['source'] == e.actor and row.get('literal_book_anchor') in (spell, HOLD):
            garment, changes_speed = source
            candidates.append((row, spell, garment, changes_speed))
    for buff, (spell, garment) in GROUND_EFFECTS.items():
        row = owned.get(str(buff))
        if (row is not None and row['source'] == e.actor
                and row.get('literal_book_source') == spell and row.get('literal_book_anchor') == SHANGWAN):
            candidates.append((row, spell, garment, True))
    if not mounted and not candidates:return None
    from native_career_action_read import active
    action = active(e)
    from native_cultivation_expiry_action import wall_at
    wall_now = coordinator.active[2].store.wall_clock() if action is None else wall_at(action)
    outfit = project_role_fashion(store_draft, now=wall_now)
    retired = [(row, spell, changes_speed) for row, spell, garment, changes_speed in candidates
               if garment not in outfit['fashion_ids']]
    if not mounted and not retired:return None
    before=copy.deepcopy(e.state)
    state=copy.deepcopy(before);packets=[]
    for row, _, _ in retired:
        del state['buffs'][str(e.actor)][str(row['id'])]
        if row['native']:
            packets.append(build_buff_remove(e.actor, row['id'], row['serial']))
    equipment=outfit['equipment']
    if ride is not None and FASHION_RIDE not in state['status'] and not equipment[29]:
        if ride.get('native')is not True or ride.get('source')!=e.actor or ride.get('group')!=11017:
            raise ValueError('Wardrobe mount original11017 identity changed')
        state['buffs'][str(e.actor)].pop('11017')
        packets.append(build_buff_remove(e.actor,11017,ride['serial']))
    reconcile_fashion_ride(e,state,packets)
    from fashion_temporary_skills import changes
    packets.extend(changes(e, before, state, at=None if action is None else action.at))
    retired_skills = frozenset(spell for _, spell, _ in retired)
    if not mounted and not any(changes_speed for _, _, changes_speed in retired):
        return WardrobeSpeedChange(e, before, make(before, state), None, packets, e.serial, e.serial, retired_skills)
    owner=getattr(e,'_career_cast_owner',None)
    if owner is None or owner.c is not coordinator:raise ValueError('Wardrobe speed actual combat owner required')
    from native_career_tick_owner import _snapshot
    context=_snapshot(owner,e);context.update(now=e.clock() if action is None else action.at,wall_now=wall_now)
    from native_mount_flight import sync_equipment
    serial_before=e.serial
    try:
        sync_equipment(e,state,context,packets,store_draft)
        projection=speed.prepare(owner,e,state,context,store_draft=store_draft,
                                 pursuit=mounted or marker.get('mount_baseline') is True)
        if projection is None:raise ValueError('Wardrobe speed proposal unavailable')
        projection=speed.bind_store(projection,store_draft)
        serial_after=e.serial
    finally:e.serial=serial_before
    return WardrobeSpeedChange(e,before,make(before,state),projection,packets,serial_before,serial_after,
                               retired_skills)

def prepare_equipment(coordinator,store_draft):
    """实体穿脱、换页和到期在原Store提交前准备当前骑乘投影。"""
    before=coordinator.active[2].store.state
    if (before.equipped==store_draft.equipped
            and before.cultivation['equipment']==store_draft.cultivation['equipment']):return None
    return prepare(coordinator,store_draft)
