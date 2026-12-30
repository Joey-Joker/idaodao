"""Wudu scripted entries under the user's approved temporary offline rules.

Original205835 resource evidence proves action arguments and status gates.
The user explicitly accepted interpreting Feique1000/900 as milliseconds and
Qianxing as30 seconds, cancelled by another martial skill, a second use, or
scene change. These lifetimes are offline policy, not official-server claims.
Call only AFTER authenticated request validation and the existing cast dedup.
The original no-target17104101 behavior is an explicit offline surrounding
attack visual branch after an accepted entry, verified by the player. Original
targeted pursuit may be supplied by the separately approved private-dungeon
authority. Landing damage is not inferred here. No login grants, client code
execution or save writes occur.
"""
from collections import OrderedDict
from copy import deepcopy
import json
import math
from pathlib import Path
import time

from native_buff_protocol import build_buff_add,build_buff_remove
from native_item_effects import build_power_sync
from skill_cast_routines import START,DEFAULT
from skill_protocol import build_cast_visual_probe
from skill_support import build_cast_failure

FEIQUE=17104001
QIANXING=17111001
FEIQUE_MARKER=171041
QIANXING_MARKER=171110
POJUN_QIANXING_MARKER=171113
STEALTH_MARKERS=(QIANXING_MARKER,POJUN_QIANXING_MARKER)
FREE_COST_MARKER=171502
CUSTOM0_INDEX=9
FEIQUE_CHILDREN=frozenset((17104101,17104201,17104301))
QIANXING_CHILDREN=frozenset((17111101,17111201,17111301,17111401))
SCRIPT_CASTS=tuple(sorted(FEIQUE_CHILDREN|QIANXING_CHILDREN))
ENTRY_SKILLS=frozenset((FEIQUE,QIANXING))
UNSUPPORTED_CASTS=frozenset((17104404,17111501))
POLICY='user_approved_offline_feique1000_900ms_qianxing30000ms'
SOURCE_BEFORE_SHA256='e3e5459c62dc520c65df3732ef2d9b195788271dc5f6b789134bf8105de71145'
RESOURCE_PATH=Path(__file__).resolve().parent/'static/advanced_skills/runtime_skills.json'


def enhance_profile(profile):
    """Return an independent career5 profile with original hidden definitions.

    Other careers are untouched. Hidden followups are cast permissions, not
    learned entries.17131101 stays passive;17104404/17111501 stay unsupported.
    """
    if profile.get('id')!=5:return profile
    data=json.loads(RESOURCE_PATH.read_text(encoding='utf-8'))
    rows=data['rows'];ids=[row['id'] for row in rows]
    if len(rows)!=12 or len(set(ids))!=12 or not set(SCRIPT_CASTS).issubset(ids):
        raise ValueError('Incomplete advanced Wudu definitions')
    for row in rows:
        if row.get('error') or row['words'][0]!=row['id'] or row['byte_at28']!=1:
            raise ValueError('Invalid original advanced Wudu definition')
    replacement={row['id']:deepcopy(row) for row in rows}
    result=dict(profile);resources=dict(profile['resources']);known=set()
    merged=[]
    for row in resources['rows']:
        sid=row['id']
        if sid in known:raise ValueError('Duplicate career skill resource')
        known.add(sid);merged.append(replacement.get(sid,row))
    merged.extend(row for sid,row in replacement.items() if sid not in known)
    resources['rows']=merged;result['resources']=resources
    result['script_casts']=sorted((set(profile.get('script_casts',()))-set(ids))|set(SCRIPT_CASTS))
    return result


class WuduAdvanced:
    def __init__(self,actor,clock=time.monotonic):
        if type(actor) is not int or not 0<actor<2**64:raise ValueError('Wudu actor RID')
        self.actor=actor;self.clock=clock;self.power_effect=None
        self._buffs={};self._seen=OrderedDict();self._instance=0x57550000
        self._pojun_form_instance=None
        self._external_buffs=set();self.last_result=None;self.feique_planner=None

    def bind_feique_planner(self,planner):
        """Trusted combat-owner callback; a client-selected RID is not a plan."""
        if not callable(planner):raise ValueError('Feique planner must be callable')
        self.feique_planner=planner

    def bind_power_effect(self,effect_handler):
        if not hasattr(effect_handler,'powers') or getattr(effect_handler,'actor_id',self.actor)!=self.actor:
            raise ValueError('Foreign or invalid power effect handler')
        # Keep the handler object: purchases/profile refresh may replace.powers.
        self.power_effect=effect_handler

    def set_external_buffs(self,buff_ids):
        """Trusted controller input, currently used only for original171502 cost exemption."""
        values=set(buff_ids)
        if any(type(v) is not int or not 0<v<2**31 for v in values):raise ValueError('External Buff IDs')
        self._external_buffs=values

    def _now(self):
        now=self.clock()
        if not isinstance(now,(int,float)) or not math.isfinite(now):raise ValueError('Wudu clock')
        return now

    def _active(self,buff,now):
        return buff in self._buffs and now<self._buffs[buff][1]

    def permits(self,spell):
        now=self._now()
        if spell in UNSUPPORTED_CASTS:return False
        if spell in FEIQUE_CHILDREN:return self._active(FEIQUE_MARKER,now)
        if spell in QIANXING_CHILDREN:return self._active(QIANXING_MARKER,now)
        return True

    def _remember(self,key):
        self._seen[key]=True
        while len(self._seen)>256:self._seen.popitem(last=False)

    def handle_entry(self,spell,flow,direction,target_id=0,*,jihun_free_cost=False,waive_feique_cost=False,at=None):
        if spell not in ENTRY_SKILLS:return None
        if type(target_id)is not int or not 0<=target_id<2**64:raise ValueError('Wudu selected target')
        # Construction validates flow/direction before any state or power write.
        visual=build_cast_visual_probe(spell,self.actor,flow,routine=START|DEFAULT,caster_direction=direction)
        key=(spell,flow)
        if key in self._seen:
            self.last_result={'accepted':False,'reason':'duplicate_entry','spell':spell,'flow':flow}
            return []
        now=self._now() if at is None else at
        new=dict(self._buffs);packets=[];power_change=None
        for buff,(instance,until) in list(new.items()):
            if now>=until:
                packets.append(build_buff_remove(self.actor,buff,instance));del new[buff]
        def remove(buff):
            state=new.pop(buff,None)
            if state:packets.append(build_buff_remove(self.actor,buff,state[0]))
        serial=self._instance
        def add(buff,milliseconds):
            nonlocal serial
            remove(buff)
            if serial>=0xffffffff:raise ValueError('Wudu Buff instance exhausted')
            serial+=1
            packets.append(build_buff_add(self.actor,buff,self.actor,serial,milliseconds))
            new[buff]=(serial,now+milliseconds/1000)
        pursuit=None
        if spell==FEIQUE:
            waive_cost=waive_feique_cost or jihun_free_cost
            reason=None
            if self.power_effect is None or CUSTOM0_INDEX not in self.power_effect.powers:
                reason='custom0_unavailable'
            else:
                current,maximum=self.power_effect.powers[CUSTOM0_INDEX]
                if type(current) is not int or type(maximum) is not int or not 0<=current<=maximum<=0x7fffffff or maximum<=0:
                    reason='invalid_custom0'
                elif current*2<maximum and not waive_cost:reason='custom0_below_50_percent'
                else:
                    free=waive_cost or FREE_COST_MARKER in self._external_buffs
                    if not free and maximum%2:reason='fractional_custom0_cost_unimplemented'
                    else:power_change=(current,maximum,current-(0 if free else maximum//2))
            if reason is None and self.feique_planner is not None:
                try:
                    from wudu_pursuit_protocol import PursuitPlan
                    pursuit=self.feique_planner(target_id,flow,direction)
                    if pursuit is not None and (not isinstance(pursuit,PursuitPlan) or pursuit.actor!=self.actor or pursuit.flow!=flow):
                        raise ValueError('Foreign pursuit plan')
                except ValueError:
                    reason='pursuit_plan_unavailable'
            # Selection is a pursuit preference, never a prerequisite for the
            # original surrounding form. No eligible soul target falls back to
            #17104101 in place, even while an unmarked enemy is selected.
            if reason:
                self.last_result={'accepted':False,'reason':reason,'spell':spell,'flow':flow,'original_error_message':25053 if reason=='custom0_below_50_percent' else None}
                self._remember(key)
                return [build_cast_failure(spell,flow)]
            # The approved other-martial-skill rule applies only to accepted casts.
            for marker in STEALTH_MARKERS:remove(marker)
            packets.append(visual)
            add(FEIQUE_MARKER,1000);add(1065,900)
            packets.append(pursuit.packet if pursuit else build_cast_visual_probe(17104101,self.actor,flow,
                routine=START|DEFAULT,caster_direction=direction))
            before,maximum,after=power_change
            packets.append(build_power_sync(self.actor,{CUSTOM0_INDEX:(after,maximum)}))
        else:
            packets.append(visual)
            if QIANXING_MARKER in new:remove(QIANXING_MARKER)
            else:add(QIANXING_MARKER,30000)
        # All packet construction succeeded before committing either state.
        if power_change:
            before,maximum,after=power_change
            self.power_effect.powers[CUSTOM0_INDEX]=(after,maximum)
        self._buffs=new;self._instance=serial;self._remember(key)
        self.last_result={'accepted':True,'spell':spell,'flow':flow,'policy':POLICY,
                          'active_buffs':sorted(new),'power_change':power_change}
        if spell==FEIQUE:
            self.last_result.update(visual_branch=17104201 if pursuit else 17104101,
                branch_policy=pursuit.policy if pursuit else 'offline_original_no_target_surrounding_visual_v1')
            if pursuit:
                self.last_result['pursuit']={'target':pursuit.target,'scene':pursuit.scene,
                    'start':list(pursuit.start_wire),'end':list(pursuit.end_wire),'distance':pursuit.distance}
        return packets

    def on_other_cast(self,spell):
        if spell==QIANXING:return []
        return self._remove_owned(STEALTH_MARKERS)

    def _remove_owned(self,buffs):
        packets=[]
        for buff in buffs:
            state=self._buffs.pop(buff,None)
            if state:packets.append(build_buff_remove(self.actor,buff,state[0]))
        return packets

    def poll(self,*,at=None):
        now=self._now() if at is None else at
        return self._remove_owned(sorted(buff for buff,state in self._buffs.items() if now>=state[1]))

    def sync_pojun_form(self,selected):
        from native_wudu_feique_ground import BUFF
        if selected==(self._pojun_form_instance is not None):return []
        if selected:
            serial=self._instance+1
            packet=build_buff_add(self.actor,BUFF,self.actor,serial,0,run_forever=True)
            self._pojun_form_instance=self._instance=serial
        else:
            packet=build_buff_remove(self.actor,BUFF,self._pojun_form_instance)
            self._pojun_form_instance=None
        return [packet]

    def clear(self):
        packets=self._remove_owned(sorted(self._buffs))+self.sync_pojun_form(False)
        self._seen.clear();self._external_buffs.clear();self.last_result={'cleared':True,'policy':POLICY}
        return packets
