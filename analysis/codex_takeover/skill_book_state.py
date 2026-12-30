"""Durable, bounded evidence for an actually consumed original Qinggong book.

No task completion, synthetic hidden skill grant, or movement state is stored.
Schema20 adds this optional-on-migration field to the existing atomic bag save.
"""
import re

SPECIAL={0:1109440,1:1109400,2:1109410,3:1109420,4:1109430,5:1109460,
         6:1109490,7:1109450,8:1109470,9:1109480,10:1109500,11:1109510,
         12:1109520,13:1109530}
BOOKS=frozenset((2490080,20160002))


def validate(progress):
    if type(progress)is not dict:raise ValueError('Invalid skill book progress')
    if not progress:return
    from fashion_idle_slots import SAVE_KEY, validate as validate_fashion_idle_slots

    if 'dual_idle'in progress:
        from fashion_dual_idle import validate as validate_idle_slots
        from literal_skill_books import unlocked as literal_unlocked
        slots=progress['dual_idle']
        validate_idle_slots(slots)
        if set(slots)-{0}-set(literal_unlocked(progress)):
            raise ValueError('双人待机动作栏包含未学习的技能')
    elif 'literal'in progress:
        from literal_skill_books import validate as validate_literal
        validate_literal(progress['literal'])
    if SAVE_KEY in progress:
        from literal_skill_books import unlocked as literal_unlocked
        slots=progress[SAVE_KEY]
        validate_fashion_idle_slots(slots)
        if set(slots)-{0}-set(literal_unlocked(progress)):
            raise ValueError('普通雅姿待机栏包含未学习的动作')
    original={k:v for k,v in progress.items()if k not in ('literal','dual_idle',SAVE_KEY)}
    if not original:return
    if set(original)!={'career','unlocks','receipt'}:raise ValueError('Invalid skill book fields')
    career=progress['career']
    if type(career)is not int or career not in SPECIAL:raise ValueError('Invalid skill book career')
    if progress['unlocks']!=[1200000,SPECIAL[career]]or any(type(s)is not int for s in progress['unlocks']):
        raise ValueError('Invalid source book unlock pair')
    r=progress['receipt']
    if type(r)is not dict or set(r)!={'token','template_id','guid','bound','callback'}:
        raise ValueError('Invalid skill book receipt')
    if type(r['token'])is not str or re.fullmatch('[0-9a-f]{64}',r['token'])is None:
        raise ValueError('Invalid skill book request identity')
    if type(r['template_id'])is not int or r['template_id']not in BOOKS:
        raise ValueError('Invalid source skill book')
    if r['template_id']==20160002 and career>9:raise ValueError('Old book has no original career branch')
    if type(r['guid'])is not int or not 0<r['guid']<2**64:raise ValueError('Invalid consumed book GUID')
    if type(r['bound'])is not int or r['bound']not in(0,1):raise ValueError('Invalid skill book binding')
    if type(r['callback'])is not int or not -2**31<=r['callback']<2**31:raise ValueError('Invalid book callback')


def unlocked(progress,career):
    validate(progress)
    if 'career'not in progress:return ()
    if progress['career']!=career:raise ValueError('Foreign career skill book unlocks')
    return tuple(progress['unlocks'])
