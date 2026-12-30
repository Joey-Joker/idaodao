"""Native entry and scene transition for Tianbofu expedition levels."""
import copy,hashlib,json,struct
from functools import cache
from pathlib import Path

from native_system_chat import build_system_chat
from static.dungeons.entry_protocol import _request

ENTER_LEVEL = 0x1A9F
ENTER_LEVEL_RSP = 0x1AA0


@cache
def resources():
    return json.loads((Path(__file__).parent/'static/tianbofu/runtime.json').read_text('utf8'))


def expedition_level(floor):
    levels=resources()['expedition_levels']
    if type(floor)is not int or not 1<=floor<=len(levels):
        raise ValueError('天波府远征关卡不存在')
    return levels[floor-1]


def response(error):
    body = struct.pack('>i', error)
    return struct.pack('>III', 12 + len(body), ENTER_LEVEL_RSP, ENTER_LEVEL_RSP) + body


def handle_request(c, inner, emit):
    store=c.active[2].store
    try:
        values=struct.unpack('>iQiQi',_request(inner,ENTER_LEVEL,c.role['actor_id'],28))
        floor=values[0]
        level=expedition_level(floor)
        if c.instances._seen(inner):return []
        if not c.scene_ready or store.state.travel['pending']:
            raise ValueError('请等待地图加载完成')
        state=store.state
        old=state.travel.get('instance')
        if old:
            from native_tianbofu import encounter
            if encounter(old)is None or old['phase']!='complete':
                raise ValueError('请先退出当前位面或完成挑战')
        if c.role['level']<int(level['nOpenLevelMin']):
            raise ValueError('本层需要等级'+level['nOpenLevelMin'])
        if state.powers[0][0]<=0:raise ValueError('重伤时不能开始天波府远征')
        plane_id=int(level['nPlaneID']);map_id=plane_id//1000*1000
        target=dict(map_id=map_id,x=238594,y=106153,z=0,layer=0,direction=0.)
        token=hashlib.sha256(c.session_nonce.encode()+inner).hexdigest()
        iid=int.from_bytes(hashlib.sha256(b'local-tianbofu-expedition'+token.encode()).digest()[:8],'big')or 1
        context=dict(id=iid,plane_id=plane_id,map_id=map_id,origin=copy.deepcopy(old['origin'])if old
            else c.travel.current_location(),location=target,created=int(store.wall_clock()),phase='loading',
            session=c.session_nonce,hp={},dead=[],casts=[],tianbofu_expedition=floor)
        packets=c.travel.change_instance(target,context,token,[response(0)],replace_instance=old is not None)
        emit('tianbofu_expedition_entered',actor=c.role['actor_id'],round=floor,instance=iid,map_id=map_id)
        return packets
    except ValueError as error:
        emit('tianbofu_expedition_action_rejected',error=str(error))
        return [response(-1),build_system_chat(str(error),server_time=int(store.wall_clock()))]
