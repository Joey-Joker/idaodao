"""苏夜来千丝线阵。单人持左端，右端由同伴代位，地形和存档沿用白柱流程。"""
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_packets import build_npc_move

TEMPLATE = 20258110
COLORS = {11626: {'red':43540, 'green':43541},
          11627: {'red':43500, 'green':43514, 'blue':43515, 'yellow':43516}}
NAMES = dict(red='红', green='绿', blue='蓝', yellow='黄')
TOUCH, LIMIT, PULL_TO = 150, 1000, 300


def pairs(s):
    for n in s['nodes'].values():
        if n['kind']=='coil' and not n['claimed'] and n['key'].startswith('coil:right:'):
            yield s['nodes']['coil:left:'+n['label']], n


def unfinished(s):
    return (s['batch']==0 or s['ground_task'] is not None and s['ground_task']['kind']=='coil'
            or any(pairs(s)))


def points(mid,origin):
    x,y,_,layer=origin
    colors=COLORS[mid]
    return [dict(key=f'coil:{side}:{color}',label=color,template=TEMPLATE,
                 x=round(x+dx),y=round(y+(len(colors)-1-2*i)*200),layer=layer)
            for i,color in enumerate(colors) for side,dx in (('left',-375),('right',375))]


def name(spec):
    return ('左' if spec['key'].startswith('coil:left:') else '右')+NAMES[spec['label']]+'圈'


class Coils:
    def __init__(self,m):
        self.m=m
        self.buff=None

    def sync(self):
        s=self.m.saved
        active=next((r['label'] for l,r in pairs(s) if l['claimed']),None)
        buff=COLORS[self.m.r.context['map_id']][active] if active else None
        if self.buff==buff:
            return []
        packets=self.clear()
        if buff:
            self.buff=buff
            packets.append(build_buff_add(self.m.r.mall.actor,buff,self.m.boss['actor'],buff,0,run_forever=True))
        return packets

    def clear(self):
        if self.buff is None:
            return []
        buff,self.buff=self.buff,None
        return [build_buff_remove(self.m.r.mall.actor,buff,buff)]

    def poll(self,point):
        m=self.m
        live=list(pairs(m.saved))
        active=next((r for l,r in live if l['claimed']),None)
        if active is None:
            target=next((l for l,r in live if m.near(point,l,TOUCH)),None)
            if target is None:
                return []
            kind='coil_pick'
            message='已拿'+NAMES[target['label']]+'线，走到右侧同色圈内。'
        else:
            target=active
            if not m.near(point,target,TOUCH):
                q=target['position']
                distance=math.dist(point[:2],q[:2])
                if point[3]==q[3] and distance>LIMIT:
                    # 只动右端。离左端仍有三米，避免牵引直接完成配对。
                    x,y=[round(a+(b-a)*PULL_TO/distance) for a,b in zip(point[:2],q[:2])]
                    p=dict(key=target['key'],label=target['label'],template=TEMPLATE,x=x,y=y,layer=q[3])
                    def pull(draft):
                        s=draft.travel['instance']['suyelai']
                        s['batch']+=1
                        s['ground_task']=dict(kind='pull',batch=s['batch'],points=[p])
                    return m.marker('coil_pull',pull)
                return []
            kind='coil_match'
            message=('千丝线阵已解，按顺序穿白柱。' if len(live)==1 else
                     NAMES[target['label']]+'线已解，继续拿左侧线头。')
        def touch(draft):
            draft.travel['instance']['suyelai']['nodes'][target['key']]['claimed']=True
        return m.marker(kind,touch,lambda:m.refresh_nodes()+m.r._notice(message))

    def pulled(self,task):
        m=self.m
        key=task['points'][0]['key']
        ground=m.ground[key]
        node=m.nodes[m.saved['nodes'][key]['actor']]
        before=node['wire']
        def change(draft):
            s=draft.travel['instance']['suyelai']
            s['nodes'][key].update(ground)
            s['ground_task']=None
        def install():
            m.cancel_ground()
            node['physical'],node['wire']=tuple(ground['position']),tuple(ground['wire'])
            after=node['wire']
            angle=math.atan2(after[1]-before[1],after[0]-before[0])
            move=build_npc_move(node['actor'],before,after,angle,speed=round(math.dist(before[:2],after[:2])*2))
            return [move]+m.r._notice('相距超过10米，右侧线圈被拉回。')
        return m.marker('coil_pulled',change,install)

    def geometry(self,s,next_label):
        m=self.m
        sample=m.r._sample()
        if sample is None or s['phase'] not in ('p1','p2') or s['started_ms'] is None:
            return None
        player=sample[0]
        sites,lines=[],[]
        for left,right in pairs(s):
            held=left['claimed']
            for n in (left,right):
                if not n['claimed']:
                    sites.append(dict(key=n['key'],kind=n['label'],label=name(n),radius=TOUCH,position=n['position']))
            start=player if held else left['position']
            lines.append(dict(color=right['label'],start=start,end=right['position'],held=held,
                              distance=math.dist(start[:2],right['position'][:2])))
        for n in s['nodes'].values():
            if n['kind']=='column' and not n['claimed']:
                sites.append(dict(key=n['key'],kind='next' if not lines and n['label']==next_label else 'column',
                    radius=180,position=n['position'],label='柱'+n['label']))
        timer=s['column_deadline_ms'] if next_label else s['column_next_ms']
        cue='白柱落地中' if timer is None else ('穿柱剩余' if next_label else '白柱出现还有')+f'{max(0,timer-m.at_ms())/1000:.1f}秒'
        held=next((l for l in lines if l['held']),None)
        if held:
            cue+=f' · 持{NAMES[held["color"]]}线，距右端{held["distance"]/100:.1f}米，超过10米右端拉回'
        elif lines:
            cue+=f' · 还剩{len(lines)}对，靠近左侧线圈拿线'
        elif next_label:
            cue+=' · 下一根白柱 '+next_label
        return dict(kind='coils',player=player,sites=sites,lines=lines,guidance=cue)
