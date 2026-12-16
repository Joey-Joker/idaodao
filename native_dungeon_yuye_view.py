"""雨夜四场导航；只读已提交机关和已核地形，与伤害判定共用尺寸。"""
import math
from native_dungeon_units import position


def _view(m,name,guidance):
    sample=m.r._sample()
    if sample is None:return None
    now=m.r.clock()
    units=[dict(kind=n['kind'],position=position(n,now)[0],radius=85,
                label=n['row']['name'],hp=n['hp'])
           for n in m.nodes.values() if n['visible'] and n['hp'][0]>0]
    return dict(kind='yuye',name=name,player=sample[0],center=m.ground['center'][0] if m.ground else m.boss['physical'],
                boss=dict(position=m.boss['physical'],hp=m.boss['hp']),units=units,zones=[],warnings=[],guidance=guidance)


def _zone(view,kind,point,radius,label,detail,**values):
    view['zones'].append(dict(kind=kind,position=point,radius=radius,label=label,detail=detail,
                             **dict(dict(active=True,available=False,danger=False),**values)))


def _warning(view,m,job,label,point,**shape):
    view['warnings'].append(dict(position=point,label=label,remaining=max(0,job['due']-m.r.clock()),**shape))


def guibuyang(m):
    g=_view(m,'鬼捕阳','引犬穿过兽夹；避开半场刀和背袭矩形，扑咬后连续挣脱三次。')
    if g is None:return None
    now=m.r.clock()
    for n in m.traps.values():
        if n['hp'][0]<=0 or not n['visible']:continue
        _zone(g,'trap',n['physical'],m.rules['traps']['trigger_radius'],n['row']['name'],
              '人犬首次接触消耗；玩家接触受伤',danger=now>=n['active_after'])
    for j in m.jobs.values():
        kind=j['kind']
        if kind=='blink':
            c=m.rules['p1_blink'];_warning(g,m,j,'背袭',j['origin'],length=c['line_length'],width=c['line_width'],direction=j['direction'])
        elif kind in ('slash','basic'):
            _warning(g,m,j,'半场狴犴破日' if kind=='slash' else '刀击',j['origin'],radius=j['radius'],angle=j['angle'],direction=j['direction'])
        elif kind=='pounce':
            _warning(g,m,j,'华英犬扑咬',m._position(m.nodes[j['source']],now)[0],radius=m.rules['dogs']['pounce_range'])
    return g


def guibuyin(m):
    g=_view(m,'鬼捕阴','侧移躲刺髓，避开交替半场地刺；落石第三圈扩大。')
    if g is None:return None
    if m.question:
        from native_dungeon_guibuyin import resources
        q=m.question;c=m.rules['minority'];qid=c['questions'][(q['number']-1)%len(c['questions'])]
        text=resources()['original_bindings']['minority']['question_chats'][str(qid)]['attributes']['szContents']
        g['guidance']=f'少数决第{q["number"]}题：{text}；{max(0,q["due"]-m.r.clock()):.1f}秒内走到少人侧并落地，形成2:2。'
        for side,label in (('yes','然'),('no','否')):
            majority=side==q['majority']
            _zone(g,side,m.ground[side][0],c['side_radius'],label,
                  '代理2人，走入成为多数' if majority else '代理1人，走入形成平票',available=not majority,danger=majority)
    for j in m.jobs.values():
        kind=j['kind']
        if kind in ('stab','chain'):
            _warning(g,m,j,'刺髓' if kind=='stab' else '闪乱斩',j['origin'],length=j['length'],width=j['width'],direction=j['direction'])
        elif kind=='spikes':
            _warning(g,m,j,'半场地刺',j['origin'],radius=j['radius'],angle=180,direction=j['direction']+j['side']*math.pi/2)
        elif kind=='pull':
            _warning(g,m,j,'拔刺：需真实霸体',j['origin'],radius=m.rules['p1_pull_spikes']['radius'])
        elif kind in ('rock','basic'):
            shape=dict(radius=j['radius'])
            if kind=='basic':shape.update(angle=j['angle'],direction=j['direction'])
            _warning(g,m,j,'落石第'+str(j['index']+1)+'击' if kind=='rock' else '刀击',j['origin'],**shape)
    return g


def conglonghuang(m):
    g=_view(m,'从龙荒','引直线飞刀穿过中央幻象破盾；天雨将至时靠近沈逆风领取援护。')
    if g is None:return None
    now=m.r.clock();c=m.rules['transfer']
    if m.danger:
        center=m.ground['center'][0];boss=m.boss['physical'];dx,dy=boss[0]-center[0],boss[1]-center[1]
        _zone(g,'danger',center,m.rules['geometry']['arena_radius'],'刀丛','绿色通道和两安全圆以外危险',danger=True)
        _zone(g,'corridor',center,0,'引刃通道','直达中央',available=True,shape='rect',length=math.hypot(dx,dy),width=c['radial_safe_corridor_half_width']*2,direction=math.atan2(dy,dx))
        _zone(g,'circle',center,c['central_safe_radius'],'中央安全圆','',available=True)
        _zone(g,'circle',boss,c['small_safe_radius'],'当前安全圆','',available=True)
    if m.support is not None and m.support['hp'][0]>0:
        _zone(g,'support',m.support['physical'],m.rules['offline_support']['interaction_radius'],'沈逆风·援护',
              f'冷却{max(0,m.support_ready-now):.1f}秒；盾余{m.support_capacity if m.support_active() else 0}',available=now>=m.support_ready)
    if m.central is not None and m.central['hp'][0]>0:
        _zone(g,'central',m.central['physical'],m.rules['blade']['center_hit_radius'],'中央幻象',
              '引刀穿过破盾' if m.central['shielded'] else '已破盾，可攻击',available=not m.central['shielded'])
    if m.blade is not None:
        n=m.blade['node'];path=n['step']['path'];a,b=path[0],path[-1]
        _zone(g,'blade-path',a,0,'飞刀路线','锁定后直行',danger=True,shape='rect',length=math.dist(a[:2],b[:2]),width=m.rules['blade']['line_radius']*2,direction=math.atan2(b[1]-a[1],b[0]-a[0]))
        _zone(g,'blade',position(n,now)[0],m.rules['blade']['line_radius'],'青梅之刃','500厘米/秒',danger=True)
    for j in m.jobs.values():
        if j['kind'] in ('basic','rain','mark'):
            shape=dict(radius=j['radius'])
            if j['kind']=='basic':shape.update(angle=j['angle'],direction=j['direction'])
            _warning(g,m,j,dict(basic='刀击',rain='天雨',mark='点名落点')[j['kind']],j['origin'],**shape)
    return g


def shenguhong(m):
    g=_view(m,'沈孤鸿','九宫剑雨走入唯一空格并落地；金掌进、黑掌出，按药毒对应关系解毒。')
    if g is None:return None
    now=m.r.clock()
    for n in m.nodes.values():
        kind=n['kind']
        if kind=='medicine':
            rule=m.rules['medicines']['mapping'][n['medicine_type']]
            _zone(g,kind,n['physical'],m.rules['medicines']['interaction_radius'],rule['medicine'],
                  f'解{rule["poison"]}；冷却{max(0,n["ready"]-now):.1f}秒',available=now>=n['ready'])
        elif kind=='poison':
            rule=m.rules['medicines']['mapping'][n['poison_type']]
            _zone(g,kind,n['physical'],m.poison_radius(n),rule['poison'],
                  f'用{rule["medicine"]}；'+('已生效' if now>=n['active_at'] else f'{n["active_at"]-now:.1f}秒后生效'),danger=True)
    for j in m.jobs.values():
        kind=j['kind']
        if kind=='grid':
            for key,p in j['cells'].items():
                safe=int(key)==j['empty'];half=m.rules['grid']['cell_half_width']
                _zone(g,'grid',p,half,'空格·落地' if safe else '剑雨'+str(int(key)-7),f'{max(0,j["due"]-now):.1f}秒',
                      available=safe,danger=not safe,shape='rect',length=half*2,width=half*2,direction=0,centered=True)
        elif kind=='palm':
            for key,label in (('gold','金掌·进入'),('black','黑掌·远离')):
                _zone(g,'palm',j[key],m.rules['palm']['radius'],label,f'{max(0,j["due"]-now):.1f}秒',available=key=='gold',danger=key=='black')
        elif kind=='trail':
            _warning(g,m,j,'飞龙剑气',j['origin'],radius=m.rules['flying']['trail_radius'])
        elif kind=='wave':
            c=m.rules['cross_wave']
            for actor in j['markers']:
                n=m.nodes[actor];a,b=n['wave_path'][0],n['wave_path'][-1]
                _zone(g,'wave',position(n,now)[0],0,'沧浪剑', '跳过浪头，避开交汇',danger=True,shape='rect',centered=True,
                      length=c['half_thickness']*2,width=c['half_length']*2,direction=math.atan2(b[1]-a[1],b[0]-a[0]))
        elif kind in ('basic','chain'):
            if kind=='chain':
                from native_dungeon_shenguhong import resources
                shape=next(row['geometry'] for row in resources()['captured_skills'] if row['id']==j['skill_id'])
                angle=j['direction'];offset=shape['distanceOffset'];p=j['origin']
                p=(p[0]+math.cos(angle)*offset,p[1]+math.sin(angle)*offset,*p[2:])
                _warning(g,m,j,'破势'+str(j['index']+1),p,radius=shape['range'],angle=shape['angle'],direction=angle)
            else:_warning(g,m,j,'刀击',j['origin'],radius=j['radius'],angle=j['angle'],direction=j['direction'])
    return g
