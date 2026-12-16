"""燕孤白场景及导航共用同一套阵眼、同伴、层数与时限。"""
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_yannantian_trial import ALLY, RING, YELLOW, OPEN, templates
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave


class TrialView:
    def __init__(self,trial):
        self.f,self.m,self.r = trial,trial.m,trial.r
        self.shown,self.buffs = {},{}

    def sites(self):
        f,t = self.f,self.f.saved
        def site(key,slot,label,kind,radius,buff,template=20258110):
            return dict(key=key,label=label,kind=kind,radius=radius,buff=buff,template=template,
                        position=f.point(slot),wire=f.point(slot,True))
        if t['yellow_end']:
            job = '太白' if self.r.c.profile['id']==2 else '神威'
            yield site('yellow0',3,job+'运功','partner',YELLOW,43405)
            yield site('yellow1',4,'空圈','yellow',YELLOW,43405,20258111)
        if self.m.native_power.saved['phase']=='open':
            for i in range(2):
                if not t['passed'] & (1<<i):
                    yield site(f'ally{i}',i,ALLY[i]+'·定身','root',160,56014,20258110+i)
        if t['injury']:
            for i,job in enumerate(('铁壁','断锋','愈脉')):
                yield site(f'ally{i}',i,ALLY[i]+'·'+job,'ally',130,56001,20258110+i%2)
        link = t['link']
        if link:
            for step,slot in enumerate(link['order']):
                if step>=link['step']:
                    yield site(f'ring{slot}',5+slot,str(step+1)+'穴','next' if step==link['step'] else 'ring',
                               RING,56013 if step==link['step'] else 56038,20258303+slot)
        for spec in self.m.saved['nodes'].values():
            if spec['kind']=='sword' and spec['claimed']:
                yield dict(key='open:'+spec['key'],label='开地',kind='open',radius=OPEN,buff=43404,
                           template=20258111,position=spec['position'],wire=spec['wire'])

    def spawn(self,s):
        from native_dungeon_wanchunliu import resources
        template = s['template']
        attrs = templates()[template] if s['kind'] in ('next','ring') else resources()['npcs'][str(template)]['attributes']
        actor = self.f.actor(s['key'])
        wire,buff = s['wire'],s['buff']
        npc = NpcSpawn(actor,template,*wire[:3],layer=wire[3],name=s['label'],level=int(attrs['nLevel']),
                       hp=(100,100),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc),build_buff_add(actor,buff,actor,buff,0,run_forever=True)]

    def effects(self,wanted):
        packets = []
        for key,n in self.buffs.items():
            if wanted.get(key)!=n:packets.append(build_buff_remove(*key,key[1]))
        for (actor,buff),n in wanted.items():
            if self.buffs.get((actor,buff))!=n:
                packets.append(build_buff_add(actor,buff,self.m.boss['actor'],buff,0,run_forever=True,layers=n))
        self.buffs = wanted
        return packets

    def clear(self):
        packets = self.effects({})
        packets.extend(build_npc_leave(self.f.actor(k)) for k in self.shown)
        self.shown.clear()
        return packets

    def status(self):
        f,t = self.f,self.f.saved
        if not t:return '首击后分站双黄圈，89%吸功传给两名定身同伴。'
        now = self.m.at_ms()
        def seconds(key):
            return str(max(0,(f.due(key)-now+999)//1000))+'秒'
        link = t['link']
        if link:
            n = link['step']+1
            return (f"连穴 {seconds('link')} · 第{n}/{len(link['order'])}穴 · 当前{f.layers(link,now)}层。"
                    f'进入{n}号圈，叠到{n}层后走出。击败内力幻形可停止冲击。')
        lines = []
        if t['yellow_end']:lines.append('走火入魔 '+seconds('yellow')+'，异职同伴占左圈，站稳右圈最后1秒。')
        if t['rage']:lines.append(f"入魔{t['rage']}层。")
        if self.m.native_power.saved['phase']=='open' and not t['yellow_end']:
            i = t['charged']
            lines.append('传功中，请站定10秒。' if self.m.command and self.m.command['skill']==20259050 else
                         '选中'+ALLY[i]+'按F传功，站定10秒。' if i>=0 else
                         '靠近'+('、'.join(('左阵给甲','右阵给乙')[j] for j in range(2) if not t['passed']&(1<<j)))+'，按F吸功。')
        if t['injury']:
            if t['stun_end']:lines.append('全员眩晕 '+seconds('stun')+'。')
            if t['punch_end']:lines.append('碎骨重拳 '+seconds('punch')+'，集合开铁壁。')
            if t['wall_end']:lines.append('铁壁 '+seconds('wall')+'。')
            lines.append('内伤（你/甲/乙/丙）'+'/'.join(map(str,t['injury']))+'，6至7层集合愈脉，10层全员眩晕。')
        if t['injury'] and not t['treated']:lines.append('靠拢三人消除全队内伤。')
        if self.m.saved['phase']=='swords':lines.append('断锋清7米内剑，绿地可避剑伤。')
        if not lines:lines.append('继续压血，70%、40%、10%依次贯通经脉。')
        return ''.join(lines)

    def geometry(self):
        if self.f.saved is None:return []
        sites = list(self.sites())
        p = self.m.native_power.saved
        if p['phase']=='open':
            for k,s in p['anchors'].items():
                i = int(k[-1])
                if not self.f.saved['passed'] & (1<<i):
                    sites.append(dict(key=k,kind='power',position=s['position'],label='吸功'+ALLY[i],radius=500))
        for n in self.m.saved['nodes'].values():
            if n['kind']=='phantom' and not n['claimed']:
                sites.append(dict(key=n['key'],kind='phantom',position=n['position'],label='幻形',radius=130))
        return sites

    def sync(self,kind):
        f,t = self.f,self.f.saved
        if self.m.saved['phase'] in ('done','closed'):return self.clear()
        if t is None:return []
        wanted = {s['key']:s for s in self.sites()}
        packets = []
        for k,s in self.shown.items():
            if wanted.get(k)!=s:packets.append(build_npc_leave(f.actor(k)))
        for k,s in wanted.items():
            if self.shown.get(k)!=s:packets.extend(self.spawn(s))
        self.shown = wanted
        buffs = {}
        player,boss = self.r.mall.actor,self.m.boss['actor']
        if t['rage']:buffs[boss,56042] = t['rage']
        if t['punch_end']:buffs[boss,56050] = 1
        if t['link']:
            layers = f.layers(t['link'],self.m.at_ms())
            if layers:buffs[player,56036] = layers
        for i,n in enumerate(t['injury']):
            actor = player if not i else f.actor(f'ally{i-1}')
            if n:buffs[actor,56005] = n
            if t['protected'] & (1<<i):buffs[actor,56011] = 1
            if t['stun_end']:buffs[actor,56049] = 1
        packets.extend(self.effects(buffs))
        if kind in ('yellow_start','yellow_fail','yellow_ok','power_anchors','four','link_start',
                    'link_wrong','link_timeout','link_step','link_done','injury','punch_start','wall','heal','duanfeng'):
            prefix = dict(link_wrong='穴位或层数错误，重新开始。',link_timeout='超时，重新开始。',
                          yellow_ok='异职运功成功。',yellow_fail='运功失败。').get(kind,'')
            packets.extend(self.r._notice(prefix+self.status()))
        return packets
