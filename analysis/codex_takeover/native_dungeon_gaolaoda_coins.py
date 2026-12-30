"""渡厄快活林两轮落钱、减速酒坛和51%、21%气血的买命判定。"""
import hashlib
import uuid
from dataclasses import dataclass

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_gaolaoda_trial import GAO_KEY, MAX_DESIRE, resources
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


COIN_CAST, COLLECT, CHECK_COINS = 20263028, 20263020, 20263033
PURSE, DESIRE, CAUGHT, PAID, CHECKING = 60018, 60003, 60024, 60022, 60045
RAGE = {60037: 1.20, 60038: 1.25}
PRICE = {202590: 15, 202591: 30}
WAVES = {202590: 6, 202591: 9}
INTERVAL_MS, BIRTH_DELAY_MS, FALL_MS = 5000, 100, 6000
COINS_PER_HIT, DESIRE_PER_HIT = 5, 10
CHECK_MS = 2000
REACH, HEIGHT = 350, 2200
# 60017只有邻近检测表现。离线按20263026选区、同话本59513的前进减速补值。
JAR_RADIUS, JAR_HEIGHT, JAR_WALK = 200, 5000, .7


def validate_coins(state, map_id, *, final=False):
    keys = {'start_ms', 'settled', 'hits'}
    if type(state) is not dict or not (set(state) == keys or final and set(state) == keys | {'until_ms'}):
        raise ValueError('高老大买命钱存档字段不符')
    start, settled, hits = state['start_ms'], state['settled'], state['hits']
    if (type(start) is not int or start < 0 or type(settled) is not int or type(hits) is not int
            or not 0 <= hits <= settled <= WAVES[map_id]):
        raise ValueError('高老大买命钱波次和计数不符')
    if 'until_ms' in state and (type(state['until_ms']) is not int or state['until_ms'] < start + CHECK_MS):
        raise ValueError('高老大末轮买命钱结算时刻不符')


@dataclass(frozen=True)
class CoinProp:
    actor: int
    position: tuple


class GaoCoins:
    def __init__(self, owner):
        self.owner, self.r = owner, owner.r
        self.ground = None
        self.props = {}
        self.jars = {}
        self.in_jar = False
        self.token = uuid.uuid4().hex
        self.scope = owner.actor, owner.map_id, self.r.scene, self.r.instance
        self.transitions = 0
        self.visuals = CastVisuals()
        self.shown = {}
        self.rage_shown = None

    @property
    def second(self):
        return not self.owner.star.pending()

    @property
    def saved(self):
        return self.owner.saved.get('final_coins' if self.second else 'coins')

    def closed(self):
        if self.second:
            return self.saved is not None and 'until_ms' in self.saved
        return self.owner.star.saved is not None

    def finished(self):
        return self.second and self.closed() and self.owner.trial.wall_ms() >= self.saved['until_ms']

    def paid(self, *, first=False):
        state = self.owner.saved['coins'] if first else self.saved
        return state['hits'] * COINS_PER_HIT >= PRICE[self.owner.map_id]

    def rage_buff(self):
        star = self.owner.star.saved
        if star is None:
            return None
        # 两图的事件8和9分别在首次回位一秒后和末次判定时触发。
        if self.second and self.closed() and not self.paid():
            return 60038
        if not self.paid(first=True) and (star['phase'] != 'retreat' or self.owner.trial.wall_ms() >= star['until_ms'] - 1000):
            return 60037
        return None

    def sync_rage(self):
        rage = self.rage_buff()
        if self.rage_shown == rage:
            return []
        actor = self.owner.boss['actor']
        packets = []
        if self.rage_shown:
            packets.append(build_buff_remove(actor, self.rage_shown, self.rage_shown))
        self.rage_shown = rage
        if rage:
            price = PRICE[self.owner.map_id]
            packets.append(build_buff_add(actor, rage, actor, rage, 0, run_forever=True))
            packets.extend(self.r._notice(f'钱币不足{price}，高老大暴怒，伤害增加{RAGE[rage] - 1:.0%}。'))
        return packets

    def sync_player(self, *, clear=False):
        role = self.owner.actor
        hits = 0 if clear or self.saved is None or self.owner.desire.lost() else self.saved['hits']
        next_layers = {PURSE: 0 if self.closed() else hits * COINS_PER_HIT,
                       DESIRE: 0 if clear else self.owner.desire.player}
        packets = []
        for buff, layers in next_layers.items():
            old = self.shown.get(buff, 0)
            if old == layers:
                continue
            if old:
                packets.append(build_buff_remove(role, buff, buff))
            if layers:
                packets.append(build_buff_add(role, buff, role, buff, 0, layers=layers, run_forever=True))
            self.shown[buff] = layers
        return packets

    def spawn(self, slot, point, kind):
        ident = f'gaolaoda-{kind}:{self.r.instance}:{slot}:{int(self.second)}'.encode()
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(ident).digest()[:6], 'big')
        wire = point['x'], point['y'], point['wire_z'], point['layer']
        actors = self.jars if kind == 'jar' else self.props
        actors[slot] = CoinProp(actor, (*wire[:2], point['physical_z'], wire[3]))
        src = resources()[kind]
        attrs = src['attributes']
        hp = int(attrs['nMAX_HP'])
        npc = NpcSpawn(actor, src['template'], *wire[:3], layer=wire[3], name=attrs['szName'], level=int(attrs['nLevel']),
                       instance_id=slot, hp=(hp, hp), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc), *(build_buff_add(actor, i, actor, i, 0, run_forever=True)
                                        for i in src['born_buffs'])]

    @property
    def slow(self):
        # 受击死亡时同一笔存档已清除本场进度，速度安装先于场景收尾。
        return int(self.in_jar and GAO_KEY in self.r.context)

    def speed_override(self, draft, inside):
        from native_dungeon_speed import prepare_override
        receipt = f'gaolaoda:{self.token}:jar:{self.transitions}'
        context = draft.travel['instance']
        context['casts'] = (context['casts'] + [receipt])[-256:]
        return prepare_override(self.r, int(inside), receipt)

    def commit_speed(self, draft, inside, *, resetting=False, departing=False):
        from native_career_speed_owner import Speed
        from native_career_speed_runtime import installed, prepare, validate
        r = self.r
        entry = r.c.active[0].entry_skills
        speed = None
        if entry is not None:
            fresh = entry.fresh_state(self.scope)
            context = dict(scope=self.scope, position=r._sample()[0], now=r.clock(),
                           powers={**r.effect.powers, **draft.powers},
                           battle=self.owner.boss['aggro'] and not (resetting or departing))
            speed = prepare(r, entry, fresh, context, draft, document_override=self.speed_override(draft, inside))
            validate(speed)

        def after():
            self.in_jar = inside
            self.transitions += 1
            if isinstance(speed, Speed) and entry.state is None:
                entry.state, entry.scope = fresh, self.scope

        packets = r._commit(draft, after_store=after, resetting_encounter=resetting)
        return packets + installed(r, entry, speed, ())[0]

    def settle(self, slot, caught):
        coin = self.props.pop(slot)
        packets = self.visuals.end(slot, 0x400)
        if caught:
            actor = self.owner.actor
            packets.append(build_buff_add(actor, CAUGHT, actor, CAUGHT, 500))
            self.r.flow = (self.r.flow + 1) & 65535
            packets.append(build_cast_visual_probe(COLLECT, coin.actor, self.r.flow, routine=0x101))
        packets.append(build_npc_leave(coin.actor))
        return packets

    def poll(self, physical, now, *, gate):
        wall = self.owner.trial.wall_ms()
        packets = []
        starting = self.saved is None
        state = dict(start_ms=wall, settled=0, hits=0) if starting else self.saved
        elapsed = wall - state['start_ms']
        total = WAVES[self.owner.map_id]
        waiting = range(state['settled'], total)
        expired = [i for i in waiting if elapsed >= i * INTERVAL_MS + BIRTH_DELAY_MS + FALL_MS]
        caught = {1100 + i for i in expired if 1100 + i in self.props
                  and inside_radius(self.props[1100 + i].position, physical, REACH, height_cm=HEIGHT)}
        if self.owner.desire.player + len(caught) * DESIRE_PER_HIT >= MAX_DESIRE:
            gate = False
        if not gate and not self.jars and not starting:
            ground = self.owner.ground('jars', resources()['jar']['points'], now)
            if ground is not None:
                for key, p in ground.items():
                    packets.extend(self.spawn(int(key), p, 'jar'))
        inside = not gate and any(inside_radius(jar.position, physical, JAR_RADIUS, height_cm=JAR_HEIGHT)
                                  for jar in self.jars.values())
        if starting or expired or gate or inside != self.in_jar:
            updated = dict(state, settled=state['settled'] + len(expired), hits=state['hits'] + len(caught))
            changes = {'final_coins' if self.second else 'coins': updated}
            if gate:
                # 同帧落地的钱和判定一起入档，失败时保留原有落点和气血门槛。
                if self.second:
                    updated['until_ms'] = wall + CHECK_MS
                else:
                    changes['star'] = dict(phase='retreat', until_ms=wall + CHECK_MS)
            operation = 'coin-check' if gate else 'coin-start' if starting else 'coin-land' if expired else 'jar'
            committed = self.owner.commit(operation, jar_inside=inside, **changes)
            if committed is None:
                return packets
            packets.extend(committed)
            for i in expired:
                slot = 1100 + i
                if slot in self.props:
                    packets.extend(self.settle(slot, slot in caught))
            if self.owner.desire.lost():
                return packets
        if gate:
            packets.extend(self.retire())
            self.r.flow = (self.r.flow + 1) & 65535
            packets.append(build_cast_visual_probe(CHECK_COINS, self.owner.boss['actor'], self.r.flow, routine=0x101))
            return packets
        if starting:
            packets.extend(self.r._notice(f'避开减速酒坛，在落钱圈内接住铜钱，凑够{PRICE[self.owner.map_id]}枚。'))
        if self.saved['settled'] == total:
            return packets
        if self.ground is None:
            # 原AI的起始事件与每五秒续发事件使用两图各自的事件数量。
            # 单人离线按原落点编号轮转，原服务器脚本的点位分配尚未取得。
            slots = {slot: xy for slot, xy in resources()['coin']['points'].items() if int(slot) < 1100 + total}
            self.ground = self.owner.ground('coins', slots, now)
            if self.ground is None:
                return packets
        for i in range(self.saved['settled'], total):
            born_at = i * INTERVAL_MS
            if elapsed < born_at:
                break
            slot = 1100 + i
            if slot not in self.props:
                packets.extend(self.spawn(slot, self.ground[str(slot)], 'coin'))
            if elapsed >= born_at + BIRTH_DELAY_MS and slot not in self.visuals.opened:
                packets.append(self.visuals.begin(self.r, slot, COIN_CAST, self.props[slot].actor, routine=0x21))
        return packets

    def retire(self):
        self.owner.cancel_ground('coins')
        self.owner.cancel_ground('jars')
        packets = self.visuals.clear()
        packets.extend(build_npc_leave(coin.actor) for coin in self.props.values())
        packets.extend(build_npc_leave(jar.actor) for jar in self.jars.values())
        self.props.clear()
        self.jars.clear()
        return packets

    def cleanup(self):
        packets = self.retire() + self.sync_player(clear=True)
        self.in_jar = False
        if self.rage_shown:
            packets.append(build_buff_remove(self.owner.boss['actor'], self.rage_shown, self.rage_shown))
            self.rage_shown = None
        return packets
