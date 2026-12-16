"""Pure, single-threaded Boss appearance leases; no native calls or game writes.

This is an explicitly offline first-spawn policy, not a recovered server trigger.
The driver must validate ``permits`` at the actual frame-thread execution point.
Player input is never locked by this module. Camera cleanup is permitted only
while the old exact scope remains current; replacement scenes own their cleanup.
"""
from collections import OrderedDict
from dataclasses import dataclass
import math


def _positive(value, name):
    if type(value) is not int or not 0 < value < 2**64:
        raise ValueError(name + ' must be a positive integer')
    return value


def _time(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('A finite monotonic time is required')
    return float(value)


@dataclass(frozen=True)
class Scope:
    actor: int
    instance: int
    map_id: int
    scene: str

    def __post_init__(self):
        for name in ('actor', 'instance', 'map_id'):
            _positive(getattr(self, name), name)
        if type(self.scene) is not str or not self.scene or len(self.scene) > 128:
            raise ValueError('A bounded scene identity is required')

    @property
    def run(self):
        return self.actor, self.instance, self.map_id


@dataclass(frozen=True)
class Action:
    kind: str                 # start or stop; the caller executes neither blindly
    token: int
    scope: Scope
    boss_id: int
    cue_id: str
    reason: str
    cleanup_allowed: bool
    lock_player_input: bool = False


@dataclass
class _Lease:
    token: int
    scope: Scope
    boss_id: int
    cue_id: str
    deadline: float
    start_deadline: float
    phase: str = 'offered'


class IntroLifecycle:
    """Use on the game socket owner thread with fresh native context samples.

    ``context`` runs before each spawn/feedback/poll and on every transfer,
    role-list transition, death, disconnect and close. ``boss_spawned`` follows
    an actual spawn, never a replayed D47. The returned start is only an offer;
    ``acknowledge`` follows a driver's successful scoped playback start.
    ``ai_blocked`` affects only this Boss and only while a bounded lease exists.
    It never changes the player or other encounters. Missing cues are omitted.
    """
    def __init__(self, *, max_duration=15.0, start_timeout=2.0, slack=0.0,
                 remembered_runs=32, max_bosses=256):
        self.max_duration = _time(max_duration)
        self.start_timeout = _time(start_timeout)
        self.slack = _time(slack)
        if not 0 < self.max_duration <= 120 or not 0 < self.start_timeout <= 10 or self.slack > 10:
            raise ValueError('Playback limits must be finite and bounded')
        if type(remembered_runs) is not int or not 1 <= remembered_runs <= 256:
            raise ValueError('Invalid run limit')
        if type(max_bosses) is not int or not 1 <= max_bosses <= 1024:
            raise ValueError('Invalid Boss limit')
        self._limit, self._boss_limit = remembered_runs, max_bosses
        self._seen = OrderedDict()
        self.scope = None
        self.ready = self.alive = False
        self._active = None
        self._serial = 0
        self._last_time = 0.0

    def _now(self, now):
        now = _time(now)
        if now < self._last_time:
            raise ValueError('Monotonic time moved backwards')
        self._last_time = now
        return now

    def _stop(self, reason, *, cleanup_allowed):
        old, self._active = self._active, None
        if old is None:
            return ()
        return (Action('stop', old.token, old.scope, old.boss_id, old.cue_id,
                       reason, cleanup_allowed),)

    def context(self, scope, *, ready, alive, now):
        """Reconcile a fresh native sample; invalid samples revoke rather than infer."""
        now = self._now(now)
        if scope is not None and not isinstance(scope, Scope):
            raise ValueError('Scope or None required')
        if type(ready) is not bool or type(alive) is not bool:
            raise ValueError('Exact native readiness/alive booleans required')
        previous = self.scope
        changed = previous != scope
        self.scope, self.ready, self.alive = scope, ready, alive
        if changed or not ready or not alive or scope is None:
            reason = 'scope_changed' if changed else ('death' if not alive else 'inactive')
            # Death can clear the old camera only if the same native scene is ready.
            return self._stop(reason, cleanup_allowed=not changed and ready and scope is not None)
        return self.poll(now=now)

    def boss_spawned(self, boss_id, cue_id, *, duration, now):
        """Reserve once per actor/private-instance/map/Boss, not per scene UUID.

        Invalid or unavailable presentation resources should not call this API.
        Refusing concurrent offers leaves the second Boss unreserved for retry.
        A reserved cue is never automatically retried after a failure/death.
        """
        now = self._now(now)
        boss_id = _positive(boss_id, 'boss_id')
        if type(cue_id) is not str or not cue_id or len(cue_id) > 128:
            raise ValueError('A bounded catalog cue identity is required')
        duration = _time(duration)
        if duration <= 0 or duration > self.max_duration:
            raise ValueError('Cue duration exceeds the configured playback bound')
        if not self.ready or not self.alive or self.scope is None or self._active is not None:
            return ()
        key = self.scope.run
        seen = self._seen.setdefault(key, set())
        self._seen.move_to_end(key)
        while len(self._seen) > self._limit:
            self._seen.popitem(last=False)
        if boss_id in seen or len(seen) >= self._boss_limit:
            return ()
        seen.add(boss_id)
        self._serial += 1
        self._active = _Lease(self._serial, self.scope, boss_id, cue_id,
                              now + duration + self.slack, now + self.start_timeout)
        return (Action('start', self._serial, self.scope, boss_id, cue_id,
                       'offline_first_spawn', False),)

    def permits(self, token, scope, *, now):
        """The frame-thread driver rechecks this immediately before any effect.

        The caller must additionally verify native actor/scene and original
        camera ownership. A cached True never authorizes a later callback.
        """
        now = self._now(now)
        a = self._active
        return bool(type(token) is int and a and a.token == token and a.scope == scope
                    and scope == self.scope and self.ready and self.alive
                    and now < a.deadline
                    and (a.phase == 'playing' or now < a.start_deadline))

    def acknowledge(self, token, scope, *, started, now):
        now = self._now(now)
        if type(started) is not bool:
            raise ValueError('An exact driver start result is required')
        if not self.permits(token, scope, now=now):
            return ()
        if not started:
            return self._stop('start_failed', cleanup_allowed=True)
        self._active.phase = 'playing'
        return ()

    def finish(self, token, scope, *, reason='completed', now):
        """Exact scoped completion/skip/failure; stale callbacks do nothing."""
        self._now(now)
        if reason not in ('completed', 'skipped', 'playback_failed', 'boss_death'):
            raise ValueError('Invalid completion reason')
        a = self._active
        if type(token) is not int or a is None or a.token != token or a.scope != scope or self.scope != scope:
            return ()
        return self._stop(reason, cleanup_allowed=self.ready)

    def cancel(self, reason, *, now):
        """Call before exit/transfer when the old native scene is still valid."""
        self._now(now)
        if reason not in ('exit', 'transfer', 'disconnect', 'close', 'role_change'):
            raise ValueError('Invalid cancellation reason')
        return self._stop(reason, cleanup_allowed=self.ready and self.scope is not None)

    def poll(self, *, now):
        now = self._now(now)
        a = self._active
        if a is None:
            return ()
        if now >= a.deadline or (a.phase == 'offered' and now >= a.start_deadline):
            return self._stop('timeout', cleanup_allowed=self.ready and a.scope == self.scope)
        return ()

    def ai_blocked(self, boss_id):
        """Offline scheduling gate only, bounded by context reconciliation/poll."""
        a = self._active
        return bool(a and a.boss_id == boss_id and a.scope == self.scope and self.ready and self.alive)

    @property
    def active(self):
        a = self._active
        if a is None:
            return None
        return dict(token=a.token, scope=a.scope, boss_id=a.boss_id,
                    cue_id=a.cue_id, phase=a.phase, deadline=a.deadline,
                    start_deadline=a.start_deadline, lock_player_input=False)
