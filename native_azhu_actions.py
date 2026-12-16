"""Original received callbacks keep their boundary while history is pending."""
from collections import deque
from contextlib import nullcontext
from dataclasses import dataclass
import copy
from native_career_action_read import perform


@dataclass
class PendingAction:
    boundary:object
    observation:object
    callback:object
    args:tuple
    drained:object=None
    completed:object=None
    suspended:object=None


class Actions:
    def __init__(self,mechanic):
        self.mechanic=mechanic;self.coordinator=mechanic.r.c;self.pending=deque();self.closed=False;self.failure=None

    def receive(self,mid,inner,boundary,observation):
        from native_raid_team import MAX_OUTBOX
        boundary.validate_request(self.coordinator,mid,inner)
        if self.closed:raise ValueError('Azhu action owner is closed')
        if mid in(0x4e2f,0x5079,0xcab):
            # Original scene exit validates its own exact packet and commits
            # Travel before releasing this encounter's uncommitted work.
            instance=self.mechanic.r.context['id']
            result=self.coordinator.instances.handle_request(mid,inner)
            current=self.coordinator.instances.context
            if current is None or current['id']!=instance:
                self.close()
                self.coordinator._request_observations.clear()
                return self.coordinator._with_scene_cleanup(result)
            return result
        if mid==0x2dd:
            return self.coordinator.return_to_role_list(inner)
        if self.failure is not None:
            from native_system_chat import build_system_chat
            return [build_system_chat('本场话本地面查询已失效，请离开位面后重新进入。',
                server_time=int(self.mechanic.r.store.wall_clock()))]
        if any(row.boundary is boundary for row in self.pending):raise ValueError('Original frame already queued')
        state=self.mechanic.r.store.state
        expiry=self.coordinator.cultivation is not None and any(
            item.expire_time for item in (*state.items,*state.equipped,*state.wenxin_collection))
        from title_item_catalog import resources as title_resources
        fashion_expiry=self.coordinator.fashion is not None and self.coordinator.scene_ready and (
            any(state.fashion_owned.values()) or bool(state.head_print.get('timed'))
            or bool((title_resources()['title_lifetimes'].keys()|title_resources()['title_calendars'].keys())
                    &state.achievements.get('titles',{}).keys()))
        if len(self.pending)+1+bool(expiry)+bool(fashion_expiry)>MAX_OUTBOX:raise ValueError('Azhu original action queue full')
        if expiry:
            self.pending.append(PendingAction(boundary,observation,self.coordinator._action_cultivation_expiry,()))
        if fashion_expiry:
            self.pending.append(PendingAction(boundary,observation,self.coordinator._action_fashion_expiry,()))
        self.pending.append(PendingAction(boundary,observation,self.coordinator._complete_request,(mid,inner)))
        return self.poll()

    def phase(self,boundary):
        boundary.validate(self.mechanic)
        if self.closed or self.pending:raise ValueError('Original autonomous action cannot pass queued requests')
        self.pending.append(PendingAction(boundary,None,self.coordinator._action_entry_phase,()))
        return self.poll()

    def autonomous(self,kind,*,args=(),boundary=None,observation=None):
        callbacks={'entry':self.coordinator._action_entry_phase,'npc':self.coordinator._action_npc_attack,
                   'engage':self.coordinator._action_azhu_engage,'mana':self.coordinator._action_mana_restore,
                   'power4':self.coordinator._action_power4,'skill_facts':self.coordinator._action_skill_facts,
                   'tangmen':self.coordinator._action_tangmen_step,'sister':self.coordinator._action_sister_step,'npc_step':self.coordinator._action_npc_step,
                   'career_tick':self.coordinator._action_career_tick,'entry_expiry':self.coordinator._action_entry_expiry,
                   'cloud_body':self.coordinator._action_cloud_body,
                   'entry_sequence':self.coordinator._action_entry_sequence,
                   'entry_channels':self.coordinator._action_entry_channels,'entry_town':self.coordinator._action_entry_town,
                   'entry_retry':self.coordinator._action_entry_retry,
                   'entry_image':self.coordinator._action_entry_image,
                   'entry_umbrella':self.coordinator._action_entry_umbrella,
                   'entry_fenghuo':self.coordinator._action_entry_fenghuo,
                   'entry_target_ground':self.coordinator._action_entry_target_ground,
                   'entry_summon':self.coordinator._action_entry_summon,
                   'travel_ground':self.coordinator._action_travel_ground,
                   'entry_bianfu':self.coordinator._action_entry_bianfu,
                   'entry_driver':self.coordinator._action_entry_driver,
                   'entry_xueyi_command':self.coordinator._action_entry_xueyi_command,
                   'entry_self_motion':self.coordinator._action_entry_self_motion,
                   'entry_dedicated':self.coordinator._action_entry_dedicated,
                   'recovery_medicine':self.coordinator._action_recovery_medicine,
                   'entry_feique':self.coordinator._action_entry_feique,
                   'entry_gaibang':self.coordinator._action_entry_gaibang,
                   'skills_pending':self.coordinator._action_skills_pending,
                   'cultivation_expiry':self.coordinator._action_cultivation_expiry,
                   'fashion_expiry':self.coordinator._action_fashion_expiry,
                   'children_background':self.coordinator._action_children_background,
                   'target_motion':self.coordinator._action_target_motion,
                   'azhu_incoming':self.coordinator._action_azhu_incoming}
        if self.closed or self.pending:raise ValueError('Original autonomous action cannot pass queued requests')
        callback=callbacks[kind]
        if boundary is None:boundary=self.coordinator._request_source.poll()
        boundary.validate(self.mechanic)
        from native_action_observation import capture
        if observation is None:observation=capture(self.mechanic.r,boundary)
        self.pending.append(PendingAction(boundary,observation,callback,args))
        return self.poll()

    def shared_damage(self,job):
        from native_action_observation import capture
        if self.closed or self.failure is not None or self.pending:
            raise ValueError('阿筑共享目标须接续已完成的原动作队列')
        boundary=self.coordinator._request_source.poll()
        observation=capture(self.mechanic.r,boundary)
        self.pending.append(PendingAction(boundary,observation,
            self.coordinator._action_azhu_shared_damage,(job,)))

    def portal(self,portal,command):
        from native_raid_team import MAX_OUTBOX
        from native_action_observation import capture
        if portal is not self.coordinator.portal or command['action']!='mechanic':
            raise ValueError('阿筑机关指令必须来自本连接的导航控制器')
        if self.closed or self.failure is not None:raise ValueError('本场阿筑机关已停止')
        if len(self.pending)>=MAX_OUTBOX:raise ValueError('Azhu original action queue full')
        boundary=self.coordinator._request_source.poll()
        observation=capture(self.mechanic.r,boundary)
        self.pending.append(PendingAction(boundary,observation,self.coordinator._action_azhu_portal,
                                          (portal,copy.deepcopy(command))))
        return []

    def poll(self):
        from native_career_counter_motion import AwaitCounterGround
        from native_career_target_runtime import AwaitIncomingGround
        from native_sister_scheduler import AwaitFollowGround
        from native_azhu_party_service import AwaitSource
        if self.closed or self.failure is not None:return []
        # 同一次共享轮询中的来袭和首领结算都可能尝试推进队列。
        if self.pending and self.pending[0].boundary.source.awaiting_reply(self.pending[0].boundary):return []
        from native_azhu_shared_damage import waiting_for_source,relayed
        if waiting_for_source(self.mechanic.r):return []
        from native_azhu_party_service import waiting as source_waiting
        if source_waiting(self.mechanic.r) and(not self.pending or self.pending[0].callback!=self.coordinator._action_azhu_party_source):
            return []
        packets=[]
        while self.pending:
            row=self.pending[0]
            if row.drained is None:
                from native_dungeon_azhu_window import WindowPaused
                before_store=self.mechanic.r.store.state
                try:result=self.mechanic.drain_to(row.boundary)
                except OSError:
                    if self.mechanic.r.store.state is not before_store:raise
                    break
                except WindowPaused as error:
                    self.failure=error.reason
                    from native_system_chat import build_system_chat
                    packets.append(build_system_chat('本场话本地面查询已失效，请离开位面后重新进入。',
                        server_time=int(self.mechanic.r.store.wall_clock())))
                    break
                packets.extend(result.packets)
                if not result.ready:break
                if self.mechanic.closed:
                    packets.extend(self.close())
                    break
                row.drained=result.window.read
            boundary=row.boundary
            before_store=self.mechanic.r.store.state
            try:
                previous=self.coordinator._request_boundary
                observation=self.coordinator._request_observation
                self.coordinator._request_boundary=boundary
                self.coordinator._request_observation=row.observation
                try:
                    if row.completed is None:
                        if row.suspended is None:
                            guard=nullcontext()
                            if row.callback==self.coordinator._complete_request and row.args[0]==0x172:
                                from native_entry_image_action import before_cast
                                guard=before_cast(self.coordinator,boundary)
                            with guard as image:
                                if image is not None:
                                    # 每份已到的镜像回执独立提交。失败时保留同一收包时刻与后续按键。
                                    self.pending.appendleft(PendingAction(boundary,row.observation,
                                        self.coordinator._action_entry_image,(image,),drained=row.drained))
                                    row.drained=None
                                    continue
                                row.completed=perform(self.mechanic.r,boundary,row.drained,row.observation,row.callback,*row.args)
                        else:
                            row.completed=perform(self.mechanic.r,boundary,row.drained,row.observation,row.callback,*row.args,resume=row.suspended)
                    replies,relay=row.completed
                finally:
                    self.coordinator._request_boundary=previous
                    self.coordinator._request_observation=observation
            except AwaitSource as error:
                if self.mechanic.r.store.state is not before_store:raise
                row.suspended=error.action
                break
            except OSError:
                # Original Store failure leaves this exact frame and logical
                # boundary queued; no next window or success reply is issued.
                if self.mechanic.r.store.state is not before_store:raise
                break
            except (AwaitCounterGround,AwaitIncomingGround,AwaitFollowGround):
                if self.mechanic.r.store.state is not before_store:raise
                break
            from native_azhu_npc_step import finish_lifecycle
            before_store=self.mechanic.r.store.state
            try:lifecycle_packets=finish_lifecycle(relay)
            except OSError:
                if self.mechanic.r.store.state is not before_store:raise
                break
            if lifecycle_packets is not None:
                packets.extend(replies or());packets.extend(lifecycle_packets)
                break
            self.mechanic.continue_after_action(relay)
            if self.mechanic.closed:
                from native_azhu_party_history import owner_hub
                hub=owner_hub(self.mechanic.r)
                if hub is not None:hub.stop_after_action(relay)
            relayed(relay)
            if relay.action.party_incoming:
                from native_azhu_shared_incoming import relayed as incoming_relayed
                incoming_relayed(relay)
            packets.extend(replies or())
            self.pending.popleft()
            self.coordinator._request_observations.pop(boundary.receive_sequence,None)
            if (not self.mechanic.closed and row.callback==self.coordinator._complete_request
                    and row.args[0]==0x172 and any(r.endswith(':cost') for r in relay.receipts)
                    and relay.action.entry.taibai_startup_due(relay.action.at)):
                # 同一收包时刻和位置，付款完成后以独立的动作和存档提交首段。
                self.pending.appendleft(PendingAction(boundary,row.observation,self.coordinator._action_entry_phase,()))
                if boundary.source.after_payment(boundary,self.poll):break
            if waiting_for_source(self.mechanic.r) or source_waiting(self.mechanic.r):break
            if self.mechanic.closed:
                packets.extend(self.close())
                break
        from native_azhu_shared_admission import broadcast
        return broadcast(self.mechanic.r,packets)

    def close(self):
        from skill_protocol import decode_cast_request
        from skill_support import build_cast_failure
        packets=[];self.closed=True
        while self.pending:
            row=self.pending.popleft()
            self.coordinator._request_observations.pop(row.boundary.receive_sequence,None)
            if row.callback==self.coordinator._action_azhu_portal:
                portal,command=row.args
                portal.cancel_azhu_command(command,'本场阿筑战斗已结束，机关指令已取消。')
            elif row.callback==self.coordinator._complete_request and row.args[0]==0x172:
                request=decode_cast_request(row.args[1])
                packets.append(build_cast_failure(request['spell_id'],request['request_flow']))
        return packets
