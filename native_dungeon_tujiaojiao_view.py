"""同一批现场角色供场景与话本导航使用，谷民不进入战斗目标或掉落表。"""
import hashlib

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_unit_powers
from native_dungeon_tujiaojiao_field import (COLORS, CONTACT, COUNTS, FORBID, FUSION, NEEDLE, POISON,
                                             RED_CAST, RED_RANGE, RING, WINDOW)
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave


def member_id(m, key):
    identity = f'{m.field.scope}:field:{key}'
    return (2<<48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')


class FieldView:
    def __init__(self, field):
        self.field, self.m = field, field.m
        self.r = self.m.r
        self.shown = {}
        self.player_buff = self.last = None
        self.fusion_due = self.rescue_due = self.red_due = 0

    def sites(self, f):
        field, color = self.field, f['color']
        if f['rescue'] is not None:
            index = len(f['rounds'])
            for i in range(COUNTS[index]):
                if not f['rescue']['mask'] & (1<<i):
                    yield self.site(f'help:{index}:{i}', 6+i, '救'+str(i+1), 'rescue', RING, 43405)
        elif not f['rounds']:
            if f['poison']:
                for i,hp in enumerate(f['partners']):
                    if hp:
                        body = color if i==0 else 1-color
                        buff = (FUSION if f['until'] else POISON)[body]
                        yield self.site(f'pair:{i}', i, COLORS[body]+'毒', 'pair', CONTACT, buff, body, hp)
            if f['white'] is not None:
                for i in range(field.count):
                    body = color if i==1 else 1-color
                    white = bool(f['white'] & (1<<i))
                    yield self.site(f'needle:{i}', 3+i, '已压白' if white else COLORS[body]+'针',
                                    'white' if white else 'needle', NEEDLE, 58503 if white else 55080+body, body)
        if f['red'] is not None:
            x,y,z,layer,wire_z = f['red']
            yield dict(key='red', label='毒水', kind='red', position=(x,y,z,layer), wire=(x,y,wire_z,layer),
                       radius=RED_RANGE, buff=43403, body=0, hp=100)

    def site(self, key, slot, label, kind, radius, buff, body=0, hp=100):
        return dict(key=key, label=label, kind=kind, position=self.field.point(slot),
                    wire=self.field.point(slot,wire=True), radius=radius, buff=buff, body=body, hp=hp)

    def spawn(self, site):
        from native_dungeon_wanchunliu import resources
        actor = member_id(self.m,site['key'])
        template = 20258110+site['body']
        attrs = resources()['npcs'][str(template)]['attributes']
        wire = site['wire']
        npc = NpcSpawn(actor, template, *wire[:3], layer=wire[3], name=site['label'], level=int(attrs['nLevel']),
                       hp=(site['hp'],100), camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        buff = site['buff']
        return [build_npc_spawn(npc),build_buff_add(actor,buff,actor,buff,0,run_forever=True)]

    def player(self, buff):
        packets = []
        actor = self.r.mall.actor
        if self.player_buff != buff:
            if self.player_buff is not None:
                packets.append(build_buff_remove(actor,self.player_buff,self.player_buff))
            if buff is not None:
                packets.append(build_buff_add(actor,buff,self.m.boss['actor'],buff,0,run_forever=True))
            self.player_buff = buff
        return packets

    def clear(self):
        packets = self.player(None)
        packets.extend(build_npc_leave(member_id(self.m,k)) for k in self.shown)
        self.shown.clear()
        self.last = None
        return packets

    def sync(self, kind):
        f = self.field.saved
        if self.m.saved['phase'] != 'fight':
            return self.clear()
        if f is None or f == self.last:
            return []
        now = self.m.at_ms()
        if kind == 'fusion':
            self.fusion_due = now + FORBID
        elif kind == 'red_start':
            self.red_due = now + RED_CAST
        elif kind == 'rescue_start':
            self.rescue_due = now + WINDOW
        buff = (FUSION if f['until'] else POISON)[f['color']] if f['poison'] else None
        packets = self.player(buff)
        wanted = {site['key']:site for site in self.sites(f)}
        for key,old in self.shown.items():
            if key not in wanted or old['buff'] != wanted[key]['buff']:
                packets.append(build_npc_leave(member_id(self.m,key)))
        for key,site in wanted.items():
            if key not in self.shown or self.shown[key]['buff'] != site['buff']:
                packets.extend(self.spawn(site))
            elif site['hp'] != self.shown[key]['hp']:
                packets.append(build_unit_powers(member_id(self.m,key),hp=(site['hp'],100)))
        self.shown, self.last = wanted, f
        message = self.notice(kind, f)
        if message:
            packets.extend(self.r._notice(message))
        return packets

    def notice(self,kind,f):
        color = COLORS[f['color']]
        opposite = COLORS[1-f['color']]
        if kind == 'rescue_start':
            index = len(f['rounds'])
            return f'擅入谷者 第{index+1}/6轮，4秒内靠近{COUNTS[index]}人。逐个进黄圈，唐门可用落地傀儡代压。'
        if kind in ('rescued','lost'):
            index = len(f['rounds'])
            count = f['rounds'][-1]['mask'].bit_count()
            return f'第{index}轮救下{count}人，失去{COUNTS[index-1]-count}人。'
        return {
            'poison_start':f'身中{color}毒，碰{opposite}毒谷民可消毒，同色碰撞会爆炸。',
            'fusion':'阴阳融合！2阴2阳分开站，5秒内不可接触任何带毒谷民。',
            'clash':'禁碰期间触发相克！请先分开。',
            'separate':f'已解除禁碰，离开后碰{opposite}毒谷民解毒。',
            'poison':'同毒相撞！请先分开，再找异色谷民。',
            'cure':'阴阳相抵，双方已解毒。',
            'needle_start':f'鸳鸯针点名{self.field.count}人。你是{color}体，进{opposite}针圈压白，远离{color}针。',
            'needle_press':'异体压毒成功，针圈已变白。',
            'red_start':'红圈点毒！2秒内离开毒水3米范围。'
        }.get(kind)

    def geometry(self):
        f = self.field.saved
        if f is None or self.m.saved['phase'] != 'fight':
            return None
        now = self.m.at_ms()
        index = len(f['rounds'])
        status = []
        left = 0
        if f['rescue'] is not None:
            count = f['rescue']['mask'].bit_count()
            status.append(f'擅入谷者 第{index+1}/6轮　已救{count}/{COUNTS[index]}人　沿黄圈依次救援')
            left = self.rescue_due-now
        elif f['red'] is not None:
            status.append('红圈点毒　离开3米范围')
            left = self.red_due-now
        elif not index:
            body, opposite = COLORS[f['color']], COLORS[1-f['color']]
            if f['until']:
                status.append('阴阳融合　禁止碰毒')
                left = self.fusion_due-now
            elif f['poison']:
                status.append(f'你中{body}毒　请碰{opposite}毒')
            else:
                status.append('已解毒')
            if f['white'] is not None:
                status.append(f'{body}体　躲{body}针、压{opposite}针　已压白{f["white"].bit_count()}圈')
        if left > 0:
            status.insert(1, f'剩余{left/1000:.1f}秒')
        if index:
            saved = sum(r['mask'].bit_count() for r in f['rounds'])
            status.append(f'已结算{index}轮　救下{saved}人，失去{sum(COUNTS[:index])-saved}人')
        return dict(status='　'.join(status), sites=list(self.shown.values()))
