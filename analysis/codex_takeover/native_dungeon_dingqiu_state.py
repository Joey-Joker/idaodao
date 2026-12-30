"""Strict per-instance save state for the offline Dingqiu encounter."""
import hashlib
import math

SAVE_VERSION = 251
MAP_ID = 11512
PLANE_ID = 511312
VALID_SCOPES = ((11512, 511312), (11520, 511381))
BOSS_ID = 1
TRAP_COUNT = 4
WAVE_COUNT = 3
WAVE_SIZE = 2


def actor(token):
    return (2 << 48) | int.from_bytes(hashlib.sha256(token.encode()).digest()[:6], 'big')


def mob_actors(instance_id):
    return {
        actor(f'dingqiu-mob:{instance_id}:{wave}:{slot}')
        for wave in range(WAVE_COUNT)
        for slot in range(WAVE_SIZE)
    }


def initial():
    return dict(version=1, boss_id=BOSS_ID, used_traps=[], armor_break={}, poison={})


def validate(value, instance):
    keys = {'version', 'boss_id', 'used_traps', 'armor_break', 'poison'}
    if type(value) is not dict or set(value) != keys:
        raise ValueError('丁裘机制状态字段不符')
    if (type(value['version']) is not int or value['version'] != 1
            or type(value['boss_id']) is not int or value['boss_id'] != BOSS_ID
            or (instance['map_id'], instance['plane_id']) not in VALID_SCOPES):
        raise ValueError('丁裘机制状态不属于雨夜镇天牢首领一')
    used = value['used_traps']
    if (type(used) is not list or len(used) > TRAP_COUNT
            or any(type(index) is not int or not 0 <= index < TRAP_COUNT for index in used)):
        raise ValueError('丁裘已触发陷阱索引无效')
    if len(set(used)) != len(used):
        raise ValueError('丁裘已触发陷阱索引重复')
    actors = mob_actors(instance['id'])
    if (type(value['armor_break']) is not dict or len(value['armor_break']) > len(actors)
            or type(value['poison']) is not dict or len(value['poison']) > len(actors)):
        raise ValueError('丁裘小怪效果记录无效')
    for key, until in value['armor_break'].items():
        _effect_target(key, until, actors, '青龙破甲')
    for key, ticks in value['poison'].items():
        if type(ticks) is not list or len(ticks) != 2:
            raise ValueError('丁裘玄武毒效状态字段不符')
        until, next_tick = ticks
        _effect_target(key, until, actors, '玄武毒效')
        _number(next_tick, '玄武毒效下次伤害时间')
        if next_tick > until:
            raise ValueError('丁裘玄武毒效时间顺序无效')


def _effect_target(key, until, actors, label):
    if (type(key) is not str or not key.isascii() or not key.isdecimal()
            or str(int(key)) != key or int(key) not in actors):
        raise ValueError(f'丁裘{label}目标不是本场江洋大盗')
    _number(until, label + '结束时间')


def _number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 2**53:
        raise ValueError(f'丁裘{label}无效')
