"""P3已封存单式的受方时间凭据，保持原Store与IO时钟。"""
from dataclasses import dataclass

KEY = '_leizang_stack_read'
_SEAL = object()


@dataclass(frozen=True)
class StackRead:
    seal: object
    owner: object
    entry: object
    hit: object
    scope: tuple
    at: float
    clock_god: object
    clock_pair: object

    def __deepcopy__(self, memo):
        return self

    def validate(self):
        controller = self.hit.controller
        if (self.seal is not _SEAL or controller.read is not self
                or controller.read_signature != (self.scope, self.at, id(self.hit), id(self.clock_god), self.clock_pair)
                or self.owner is not controller.r or self.owner.c.active[0].entry_skills is not self.entry
                or self.owner.document_mechanics is not controller.m
                or self.scope != (self.entry.actor, self.owner.context['map_id'], self.owner.scene, self.owner.instance)
                or self.at != self.hit.at):
            raise ValueError('P3封存单式时间或受方owner已变化')
        if self.hit.receipt not in self.owner.context['casts']:
            self.hit.validate()
        elif self.hit.shared_source is not None:
            from native_longshou_party_incoming import validate_source
            validate_source(self.hit.shared_source)
        return self


def bind(owner, entry, hit):
    from native_leizang_seals import SealHit
    from native_leizang_stacks import Stacks
    if type(hit) is not SealHit or type(hit.controller) is not Stacks:
        return None
    hit.validate()
    stacks = hit.controller
    if stacks.r is not owner or owner.c.active[0].entry_skills is not entry:
        raise ValueError('P3单式必须由实际受方线程报价')
    if stacks.read is not None and stacks.read.hit is hit:
        return stacks.read.validate()
    authority = stacks.authority()
    release = authority.saved['release']
    batch = release['seal']
    god = owner.c.shenbing_combat
    if stacks.read_clock is None or stacks.read_clock[0] != batch:
        pair = None if god is None else (owner.clock(), god.qls.clock())
        stacks.read_clock = (batch, god, pair)
    _, clock_god, clock_pair = stacks.read_clock
    scope = (entry.actor, owner.context['map_id'], owner.scene, owner.instance)
    read = StackRead(_SEAL, owner, entry, hit, scope, hit.at, clock_god, clock_pair)
    stacks.read = read
    stacks.read_signature = (scope, hit.at, id(hit), id(clock_god), clock_pair)
    return read.validate()


def get(entry, context):
    read = context.get(KEY)
    if read is None:
        return None
    if type(read) is not StackRead or read.entry is not entry:
        raise ValueError('P3时间上下文不属于原受方Entry')
    read.validate()
    if context.get('scope', read.scope) != read.scope or context.get('now', read.at) != read.at:
        raise ValueError('P3上下文与封存时间不符')
    return read
