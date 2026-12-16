"""用户提供的两份话本资料与本地首领的固定对应关系。"""
from functools import lru_cache
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/catalog.json'
POLICY = 'document-dungeon-mechanics-20261109'


@lru_cache(maxsize=1)
def catalog():
    data = json.loads(PATH.read_text(encoding='utf-8'))
    if data['schema'] != 'document-dungeon-mechanics-v1':
        raise ValueError('话本资料目录版本不符')
    return data


def encounter(map_id, boss_id):
    return catalog()['encounters'].get(f'{map_id}:{boss_id}')


def thresholds(map_id, boss_id):
    if map_id in(11611,11612,11613,11614)and boss_id==5:return (90,)
    if map_id in(11611,11612,11613,11614)and boss_id==1:return (89,69,29)if map_id in(11612,11614)else(79,49)
    if map_id in(11608,11609)and boss_id==2:return (79,59,39)if map_id==11609 else(59,)
    if map_id in(11608,11609)and boss_id==1:return (80,39)
    if map_id in(11604,11605,11606,11607)and boss_id==4:return (70,40)if map_id in(11605,11607)else(50,)
    if map_id in(11604,11605,11606,11607)and boss_id==3:return (69,40)if map_id in(11605,11607)else(50,)
    if map_id in(11604,11605,11606,11607)and boss_id==2:return (70,40)if map_id in(11605,11607)else(60,)
    if map_id in(11604,11605,11606,11607)and boss_id==1:return (60,)
    if map_id in(11602,11603)and boss_id==4:return (80,40)
    if map_id in(11602,11603)and boss_id==3:return (50,)
    if map_id in(11602,11603)and boss_id==2:return (75,50)
    if map_id in(11602,11603)and boss_id==1:return (60,)
    if(map_id,boss_id)==(11562,5):return (70,40)
    if map_id in(11600,11601)and boss_id==4:return (90,80,60,50)if map_id==11601 else(90,60)
    if map_id in(11600,11601)and boss_id==3:return (90,70,65,40,30)if map_id==11601 else(90,65,40)
    if map_id in(11600,11601)and boss_id==2:return (90,70,50,30,10)
    if(map_id,boss_id)==(11562,4):return ()
    row = encounter(map_id,boss_id)
    return tuple(row['phase_plan']['thresholds']) if row else (60,30)


def phase(map_id, boss_id, hp, maximum):
    return sum(hp*100<=maximum*percent for percent in thresholds(map_id,boss_id))


def phase_label(map_id, boss_id, value):
    if map_id in(11611,11612,11613,11614)and boss_id==5:
        return ('本体试探','第一梦180秒与锁链巨刃','第二梦120秒与锁链巨刃','第三梦60秒与锁链巨刃')[value]
    if map_id in(11611,11612,11613,11614)and boss_id==1:
        return (('举盾冲撞','89%九波水瀑后落地','69%绕背破定与十秒虚弱','29%天龙巨浪45/60秒')if map_id in(11612,11614)else('举盾冲撞','79%九波水瀑后落地','49%绕背破定与十秒虚弱'))[value]
    if map_id in(11608,11609)and boss_id==3:return ('成劫：法相同击','住劫：风缚冰体离火','坏劫：三千世界','空劫：虚无末法100秒')[value]
    if map_id in(11608,11609)and boss_id==2:return (('落杵与木桩','79%吸引与三轮千机扫','59%持续小怪','39%法观界与对掌')if map_id==11609 else('落杵与木桩','59%持续小怪'))[value]
    if map_id in(11608,11609)and boss_id==1:return ('红圈与正面直线','80%三批佛像与金佛阵','39%六佛座洗髓')[value]
    if map_id in(11604,11605,11606,11607)and boss_id==4:return ('四波影卫与八影九格','70%升腾，50%另开飞龙沧浪','40%四药解毒')[value]if map_id in(11605,11607)else('四波影卫与八影九格','清卫后升腾金黑掌','50%飞龙与四方沧浪')[value]
    if map_id in(11604,11605,11606,11607)and boss_id==3:return ('四端转场与引刃破盾','继续转场与50%刀灵','40%外围潮怪与点名圈')[value]if map_id in(11605,11607)else('四端转场与引刃破盾','50%两端刀灵')[value]
    if map_id in(11604,11605,11606,11607)and boss_id==2:return ('刺髓、拔刺与交替地刺','三段落石','落石与39%少数决')[value]
    if map_id in(11604,11605,11606,11607)and boss_id==1:return ('背袭与狴犴破日','回中半场刀与华英犬'+('；59%双犬轮刷'if map_id in(11605,11607)else''))[value]
    if map_id in(11602,11603)and boss_id==4:return ('桑叶与三方向傀儡','80%阶段与50%杏仁','四远程与八极阵'if map_id==11603 else'傀儡八极阵')[value]
    if map_id in(11602,11603)and boss_id==3:return ('星辉分界与双生锁血','分界旋转与四象'+('；40%斗转星移'if map_id==11603 else''))[value]
    if map_id in(11602,11603)and boss_id==2:return ('魔道不孤','明月碎与月光调息','碧海潮生与魔傀横行')[value]
    if map_id in(11602,11603)and boss_id==1:return ('八名干扰援兵','隐身背刺与勘破'+('；50%另启合击'if map_id==11603 else''))[value]
    if(map_id,boss_id)==(11562,5):return ('万流归宗接转刀','70%飞镖判定与41%飞剑窗口','40%末段')[value]
    if map_id in(11600,11601)and boss_id==4:return (("燕南飞形态","四剑剑阵","80%悲煞","60%悲煞与七叶","强化七叶")if map_id==11601 else("燕南飞形态","四剑剑阵","七叶莲华"))[value]
    if map_id in(11600,11601)and boss_id==3:return (("圆弧三连","三圈丝线","首次阴阳阵完成","飞刀与增防分身","点穴已解","末次阴阳阵完成")if map_id==11601 else("圆弧三连","三圈丝线","飞刀与增防分身","点穴已解"))[value]
    if map_id in(11600,11601)and boss_id==2:return ("玄磁阴阳","火孔雀处理完毕","金孔雀处理完毕","木孔雀处理完毕","土孔雀处理完毕","水孔雀与五行阵")[value]
    if(map_id,boss_id)==(11562,4):return ("种植成熟","六轮花生阵")[value]
    if map_id in(11561,11562)and boss_id==1:
        return (('四批兵种军阵','50%全屏与持续召兵')if map_id==11562 else('四批兵种军阵','70%天龙扑月','40%断龙枪'))[value]
    if map_id in(11561,11562)and boss_id==3:
        return ('五轮赶宠喂鹰','60%倒数喂肉','30%解穴限时')[value]
    if map_id in(11561,11562)and boss_id==2:
        return ('双影与寄生蛊','40%鬼阵·顺序斩鬼','百鬼潜行')[value]
    row = encounter(map_id,boss_id)
    return row['phase_plan']['labels'][value] if row else f'P{value+1}'
