"""Current-resource consumable samples and native absolute power synchronization.

Resource evidence: static/feature_resources/runtime_20261029_082614/items.jsonl.
DA3 type26 is decoded by396be40; consumer1d166a8 calls1d06890.
This models only the two simple, immediate restores in the offline world.
"""
from dataclasses import dataclass
import struct
import time
from native_items import NormalItem, Inventory, EffectRejected, response
from native_item_lifetime import epoch_seconds
from native_item_cooldowns import shared_item_ids


def build_power_sync(actor_id, powers, reason=0):
    """powers maps native power index to (current,max); only selected bits sent.

    3ade570: RID,count,reason,(type,union). 396be40: mask,count,pairs.
    1d06890 consumes packed pairs in increasing mask-bit order, not a full array.
    Negative max is native leave-max-unchanged; this API requires explicit max.
    """
    if not powers or any(not 0 <= p < 15 for p in powers):
        raise ValueError('one to fifteen valid native power indices required')
    mask = sum(1 << p for p in powers)
    body = struct.pack('>QBBBIB', actor_id, 1, reason, 26, mask, len(powers))
    for index in sorted(powers):
        current, maximum = powers[index]
        if not 0 <= current <= maximum <= 0x7fffffff:
            raise ValueError('invalid power bounds')
        body += struct.pack('>ii', current, maximum)
    return response(0xda3, body)


@dataclass(frozen=True)
class Restore:
    name: str
    power_index: int
    amount: int
    skill_id: int
    cooldown_ms: int


RESTORES = {
    2220250: Restore('特制山药粥', 0, 80000, 332009, 180000),
    2002018: Restore('阴霄丹', 1, 200, 330065, 180000),
}


class ItemEffects:
    def __init__(self, actor_id, powers=None, clock=time.monotonic, cooldown_builder=None, wall_clock=time.time):
        self.actor_id = actor_id
        self.powers = dict(powers if powers is not None else {0: (280,280), 1: (500,500)})
        self.clock = clock
        self.wall_clock = wall_clock
        self.ready_at = {}
        self.cooldown_builder = cooldown_builder
        self.last_effect = None
        self.received_heal = None

    def sync(self):
        return build_power_sync(self.actor_id, self.powers)

    def __call__(self, item, amount, request):
        restore = RESTORES.get(item.template_id)
        if restore is None or amount != 1:
            raise EffectRejected(-120008)
        # These table rows are ordinary self restores, not targeted/batch effects.
        if request['target_type'] != 0 or request['reward']:
            raise EffectRejected(-120008)
        if item.expire_time and item.expire_time <= epoch_seconds(self.wall_clock()):
            raise EffectRejected(-120008)
        now = self.clock()
        if any(now < self.ready_at.get(tid, 0) for tid in shared_item_ids(item.template_id)):
            raise EffectRejected(-120008)
        current, maximum = self.powers[restore.power_index]
        restored = self.received_heal(restore.amount) if restore.power_index==0 and self.received_heal is not None else restore.amount
        updated = min(maximum, current + restored)
        packets = [build_power_sync(self.actor_id, {restore.power_index: (updated,maximum)})]
        if self.cooldown_builder is not None:
            packets.extend(self.cooldown_builder(restore.skill_id, restore.cooldown_ms))
        self.powers[restore.power_index] = (updated,maximum)
        self.ready_at[item.template_id] = now + restore.cooldown_ms / 1000
        self.last_effect = dict(template_id=item.template_id, power_index=restore.power_index,
                                before=current, after=updated, maximum=maximum,
                                requested_restore=restore.amount, cooldown_ms=restore.cooldown_ms)
        return packets


def make_inventory(actor_id, *, powers=None, clock=time.monotonic, cooldown_builder=None, wall_clock=time.time):
    effect = ItemEffects(actor_id, powers, clock, cooldown_builder, wall_clock)
    items = [NormalItem(2220250,0x7000000000000001,5,0),
             NormalItem(2002018,0x7000000000000002,5,1)]
    return Inventory(items, RESTORES, effect)


if __name__ == '__main__':
    now=[1000.0]
    bag=make_inventory(0x100000000000001,powers={0:(100,280),1:(100,500)},clock=lambda:now[0])
    def use(slot):
        body=struct.pack('>BBHBIHHHi',3,2,slot,0,0,1,0,0,77)
        return struct.pack('>II',28+len(body),0x3e80)+bytes(16)+struct.pack('>I',0x3e80)+body
    hp=bag.handle_request(0x3e80,use(0))
    assert len(hp)==4 and bag.effect_handler.powers[0]==(280,280)
    assert bag.items[(2,0)].count==4
    failed=bag.handle_request(0x3e80,use(0))
    assert len(failed)==1 and bag.items[(2,0)].count==4
    mp=bag.handle_request(0x3e80,use(1))
    assert bag.effect_handler.powers[1]==(300,500)
    now[0]+=180
    bag.handle_request(0x3e80,use(1))
    assert bag.effect_handler.powers[1]==(500,500)
    packet=bag.effect_handler.sync()
    assert len(packet)==44 and struct.unpack_from('>QBBBIB',packet,12)[1:]==(1,0,26,3,2)
    assert struct.unpack_from('>4i',packet,28)==(280,280,500,500)
    print('native power mask/pair layout, clamp, stack accounting and cooldown rejection passed')
