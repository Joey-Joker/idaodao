"""Project saved timed appearance effects to original actor status packets."""

from native_buff_protocol import build_buff_add, build_buff_remove
from native_item_lifetime import epoch_seconds
from native_purchase_store import PurchaseError
import native_bliss_flower as flower
import native_footprints as footprints

LEASE_SECONDS = 30 * 86400
LEASE_REFRESH_SECONDS = 60


class TimedAppearance:
    def __init__(self, session):
        self.session = session
        self.published = {}
        self.lease_until = {}

    def apply(self, proposed, rule):
        if not self.session.scene_ready:
            raise PurchaseError('角色尚未进入场景，道具未消耗。')
        entry = self.session.active[0].entry_skills
        now = epoch_seconds(self.session.active[2].store.wall_clock())
        used = proposed.bliss_flower_started_at
        bliss_active = bool(used and used + flower.LINGERING_SECONDS > now)
        if 'timed_appearance' in rule:
            # Single-buff appearance effects share the existing deadline map.
            active = {buff:deadline for buff,deadline in proposed.firework_ashes.items() if deadline > now}
            if any(buff in active or (buff == flower.LINGERING and bliss_active)
                   or (entry.state and entry._buff(entry.state, entry.actor, buff, entry.clock()))
                   for buff in rule['blockers']):
                raise PurchaseError(rule['notice'])
            buff, duration = rule['timed_appearance']
            active[buff] = now + duration
            proposed.firework_ashes = active
            return
        if 'footprint' in rule:
            active = {buff: deadline for buff, deadline in proposed.footprints.items() if deadline > now}
            blockers = rule['footprint_blockers']
            notices = rule.get('footprint_notice_by_buff', ((buff, footprints.BLOCKED) for buff in blockers))
            for buff, notice in notices:
                if buff in active or (entry.state and entry._buff(entry.state, entry.actor, buff, entry.clock())):
                    raise PurchaseError(notice)
            active[rule['footprint']] = now + rule['footprint_duration']
            proposed.footprints = active
            return
        if bliss_active or proposed.firework_ashes.get(flower.FRAGRANCE, 0) > now or (entry.state and any(
                entry._buff(entry.state, entry.actor, buff, entry.clock())
                for buff in (flower.LINGERING, flower.FRAGRANCE))):
            raise PurchaseError(flower.BLOCKED)
        proposed.bliss_flower_started_at = now

    def leave_scene(self):
        actor = self.session.active[2].actor
        packets = [build_buff_remove(actor, buff, serial)
                   for buff, (_, serial) in self.published.items()]
        self.published.clear()
        self.lease_until.clear()
        return packets

    def sync(self):
        if not self.session.scene_ready:
            return []
        mall = self.session.active[2]
        saved = mall.store.state
        deadlines = {**saved.firework_ashes, **saved.footprints}
        received_flowers = saved.social['flowers']
        if received_flowers.get('notice_until'):
            from native_flower_gifts import RECEIVED_EFFECT
            deadlines[RECEIVED_EFFECT] = received_flowers['notice_until']
        if saved.bliss_flower_started_at:
            deadlines.update(flower.deadlines(saved.bliss_flower_started_at))
        now = epoch_seconds(mall.store.wall_clock())
        active = {buff: deadline for buff, deadline in deadlines.items() if deadline > now}
        packets = []
        for buff, (deadline, serial) in tuple(self.published.items()):
            if active.get(buff) != deadline:
                packets.append(build_buff_remove(mall.actor, buff, serial))
                del self.published[buff]
                self.lease_until.pop(buff, None)
        entry = self.session.active[0].entry_skills
        for buff, deadline in active.items():
            lease = self.lease_until.get(buff, deadline)
            if buff in self.published and lease < deadline and now >= lease - LEASE_REFRESH_SECONDS:
                packets.append(build_buff_remove(mall.actor, buff, self.published[buff][1]))
                del self.published[buff]
            if buff not in self.published:
                entry.serial = (entry.serial + 1) & 0xffffffff
                seconds = min(deadline - now, LEASE_SECONDS)
                packets.append(build_buff_add(mall.actor, buff, mall.actor, entry.serial, seconds*1000))
                self.published[buff] = (deadline, entry.serial)
                self.lease_until[buff] = now + seconds
        return packets
