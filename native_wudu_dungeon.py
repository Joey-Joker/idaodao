"""User-approved private-dungeon soul mark and Feique pursuit policy.

Approval: three named Wudu attacks actually hit -> own soul status10s;
Feique automatically pursues within30m, without parasite.171405 is the
captured original soul-poison row(group171401); using it as this offline mark
is explicit reconstruction. The user accepted20%maximum Custom0 per ordinary
owned soul expiry/reimplant settlement. The current detailed description says
a head or player target restores more, and the user authorized a labeled
offline amount. The sole Tracking owner uses30% for verified heads or signed
player targets. Floor integer gain, cap at maximum; no duplicate credit or
gain from death/scene cleanup. These percentages are offline rules, not
recovered original numbers. No poison damage, arbitrary periodic regeneration
or Feique whiff refund is inferred.
Only DungeonRuntime's current live hostile and ground samples are authority.
"""
import math
from native_buff_protocol import build_buff_add, build_buff_remove
from native_item_effects import build_power_sync
from native_wudu_tracking import StatusRegistry, TargetView, select_feique_target
from wudu_pursuit_protocol import PursuitPlan, build_pursuit_visual

POLICY = 'user_approved_offline_wudu_hit_soul10s_feique30m_v1'
RECOVERY_POLICY = 'user_approved_offline_wudu_soul_settlement20pct_v1'
CUSTOM0 = 9
SOUL_BUFF = 171405
SOUL_GROUP = 171401
IMPLANT_SKILLS = frozenset((17121901, 17101001, 17102001))


class WuduDungeonTracking:
    def __init__(self, runtime):
        self.runtime = runtime
        self.actor = runtime.mall.actor
        self.serial = 0x57560000
        self.reset()

    def reset(self):
        self.scene = None
        self.statuses = None
        self.marks = {}
        from native_wudu_soul_shared import publish_tracker
        publish_tracker(self)

    def _token(self,*,allow_dead=False):
        r = self.runtime
        if (not r.active() or r.mall.actor != self.actor or
            r.c.profile.get('id') != 5 or (not allow_dead and r.store.state.powers[0][0] <= 0)):
            return None
        return f'{self.actor}:{r.instance}:{r.scene}'

    def _ensure(self):
        token = self._token()
        if token is None:
            return False
        if self.scene != token:
            self.reset(); self.scene = token
            self.statuses = StatusRegistry(token, clock=self.runtime.clock,
                                          buff_groups={SOUL_BUFF: SOUL_GROUP})
        return True

    def clear(self):
        packets = [build_buff_remove(target, SOUL_BUFF, row[0])
                   for target, row in self.marks.items()]
        self.reset()
        return packets

    def remove_target(self, target):
        row = self.marks.get(target)
        packet = build_buff_remove(target, SOUL_BUFF, row[0]) if row else None
        self.marks.pop(target, None)
        if self.statuses:
            self.statuses.remove_actor(target)
        from native_wudu_soul_shared import publish_tracker
        publish_tracker(self)
        return [packet] if packet is not None else []

    def _recovery_quote(self,percent=20):
        """Build the complete native resource reply before any state change.

        The live handler owns career resources, not the HP/MP-only save pool.
        Missing/invalid maxima never create a resource or a deferred grant.
        """
        powers=self.runtime.effect.powers
        pair=powers.get(CUSTOM0)
        if not isinstance(pair,(tuple,list)) or len(pair)!=2:return None
        before,maximum=pair
        if (type(before)is not int or type(maximum)is not int or
                not 0<=before<=maximum<=0x7fffffff or maximum<=0):return None
        requested=maximum*percent//100
        after=min(maximum,before+requested)
        packet=build_power_sync(self.actor,{CUSTOM0:(after,maximum)}) if after!=before else None
        return powers,before,maximum,after,requested,packet

    def _settle_target(self,target,reason,*,recovery_percent=20):
        """Consume one live owned mark and credit its LOCAL recovery once.

        Only call for an alive same-scene source+enemy, after a committed hit
        or the authoritative deadline. Cleanup paths use remove_target/clear.
        """
        if target not in self.marks:return []
        quote=self._recovery_quote(recovery_percent)
        packets=self.remove_target(target)
        if quote is None:
            self.runtime.emit('wudu_soul_recovery_skipped',actor=self.actor,target=target,
                reason='career_power_unavailable',settlement=reason,policy=RECOVERY_POLICY)
            return packets
        powers,before,maximum,after,requested,packet=quote
        powers[CUSTOM0]=(after,maximum)
        if packet is not None:packets.append(packet)
        self.runtime.emit('wudu_soul_recovered',actor=self.actor,target=target,
            reason=reason,before=before,after=after,maximum=maximum,
            requested=requested,gained=after-before,policy=RECOVERY_POLICY if recovery_percent==20
                else'LOCAL current description head/player additional10 percentage points;total30pct on sole Tracking owner')
        return packets

    def after_hit(self, spell, plan):
        """Only after DungeonRuntime committed a genuine accepted hit plan."""
        if not self._ensure():
            return []
        r = self.runtime; b = r.boss
        if not b or plan.get('target') != b['actor'] or plan.get('caster') != self.actor:
            return []
        if b['hp'][0] <= 0 or plan.get('killed'):
            return self.remove_target(b['actor'])
        if r.c.profile.get('_description_semantics_enabled')is True:
            return []
        if (spell not in IMPLANT_SKILLS or not plan.get('damage', 0) > 0 or
            not any(h.get('hit') and h.get('damage', 0) > 0 for h in plan.get('hits', ()))):
            return []
        if self.serial >= 0xffffffff:
            raise ValueError('Soul status serial exhausted')
        serial = self.serial + 1
        packet = build_buff_add(b['actor'], SOUL_BUFF, self.actor, serial, 10000)
        expires = self.runtime.clock() + 10
        packets = self._settle_target(b['actor'],'reimplant')
        self.statuses.apply(SOUL_BUFF, self.actor, b['actor'], expires_at=expires,
                            scene_token=self.scene)
        self.serial = serial; self.marks[b['actor']] = (serial, expires)
        r.emit('wudu_soul_applied', actor=self.actor, target=b['actor'], spell=spell,
               buff=SOUL_BUFF, lifetime_ms=10000, policy=POLICY)
        return [*packets, packet]

    def _target_snapshot(self):
        b = self.runtime.boss
        if not b or b['hp'][0] <= 0:
            return None
        physical = b['physical']; wire = b['wire']; step = b.get('step')
        if step:
            # Interpolate both coordinate spaces independently. Physical Z is
            # NEVER substituted for native path Z, including during NPC steps.
            ratio = max(0., min(1., (self.runtime.clock()-step['begin']) /
                               (step['end_at']-step['begin'])))
            physical = tuple(step['start'][i]+(step['end'][i]-step['start'][i])*ratio
                             for i in range(3)) + (step['start'][3],)
            wire = tuple(round(wire[i]+(step['wire_end'][i]-wire[i])*ratio)
                         for i in range(3)) + (wire[3],)
        return TargetView(b['actor'], b['hp'][0], True, physical, self.scene), wire

    def plan(self, selected_target_id, flow, direction):
        """Pure packet plan; no cast, status, resource or movement commitment."""
        if not self._ensure():
            return None
        sample = self.runtime._sample(); snapshot = self._target_snapshot()
        if not sample or not snapshot:
            return None
        target, wire = snapshot
        decision = select_feique_target(caster_id=self.actor,
            caster_position=sample[0], scene_token=self.scene, candidates=[target],
            statuses=self.statuses, required_group_id=SOUL_GROUP,
            selected_target_id=selected_target_id,
            enhanced_radius=self.runtime.c.profile.get('_description_semantics_enabled')is True
                and 17104001 in self.runtime.c.profile['skills'])
        if decision is None:
            return None
        start = tuple(round(v) for v in sample[1])
        end = tuple(round(v) for v in wire)
        packet = build_pursuit_visual(self.actor, target.actor_id, flow, start, end)
        return PursuitPlan(packet, self.actor, target.actor_id, flow, self.scene,
                           start, end, math.sqrt(decision.distance_squared), POLICY)

    def poll(self):
        token = self._token(allow_dead=True)
        if token is None or token != self.scene:
            # A changed client scene discarded its old units/buff instances.
            self.reset(); return []
        if self.runtime.store.state.powers[0][0] <= 0:
            return self.clear()
        now = self.runtime.clock(); b = self.runtime.boss
        packets = []
        for target, (_, expiry) in list(self.marks.items()):
            # Death/despawn wins over an elapsed deadline: cleanup never pays.
            if not b or target != b['actor'] or b['hp'][0] <= 0:
                packets.extend(self.remove_target(target))
            elif now >= expiry:
                packets.extend(self._settle_target(target,'expiry'))
        return packets
