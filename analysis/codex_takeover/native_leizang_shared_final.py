"""共享枭者狂截止，每个成员只在自己的owner线程提交原硬失败。"""
from native_career_action_read import now as action_now
from native_dungeon_leizang_final import MAP_ID


REASON = '枭者狂60秒内未击败雾隐雷藏'


def bind(member):
    encounter = member.encounter
    if encounter.map_id != MAP_ID or member.closed or not member.ready:
        return None
    with member.manager.registry.lock:
        current = encounter.leizang_final
        if current is not None and current.generation == encounter.generation:
            return current
        if not member.is_owner or encounter.npc is None:
            return None
        from native_dungeon_leizang import Leizang
        mechanic = member.runtime.document_mechanics
        if type(mechanic) is not Leizang:
            return None
        current = SharedFinal(member, mechanic.final)
        encounter.leizang_final = current
        return current


def blocked(member):
    current = member.encounter.leizang_final
    return bool(member.ready and not member.closed and not member.encounter.closed
                and current is not None and current.generation == member.encounter.generation
                and current.batch is not None
                and not current.batch['complete'])


def poll(member):
    current = bind(member)
    return [] if current is None else current.poll(member)


def damage_expired(runtime):
    member = runtime.shared_npc
    if member is None or not member.is_owner:
        return False
    current = bind(member)
    return bool(current is not None and current.active()
                and current.final.deadline is not None
                and action_now(runtime) >= current.final.deadline)


class SharedFinal:
    def __init__(self, owner, final):
        self.owner = owner
        self.final = final
        self.encounter = owner.encounter
        self.registry = owner.manager.registry
        self.generation = self.encounter.generation
        self.batch = None
        self.reservation = None

    def active(self):
        """唯一NPC owner场次有效性，死亡不撤销该owner的共享职责。"""
        m, r = self.final.m, self.owner.runtime
        with self.registry.lock:
            return bool(not self.owner.closed and not self.encounter.closed
                        and self.encounter.leizang_final is self
                        and self.encounter.generation == self.generation
                        and self.encounter.owner_lease is self.owner.lease
                        and self.encounter.members.get(self.owner.lease.token) is self.owner
                        and not m.closed and r.document_mechanics is m and r.boss is m.boss
                        and self.encounter.npc_identity == id(m.boss)
                        and r.active() and m.boss['hp'][0] > 0
                        and (r.mall.actor, r.context['map_id'], r.scene, r.instance) == m.scope)

    def _seal(self):
        now = action_now(self.owner.runtime)
        if (self.batch is not None or self.final.deadline is None
                or now < self.final.deadline or not self.active()):
            return
        with self.registry.lock:
            self.owner._own()
            targets = {}
            for member in self.encounter.members.values():
                if member.closed:
                    continue
                targets[member.lease.token] = dict(member=member, scene=member.scene,
                                                  prepared=None, status='pending')
            event = f'document-failure:{self.final.m.token}:{self.final.m.round}'
            self.batch = dict(event=event, deadline=self.final.deadline, targets=targets,
                              complete=False)

    def _reserve(self):
        from native_longshou_party_combat import bind as combat
        if self.reservation is not None or self.batch['complete']:
            return
        service = combat(self.owner)
        with self.registry.lock:
            # 已撤销的原phase须先由源成员完成cancel，再捕获其死亡草稿。
            if any(member.combat is not None and member.combat.pending is not None
                   for member in self.encounter.members.values() if not member.closed):
                return
            if service.acquire_mechanic(self.batch['event'], self.owner.lease.token):
                self.reservation = self.encounter.combat_active

    def _receive(self, member, row):
        from native_dungeon_failure import prepare, commit
        from native_leizang_shared import attach, stage_boundary
        runtime = member.runtime
        with self.registry.lock:
            member._own()
            # 截止时仍在原loading的准入也属于本批，在本人scene-ready后落盘。
            if not member.ready:
                return []
            if row['scene'] is None:
                row['scene'] = member.scene
            if (self.encounter.leizang_final is not self
                    or self.encounter.generation != self.generation
                    or self.encounter.combat_active is not self.reservation
                    or self.encounter.members.get(member.lease.token) is not member
                    or member.scene != row['scene']):
                raise ValueError('共享枭者狂失败凭据已离开原场次')
            if row['status'] == 'fault':
                raise RuntimeError('共享枭者狂失败Store已提交后异常，禁止重放')
            if row['status'] != 'pending':
                return []
            if runtime.store.state.powers[0][0] <= 0:
                row['status'] = 'already_dead'
                return []
            if row['prepared'] is None:
                attach(member)
                row['prepared'] = prepare(runtime, runtime.document_mechanics,
                    self.batch['event'], REASON,
                    stage=lambda draft: stage_boundary(runtime, draft))
            row['status'] = 'committing'
        proposal = row['prepared']
        try:
            packets = commit(proposal, at=self.batch['deadline'])
            member.publish()
        except Exception:
            with self.registry.lock:
                row['status'] = 'fault' if runtime.store.state is not proposal['before'] else 'pending'
            raise
        with self.registry.lock:
            row['status'] = 'committed'
            # 与原共享来袭一致，已提交结果交付各自socket，其他连接只收可见回包。
            for other in self.encounter.members.values():
                if other is not member and not other.closed and other.ready:
                    other._queue(packets)
        return packets

    def _finish(self):
        from native_longshou_party_combat import bind as combat
        with self.registry.lock:
            targets = self.batch['targets']
            for row in targets.values():
                member = row['member']
                if (row['status'] == 'pending' and
                        (member.closed or self.encounter.members.get(member.lease.token) is not member
                         or row['scene'] is not None and member.scene != row['scene'])):
                    row['status'] = 'retired'
            if any(row['status'] == 'fault' for row in targets.values()):
                raise RuntimeError('共享枭者狂失败存在已提交异常，保留原凭据')
            if any(row['status'] in ('pending', 'committing') for row in targets.values()):
                return
            combat(self.owner).finish_mechanic(self.batch['event'])
            self.batch['complete'] = True
            self.reservation = None
            # 全员提交完成后开始原无人存活的五秒重置等待。
            if self.encounter.inactive_at is None:
                self.encounter.inactive_at = self.registry.clock()

    def poll(self, member):
        if member.is_owner:
            self._seal()
        if self.batch is None or self.batch['complete']:
            return []
        if member.is_owner:
            self._reserve()
        if self.reservation is None:
            return []
        row = self.batch['targets'].get(member.lease.token)
        packets = [] if row is None else self._receive(member, row)
        if member.is_owner:
            self._finish()
        return packets
