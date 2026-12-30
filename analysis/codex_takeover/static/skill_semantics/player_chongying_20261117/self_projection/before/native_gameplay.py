"""Native request handlers under active verification for the offline client."""
from collections import OrderedDict
import json
from pathlib import Path
import time

from build_create_role_probe import records_from_file
from skill_protocol import SkillEntry, decode_learn_all, decode_cast_request, decode_skill_slots, build_learn_all, request_body
from skill_child_visuals import build_base_branch_visuals
from skill_support import display_entries, restriction_reason, build_cast_failure, SKILL_NOT_LEARNED
from native_item_effects import make_inventory
from build_full_attr_cache_probe import read_scene_attributes, build_cache_sync
from container_capacity_protocol import bag_fixture
from native_item_cooldowns import build_restore_cooldown, build_item_cooldown
from native_inventory_transfer import BagTransfers
from native_inventory_store import load_state, save_state
from native_items import EquipmentItem, build_update
from native_inventory_init import build_bag_init
from fashion_init_protocol import build_empty_wardrobe_dye_info
from battle_state_protocol import decode_battle_request, build_battle_state_sync
from skill_phase_policy import POSTPONE_MS,POSTPONE_OPEN_ROUTINE

HERE=Path(__file__).resolve().parent


class Skills:
    def __init__(self, candidate, emit, *, profile=None, actor=None, movement=None, clock=time.monotonic):
        self.emit=emit
        self.profile=profile
        self.movement=movement
        self.clock=clock
        self.pending=[]
        self.zhenwu_window=None
        self.wudu_advanced=None;self.wudu_entries=frozenset()
        self.gaibang_xp=None
        self.entry_skills=None
        if profile is not None:
            from native_entry_skills import EntrySkills
            self.entry_skills=EntrySkills(actor,profile,clock,emit)
        if profile is not None and profile['id']==3:
            from native_gaibang_xp import GaibangXP
            self.gaibang_xp=GaibangXP(actor,profile,clock,emit)
        if profile is not None and profile['id']==5:
            from native_wudu_advanced import WuduAdvanced,ENTRY_SKILLS
            self.wudu_advanced=WuduAdvanced(actor,clock)
            self.wudu_entries=ENTRY_SKILLS
        if profile is not None and profile['id']==0:
            from native_zhenwu_window import ZhenwuWindow
            self.zhenwu_window=ZhenwuWindow(actor,clock)
        self.learn_packet=next((b for mid,d,b in records_from_file(Path(candidate)) if mid==0x187 and d==0),None)
        learned=HERE/'skills_candidate.187.bin'
        if self.learn_packet is None and learned.exists():
            self.learn_packet=learned.read_bytes()
        self.actor,self.entries=decode_learn_all(self.learn_packet) if self.learn_packet else (0,[])
        self.groups={s.group_id for s in self.entries}
        self.spells={s.skill_id for s in self.entries}
        # Audited snapshot includes actual native behavior IDs and subskill arrays.
        snapshot=HERE/'static/feature_resources/runtime_20261029_103807/skills.json'
        self.resources=json.loads(snapshot.read_text(encoding='utf-8'))
        if self.learn_packet:
            # Offline convenience grant: original resources at skill rank one.
            # Character level is unchanged; learning is not full combat support.
            self.entries=display_entries(self.resources)
            self.learn_packet=build_learn_all(self.actor,self.entries)
            self.groups={s.group_id for s in self.entries}
            self.spells={s.skill_id for s in self.entries}
        self.spells.update(r['id'] for r in self.resources['rows'] if r['group_at8'] in self.groups)
        if profile is not None:
            self.actor=actor
            self.resources=profile['resources']
            self.entries=([SkillEntry(**row)for row in profile['skill_entries']]if 'skill_entries'in profile
                          else[SkillEntry(s,1,s)for s in profile['skills']])
            self.learn_packet=build_learn_all(self.actor,self.entries)
            self.groups={s.group_id for s in self.entries}
            self.spells={r['id'] for r in self.resources['rows'] if r['group_at8'] in self.groups}
            self.spells.update(profile['skills'])
            self.spells.update(profile.get('script_casts',[]))
        from native_jump import JUMP_IDS,jump_rows
        self.jump_ids=JUMP_IDS
        self.resources=dict(self.resources,rows=[*self.resources['rows'],*jump_rows()])
        self.spells.update(self.jump_ids)
        if self.entry_skills:
            self.spells.update(s for s in self.entry_skills.entries if self.entry_skills.data['entries'][s].get('intrinsic')is True)
        self.seen=OrderedDict()
        from native_skillbar_store import SkillbarStore
        self.skillbar=SkillbarStore(HERE,self.actor,self.profile['id'] if self.profile is not None else None) if self.actor else None

    def bind_power_effect(self,effect_handler):
        if self.wudu_advanced:self.wudu_advanced.bind_power_effect(effect_handler)
        if self.gaibang_xp:self.gaibang_xp.bind_power_effect(effect_handler)
        if self.entry_skills:self.entry_skills.bind_power_effect(effect_handler)

    def clear_wudu_state(self):
        return self.wudu_advanced.clear() if self.wudu_advanced else []

    def _cancel_pending(self):
        if self.pending:
            self.emit('skill_cast_phase_cancelled',flows=[r[3] for r in self.pending])
            for row in self.pending:self.seen[(row[2],row[3])]=[]
            self.pending=[]

    def finish_entry(self,spell,flow,packets):
        self._cancel_pending()
        if self.gaibang_xp:self.gaibang_xp.cancel('other_accepted_skill')
        if self.wudu_advanced:
            from native_wudu_fusion import preserve_stealth
            if not preserve_stealth(self.entry_skills,spell):packets+=self.wudu_advanced.on_other_cast(spell)
        if self.zhenwu_window:packets+=self.zhenwu_window.on_cast(spell)
        self.seen[(spell,flow)]=packets
        while len(self.seen)>256:self.seen.popitem(last=False)
        return packets

    def update_profile(self,profile):
        """Refresh learned passives without resetting casts, jumps or shortcuts."""
        if profile.get('_knack_deco_groups',())!=(self.profile or {}).get('_knack_deco_groups',()):
            self._cancel_pending()
        self.profile=profile
        if self.gaibang_xp:self.gaibang_xp.update_profile(profile)
        if self.entry_skills:self.entry_skills.update_profile(profile)
        from native_jump import jump_rows
        self.resources=dict(profile['resources'],rows=[*profile['resources']['rows'],*jump_rows()])
        self.entries=([SkillEntry(**row) for row in profile['skill_entries']] if 'skill_entries' in profile
                      else [SkillEntry(s,1,s) for s in profile['skills']])
        self.learn_packet=build_learn_all(self.actor,self.entries)
        self.groups={s.group_id for s in self.entries}
        self.spells={r['id'] for r in self.resources['rows'] if r['group_at8'] in self.groups}
        self.spells.update(profile['skills'])
        self.spells.update(profile.get('script_casts',[]))
        self.spells.update(self.jump_ids)
        if self.entry_skills:
            self.spells.update(s for s in self.entry_skills.entries if self.entry_skills.data['entries'][s].get('intrinsic')is True)

    def decorate_replies(self,mid,packets):
        if mid==0x320:
            if self.learn_packet:
                packets=[self.learn_packet if int.from_bytes(p[4:8],'big')==0x187 else p for p in packets]
            scene=next((p for p in packets if int.from_bytes(p[4:8],'big')==0x3fd),None)
            if scene:
                full=build_cache_sync(*read_scene_attributes(scene))
                packets=[full if int.from_bytes(p[4:8],'big')==0x515 else p for p in packets]
            bar=HERE/'skills_bar_candidate.343.bin'
            if bar.exists() and not any(int.from_bytes(p[4:8],'big')==0x343 for p in packets):
                index=next((i for i,p in enumerate(packets) if int.from_bytes(p[4:8],'big')==0x349),len(packets))
                packets=[*packets[:index],bar.read_bytes(),*packets[index:]]
            if self.skillbar is not None:
                from native_skillbar_store import SkillbarError
                updated=[]
                for packet in packets:
                    opcode=int.from_bytes(packet[4:8],'big')
                    if opcode==0x349:
                        try:packet=self.skillbar.restore_settings(packet)
                        except (SkillbarError,OSError) as error:
                            self.emit('client_settings_load_rejected',actor=self.actor,error=str(error))
                    elif opcode==0x343:
                        try:
                            packet,origin=self.skillbar.restore(packet,self.profile['main_slots'] if self.profile is not None else None)
                            self.emit('skillbar_restored',actor=self.actor,origin=origin)
                        except (SkillbarError,OSError) as error:
                            # Preserve damaged user data; a valid default is
                            # only a live fallback, never written over the save.
                            self.emit('skillbar_load_rejected',actor=self.actor,error=str(error))
                            from native_skillbar_store import default_response
                            packet=default_response(packet,self.profile['main_slots'] if self.profile is not None else None)
                    updated.append(packet)
                packets=updated
            if self.learn_packet and not any(int.from_bytes(p[4:8],'big')==0x187 for p in packets):
                packets=[*packets,self.learn_packet]
        return packets

    def handle_request(self, mid, inner, *, spatial=None):
        if mid==0xbf5:
            state=decode_battle_request(inner,self.actor)
            self.emit('battle_state_sync',actor=self.actor,state=state)
            return [build_battle_state_sync(self.actor,state)]
        if mid==0x1ca and self.learn_packet:
            return [self.learn_packet]
        if mid==0x355 and self.skillbar is not None:
            try:
                self.skillbar.save_settings_request(inner)
                self.emit('client_settings_saved',actor=self.actor)
            except (ValueError,OSError) as error:
                self.emit('client_settings_save_rejected',actor=self.actor,error=str(error))
            return []
        if mid==0x33f and self.skillbar is not None:
            from native_skillbar_store import SkillbarError
            try:
                parsed=self.skillbar.save_request(inner)
                self.emit('skillbar_saved',actor=self.actor,career=self.profile['id'] if self.profile is not None else None,
                    bars=[dict(initialized=i,slots=[list(s) for s in slots]) for i,slots in parsed['bars']],key_count=parsed['key_count'])
            except (ValueError,OSError) as error:
                self.emit('skillbar_save_rejected',actor=self.actor,error=str(error))
            return []
        if mid==0x409:
            if int.from_bytes(inner[16:24],'big')!=self.actor:return []
            slots=decode_skill_slots(inner)
            self.emit('skill_slots',slots=slots)
            if any(slots):
                target=HERE/'offline_skill_slots.json'
                if self.profile is not None and self.actor!=0x10000034fa031:
                    target=HERE/f'role_skill_slots_{self.actor}.json'
                temp=target.with_suffix('.tmp')
                temp.write_text(json.dumps({'actor':self.actor,'slots':slots,'updated':time.time()},indent=2),encoding='utf-8')
                temp.replace(target)
            return []
        if mid!=0x172 or not self.learn_packet:
            return None
        request=decode_cast_request(inner)
        from native_jump_request import normalize_self_jump_request
        request=normalize_self_jump_request(request,inner,self.actor,self.profile)
        self.emit('skill_cast_request',**request)
        spell=request['spell_id']
        if spell==1108002:
            from native_common_skills import MOUNT_CANCEL_POLICY
            if request.get('effective_target_policy')!=MOUNT_CANCEL_POLICY:
                return [build_cast_failure(spell,request['request_flow'])]
        if spell in (1101800,1200001) and request.get('effective_target_policy')!='original-alternate-qinggong-self':
            return [build_cast_failure(spell,request['request_flow'])]
        from native_career_flight import HOP,roots as flight_roots,POLICY as flight_policy
        if self.profile and (spell==HOP or spell in flight_roots(self.profile['id'])) and request.get('effective_target_policy')!=flight_policy:
            return [build_cast_failure(spell,request['request_flow'])]
        if spell in (20201907,20201692):
            from native_mount_flight import POLICY as mount_flight_policy
            if request.get('effective_target_policy')!=mount_flight_policy:
                return [build_cast_failure(spell,request['request_flow'])]
        if spell==1105002:
            from native_jump_cleanup import validate_request
            try:validate_request(request,inner,self.actor,self.profile)
            except ValueError as error:
                self.emit('native_jump_cleanup_rejected',actor=self.actor,spell=spell,flow=request['request_flow'],reason=str(error))
                return []
        from native_first_jump import STAGES, qualified
        if spell in self.jump_ids or spell in STAGES:
            from native_jump import validate_jump
            try:validate_jump(request,inner,self.actor)
            except ValueError as error:
                self.emit('native_jump_rejected',actor=self.actor,spell=spell,flow=request['request_flow'],reason=str(error))
                return []
        if (self.wudu_advanced or self.gaibang_xp or self.entry_skills) and int.from_bytes(inner[16:24],'big')!=self.actor:return []
        if spell in STAGES:
            if not qualified(self.profile)or not self.entry_skills or not self.entry_skills.handles(spell):
                self.emit('native_jump_rejected',actor=self.actor,spell=spell,flow=request['request_flow'],reason='source-qualified shared first-jump entry missing')
                return []
        if spell not in self.spells:
            if self.entry_skills and (self.entry_skills.data['entries'].get(spell,{}).get('literal_temporary_sources')
                or self.entry_skills.data['entries'].get(spell,{}).get('mount_replacement'))and self.entry_skills.handles(spell):
                self.spells.add(spell)
            else:
                self.emit('unsupported_spell',spell=spell,sequence=request['sequence_id'])
                return [build_cast_failure(spell,request['request_flow'],SKILL_NOT_LEARNED)]
        if (self.entry_skills and (self.entry_skills.data['entries'].get(spell,{}).get('literal_temporary_sources')
            or self.entry_skills.data['entries'].get(spell,{}).get('mount_replacement'))
            and not self.entry_skills.handles(spell)):
            self.emit('unsupported_spell',spell=spell,sequence=request['sequence_id'])
            return [build_cast_failure(spell,request['request_flow'],SKILL_NOT_LEARNED)]
        key=(spell,request['request_flow'])
        if key in self.seen:
            # Replaying an old AddBuff frame would restart the native client
            # timer even though the authoritative window was not extended.
            if self.wudu_advanced and (spell in self.wudu_entries or spell in self.profile.get('script_casts',())):return []
            if self.gaibang_xp and spell==13400001:return []
            if self.entry_skills and self.entry_skills.handles(spell):return []
            return self.seen[key]
        from native_career_driver_parent import route_request
        routed=route_request(self,request)
        if routed is not None:return routed
        if self.zhenwu_window and not self.zhenwu_window.permits(spell):
            self.emit('skill_cast_restricted',spell=spell,flow=request['request_flow'],reason='zhenwu_driver_window_closed')
            return [build_cast_failure(spell,request['request_flow'])]
        restricted=restriction_reason(spell,self.resources)
        if self.profile is not None:
            row=next((r for r in self.resources['rows'] if r['id']==spell),None)
            restricted='unsupported_career_branch' if row is None or (row['words'][15]>>16)&255 or (not row.get('behaviorID') and spell not in self.profile['branches']) else None
        if self.wudu_advanced:
            if spell in self.wudu_entries:restricted=None
            elif not self.wudu_advanced.permits(spell):restricted='wudu_followup_marker_missing'
        if self.gaibang_xp and spell==13400001:restricted=None
        if self.gaibang_xp:
            from native_gaibang_xp import CHILDREN
            if spell in CHILDREN:restricted='gaibang_xp_stage_requires_root'
        if self.entry_skills and self.entry_skills.handles(spell):restricted=None
        if spell in (self.profile or {}).get('_literal_book_skills',())and not(self.entry_skills and self.entry_skills.handles(spell)):
            restricted='literal_book_interaction_requires_original_runtime'
        # Native jump1105013 has no behavior: it acknowledges a locally built
        # movement path. A17D failure cancels that path before it can advance.
        if spell in self.jump_ids:restricted=None
        if restricted:
            packets=[build_cast_failure(spell,request['request_flow'])]
            self.seen[key]=packets
            while len(self.seen)>256:self.seen.popitem(last=False)
            self.emit('skill_cast_restricted',spell=spell,flow=request['request_flow'],reason=restricted)
            return packets
        from native_skill_motion import PATH_DISTANCE,apply_rush_path
        basic_entry=bool(self.entry_skills and self.entry_skills.handles(spell)
                         and self.entry_skills.data['entries'][spell].get('basic_attack'))
        if spell in PATH_DISTANCE and not basic_entry and (self.movement is None or not self.movement.sampled):
            self.emit('skill_cast_restricted',spell=spell,flow=request['request_flow'],reason='ground_position_not_received')
            return [build_cast_failure(spell,request['request_flow'])]
        if self.entry_skills and self.entry_skills.handles(spell):
            spatial_args=dict(spatial=spatial)if spatial is not None else{}
            packets=self.entry_skills.handle_entry(spell,request['request_flow'],request['caster_direction'],request['selected_target_id'],sequence_id=request['sequence_id'],**spatial_args)
            if self.entry_skills.last_result.get('accepted'):
                packets=self.finish_entry(spell,request['request_flow'],packets)
            return packets
        if self.gaibang_xp and spell==13400001:
            packets=self.gaibang_xp.handle_entry(spell,request['request_flow'],request['caster_direction'],request['selected_target_id'])
            if self.gaibang_xp.last_result.get('accepted'):
                self._cancel_pending();self.seen[key]=packets
                while len(self.seen)>256:self.seen.popitem(last=False)
            return packets
        if self.wudu_advanced and spell in self.wudu_entries:
            from native_career_dedicated_bridge import route_wudu
            packets=route_wudu(self.entry_skills,self.wudu_advanced,spell,request['request_flow'],request['caster_direction'],request['selected_target_id'])
            if packets is None:packets=self.wudu_advanced.handle_entry(spell,request['request_flow'],request['caster_direction'],request['selected_target_id'])
            result=self.wudu_advanced.last_result
            if result.get('accepted'):self._cancel_pending()
            if not result.get('retryable'):self.seen[key]=packets
            while len(self.seen)>256:self.seen.popitem(last=False)
            self.emit('wudu_advanced_entry',actor=self.actor,**result)
            return packets
        # Ordinary learned skills also have selected Knack prerequisites;
        # they are not all members of the scripted Entry families.
        from native_selected_skill_gates import check as check_selected_gates
        try:
            check_selected_gates(self,spell,request['request_flow'],request['selected_target_id'])
            from native_normal_event_bridge import preview as preview_event
            event_modifiers=preview_event(self,spell,request['request_flow'],request['selected_target_id'])
            presentation=[]
            if self.zhenwu_window and spell==18102001:
                from native_zhenwu_shadow import cast_position
                current=self.entry_skills.authority('snapshot',dict(spell=spell,flow=request['request_flow'],target=0,observe_only=True))
                presentation=cast_position(self.entry_skills,spell,current)
        except (ValueError,OSError)as error:
            self.emit('skill_cast_restricted',spell=spell,flow=request['request_flow'],
                      reason='selected_knack_gate',detail=str(error))
            return [build_cast_failure(spell,request['request_flow'])]
        # Only a validated, accepted new cast supersedes a postponed cast.
        # Do not replay a cancelled phase if an old flow is received again.
        self._cancel_pending()
        # Native behavior mask START|DEFAULT; entrance skills can have no visual
        # behavior themselves. Apply the audited offline base-branch selection.
        packets=build_base_branch_visuals(spell,self.actor,request['request_flow'],self.resources,
                                        branches=None if self.profile is None else self.profile['branches'],
                                        caster_direction=request['caster_direction'])
        packets[:0]=presentation
        if spell in self.jump_ids:self.emit('native_jump_accepted',actor=self.actor,spell=spell,flow=request['request_flow'])
        motion=None
        delay_ms=POSTPONE_MS.get(spell,0)
        event_reading=event_modifiers.reading_ms if event_modifiers is not None else None
        if event_reading is not None:delay_ms=event_reading
        if not delay_ms:
            packets,motion=apply_rush_path(packets,spell,request['caster_direction'],self.movement,profile=self.profile)
        if delay_ms:
            from skill_protocol import build_cast_visual_probe
            from skill_cast_routines import DEFAULT
            # Audited FullSkill CT_POSTPONE delay in native milliseconds.
            # CT_POSTPONE rejects ordinary CHANT at371866d. Alternate CHANT
            # passes that gate while selecting the same usage2 animation.
            # DEFAULT remains separate and carries impact/movement.
            impact=[p[:35]+DEFAULT.to_bytes(2,'big')+p[37:] for p in packets]
            self.pending=[(self.clock()+delay_ms/1000,impact,spell,request['request_flow'],request['caster_direction'])]
            packets=[build_cast_visual_probe(spell,self.actor,request['request_flow'],
                        routine=3 if event_reading is not None else POSTPONE_OPEN_ROUTINE,caster_direction=request['caster_direction'])]
            self.emit('skill_cast_phase_scheduled',spell=spell,flow=request['request_flow'],delay_ms=delay_ms)
        if self.zhenwu_window:
            if spell==18102001:
                from native_zhenwu_window import build_driver_visuals,DRIVER_POSTPONE_MS
                start=list(self.movement.position) if self.movement is not None else None
                driver,tail=build_driver_visuals(self.actor,request['request_flow'],request['caster_direction'],movement=self.movement)
                packets+=driver
                self.zhenwu_window.schedule_driver_tail(tail)
                if start is not None:
                    motion=dict(start=start,end=list(self.movement.position),distance=PATH_DISTANCE[18102201])
                self.emit('zhenwu_driver_branches',flow=request['request_flow'],skills=[18101501,18102201],postpone_ms=DRIVER_POSTPONE_MS,motion=motion)
            elif spell==18101501:
                from native_zhenwu_window import build_driver_visuals
                driver,tail=build_driver_visuals(self.actor,request['request_flow'],request['caster_direction'])
                packets=[p for p in driver if int.from_bytes(p[4:8],'big')==0xb or int.from_bytes(p[12:16],'big')==18101501]
                self.zhenwu_window.schedule_driver_tail(tail)
            packets+=self.zhenwu_window.on_cast(spell)
        if self.wudu_advanced:packets+=self.wudu_advanced.on_other_cast(spell)
        if self.gaibang_xp:self.gaibang_xp.cancel('other_accepted_skill')
        if self.entry_skills:packets+=self.entry_skills.on_other_cast(spell)
        self.seen[key]=packets
        while len(self.seen)>256:self.seen.popitem(last=False)
        self.emit('skill_cast_visual_response',spell=spell,flow=request['request_flow'],routine=(3 if event_reading is not None else POSTPONE_OPEN_ROUTINE)if delay_ms else 0x101,
                  caster_direction=request['caster_direction'],direction_event=True,
                  motion=motion,
                  support='offline_animation_and_audited_self_movement_no_damage',
                  broadcast_skills=[int.from_bytes(p[12:16],'big') for p in packets if int.from_bytes(p[4:8],'big')==0x15f])
        return packets

    def poll_replies(self):
        now=self.clock();due=[];keep=[]
        for deadline,packets,spell,flow,direction in self.pending:
            if deadline<=now:
                from native_skill_motion import apply_rush_path
                packets,motion=apply_rush_path(packets,spell,direction,self.movement,profile=self.profile)
                due.extend(packets);self.seen[(spell,flow)]=packets
                self.emit('skill_cast_phase_default',spell=spell,flow=flow,motion=motion)
            else:keep.append((deadline,packets,spell,flow,direction))
        self.pending=keep
        if self.zhenwu_window:due+=self.zhenwu_window.poll()
        if self.wudu_advanced:due+=self.wudu_advanced.poll()
        if self.gaibang_xp:due+=self.gaibang_xp.poll()
        if self.entry_skills:due+=self.entry_skills.poll()
        if self.entry_skills:
            from native_career_driver_parent import poll as poll_driver
            due+=poll_driver(self.entry_skills)
        if self.entry_skills and self.wudu_advanced:
            from native_career_dedicated_bridge import reconcile_wudu_marker
            due+=reconcile_wudu_marker(self.entry_skills,self.wudu_advanced)
        return due


class Items:
    def __init__(self,actor,emit,*,profile=None):
        self.emit=emit
        self.profile=profile;self.power4=None
        self._power4_retry_at=0.;self._power4_poll_time=None
        # Explicit temporary fixture, never enabled by the normal launcher.
        testing=(HERE/'feature_test_low_powers.flag').exists()
        self.bag=make_inventory(actor,powers={0:(100,280),1:(100,500)} if testing else None,
                                cooldown_builder=build_restore_cooldown)
        self.bag.effect_handler.powers[9]=(326,326)
        if profile is not None:
            self.bag.effect_handler.powers={i:(v,v) for i,v in enumerate(profile['powers']) if i in (0,1) or v>0}
            from native_power4 import aligned_pair
            self.bag.effect_handler.powers[4]=aligned_pair(profile)
        self.actor=actor
        self.bag_slots=32;self.installed_bags=()
        self.save_path=HERE/('offline_inventory_test.json' if testing else 'offline_inventory.json')
        if profile is not None and actor!=0x10000034fa031:
            self.save_path=HERE/f'role_inventory_{actor}.json'
        saved=load_state(self.save_path,actor,mono_now=self.bag.effect_handler.clock())
        if saved is not None:
            self.bag.items={(i.container,i.position):i for i in saved.items}
            self.bag.effect_handler.powers.update(saved.powers)
            self.bag.effect_handler.ready_at=saved.ready_at
        self.transfers=BagTransfers(self.bag,bag_slots=32,
                                   stack_limits={2220250:9999,2002018:9999},
                                   zero_means_all=True)
        self.testing=testing
        # Current EquipmentTable (world+298), career requirement [2], level1,
        # native equipment slots0/1. Fixed starter gear; no stat bonuses invented.
        self.active_equipment_container=1
        self.equipment=(EquipmentItem(6201001,0x7000000000001001,0,1000,container=1),
                        EquipmentItem(6202001,0x7000000000001002,1,1000,container=1))
        if profile is not None:
            self.equipment=tuple(EquipmentItem(row['template_id'],0x7000000000001001+i,row['position'],
                                             row['durability'],container=1) for i,row in enumerate(profile['equipment']))

    def bind_power4(self,store,active_provider,*,profile_provider=None):
        from native_power4 import Power4Ticker
        self.reset_power4()
        self.power4=Power4Ticker(store,self.bag.effect_handler,profile_provider or (lambda:self.profile),active_provider,self._emit_power4)
        return self.power4

    def reset_power4(self):
        if self.power4:self.power4.reset()
        self._power4_retry_at=0.;self._power4_poll_time=None

    def _emit_power4(self,*args,**fields):
        try:self.emit(*args,**fields)
        except OSError:pass # An optional automatic-tick log is not a transport failure.

    def poll_replies(self):
        if self.power4 is None:return []
        import math
        now=self.power4.clock()
        if type(now)not in(int,float)or not math.isfinite(now)or now<0:
            self.reset_power4();raise ValueError('XP4 monotonic clock required')
        if self._power4_poll_time is not None and now<self._power4_poll_time:self.reset_power4()
        self._power4_poll_time=now
        if now<self._power4_retry_at:
            self.power4.reset();return [] # Never accumulate active seconds during I/O backoff.
        try:return self.power4.poll()
        except OSError as error:
            self.power4.reset();self._power4_retry_at=now+2.
            prior=getattr(self,'_power4_last_io_log',None)
            if prior is None or now<prior or now-prior>=30.:
                self._power4_last_io_log=now
                self._emit_power4('offline_xp4_auto_io_backoff',actor=self.actor,
                    policy='offline-active-second-xp-v1',retry_seconds=2,error=str(error)[:256])
            return []

    def persist(self):
        effect=self.bag.effect_handler
        save_state(self.save_path,self.actor,self.bag.items.values(),
                   {i:effect.powers[i] for i in (0,1)},effect.ready_at,
                   mono_now=effect.clock())

    def decorate_replies(self,mid,packets):
        if mid==0x320:
            sync=self.bag.effect_handler.sync()
            self.persist()
            cooldowns=[]
            now=self.bag.effect_handler.clock()
            for tid,ready in self.bag.effect_handler.ready_at.items():
                if ready>now:
                    cooldowns.extend(build_item_cooldown(tid,min(180000,round((ready-now)*1000))))
            self.emit('inventory_initialized',testing_low_powers=self.testing,
                      items=[dict(template_id=i.template_id,count=getattr(i,'count',1),position=i.position) for i in self.bag.items.values()])
            from native_bag_expansion import capacity_packet
            from original_bag_layout import update_packets
            from equipment_protocol import page_info
            return [*packets,capacity_packet(self.bag_slots),page_info(self.active_equipment_container),build_update(self.equipment),
                    *update_packets([*self.bag.items.values(),*self.installed_bags]),sync,sync,*cooldowns]
        return packets

    def handle_request(self,mid,inner):
        if mid==0xd47:
            # MAP_LOAD_FINISH_REQ follows3FD's reset of bag-ready state.
            # Complete the bag and appearance components through native
            # messages before applying the same equipped item GUIDs.
            body=request_body(mid,inner)
            if len(body)!=12:
                raise ValueError('unexpected map-load-finish body')
            self.emit('equipment_scene_ready_sync',map_id=int.from_bytes(body[:4],'big'),
                      items=[i.template_id for i in self.equipment])
            from equipment_protocol import page_info
            return [build_bag_init(),build_empty_wardrobe_dye_info(),page_info(self.active_equipment_container),build_update(self.equipment)]
        result=self.transfers.handle_request(mid,inner)
        transfer=result is not None
        if not transfer:
            result=self.bag.handle_request(mid,inner)
        if result is not None:
            # Commit before acknowledging the operation. Save errors close the
            # connection through LocalServer's error path, never send success.
            self.persist()
        if mid==0x3e80:
            request=self.transfers.last_request if transfer else self.bag.last_request
            if request:
                request={k:(v.hex() if isinstance(v,bytes) else v) for k,v in request.items()}
            self.emit('inventory_request',request=request,handled=result is not None,
                      effect=self.transfers.last_result if transfer else self.bag.effect_handler.last_effect,
                      stacks=[dict(template_id=i.template_id,count=getattr(i,'count',1),position=i.position) for i in self.bag.items.values()])
        return result


def create_handlers(candidate, emit, *, terrain=None,autoselect_actor=None,team_registry=None,youyu_casts=None,player_combat=None):
    from career_session import create_career_handlers
    return create_career_handlers(candidate,emit,terrain=terrain,autoselect_actor=autoselect_actor,team_registry=team_registry,youyu_casts=youyu_casts,player_combat=player_combat)
