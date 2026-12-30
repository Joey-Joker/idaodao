"""鲛游原派生召唤与美人鱼大海螺。"""
from fashion_youyu_protocol import JIAOYOU_SUMMON
from fashion_youyu_props import GroundSummon

NPC=20186161
EFFECT=402236


def summon(casts,row):
    expected=['EventSource',str(NPC),'8','1','69','EventSource','270','EventSource','100',
              '-1','0','-1','-1','-1',str(EFFECT),'0','EventSource','0','0','EventTarget','0']
    frames=row['functions']['LogicFunc']['frames']
    if (casts!=[['EventSource','EventSource',str(JIAOYOU_SUMMON),'200','0']] or len(frames)!=1
        or frames[0]['conditions'] or len(frames[0]['operations'])!=1):
        raise ValueError('Original Jiaoyou summon callback changed')
    op,=frames[0]['operations']
    if op['operation_name']!='RespawnMonsterByTarget' or [a['value']for a in op['arguments']]!=expected:
        raise ValueError('Original Jiaoyou shell recipe changed')
    return GroundSummon('jiaoyou-shell',NPC,'美人鱼大海螺',90,200,69,270,100,(EFFECT,))
