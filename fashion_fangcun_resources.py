"""召方寸的原技能、入口和三希堂位面。"""
from functools import lru_cache

NAME = '召方寸'
ROOT = 20182817
NPC = 20186011
BUFF = 400656
FUNCTION = 2018601100
PLANE = 700252
MAP = 240141
CD_MS = 300000
LEASE_MS = 300000
POLICY = 'LOCAL owned solo FRIEND plane;Transfer2099 arrival;current-player portal;300s portal lease'


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    root = books()['rows'][ROOT]
    calls = [operation for frame in root['functions']['LogicFunc']['frames']
             for operation in frame['operations']]
    if (root['behaviorID'] != 20182835 or root['cdLength'] != CD_MS or root['costMP'] != 0
            or root['selection']['method'] != 5 or root['selection']['identity'] != 4
            or [(op['operation_name'], [arg['value'] for arg in op['arguments']]) for op in calls]
            != [('RespawnMonsterByTarget', [
                'EventSource', str(NPC), '8', '1', '300', 'EventSource', '180',
                'EventSource', '100', '-1', '0', '-1', '-1', '-1', '0', '0',
                'EventSource', '0', '0', 'EventTarget', '0',
            ])]):
        raise ValueError('Original Fangcun root changed')
    return dict(
        root=root,
        template=dict(id=NPC, name='云中三希堂', level=70, hp=(1000, 1000), camp=14, nature=3),
        # 事件744指定原位面。离线房间使用同图Transfer2099作为落点。
        arrival=dict(map_id=MAP, x=5284, y=20204, z=0, layer=0, direction=0.),
    )
