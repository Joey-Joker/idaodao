"""单体时装召唤所用的原模板和出生状态。"""
from functools import lru_cache
import hashlib
import json

POLICY = 'LOCAL single pendant lifetime follows the authored Born Buff'
INTERACTIVE_POLICY = 'LOCAL pendant expiry follows the authored NPC or owner state'
PINGANYE = 20182667
FUZHAO = 20164150
SHEYUE = 20162610
WENXIN = 20162720
XIANGTA = 20164130
RUXI = 20164140
ZHUOJI = 20182822

# 原 mNpcProperty 接原 BuffLogicalWaiZhuang。照帘和鹊桥的非战斗模板未声明HP，
# 沿用普通离线服务NPC的1/1初始生命值。离线召唤物随原出生状态到期。
SOURCES = {
    20162010: ('照帘', '照帘', 90, (1, 1), 9, 3, ((20161002, 300020),), 175000,
               '72b2563aea7cda6f84365a09d5b62a48b9e539fb1e05167383cc298f431f02ab'),
    20182863: ('庆浮光', '圣诞树', 105, (1000, 1000), 14, 3, ((20186024, 400691),), 300000,
               'b5e799eb765e396ee236bc4ed04e2f01e5ec81e6d9275ccf9b4a05b8e2e12a37'),
    20201310: ('雪忆', '宫墙红梅', 90, (1000, 1000), 14, 3, ((20186091, 401438),), 299900,
               'ae83b1ef5f6964f1faf51c17fd5539175bced8f7adb8acbb6a334338d80dde4f'),
    PINGANYE: ('平安夜', '雪人', 90, (1000, 1000), 14, 3,
               ((20186001, 400493), (20186002, 400494), (20186003, 400495)), 299900,
               '3f451ebb29f0b0960774db26e07e853f5b35f0b5fa5ee653e48e9dfeff5d0bd0'),
    FUZHAO: ('浮照', '鹊桥', 90, (1, 1), 9, 3, ((20161051, 300099),), 35000,
             'c368540f25b56804bcd4d9ad3de8121eb036531a41f271a03f83b7b0f69faf00'),
    ZHUOJI: ('捉鸡', '昴日星君', 90, (1000, 1000), 14, 3, ((20186014, 400658),), 60000,
             'fe13eb73841e0070d09756cce6797f02ae2786b6ef0410f439aa137d63d8db66'),
}

# 原NPC均为90级、1000/1000、中立友好。存在作者时限的出生或角色状态时，
# 离线实体按最接近的对应时限回收，不从CallPendantMonster未知字段推导单位。
# NPC状态三元组依次为ID、毫秒、是否由实际召唤者施加。
INTERACTIVE = {
    SHEYUE: ('射月', 20161010, '人间大炮', 60000,
             ((400112, 57000, False), (400110, 0, False)),
             'a2c6235d35d87fb5e1c4b3839a78eb9ac40fd3abf534cd2fb2a49c427e51be65'),
    WENXIN: ('问心', 20161035, '占卜', 300000, ((300200, 299000, True),),
             '995b2fd9f65b91993a963a0b36e7c27da7d3c01dd7f2b1c1694c46217a11f336'),
    XIANGTA: ('享榻', 20161042, '卧榻', 300000, ((400261, 300000, False),),
              '78545c0b3287a30786b08ee729d417955f59f904c4390e56362c33c083798d74'),
    RUXI: ('入戏', 20161050, '戏台', 360000,
           ((400280, 360000, False), (400291, 300000, True)),
           'f362a4c8b035a9dccac2b823f73a3906784a5aba5e015f36bffb340bed3e0665'),
}
SPELLS = (*SOURCES, *INTERACTIVE)


@lru_cache(maxsize=len(SPELLS))
def material(spell):
    from literal_skill_books import material as books

    if spell in INTERACTIVE:
        name, tid, npc_name, lifetime, buffs, source_sha = INTERACTIVE[spell]
        rows = books()['rows']
        root = rows[spell]
        _verify(root, source_sha)
        if spell == RUXI:
            _verify(rows[20164151], '05a8fad718f2e0275b75b15370a5a4e4def3a199a83bfbdcb7e9de43ee29aa8a')
        template = dict(name=npc_name, level=90, hp=(1000, 1000), camp=14, nature=3,
                        buffs=tuple(bid for bid, _, _ in buffs),
                        buff_lifetimes={bid: ms for bid, ms, _ in buffs},
                        permanent_buffs={bid for bid, ms, _ in buffs if ms == 0},
                        owner_sources={bid for bid, _, is_owned in buffs if is_owned})
        return dict(root=root, name=name, parents=(tid,), children=(), lease_ms=lifetime, templates={tid: template},
                    remove_birth_on_leave=True, policy=INTERACTIVE_POLICY)
    name, npc_name, level, hp, camp, nature, births, lifetime, source_sha = SOURCES[spell]
    row = books()['rows'][spell]
    _verify(row, source_sha)
    # 昴日星君的出生标记为常驻，本地按根召唤的60秒配置回收实体。
    templates = {tid: dict(name=npc_name, level=level, hp=hp, camp=camp, nature=nature, buffs=(buff,))
                 for tid, buff in births}
    if spell == ZHUOJI:
        template, = templates.values()
        template['permanent_buffs'] = template['buffs']
    return dict(root=row, name=name, parents=tuple(tid for tid, _ in births), children=(), lease_ms=lifetime,
                templates=templates, remove_birth_on_leave=spell in (PINGANYE,FUZHAO,ZHUOJI),
                policy='LOCAL pendant expiry follows the root summon duration' if spell == ZHUOJI else POLICY)


def _verify(row, source_sha):
    graph = json.dumps({key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')},
                       sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(graph).hexdigest() != source_sha:
        raise ValueError('Original pendant spell changed: ' + str(row['id']))
