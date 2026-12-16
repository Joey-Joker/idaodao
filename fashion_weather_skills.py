"""天地世相：沿用原技能、天空配置及同一 Entry 事务和轮询。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json,math
from tiankonghe_protocol import build_skybox

HERE=Path(__file__).resolve().parent
SPECS={20201707:1,20201834:2,20201910:3,20201963:4,20201970:5,20202064:7}
KEY='tiankonghe'


@lru_cache(maxsize=1)
def definitions():
    contract=json.loads((HERE/'static/tiankonghe/skill_contract.json').read_bytes())
    for ref in contract['sources']:
        if hashlib.sha256((HERE/ref['path']).read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('天地世相原技能来源已改变')
    table=json.loads((HERE/'static/tiankonghe/TiankongCfgTable.json').read_bytes())
    raw=(HERE/'static/tiankonghe/TiankongCfgTable.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=table['source']['sha256']:
        raise ValueError('天地世相原天空配置已改变')
    return {r['id']:r for r in contract['rows']},{r['id']:r for r in table['rows']}


def supported(row):
    if row['id'] not in SPECS:return False
    original=definitions()[0][row['id']]
    if (row['raw_sha256']!=original['raw_sha256'] or row['functions']!=original['functions']
        or row['behaviorID']!=original['behavior_id'] or row['cdLength']!=original['cooldown_ms']
        or row['selection']['method']!=5 or row['subSkills']['values']):
        raise ValueError('天地世相原技能定义不一致')
    return True


def can_use(controller,state,context):
    current=state['status'].get(KEY)
    return current is None or controller.clock()>=current['occupied_until']


def entry_resources(profile):
    """Register only the six learned roots; keep the original callbacks intact."""
    learned=set(profile.get('_literal_book_skills',()))
    rows={};entries={}
    if not learned.intersection(SPECS):
        return dict(rows=rows,entries=entries)
    from literal_skill_books import material
    source=material()['rows']
    for sid in sorted(learned.intersection(SPECS)):
        row=dict(source[sid],literal_book_source=True,weather_source=True)
        if not supported(row):
            raise ValueError('天地世相原技能未通过完整回调校验')
        rows[sid]=row
        entries[sid]=dict(career=profile['id'],name=str(sid),mode='variant',xp=False,
            literal_book=True,weather_skill=True)
    return dict(rows=rows,entries=entries)


def prepare(controller,row,state,context,packets,sky_id=None):
    if not supported(row):raise ValueError('未知天地世相技能')
    sky=SPECS[row['id']];table=definitions()[1];first=table[sky];now=controller.clock()
    if sky_id is not None and sky_id != sky:
        raise ValueError('天地世相天空配置与技能回调不一致')
    if not can_use(controller,state,context):
        raise ValueError('当前地图已有世相效果，请稍后使用')
    until=now+first['delay_time_ms']/1000+first['duration']
    # 凤引的两行原资源分别为25/155秒；缺失的服务端过渡由同一轮询续接。
    occupied=max(until,now+first['protect_cd'])
    if sky==5:
        second=table[6]
        occupied=max(occupied,until+second['protect_cd'],until+second['delay_time_ms']/1000+second['duration'])
    state['status'][KEY]=dict(spell=row['id'],sky=sky,started=now,until=until,occupied_until=occupied,cleared=False)
    context['weather_cast']=row['id']
    packets.append(build_skybox(sky,controller.actor,first['duration']))


def finalize(plan):
    if plan['spell'] not in SPECS:return
    # 原QS的276保留；服务端采用角度转弧度，交原event36统一朝向。
    plan['direction']=math.radians(276)
    plan['weather_cast']=plan['spell']


def validate_commit(controller,plan,context):
    if 'weather_cast' not in plan:return
    context=dict(context,literal_book_root=plan['spell'])
    controller.check(controller.row(plan['spell']),controller.fresh_state(context['scope']),context)


def installed(controller,plan):
    if 'weather_cast' not in plan:return
    current=controller.state['status'][KEY];now=controller.clock()
    elapsed=now-current['started']
    current.update(started=now,until=current['until']+elapsed,occupied_until=current['occupied_until']+elapsed)


def poll(controller):
    if controller.state is None:return []
    current=controller.state['status'].get(KEY)
    if current is None:return []
    now=controller.clock();packets=[]
    if now>=current['until'] and current['sky']==5:
        second=definitions()[1][6];start=current['until']
        current.update(sky=6,until=start+second['delay_time_ms']/1000+second['duration'])
        remaining=math.ceil(current['until']-now-second['delay_time_ms']/1000)
        if remaining>0:packets.append(build_skybox(6,controller.actor,remaining))
    if now>=current['until'] and not current['cleared']:
        packets.append(build_skybox(0,controller.actor,0));current['cleared']=True
    if now>=current['occupied_until']:del controller.state['status'][KEY]
    return packets


def cleanup(controller):
    if controller.state is None:return []
    current=controller.state['status'].pop(KEY,None)
    return [build_skybox(0,controller.actor,0)] if current and not current['cleared'] else []


def description_rules(skill_id):
    table=definitions()[1];sky=SPECS[skill_id];row=table[sky]
    duration='25秒后转入第二阶段155秒' if sky==5 else str(row['duration'])+'秒'
    return ('世相持续'+duration+'，调息4小时。仅可在原允许的大世界或侠客岛地图使用；'
        '战斗、骑乘等受限状态不可用，当前地图已有世相效果时需等待结束。'
        '本地模式切换场景或退出后结束本次世相。')
