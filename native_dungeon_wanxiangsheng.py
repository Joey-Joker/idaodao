"""毫端万象生（202571 普通 / 202572 挑战）三王专属阶段与预警机制（单人友好）。"""
import math
from dataclasses import replace

MAPS = (202571, 202572)

BOSS_SPECS = {
    1: {
        'name': '云中君',
        'p2_pct': 70,
        'p3_pct': 35,
        'weak_sec': 10.0,
        'weak_bonus': 1.35,
        'p2_notice': '【云中君 · 二阶段】云墨骤雨将至！注意躲避直线墨斩与外圈波纹，破定后可趁虚弱爆发！',
        'p3_notice': '【云中君 · 三阶段】万象归墨！破除云中君定力可使其陷入 10 秒虚弱！',
        'telegraphs': {
            299004: '【预警】云中君蓄力直线墨斩（30米矩形），请向两侧翻滚躲避！',
            299035: '【预警】云中君释放环形墨波，贴近内圈或翻滚可规避伤害！',
        },
        'safe_skills': (299004, 299035),
    },
    2: {
        'name': '孔清瑟',
        'p2_pct': 65,
        'p3_pct': 30,
        'weak_sec': 10.0,
        'weak_bonus': 1.35,
        'p2_notice': '【孔清瑟 · 二阶段】清瑟破阵！留意大范围琴音爆发，及时拉远至 10 米外！',
        'p3_notice': '【孔清瑟 · 三阶段】绝响余音！破定后孔清瑟陷入 10 秒虚弱，全力输出！',
        'telegraphs': {
            298532: '【预警】孔清瑟蓄力琴音爆发（10米范围），请迅速后撤至 10 米外！',
        },
        'safe_skills': (298501, 298532),
    },
    3: {
        'name': '裴瑜',
        'p2_pct': 70,
        'p3_pct': 35,
        'weak_sec': 12.0,
        'weak_bonus': 1.40,
        'p2_notice': '【裴瑜 · 二阶段】墨影重重！裴瑜画卷攻势加剧，注意侧移躲避画卷斩与墨潮！',
        'p3_notice': '【裴瑜 · 三阶段】毫端终章！破除定力可触发 12 秒虚弱增伤！',
        'telegraphs': {
            299505: '【预警】裴瑜挥毫释放长距画卷斩，请向两侧闪避！',
            299506: '【预警】裴瑜引动全屏墨潮，请使用翻滚或减伤技规避！',
        },
        'safe_skills': (299505, 299506),
    },
}


def attack_options(map_id, boss_id, options):
    if map_id not in MAPS:
        return options
    spec = BOSS_SPECS.get(boss_id)
    if spec is None:
        return options
    allowed = set(spec['safe_skills'])
    filtered = [o for o in options if o.get('skill_id') in allowed]
    return filtered or options


class Wanxiangsheng:
    """Clean, self-contained mechanic controller for Haoduan Wanxiangsheng (202571/202572)."""

    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.boss_id = runtime.boss['row']['boss_id']
        self.spec = BOSS_SPECS.get(self.boss_id, BOSS_SPECS[1])
        self.phase = 1
        self.weak_until = 0.0
        self.weak_cd_until = 0.0
        self.last_telegraph_at = {}

    def active(self):
        return (self.r.active() and self.r.boss is self.boss
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def open_stage(self, job, position):
        if not self.active() or not job:
            return None, []
        sid = job.get('root') or (job['stages'][job['index']]['skill_id'] if job.get('stages') else 0)
        msg = self.spec['telegraphs'].get(sid)
        if not msg:
            return None, []
        now = self.r.clock()
        if now - self.last_telegraph_at.get(sid, -1e9) < 3.0:
            return None, []
        self.last_telegraph_at[sid] = now
        return None, list(self.r._notice(msg))

    def inside(self, job, position):
        if not self.active() or not job or position is None:
            return None
        sid = job.get('root') or (job['stages'][job['index']]['skill_id'] if job.get('stages') else 0)
        origin = self.boss['physical']
        if origin[3] != position[3]:
            return False
        dist = math.hypot(position[0] - origin[0], position[1] - origin[1])
        # 孔清瑟琴音爆发: 10m (1000cm) circle; moving outside 10m cleanly dodges it
        if sid == 298532:
            return dist <= 1000.0
        # 云中君环形波: inner 6m safe zone, outer > 25m safe
        if sid == 299035:
            return 600.0 <= dist <= 2500.0
        return None

    def quote(self, sid, npc, defender, *, policy=None, rng=None, now=None, **incoming_args):
        return self.r.attack_provider.quote_npc_attack(
            self.r.context['map_id'], self.boss_id, sid, npc, defender,
            policy=policy, rng=rng, now=now, **incoming_args,
        )

    def block(self, job, position, plan):
        return None

    def cleanup(self, reason=None):
        self.weak_until = 0.0
        self.weak_cd_until = 0.0
        return []

    def project(self, combatant):
        if not self.active() or 'wanxiangsheng-weak' in combatant.adapter_notes:
            return combatant
        if self.r.clock() < self.weak_until and combatant.actor_id == self.r.mall.actor:
            bonus = self.spec['weak_bonus']
            return replace(
                combatant,
                outer_attack_min=int(combatant.outer_attack_min * bonus),
                outer_attack_max=int(combatant.outer_attack_max * bonus),
                inner_attack_min=int(combatant.inner_attack_min * bonus),
                inner_attack_max=int(combatant.inner_attack_max * bonus),
                adapter_notes=(*combatant.adapter_notes, 'wanxiangsheng-weak'),
            )
        return combatant

    def poll(self, position=None, now=None):
        if not self.active():
            return []
        if now is None:
            now = self.r.clock()
        packets = []
        hp_cur, hp_max = self.boss['hp']
        if hp_max > 0:
            pct = hp_cur * 100.0 / hp_max
            if self.phase < 2 and pct <= self.spec['p2_pct']:
                self.phase = 2
                packets.extend(self.r._notice(self.spec['p2_notice']))
                self.r.emit('dungeon_wanxiangsheng_phase', instance=self.r.instance,
                            boss_id=self.boss_id, phase=2, hp_pct=round(pct, 1))
            elif self.phase < 3 and pct <= self.spec['p3_pct']:
                self.phase = 3
                packets.extend(self.r._notice(self.spec['p3_notice']))
                self.r.emit('dungeon_wanxiangsheng_phase', instance=self.r.instance,
                            boss_id=self.boss_id, phase=3, hp_pct=round(pct, 1))
        # Break dingli in P2/P3 -> trigger vulnerability window
        dingli_cur, dingli_max = self.boss.get('dingli', (0, 0))
        if (self.phase >= 2 and dingli_max > 0 and dingli_cur <= 0
                and now >= self.weak_cd_until and now >= self.weak_until):
            sec = self.spec['weak_sec']
            self.weak_until = now + sec
            self.weak_cd_until = now + sec + 20.0
            pct_bonus = int(round((self.spec['weak_bonus'] - 1.0) * 100))
            packets.extend(self.r._notice(
                f'【破定虚弱】{self.spec["name"]}定力已破，陷入 {int(sec)} 秒虚弱（受到伤害提升 {pct_bonus}%）！'))
            self.r.emit('dungeon_wanxiangsheng_weak', instance=self.r.instance,
                        boss_id=self.boss_id, duration=sec)
        return packets
