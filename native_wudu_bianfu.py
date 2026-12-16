"""Owned, transactional golden-cicada shield for the original Wudu entry.

This module has no socket, Store, process, file-write or timer thread. Quotes
are pure; the socket owner commits them only after its durable transaction.
171090 is the original shield; 17103101 is the original cancellation entry,
not a proved knockdown animation. Control intents below still need an owner
with proved target selection, radius, immunity and control-wire support.

Original evidence: static/skills/description_lua_audit.json (15 seconds),
static/advanced_skills/bianfu_wuqu_source_audit.json (native rows, 0.7 shield,
23-second base cooldown), and static/knack/catalog.json (selected variants).
Integer resource rounding is explicit local policy, not recovered server code:
ceil(10*absorbedDamage/7), floor(7*availableResource/10) when exhausted, and
floor(35*maximumResource/100) for an active Wuqu cancellation. Missing effect
parameters use the explicitly human-approved local policy in
native_bianfu_effects; that policy is never presented as original server code.
"""
from collections import OrderedDict
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import json
import math
import time

from native_buff_protocol import build_buff_add, build_buff_remove

ENTRY = 17103001
CANCEL = 17103101
SHIELD = 171090
CUSTOM0 = 9
LIFETIME_MS = 15000
BASE_COOLDOWN_MS = 23000
WUQU = 19005100
QISHA = 19005200
POJUN = 19005300
POLICY = 'original-description-bianfu-owned-shield-local-integer-rounding-v1'


class BianfuRejected(ValueError):
    pass


@lru_cache(maxsize=1)
def _resources():
    """Keep the exact captured rows; do not invent a synthetic cast tree."""
    root = Path(__file__).resolve().parent / 'static/advanced_skills'
    data = json.loads((root / 'regeneration_resources_002231.json').read_text('utf8'))
    if data.get('schema_version') != 1 or data.get('read_only') is not True:
        raise ValueError('Original read-only Wudu capture required')
    rows = {r['id']: r for r in data['definitions']['rows']}
    for sid in (ENTRY, CANCEL):
        row = rows[sid]
        if row['group_at8'] != sid or row['byte_at28'] != 1 or row['words'][0] != sid:
            raise ValueError('Invalid original Bianfu definition')
    if rows[ENTRY]['cdLength'] != BASE_COOLDOWN_MS or rows[CANCEL]['cdLength'] != 0:
        raise ValueError('Original Bianfu cooldown changed')
    return {sid: rows[sid] for sid in (ENTRY, CANCEL)}


def entry_resources(profile):
    """Return hidden resources only; caller must not learn the cancel child."""
    if profile.get('id') != 5 or ENTRY not in profile.get('skills', ()):
        raise BianfuRejected('bianfu_not_learned')
    return [copy.deepcopy(_resources()[sid]) for sid in (ENTRY, CANCEL)]


def selected_variant(profile):
    if profile.get('id') != 5 or ENTRY not in profile.get('skills', ()):
        raise BianfuRejected('bianfu_not_learned')
    groups = profile.get('_knack_deco_groups', ())
    chosen = set(groups) & {WUQU, QISHA, POJUN}
    if len(chosen) > 1:
        raise BianfuRejected('conflicting_bianfu_knack')
    if chosen:
        from native_knack_effects import expand_groups
        if not set(expand_groups(chosen)) <= set(profile.get('deco_ids', ())):
            raise BianfuRejected('uncommitted_bianfu_knack')
    return next(iter(chosen), 0)


def _uint(value, maximum, name):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError('Invalid ' + name)
    return value


def _pair(powers, index):
    pair = powers.get(index)
    if not isinstance(pair, (tuple, list)) or len(pair) != 2:
        raise BianfuRejected('missing_power_' + str(index))
    current, maximum = pair
    _uint(current, 0x7fffffff, 'power'); _uint(maximum, 0x7fffffff, 'maximum')
    if current > maximum or maximum == 0:
        raise BianfuRejected('invalid_power_' + str(index))
    return current, maximum


@dataclass(frozen=True)
class ShieldState:
    revision: int = 0
    scope: tuple = ()
    instance: int = 0
    until: float = 0
    cooldown_until: float = 0
    cooldown_ms: int = BASE_COOLDOWN_MS
    variant: int = 0
    original_pool_maximum: int = 0
    drained: int = 0
    healed_steps: int = 0
    next_drain_at: float = 0
    drain_sequence: int = 0


@dataclass(frozen=True)
class Transition:
    owner: object
    key: tuple
    before: ShieldState
    after: ShieldState
    kind: str
    expected_powers: tuple = ()
    changes: tuple = ()
    packets: tuple = ()
    damage_remaining: int = 0
    absorbed: int = 0
    control: str = ''
    control_source: int = 0
    unresolved: tuple = ()
    at: float = 0

    def power_changes(self):
        return {index: (current, maximum) for index, current, maximum in self.changes}

    @property
    def expected_hp(self):
        return next(((current,maximum) for index,current,maximum in self.expected_powers
                     if index == 0),None)


class BianfuShield:
    def __init__(self, actor, clock=time.monotonic):
        _uint(actor, 2**64 - 1, 'actor')
        if not actor: raise ValueError('Invalid actor')
        self.actor = actor; self.clock = clock
        self.state = ShieldState(); self._serial = 0x57420000
        self._owner = object(); self._seen = OrderedDict()

    def _now(self):
        value = self.clock()
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('Invalid Bianfu clock')
        return value

    def _scope(self, scope):
        if not isinstance(scope, tuple) or len(scope) != 4 or scope[0] != self.actor:
            raise BianfuRejected('foreign_scope')
        try: hash(scope)
        except TypeError: raise ValueError('Unhashable Bianfu scope')
        return scope

    def _key(self, kind, value, scope):
        scope = self._scope(scope)
        if kind == 'cast': _uint(value, 0xffff, 'request flow')
        elif not isinstance(value, str) or not 1 <= len(value) <= 256:
            raise ValueError('Bounded authoritative event ID required')
        # Native request flows restart on a new scene/instance. Keep old
        # replay guards scoped, rather than clearing every earlier receipt.
        key = (scope, kind, value)
        if key in self._seen: raise BianfuRejected('duplicate_bianfu_event')
        return key

    def can_cancel(self, scope, *, action_read=None):
        if action_read is not None:
            from native_career_action_defense import at
            now = at(action_read, self, scope)
        return (self._scope(scope) == self.state.scope and self.state.instance != 0
                and (self._now() if action_read is None else now) < self.state.until)

    def suppresses_time_recovery(self, scope):
        return self.can_cancel(scope)

    def _quote(self, key, kind, after, *, expected=(), changes=(), packets=(),
               damage=0, absorbed=0, control='', unresolved=(), before=None, at=None):
        before=self.state if before is None else before
        return Transition(self._owner, key, before,
                          replace(after, revision=before.revision + 1), kind,
                          tuple(expected), tuple(changes), tuple(packets), damage,
                          absorbed, control, (CANCEL if control == 'knockdown' else
                                              ENTRY if control == 'knockup' else 0),
                          tuple(unresolved),self._now()if at is None else at)

    def quote_open(self, scope, flow, profile, powers, *, controlled=False):
        """Called only after the normal entry/CD/ground/control validation.

        It never grants a learned root or clears the authoritative cooldown.
        The owner may clear only this skill's UI cooldown while can_cancel is
        true, restoring its remaining cooldown after remove/expiry.
        """
        scope = self._scope(scope); key = self._key('cast', flow, scope); now = self._now()
        if type(controlled) is not bool: raise ValueError('Controlled boolean required')
        if self.can_cancel(scope): raise BianfuRejected('shield_requires_cancel')
        if self.state.instance: raise BianfuRejected('old_shield_requires_cleanup')
        if now < self.state.cooldown_until: raise BianfuRejected('bianfu_cooldown')
        current, maximum = _pair(powers, CUSTOM0)
        variant = selected_variant(profile)
        cooldown = BASE_COOLDOWN_MS - (5000 if variant == QISHA and not controlled else 0)
        serial = self._serial + 1
        if serial > 0xffffffff: raise BianfuRejected('buff_instance_exhausted')
        state = ShieldState(self.state.revision, scope, serial, now + 15,
                            now + cooldown / 1000, cooldown, variant, maximum)
        if variant == POJUN:state=replace(state,next_drain_at=now+1)
        packets = (build_buff_add(self.actor, SHIELD, self.actor, serial, LIFETIME_MS),)
        unresolved = ('original_qisha_link_duration_threat_replaced_by_approved_local_policy',) if variant == QISHA else ()
        if variant == POJUN: unresolved = ('original_pojun_spend_rate_replaced_by_approved_local_policy',)
        return self._quote(key, 'open', state, expected=((CUSTOM0,current,maximum),),
                           packets=packets, unresolved=unresolved)

    def _closed(self,state=None):
        return replace(self.state if state is None else state, scope=(), instance=0, until=0,
                       variant=0, original_pool_maximum=0, drained=0, healed_steps=0,
                       next_drain_at=0,drain_sequence=0)

    def quote_cancel(self, scope, flow, powers):
        """The only cooldown bypass; no refund for expiry, break or cleanup."""
        key = self._key('cast', flow, scope)
        if not self.can_cancel(scope): raise BianfuRejected('no_owned_bianfu_shield')
        current, maximum = _pair(powers, CUSTOM0)
        changes = ()
        if self.state.variant == WUQU:
            changes = ((CUSTOM0,min(maximum,current + maximum * 35 // 100),maximum),)
        return self._quote(key, 'cancel', self._closed(),
            expected=((CUSTOM0,current,maximum),), changes=changes,
            packets=(build_buff_remove(self.actor,SHIELD,self.state.instance),),
            control='knockdown', unresolved=('original_knockdown_animation_wire_unverified',))

    def quote_damage(self, scope, event_id, damage, powers, *, expected_hp=None, action_read=None):
        """Quote only the shield debit. Caller subtracts damage_remaining HP.

        The caller must commit HP, optional other defensive effects and this
        proposal as one transaction, then advance this transient state once.
        Neither the quote nor commit writes the provided powers object.
        """
        if action_read is not None:
            from native_career_action_defense import at
            now = at(action_read, self, scope)
        else: now = self._now()
        return self._quote_damage_at(scope,event_id,damage,powers,expected_hp=expected_hp,
            state=self.state,at=now)

    def _quote_damage_at(self,scope,event_id,damage,powers,*,expected_hp,state,at):
        """同一真实owner的顺序草稿；不更改live状态、时钟或凭据。"""
        scope = self._scope(scope); key = self._key('damage',event_id,scope)
        _uint(damage,0x7fffffff,'incoming damage')
        hp_expectation = ()
        if expected_hp is not None or 0 in powers:
            hp = _pair(powers,0)
            if expected_hp is not None and (not isinstance(expected_hp,(tuple,list)) or tuple(expected_hp) != hp):
                raise BianfuRejected('incoming_hp_changed_before_quote')
            hp_expectation = ((0,*hp),)
        quote=lambda key,kind,after,**kw:self._quote(key,kind,after,before=state,at=at,**kw)
        if not(scope==state.scope and state.instance and at<state.until):
            if state.instance and scope==state.scope and at>=state.until:
                return quote(key,'expired',self._closed(state),damage=damage,expected=hp_expectation,
                    packets=(build_buff_remove(self.actor,SHIELD,state.instance),))
            return quote(key,'unshielded',state,damage=damage,expected=hp_expectation)
        current, maximum = _pair(powers,CUSTOM0)
        absorbed = min(damage,current * 7 // 10)
        cost = min(current,(absorbed * 10 + 6) // 7)
        # When capacity is insufficient, spend the whole remaining pool,
        # including its unusable fractional residue, and break once.
        if damage > absorbed: cost = current
        after_resource = current - cost
        broken = damage > 0 and after_resource == 0
        control = 'knockup' if broken and state.variant == WUQU else ''
        after = self._closed(state) if broken else state
        packets = (build_buff_remove(self.actor,SHIELD,state.instance),) if broken else ()
        changes = ((CUSTOM0,after_resource,maximum),) if cost else ()
        return quote(key,'broken' if broken else 'absorbed',after,
            expected=((CUSTOM0,current,maximum),)+hp_expectation,changes=changes,packets=packets,
            damage=damage-absorbed,absorbed=absorbed,control=control,
            unresolved=('original_knockup_animation_wire_unverified',) if control else ())

    def quote_drain(self, scope, event_id, amount, powers, *, received_heal=None):
        """Pojun spend/heal transaction under the explicit local rate policy.

        Never scheduled by a thread. Counts only this explicit periodic
        drain, not unrelated skills' resource costs or inferred shield costs.
        Original percentage text supplies the 10%->2% ratio. Maximum-resource
        basis is fixed at shield activation as an explicit local policy.
        """
        return self._quote_drain_at(scope,event_id,amount,powers,received_heal=received_heal,state=self.state,at=self._now())

    def _quote_drain_at(self,scope,event_id,amount,powers,*,received_heal,state,at):
        key = self._key('drain',event_id,scope);_uint(amount,0x7fffffff,'drain amount')
        if not(scope==state.scope and state.instance and at<state.until)or state.variant!=POJUN:
            raise BianfuRejected('no_owned_pojun_shield')
        current, maximum = _pair(powers,CUSTOM0);hp,hpmax = _pair(powers,0)
        if hp == 0:raise BianfuRejected('dead_player_cannot_receive_pojun_heal')
        spent = min(current,amount);total = state.drained + spent
        steps = total * 10 // state.original_pool_maximum
        heal = (steps-state.healed_steps) * (hpmax * 2 // 100)
        if heal and received_heal is not None:heal=_uint(received_heal(heal),0x7fffffff,'received heal')
        after = replace(state,drained=total,healed_steps=steps)
        broken = spent > 0 and spent == current
        if broken: after = self._closed(state)
        packets = (build_buff_remove(self.actor,SHIELD,state.instance),) if broken else ()
        return self._quote(key,'drain_broken' if broken else 'drain',after,before=state,at=at,
            expected=((CUSTOM0,current,maximum),(0,hp,hpmax)),
            changes=((CUSTOM0,current-spent,maximum),(0,min(hpmax,hp+heal),hpmax)),
            packets=packets,unresolved=('original_pojun_spend_rate_replaced_by_approved_local_policy',))

    def quote_periodic(self, scope, powers, *, expected_hp=None, received_heal=None):
        """At most one owned Pojun tick; discarded backlog never bursts HP.

        Owner must stage this with the real HP/resource transaction. A failed
        write does not advance the due time, sequence, spend or heal counter.
        """
        return self._quote_periodic_at(scope,powers,expected_hp=expected_hp,received_heal=received_heal,state=self.state,at=self._now())

    def _quote_periodic_at(self,scope,powers,*,expected_hp,received_heal,state,at):
        from native_bianfu_effects import POJUN_INTERVAL_SECONDS,POJUN_SPEND_PERCENT
        self._scope(scope)
        if not(scope==state.scope and state.instance and at<state.until)or state.variant!=POJUN:return None
        if state.next_drain_at<=0 or at<state.next_drain_at:return None
        hp,hpmax=_pair(powers,0)
        if expected_hp is not None and (not isinstance(expected_hp,(tuple,list))or tuple(expected_hp)!=(hp,hpmax)):
            raise BianfuRejected('periodic_hp_changed_before_quote')
        if hp==0:return self._quote_clear_at('dead',state=state,at=at)
        current,maximum=_pair(powers,CUSTOM0)
        event='periodic:'+str(state.instance)+':'+str(state.drain_sequence+1)
        if current==0:
            return self._quote(self._key('drain',event,scope),'drain_empty',self._closed(state),before=state,at=at,
                expected=((CUSTOM0,current,maximum),(0,hp,hpmax)),
                packets=(build_buff_remove(self.actor,SHIELD,state.instance),))
        amount=max(1,state.original_pool_maximum*POJUN_SPEND_PERCENT//100)
        proposal=self._quote_drain_at(scope,event,amount,powers,received_heal=received_heal,state=state,at=at)
        after=proposal.after
        if after.instance:
            after=replace(after,next_drain_at=at+POJUN_INTERVAL_SECONDS,drain_sequence=state.drain_sequence+1)
        return replace(proposal,after=after,kind='periodic_drain'if after.instance else'periodic_broken')

    def quote_expire(self):
        return self._quote_expire_at(state=self.state,at=self._now())

    def _quote_expire_at(self,*,state,at):
        if not state.instance or at<state.until:return None
        return self._quote((state.scope,'expire',state.instance),'expired',self._closed(state),before=state,at=at,
            packets=(build_buff_remove(self.actor,SHIELD,state.instance),))

    def quote_clear(self, reason):
        return self._quote_clear_at(reason,state=self.state,at=self._now())

    def _quote_clear_at(self,reason,*,state,at):
        if reason not in ('scene_changed','role_changed','dead','knack_changed','logout'):
            raise ValueError('Exact cleanup cause required')
        if not state.instance:return None
        return self._quote((state.scope,'clear',state.instance),reason,self._closed(state),before=state,at=at,
            packets=(build_buff_remove(self.actor,SHIELD,state.instance),))

    def validate(self, proposal, current_powers):
        """Preflight CAS immediately before the owner's single Store commit."""
        if not isinstance(proposal,Transition) or proposal.owner is not self._owner:
            raise BianfuRejected('foreign_bianfu_proposal')
        if proposal.before != self.state or proposal.key in self._seen:
            raise BianfuRejected('stale_bianfu_proposal')
        for index,current,maximum in proposal.expected_powers:
            if _pair(current_powers,index) != (current,maximum):
                raise BianfuRejected('bianfu_power_changed')
        return True

    def commit(self, proposal, current_powers):
        """Advance after durable success, before applying changes to effects.

        For a composed incoming pipeline, pass its retained before-Store power
        snapshot, not Store.powers after HP has been durably changed. Validate
        this proposal and every later layer immediately before the one write.
        All operations must remain on the owning socket thread.
        """
        self.validate(proposal,current_powers)
        self.state = proposal.after
        self._serial = max(self._serial,self.state.instance)
        self._seen[proposal.key] = True
        while len(self._seen) > 256:self._seen.popitem(last=False)
        return proposal.power_changes()

    def cooldown_display(self):
        """Derived UI only; active shield exposes the same button for cancel."""
        now = self._now()
        if self.state.instance and now < self.state.until:
            return dict(total_ms=0,remaining_ms=0)
        remaining = max(0,math.ceil((self.state.cooldown_until-now)*1000))
        return dict(total_ms=self.state.cooldown_ms,remaining_ms=min(self.state.cooldown_ms,remaining))
