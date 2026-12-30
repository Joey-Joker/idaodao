"""鹰眼老七的持续追踪龙卷；原模板/Buff，离线刷新、碰撞和伤害尺度。"""
import hashlib,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_dungeon_packets import build_npc_move,build_npc_walk_speed
from native_dungeon_hazard import HazardHit

RADIUS=220
COLLISION=250
INTERVAL=15
SPEED=300


def _interpolate(start,end,fraction):
    return tuple(start[i]+(end[i]-start[i])*fraction for i in range(3))+(start[3],)


def _swept_contact(a,b,u,v,radius):
    if not a[3]==b[3]==u[3]==v[3]:return False
    x,y,z=(a[i]-u[i]for i in range(3))
    dx,dy,dz=(b[i]-v[i]-offset for i,offset in enumerate((x,y,z)))
    lo,hi=0.,1.
    if dz:
        zlo,zhi=sorted(((-300-z)/dz,(300-z)/dz))
        lo,hi=max(lo,zlo),min(hi,zhi)
    elif abs(z)>300:return False
    if lo>hi:return False
    square=dx*dx+dy*dy
    t=max(lo,min(hi,-(x*dx+y*dy)/square))if square else lo
    return math.hypot(x+t*dx,y+t*dy)<=radius


class Tornadoes:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.entities={};self.pending=None;self.started=None
        self.next_spawn=0;self.next_move=0;self.next_damage=0;self.serial=1;self.spawn_count=0
        self.token=uuid.uuid4().hex
        self.last_sample=None
        self._damage_sample=None

    def cleanup(self):
        packets=[build_npc_leave(a)for a in self.entities]
        self.entities={};self.pending=None;self.last_sample=None
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def contacts(self,position):
        contacts={a for a,n in self.entities.items()
            if n['physical'][3]==position[3]and abs(n['physical'][2]-position[2])<=300
            and math.dist(n['physical'][:2],position[:2])<=RADIUS}
        if self._damage_sample is None or self.last_sample is None:
            return tuple(sorted(contacts))
        now,point=self._damage_sample
        before,origin,paths=self.last_sample
        start=max(before,self.next_damage)
        if point!=position or now<=start or origin[3]!=point[3]:
            return tuple(sorted(contacts))
        for actor,(initial,step) in paths.items():
            if actor not in self.entities or actor in contacts or initial[3]!=point[3]:continue
            # A move may finish before this poll; test the moving and stopped segments separately.
            cuts=(start,step['end'],now)if step is not None and start<step['end']<now else(start,now)
            player=[_interpolate(origin,point,(t-before)/(now-before))for t in cuts]
            wind=[_interpolate(step['from'],step['to'],
                min(1,(t-step['start'])/(step['end']-step['start'])))for t in cuts]if step is not None else [initial]*len(cuts)
            if any(_swept_contact(a,b,u,v,RADIUS)for (a,b),(u,v) in
                   zip(zip(player,player[1:]),zip(wind,wind[1:]))):
                contacts.add(actor)
        return tuple(sorted(contacts))

    def _actor(self):
        key=f'document-tornado:{self.r.instance}:{self.token}:{self.spawn_count}'
        return (2<<48)|int.from_bytes(hashlib.sha256(key.encode()).digest()[:6],'big')

    def _advance(self,now):
        for n in self.entities.values():
            step=n['step']
            if step is None:continue
            ratio=max(0,min(1,(now-step['start'])/(step['end']-step['start'])))
            n['physical']=_interpolate(step['from'],step['to'],ratio)
            if ratio==1:
                n['wire']=step['wire'];n['step']=None

    def _collisions(self,previous):
        gone=set();actors=sorted(self.entities)
        for i,a in enumerate(actors):
            if a in gone:continue
            one=self.entities[a]['physical'];p1=previous[a]
            for b in actors[i+1:]:
                if b in gone:continue
                two=self.entities[b]['physical'];p2=previous[b]
                if _swept_contact(p1,one,p2,two,COLLISION):
                    gone.update((a,b));break
        for a in gone:self.entities.pop(a)
        if gone:self.r.emit('dungeon_tornado_collision',instance=self.r.instance,actors=sorted(gone))
        return [build_npc_leave(a)for a in sorted(gone)]

    def poll(self):
        r=self.r;now=r.clock()
        if self.boss is not r.boss or self.boss['hp'][0]<=0 or not self.boss['aggro']:return []
        sample=r._sample()
        if sample is None:
            self.last_sample=None
            return []
        position=sample[0];packets=[]
        if self.started is None:
            self.started=now;self.next_spawn=now+INTERVAL
        previous={a:n['physical']for a,n in self.entities.items()}
        self._advance(now);packets.extend(self._collisions(previous))
        if self.pending:
            pending=self.pending;answer=r.terrain.take(pending['id'])
            if answer is None and now>=pending['deadline']:
                self.pending=None;self.next_move=now+1
                if pending['kind']=='spawn':self.next_spawn=now+1
            elif answer is not None:
                self.pending=None
                if pending['kind']=='spawn':self.next_spawn=now+1
                points={p['key']:p for p in answer.get('points',())if p.get('ok')}
                if answer.get('scene',r.scene)==r.scene:
                    if pending['kind']=='spawn'and pending['key']in points:
                        from native_dungeon_longshou import resources
                        data=resources();template=data['tornado_templates'][str(r.context['map_id'])]
                        attrs=data['npcs'][str(template)]['attributes'];p=points[pending['key']]
                        actor=pending['actor'];wire=(round(p['x']),round(p['y']),round(p['wire_z']),position[3])
                        physical=(p['x'],p['y'],p['physical_z'],wire[3])
                        packets.extend((build_npc_spawn(NpcSpawn(actor,template,*wire[:3],layer=wire[3],name='龙卷风',
                            level=int(attrs['nLevel']),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                            build_buff_add(actor,data['buffs']['tornado_hidden'],actor,1,0,run_forever=True),
                            build_buff_add(actor,data['buffs']['tornado_effect'],actor,2,0,run_forever=True),
                            build_npc_walk_speed(actor,SPEED)))
                        self.entities[actor]=dict(wire=wire,physical=physical,step=None)
                        self.spawn_count+=1;self.next_spawn=now+INTERVAL
                        r.emit('dungeon_tornado_spawned',instance=r.instance,actor=actor,template=template,target=r.mall.actor)
                        packets.extend(r._notice('死亡龙卷风正在追踪你；引导两股龙卷相撞可将它们抵消。'))
                    elif pending['kind']=='move':
                        for actor,key in pending['keys'].items():
                            n=self.entities.get(actor);p=points.get(key)
                            if n is None or p is None or n['step']is not None:continue
                            end=(p['x'],p['y'],p['physical_z'],n['wire'][3]);wire=(round(p['x']),round(p['y']),round(p['wire_z']),n['wire'][3])
                            length=math.dist(n['physical'][:2],end[:2])
                            if length<1 or wire==n['wire']:continue
                            angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0])
                            packets.append(build_npc_move(actor,n['wire'],wire,angle,speed=SPEED))
                            n['step']={'start':now,'end':now+length/SPEED,'from':n['physical'],'to':end,'wire':wire}
                self.next_move=now+.25
        if now>=self.next_damage:
            self._damage_sample=now,position
            try:
                contacts=self.contacts(position)
                if contacts:
                    maximum=r.store.state.powers[0][1];amount=min(2**31-1,max(1,maximum//10)*len(contacts))
                    hit=HazardHit(self,self.serial,contacts,tuple(position),amount)
                    if hit.receipt in r.context['casts']:hit.committed()
                    else:packets.extend(r._attack(position,environment=hit))
            finally:
                self._damage_sample=None
            if r.store.state.powers[0][0]<=0 or self.boss['hp'][0]<=0:return packets
        self.last_sample=now,position,{a:(n['physical'],n['step'])for a,n in self.entities.items()}
        if self.pending:return packets
        if now>=self.next_spawn and len(self.entities)<16:
            # 场上持续保留；16股时等旧风相撞后再生，避免无界创建实体。
            angle=(self.spawn_count%4)*math.pi/2;x,y,z,layer=self.boss['spawn_wire']
            actor=self._actor();key=f'{r.instance}:tornado:{actor}'
            point=dict(key=key,x=round(x+1500*math.cos(angle)),y=round(y+1500*math.sin(angle)),layer=layer)
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[point],z)
            if ticket:self.pending=dict(id=ticket,deadline=now+3,kind='spawn',key=key,actor=actor)
            else:self.next_spawn=now+1
        elif now>=self.next_move:
            keys={};points=[]
            for actor,n in self.entities.items():
                origin=n['physical'];distance=math.dist(origin[:2],position[:2])
                if n['step']is not None or origin[3]!=position[3]or distance<50:continue
                length=min(300,distance);ratio=length/distance;key=f'{r.instance}:tornado-move:{actor}'
                points.append(dict(key=key,x=round(origin[0]+(position[0]-origin[0])*ratio),y=round(origin[1]+(position[1]-origin[1])*ratio),layer=origin[3]));keys[actor]=key
            if points:
                ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,round(sample[1][2]))
                if ticket:self.pending=dict(id=ticket,deadline=now+2,kind='move',keys=keys)
            self.next_move=now+.25
        return packets
