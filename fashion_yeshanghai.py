"""夜上海原召唤配方和NPC出生状态。"""
from fashion_youyu_props import GroundSummon

NPC=20186156
SUMMON_BUFF=402169
BORN_BUFF=402170
CYLINDER=('400','200','0.5','0')


def summon(recipe):
    seconds=recipe[4]
    expected=['EventSource',str(NPC),'8','1',seconds,'EventSource','180','EventSource','550',
              '-1','0','-1','-1','-1',str(SUMMON_BUFF),'0','EventSource','0','0','EventTarget','0']
    if recipe!=expected or seconds not in ('98','99','100','105'):
        raise ValueError('Original Yeshanghai summon recipe changed')
    # 原NPC的BornEvent给自己施加402170。两个状态随召唤物一同移除。
    return GroundSummon('yeshanghai-npc',NPC,'夜上海',100,0,int(seconds),180,550,(SUMMON_BUFF,BORN_BUFF))
