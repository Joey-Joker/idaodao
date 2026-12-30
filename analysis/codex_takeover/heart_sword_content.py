"""心剑原NPC与分级属性；波次、抽取及五项系数合成为明示离线规则。"""
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,random

MAPS={10190:500570,10191:500571,10192:500572,10193:500573}
SAVE_VERSION=247
SCALED=('nMAX_HP','nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX')
HERE=Path(__file__).resolve().parent
ARCHER=20187310
OFFLINE_ARCHER=20187317
ARCHER_SKILL=2018651001
ARCHER_DAMAGE=2018651002
MELEE=20187301
MELEE_SKILL=4330
COMMANDER=20187332
GUAI=20187327
GUAI_SKILL=3030
MARTIAL=20187323
MARTIAL_SKILL=78979
ELDER=20187321
ELDER_SKILL=84501
MARTIAL_CONTROLS=frozenset((78901,78902,78982,78983,78985,78986,78987,78989,78990,78991,78992,8107,8108,8109,8116,8117,8118))
GUARD_CONTROLS=MARTIAL_CONTROLS|{3034,4342,78023,78024,78025,78910,78916,78924,78925,78926,79503,79518,79505,79506,79507,79508,79513,79514,79516,79517,79521,79522,79525,79527,79528,79529,79531,79532,79533,79536,79540,79541,79543,79544,79545,79547,79548,79549,81054,81071,81072,81073,83301,83302,83303,83311,83312,84503,84504,84505,84506}

@lru_cache(maxsize=1)
def archer_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_archer.json').read_bytes())
    if d['schema']!='heart-sword-archer-source-v1' or d['npc_id']!=ARCHER:
        raise ValueError('心剑弓手资源版本不符')
    for source in (d['source'],d['ai']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑弓手原始资源已变化')
    return d

@lru_cache(maxsize=1)
def melee_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_melee.json').read_bytes())
    if d['schema']!='heart-sword-melee-source-v1' or d['npc_id']!=MELEE:
        raise ValueError('心剑刀盾兵资源版本不符')
    for source in (d['source'],d['ai']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑刀盾兵原始资源已变化')
    return d

@lru_cache(maxsize=1)
def commander_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_commander.json').read_bytes())
    if d['schema']!='heart-sword-commander-source-v1' or d['npc_id']!=COMMANDER:
        raise ValueError('心剑万夫长资源版本不符')
    for source in(d['source'],d['ai'],d['sequence_prefix']['source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑万夫长原始资源已变化')
    return d

@lru_cache(maxsize=1)
def commander_state_two_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261206/commander_state_two_source/state_two_source.json').read_bytes())
    commander=commander_resources();inputs=d['inputs']
    if (d['schema']!='heart-sword-commander-state-two-source-v1' or d['npc']!=COMMANDER
        or (inputs['logic']['path'],inputs['logic']['sha256'])!=(commander['source']['path'],commander['source']['sha256'])
        or (inputs['ai']['path'],inputs['ai']['sha256'])!=(commander['ai']['path'],commander['ai']['sha256'])):
        raise ValueError('心剑万夫长第二状态来源版本不符')
    behavior=inputs['behavior'];raw=(HERE/behavior['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=behavior['sha256']:
        raise ValueError('心剑万夫长第二状态动作资源已变化')
    for sid in ('83311','83312'):
        row=d['logical'][sid]
        if row!=commander['rows'][sid]:raise ValueError('心剑万夫长第二状态技能行变化')
        action=d['behaviors'][str(row['fields']['m_nBehaviorID'])]
        if hashlib.sha256(raw[action['offset']:action['end']]).hexdigest()!=action['row']['_serialized_sha256']:
            raise ValueError('心剑万夫长第二状态动作行变化')
    return d

@lru_cache(maxsize=1)
def commander_air_resources():
    root=HERE/'static/dungeons/heart_sword/repair_20261205/commander_motion_followup'
    data=json.loads((root/'motion_verified.json').read_bytes())
    source=data['sources']['SkillBehavior_TeamHB_CWC']
    raw=(root/'SkillBehavior_TeamHB_CWC.bin').read_bytes()
    if (data['schema']!='heart-sword-commander-motion-source-v1'
        or hashlib.sha256(raw).hexdigest()!=source['plaintext_sha256']
        or {sid:data['rows'][sid]['row']['_serialized_sha256']for sid in('83301','83302','83303')}!={
            '83301':'deb628295fa49acf4661ce238e90bdd55e99e9e20dabf2c178502b713570d4f3',
            '83302':'ee2418e230c9ef1eb9597c5734bf7879aa0c067cb44a0a057182e1afa8b03c37',
            '83303':'eee17683d38c57a06a0b131a534d4f2ce4dad8ccaadf2815261d05c245663c96'}):
        raise ValueError('心剑万夫长空中连招原动作资源变化')
    data['dash']=json.loads((root/'behavior_77040.json').read_bytes())
    if (data['dash']['mID']!=77040
        or data['dash']['_serialized_sha256']!='8dac44854d7a1cda45e0640937deee7bd340759a12837586c1f2ee6ae81ba9b4'):
        raise ValueError('心剑万夫长83299冲锋动作资源变化')
    return data


@lru_cache(maxsize=1)
def commander_air_chain_resources():
    path=HERE/'static/dungeons/heart_sword/repair_20261205/commander_air_followup/air_verified.json'
    data=json.loads(path.read_bytes())
    if data.get('schema')!='heart-sword-commander-air-source-v1':
        raise ValueError('心剑万夫长26261链资源版本不符')
    for table in ('MST_G_H','MST_B_D'):
        source=data['logical'][table]['source']
        raw=(HERE/data['logical'][table]['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['plaintext_sha256']:
            raise ValueError('心剑万夫长26261链逻辑资源已变化')
    source=data['behavior']['source']
    raw=(HERE/data['behavior']['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source['plaintext_sha256']:
        raise ValueError('心剑万夫长26261链动作资源已变化')
    buff,= (row for row in data['buffs']['target_rows']
        if row['fields']['dwBuffID']==2003)
    if (hashlib.sha256(bytes.fromhex(buff['raw_hex'])).hexdigest()!=buff['sha256']
        or (buff['fields']['Group'],buff['fields']['Level'],buff['fields']['MaxStack'],
            buff['fields']['bRemovable'],buff['fields']['Category1'],buff['fields']['Category2'],
            buff['fields']['Category3'],buff['fields']['Category4'])!=(2003,1,5,False,0,0,0,0)):
        raise ValueError('心剑万夫长Buff2003原始资源已变化')
    data['buff_2003']=buff['fields']
    return data

@lru_cache(maxsize=1)
def basic_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_basics.json').read_bytes())
    if d['schema']!='heart-sword-guard-basics-source-v1':
        raise ValueError('心剑心魔普攻资源版本不符')
    proof=d['behavior_proof']
    sources=[d['source'],proof,dict(path=proof['raw_path'],sha256=proof['raw_sha256']),
        *(row['definition']for row in d['bindings'].values())]
    for source in sources:
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑心魔普攻原始资源已变化')
    return d

@lru_cache(maxsize=1)
def basic_behaviors():
    return json.loads((HERE/basic_resources()['behavior_proof']['path']).read_bytes())['rows']

@lru_cache(maxsize=1)
def martial_extra_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_martial_extra.json').read_bytes())
    if d['schema']!='heart-sword-martial-extra-source-v1':
        raise ValueError('心剑苍梧精锐追加招式资源版本不符')
    sources=[d['logical_source'],d['behavior_source'],
        dict(path=d['hitup_projection']['source'],sha256=d['hitup_projection']['sha256']),
        *d['npc_sources'].values()]
    for source in sources:
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐追加招式原始资源已变化')
    return d

@lru_cache(maxsize=1)
def guard_79541_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_79541.json').read_bytes())
    if d['schema']!='heart-sword-guard-79541-source-v1' or (d['npc_id'],d['skill_id'])!=(20187331,79541):
        raise ValueError('心剑千夫长79541资源版本不符')
    for source in(d['npc_source'],d['logical_source'],d['behavior_source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑千夫长79541原始资源已变化')
    return d

@lru_cache(maxsize=1)
def chiliarch_leap_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261208/chiliarch_leap_source/source.json').read_bytes())
    if d['schema']!='heart-sword-chiliarch-leap-source-v1' or (d['npc'],d['skill'])!=(20187331,79538):
        raise ValueError('心剑千夫长79538资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑千夫长79538原始资源已变化')
    return d

@lru_cache(maxsize=1)
def ranged_strike_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_ranged_strike.json').read_bytes())
    if d['schema']!='heart-sword-ranged-strike-source-v1' or(d['npc'],d['skill'])!=(20187326,78902):
        raise ValueError('心剑苍梧精锐78902资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐78902原始资源已变化')
    return d

@lru_cache(maxsize=1)
def ranged_rush_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261208/ranged_rush_runtime/source.json').read_bytes())
    if d['schema']!='heart-sword-ranged-rush-source-v1' or(d['npc'],d['skill'])!=(20187326,78903):
        raise ValueError('心剑远程突进78903资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑远程突进78903原始资源已变化')
    return d

@lru_cache(maxsize=1)
def ranged_retreat_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261208/ranged_retreat_runtime/source.json').read_bytes())
    if d['schema']!='heart-sword-ranged-retreat-source-v1' or d['skill']!=78910:
        raise ValueError('心剑远程后跳78910资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑远程后跳78910原始资源已变化')
    return d

@lru_cache(maxsize=1)
def mst_mh_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261208/mst_mh_source/source.json').read_bytes())
    if d['schema']!='heart-sword-mst-mh-combo-source-v1':
        raise ValueError('心剑远程精锐跨表连招资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑远程精锐跨表连招原始资源已变化')
    return d


@lru_cache(maxsize=1)
def chiliarch_combos_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_chiliarch_combos.json').read_bytes())
    if d['schema']!='heart-sword-chiliarch-combos-source-v1' or d['npc']!=20187331:
        raise ValueError('心剑千夫长连招资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑千夫长连招原始资源已变化')
    return d

@lru_cache(maxsize=1)
def cavalry_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_cavalry.json').read_bytes())
    if d['schema']!='heart-sword-guard-cavalry-source-v1' or (d['npc_id'],d['skill_id'])!=(20187329,79536):
        raise ValueError('心剑苍梧轻骑79536资源版本不符')
    for source in(d['npc_source'],d['logical_source'],d['behavior_source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧轻骑79536原始资源已变化')
    return d

@lru_cache(maxsize=1)
def cangwu_elite_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_cangwu_elite.json').read_bytes())
    if d['schema']!='heart-sword-cangwu-elite-source-v1' or (d['npc_id'],d['skill_id'])!=(20187325,79522):
        raise ValueError('心剑苍梧精锐79522资源版本不符')
    for source in(d['npc_source'],d['logical_source'],d['behavior_source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐79522原始资源已变化')
    return d

@lru_cache(maxsize=2)
def cangwu_elite_combo_resources(root_id=79530):
    name={79530:'guard_cangwu_elite_combo.json',79526:'guard_cangwu_elite_chain.json'}[root_id]
    d=json.loads((HERE/'static/dungeons/heart_sword'/name).read_bytes())
    if d['schema']!='heart-sword-cangwu-elite-combo-source-v1' or (d['npc'],d['root'])!=(20187325,root_id):
        raise ValueError(f'心剑苍梧精锐{root_id}资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError(f'心剑苍梧精锐{root_id}原始资源已变化')
    return d

@lru_cache(maxsize=1)
def cangwu_elite_dash_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_cangwu_elite_dash.json').read_bytes())
    if d['schema']!='heart-sword-cangwu-elite-dash-source-v1' or (d['npc'],d['root'],d['child'])!=(20187325,79520,79521):
        raise ValueError('心剑苍梧精锐79520资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐79520原始资源已变化')
    return d

@lru_cache(maxsize=1)
def cangwu_type2_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/repair_20261208/cangwu_type2_offline/source.json').read_bytes())
    if d['schema']!='heart-sword-cangwu-elite-remaining-source-v1' or d['npc']!=20187325:
        raise ValueError('心剑苍梧精锐79523资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐79523原始资源已变化')
    return d

@lru_cache(maxsize=1)
def centurion_combo_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_centurion_combo.json').read_bytes())
    if d['schema']!='heart-sword-centurion-combo-source-v1' or (d['npc'],d['root'])!=(20187330,81070):
        raise ValueError('心剑百夫长81070资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑百夫长81070原始资源已变化')
    return d

@lru_cache(maxsize=1)
def centurion_strike_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_centurion_strike.json').read_bytes())
    if d['schema']!='heart-sword-centurion-strike-source-v1' or (d['npc'],d['skill'])!=(20187330,81054):
        raise ValueError('心剑百夫长81054资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑百夫长81054原始资源已变化')
    return d

@lru_cache(maxsize=1)
def centurion_ring_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_centurion_ring.json').read_bytes())
    if d['schema']!='heart-sword-centurion-ring-source-v1' or (d['npc'],d['root'])!=(20187330,78021):
        raise ValueError('心剑百夫长78021资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑百夫长78021原始资源已变化')
    return d

@lru_cache(maxsize=1)
def birth_bind_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_birth_bind.json').read_bytes())
    if d['schema']!='heart-sword-birth-bind-source-v1':
        raise ValueError('心剑出生定身资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑出生定身原始资源已变化')
    return d

@lru_cache(maxsize=1)
def birth_random_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_birth_random.json').read_bytes())
    if d['schema']!='heart-sword-birth-random-source-v1':
        raise ValueError('心剑出生随机标记资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑出生随机标记原始资源已变化')
    return d

@lru_cache(maxsize=1)
def birth_motion_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_birth_motion.json').read_bytes())
    if d['schema']!='heart-sword-birth-motion-offline-v1' or d['root_skill']!={'skill_id':61900,'children':[61901,61902]}:
        raise ValueError('心剑61900离线出生动作资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑61900出生动作来源变化')
    return d

@lru_cache(maxsize=1)
def cangwu_dash_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_cangwu_dash.json').read_bytes())
    if d['schema']!='heart-sword-cangwu-dash-v1' or d['npc_id']!=20187324:
        raise ValueError('心剑苍梧冲锋资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧冲锋原始资源已变化')
    return d


@lru_cache(maxsize=1)
def cangwu_special_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_cangwu_special.json').read_bytes())
    if d['schema']!='heart-sword-cangwu-special-v1' or d['npc_id']!=20187324:
        raise ValueError('心剑苍梧特殊动作资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧特殊动作原始资源已变化')
    return d

@lru_cache(maxsize=1)
def guai_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_guai.json').read_bytes())
    if d['schema']!='heart-sword-guai-source-v1' or d['npc_id']!=GUAI:
        raise ValueError('心剑潜堂精锐资源版本不符')
    for source in(d['source'],d['definition'],d['behavior']['source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑潜堂精锐原始资源已变化')
    return d

@lru_cache(maxsize=1)
def martial_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_martial.json').read_bytes())
    if d['schema']!='heart-sword-martial-source-v1' or d['npc_id']!=MARTIAL:
        raise ValueError('心剑苍梧精锐资源版本不符')
    for source in(d['source'],d['definition'],d['behavior']['source']):
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑苍梧精锐原始资源已变化')
    return d

@lru_cache(maxsize=1)
def shield_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_shield.json').read_bytes())
    if d['schema']!='heart-sword-guard-shield-source-v1' or d['npc']!=MELEE:
        raise ValueError('心剑刀盾兵完整动作资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑刀盾兵完整动作来源已变化')
    return d

@lru_cache(maxsize=1)
def elder_resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/guard_elder.json').read_bytes())
    if d['schema']!='heart-sword-elder-source-v1' or d['npc']!=ELDER:
        raise ValueError('心剑玄堂长老资源版本不符')
    for source in d['inputs'].values():
        if hashlib.sha256((HERE/source['path']).read_bytes()).hexdigest()!=source['sha256']:
            raise ValueError('心剑玄堂长老原始资源已变化')
    return d

@lru_cache(maxsize=1)
def damage_nodes():
    nodes={}
    from native_dungeon_heart_sword_jump import resources as jump_resources
    from native_dungeon_heart_sword_fire import resources as fire_resources
    from native_dungeon_heart_sword_blade import resources as blade_resources
    from native_dungeon_heart_sword_cangwu import resources as cangwu_resources
    jump=jump_resources()
    fire=fire_resources()
    blade=blade_resources()
    air=commander_air_chain_resources()
    for d in (archer_resources(),melee_resources(),commander_resources(),basic_resources(),guai_resources(),martial_resources(),
        dict(rows={sid:shield_resources()['logical'][sid]for sid in('4339','4341','4342')},
            source=dict(path=shield_resources()['inputs']['logical']['path'],
                sha256=shield_resources()['inputs']['logical']['compressed_sha256'])),
        dict(rows=air['logical']['MST_G_H']['rows'],
            source=dict(path=air['logical']['MST_G_H']['path'],
                sha256=air['logical']['MST_G_H']['source']['plaintext_sha256'])),
        dict(rows=air['logical']['MST_B_D']['rows'],
            source=dict(path=air['logical']['MST_B_D']['path'],
                sha256=air['logical']['MST_B_D']['source']['plaintext_sha256'])),
        dict(rows={'78901':martial_extra_resources()['logical']},source=martial_extra_resources()['logical_source']),
        dict(rows={'78902':ranged_strike_resources()['logical']},source=ranged_strike_resources()['inputs']['logical']),
        dict(rows={'78910':ranged_retreat_resources()['logical']},source=ranged_retreat_resources()['inputs']['logical_source']),
        dict(rows={'78903':ranged_rush_resources()['logical']},source=ranged_rush_resources()['inputs']['logical_source']),
        dict(rows=mst_mh_resources()['logical'],source=mst_mh_resources()['inputs']['logical']),
        dict(rows=mst_mh_resources()['roots'],source=mst_mh_resources()['inputs']['root_logical']),
        dict(rows={'79541':guard_79541_resources()['logical']},source=guard_79541_resources()['logical_source']),
        dict(rows=chiliarch_combos_resources()['logical'],source=chiliarch_combos_resources()['inputs']['logical']),
        dict(rows={'79538':chiliarch_leap_resources()['logical']},source=chiliarch_leap_resources()['inputs']['logical']),
        dict(rows={'79536':cavalry_resources()['logical']},source=cavalry_resources()['logical_source']),
        dict(rows={'79522':cangwu_elite_resources()['logical']},source=cangwu_elite_resources()['logical_source']),
        dict(rows=cangwu_elite_combo_resources()['logical'],source=cangwu_elite_combo_resources()['inputs']['logical_source']),
        dict(rows=cangwu_elite_combo_resources(79526)['logical'],source=cangwu_elite_combo_resources(79526)['inputs']['logical_source']),
        dict(rows=cangwu_elite_dash_resources()['logical'],source=cangwu_elite_dash_resources()['inputs']['logical_source']),
        dict(rows=cangwu_type2_resources()['logical'],source=cangwu_type2_resources()['inputs']['logical_source']),
        dict(rows=centurion_combo_resources()['logical'],source=centurion_combo_resources()['inputs']['logical']),
        dict(rows={'81054':centurion_strike_resources()['logical']},source=centurion_strike_resources()['inputs']['logical']),
        dict(rows=centurion_ring_resources()['logical'],source=centurion_ring_resources()['inputs']['logical']),
        dict(rows={'3034':jump['logical']},source=jump['inputs']['logic']),
        dict(rows={'78916':fire['logical']},source=fire['inputs']['logic']),
        dict(rows=blade['logical'],source=blade['inputs']['logic']),
        dict(rows=elder_resources()['logical'],source=elder_resources()['inputs']['logical']),
        dict(rows={sid:s['logical']for sid,s in cangwu_special_resources()['skills'].items()},
            source=cangwu_special_resources()['inputs']['logical']),
        dict(rows={sid:cangwu_resources()['logical'][sid]for sid in('79504','79505','79506','79507','79508','79512','79513','79514','79515','79516','79517')},
            source=cangwu_resources()['inputs']['logical'])):
        for key,row in d['rows'].items():
            f=row['fields']
            logic=f['LogicFunc']
            frames=[]
            if logic is not None:
                for frame in logic['frames']:
                    frames.append(dict(conditions=copy.deepcopy(frame['conditions']),operations=[
                        dict(function=op['operation_name'],operands=[dict(offset=8+16*i,value=a['value'])
                            for i,a in enumerate(op['arguments'])])for op in frame['operations']]))
            fixed=tuple(f['m_nCategory'+str(i)]for i in range(1,5))
            nodes[key]=dict(id=f['m_nSkillID'],fixed_categories=fixed,categories=(*fixed,*f['m_nCategoryArray']),fields={name:f[name]for name in
                ('m_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
                selection=dict(cooperatorType=f['m_eCooperatorType'],refPoint=f['m_eSelectRefPoint'],
                    method=f['m_eSelectMethod'],connectivity=f['m_eSelectConnectivity'],modelType=f['m_eSelectModelType'],
                    range=f['m_fSelectRange'],height=f['m_nSelectHeight'],identity=f['m_eSelectIdentity'],
                    distanceMin=f['m_nNeedsDistanceMin'],distanceMax=f['m_nNeedsDistanceMax']),
                declared_subskills=f['m_kSubSkillsArray'],cooldown=dict(length_ms=f['m_fCDLength']),cost_mp=f['m_nCostMP'],
                behavior_id=f['m_nBehaviorID'],has_logic=logic is not None,functions=dict(LogicFunc=dict(frames=frames)),
                source=d['source'])
    return nodes

@lru_cache(maxsize=1)
def resources():
    d=json.loads((HERE/'static/dungeons/heart_sword/resources.json').read_bytes())
    if d['schema']!='heart-sword-resources-v1':raise ValueError('心剑资源版本不符')
    raw=(HERE/d['template_source']).read_bytes()
    source=d['sources'][d['template_source']]
    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('心剑原属性表已变化')
    return d

@lru_cache(maxsize=1)
def panel():
    data=json.loads((HERE/'static/dungeons/heart_sword/panel.json').read_bytes())
    levels={int(mode):{int(n):row for n,row in group.items()} for mode,group in data['levels'].items()}
    routes={int(plane):row for plane,row in data['routes'].items()}
    return levels,routes

@lru_cache(maxsize=1)
def panel_maps():
    return {row['target']['map_id']:plane for plane,row in panel()[1].items()}

def validate(plan,context):
    d=resources();keys={'version','level','bosses','weather'};minimum=106
    mid=context['map_id'];plane=context['plane_id']
    if type(plan)is dict and 'tower' in plan:
        keys.add('tower');selection=plan['tower']
        if (type(selection)is not list or len(selection)!=2 or any(type(i)is not int for i in selection)
            or panel_maps().get(mid)!=plane):raise ValueError('无效心剑战境场地')
        mode,floor=selection;row=panel()[0].get(mode,{}).get(floor)
        if not row or plane not in row['planes']:raise ValueError('无效心剑战境层数')
        minimum=row['required']
    elif MAPS.get(mid)!=plane:raise ValueError('无效心剑地图')
    if (type(plan)is not dict or set(plan)!=keys
        or type(plan['version'])is not int or plan['version']!=1
        or type(plan['level'])is not int or not minimum<=plan['level']<=194):
        raise ValueError('无效心剑挑战计划')
    for key,pool in (('bosses',d['bosses']),('weather',[w['id']for w in d['weather']])):
        values=plan[key]
        if type(values)is not list or len(values)!=3 or any(type(v)is not int or v not in pool for v in values):
            raise ValueError('无效心剑'+key)
    if len(set(plan['bosses']))!=3:raise ValueError('心剑首领必须无放回抽取')
    if set(context)&{'mechanics','admission','drunk_visit','xiaoye_family','league_match','manor_match'}:
        raise ValueError('心剑挑战与其他位面凭据冲突')

def random_for(instance,tag):
    return random.Random(int.from_bytes(hashlib.sha256(f'heart-sword-v1:{instance}:{tag}'.encode()).digest(),'big'))

def plan(instance,level,*,minimum=106):
    d=resources();rng=random_for(instance,'plan')
    # 195级起部分原心魔气血系数超过原生有符号32位血池；统一上限194。
    return dict(version=1,level=max(minimum,min(194,level)),bosses=rng.sample(d['bosses'],3),
                weather=[rng.choice(d['weather'])['id']for _ in range(3)])

def compose(npc_id,level,stage,position):
    d=resources();source=d['npcs'][str(npc_id)];original=source['attributes']
    base=d['levels'][f'{original["nTmplID"]}:{level}']['attributes']
    attrs=dict(original);attrs.update(base)
    for key in SCALED:
        coefficient=Decimal(original.get(key,'-1'))
        if coefficient>=0:attrs[key]=int(Decimal(str(base[key]))*coefficient)
        if not 0<=attrs[key]<2**31:raise ValueError('心剑合成属性溢出')
    if attrs['nMAX_HP']<=0:raise ValueError('心剑合成气血必须为正')
    attrs.update(dwNpcID=npc_id,nLevel=level,nTmplID=0,nINIT_HP=attrs['nMAX_HP'])
    choices=attacks(npc_id)
    speed=int(attrs['nBattleSpeed'])
    if npc_id in (ARCHER,OFFLINE_ARCHER):speed=archer_resources()['ai']['battle_speed']
    elif npc_id==MELEE:speed=melee_resources()['ai']['battle_speed']
    return dict(boss_id=stage,template_id=npc_id,name=original['szName'],level=level,max_hp=attrs['nMAX_HP'],
        position=copy.deepcopy(position),skills=[a['skill_id']for a in choices],
        original_definition=dict(attributes=attrs),basic_attack_skill=choices[0]['skill_id'],
        battle_speed=speed)

def encounters(context):
    from native_dungeon_heart_sword_guide import guide_points
    p=context['heart_sword'];mid=context['map_id']
    points=guide_points(mid)
    return [compose(n,p['level'],stage,dict(map_id=mid,z=None,
        x=point['x'],y=point['y'],layer=point['layer']))
        for stage,(n,point) in enumerate(zip(p['bosses'],points[:3],strict=True),1)]

def wave(context,stage,index):
    d=resources();rng=random_for(context['id'],f'guards:{stage}:{index}')
    return rng.sample(d['guards'],d['local_rules']['waves'][index])

def _martial_sequence(d,root):
    f=d['rows'][str(root)]['fields'];stages=[]
    for sid in f['m_kSubSkillsArray']:
        leaf=d['rows'][str(sid)]['fields'];own=[];target=[];buffs=[];damage=[];warning=[];binding=0;hitup=None
        for element in d['behavior']['rows'][str(sid)]['row']['mBehaviorElements']:
            for role in('mAttackerInfos','mDefenderInfos'):
                if not element[role]:continue
                strike,=(s for s in element[role]if s['m_eStrikeType']==0)
                case,=strike['mBehaviorCases'];atom=case['mBehaviorAtom']
                curves=atom['m_vecCurveBeheaviorSet'];moves=atom['m_vecMoveBehaviorSet']
                if any(c['m_bDynamicCurve']or c['m_fHeight']or not c['mEnable']for c in curves):
                    raise ValueError('苍梧连招只接入原平地非动态曲线')
                if role=='mAttackerInfos':
                    if element['mElementUsage']!=2 and(curves or moves):raise ValueError('苍梧连招自身位移usage变化')
                    own.extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'])for c in curves)
                    own.extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fDis'])for c in moves)
                    for b in atom['m_vecBuffBehaviorSet']:
                        if b['m_nBuffID']!=1002 or b['m_fLeftTime']:raise ValueError('苍梧连招自身Buff变化')
                        binding=round(b['m_fTime']*1000)
                    warning.extend(copy.deepcopy(atom['m_vecShowAttackAreaSet']))
                else:
                    if element['mElementUsage']!=1:continue
                    target.extend(copy.deepcopy(curves));damage.extend(copy.deepcopy(atom['m_kDamageBehaviorSet']))
                    buffs.extend((b['m_nBuffID'],round(b['m_fTime']*1000))for b in atom['m_vecBuffBehaviorSet'])
                    if atom['m_vecHitUpBehaviorSet']:
                        hitup,=atom['m_vecHitUpBehaviorSet']
                        if hitup['m_nDecoratorID']!=1 or hitup['m_fDeltaFloatingTime']or hitup['m_fDeltaDistance']:
                            raise ValueError('苍梧连招HitUp零delta契约变化')
                        # 原decorator1的零delta基值；不声称原RealCurve最终时长。
                        buffs.extend(((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                            (1004,round(hitup['m_fFloatingTime']*1000))))
        if any(leaf[k]is not None for k in('NeedsStatusFunc','PreCastFunc','LogicFunc')):
            raise ValueError('苍梧连招逻辑门禁变化')
        stages.append(dict(skill_id=sid,behavior_id=leaf['m_nBehaviorID'],cast_ms=leaf['m_fCastLength'],
            minimum_range=leaf['m_nNeedsDistanceMin'],maximum_range=leaf['m_nNeedsDistanceMax'],
            target_height=leaf['m_nSelectHeight'],group_sn=leaf['m_nCastGroupSN'],group_param=leaf['m_fCastGroupParam'],
            shape=dict(modelType=leaf['m_eSelectModelType'],range=leaf['m_fSelectRange'],width=leaf['m_fSelectWide'],
                angle=leaf['m_fSelectAngle'],height=leaf['m_nSelectHeight'],distanceOffset=leaf['m_fSelectDistanceOffset'],
                directionOffset=leaf['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,
                self_motion=tuple(own),self_bind_ms=binding,target_curves=tuple(target),
                distance=hitup['m_fDistance']if hitup else sum(c['m_fLength']for c in target),buffs=tuple(buffs),
                hitup=copy.deepcopy(hitup),damage_atoms=tuple(damage),warnings=tuple(warning),
                policy='LOCAL original-time signed linear motion; terrain path; next child after commit and own motion end; one logical hit')) )
    return dict(skill_id=root,minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],cast_ms=0,
        launch=dict(stages=tuple(stages)),source_kind='original_TeamHB_CWC_group_LOCAL_motion_schedule',scope=d['local_rules'])


def _cangwu_elite_combo(root_id=79530):
    d=cangwu_elite_combo_resources(root_id);root=d['logical'][str(root_id)]['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        if sid==6460:continue
        f=d['logical'][str(sid)]['fields'];phases={1:[],2:[]};bindings=[];warnings=[]
        target_curves=[];target_buffs=[];hitups=[];damage=[]
        for element in d['behavior'][str(sid)]['row']['mBehaviorElements']:
            usage=element['mElementUsage']
            for role in('mAttackerInfos','mDefenderInfos'):
                for strike in element[role]:
                    if strike['m_eStrikeType']!=0:continue
                    for case in strike['mBehaviorCases']:
                        atom=case['mBehaviorAtom']
                        if role=='mAttackerInfos':
                            phases[usage].extend(dict(left=v['m_fLeftTime'],time=v['m_fTime'],length=v['m_fLength'],
                                height=v['m_fHeight'])for v in atom['m_vecCurveBeheaviorSet'])
                            phases[usage].extend(dict(left=v['m_fLeftTime'],time=v['m_fTime'],length=v['m_fDis'],height=0.)
                                for v in atom['m_vecMoveBehaviorSet'])
                            bindings.extend((usage,b)for b in atom['m_vecBuffBehaviorSet'])
                            warnings.extend(copy.deepcopy(atom['m_vecShowAttackAreaSet']))
                        elif usage==1:
                            target_curves.extend(copy.deepcopy(atom['m_vecCurveBeheaviorSet']))
                            target_buffs.extend(atom['m_vecBuffBehaviorSet']);hitups.extend(atom['m_vecHitUpBehaviorSet'])
                            damage.extend(copy.deepcopy(atom['m_kDamageBehaviorSet']))
        bind_usage,binding=bindings[0];usage=2 if phases[2]else 1;hitup=hitups[0]if hitups else None
        rule=dict(self_motion=tuple(phases[usage]),self_motion_usage=usage,motion_at_hit=usage==1,
            self_bind_ms=round(binding['m_fTime']*1000),self_bind_at_hit=bind_usage==1,
            cast_routine=3,hit_routine=256,target_curves=tuple(target_curves),
            distance=hitup['m_fDistance']if hitup else sum(v['m_fLength']for v in target_curves),
            hitup=copy.deepcopy(hitup),buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target_buffs),
            hitup_buffs=tuple((int(buff),duration)for buff,duration in d['hitup_projection']['buffs'].items())if hitup else(),
            damage_atoms=tuple(damage),warnings=tuple(warnings),policy=d['local_rules'])
        if phases[1]and phases[2]:rule['self_phases']={k:tuple(v)for k,v in phases.items()}
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    attack=dict(skill_id=root_id,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind=f'original_TeamHB_CWC_{root_id}_LOCAL_phase_rotation')
    if root_id==79526:attack['original_prefix']=copy.deepcopy(d['prefix'])
    return attack


def _ranged_strike():
    d=ranged_strike_resources();f=d['logical']['fields'];chant,impact=d['behavior']['row']['mBehaviorElements']
    own=chant['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    target=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    arc,=own['m_vecCurveBeheaviorSet'];buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
    hitup,=target['m_vecHitUpBehaviorSet']
    stage=dict(skill_id=78902,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
            angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
            directionOffset=f['m_fSelectDirectionOffset']),
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,self_bind_ms=buffs[1002],armor_ms=buffs[1023],
            self_motion=(dict(left=arc['m_fLeftTime'],time=arc['m_fTime'],length=arc['m_fLength']),),self_arc=copy.deepcopy(arc),
            target_curves=(),distance=hitup['m_fDistance'],hitup=copy.deepcopy(hitup),buffs=(),
            hitup_buffs=tuple((int(buff),ms)for buff,ms in d['hitup_projection']['buffs'].items()),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
            warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),policy=d['local_rules']))
    return dict(skill_id=78902,cast_ms=0,minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),
        source_kind='original_TeamHB_CWC_78902_LOCAL_rotation')


def _ranged_rush():
    d=ranged_rush_resources();f=d['logical']['fields'];own=d['own']
    buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
    motion=tuple(copy.deepcopy(d['rush_motion']))
    stage=dict(skill_id=78903,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],no_damage=True,
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        launch=dict(hit_routine=256,self_motion_usage=1,motion_at_hit=True,self_rush=True,self_motion=motion,
            self_bind_at_hit=True,self_bind_ms=buffs[1002],armor_at_hit=True,armor_id=1039,armor_ms=buffs[1039],
            target_curves=(),distance=0.,hitup=None,buffs=(),damage_atoms=(),warnings=(),policy=d['local_rules']))
    return dict(skill_id=78903,cast_ms=0,minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),
        source_kind='original_TeamHB_CWC_78903_LOCAL_heading_native_rush_profile')


def _ranged_retreat():
    d=ranged_retreat_resources();f=d['logical']['fields']
    own=d['branches']['mAttackerInfos']['0'];target=d['branches']['mDefenderInfos']['0']
    arc,=own['m_vecCurveBeheaviorSet'];buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
    # LOCAL只走当前strike0；原禁用曲线及其他strike完整保留在来源，不混入此路径。
    curves=tuple(copy.deepcopy(c)for c in target['m_vecCurveBeheaviorSet']if c['mEnable'])
    stage=dict(skill_id=78910,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
            angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
            directionOffset=f['m_fSelectDirectionOffset']),
        launch=dict(hit_routine=256,self_motion_usage=1,motion_at_hit=True,
            self_bind_ms=buffs[1002],self_bind_at_hit=True,armor_id=1039,armor_ms=buffs[1039],armor_at_hit=True,
            self_motion=(dict(left=arc['m_fLeftTime'],time=arc['m_fTime'],length=arc['m_fLength']),),self_arc=copy.deepcopy(arc),
            target_curves=curves,distance=sum(c['m_fLength']for c in curves),hitup=None,
            buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),warnings=(),policy=d['local_rules']))
    return dict(skill_id=78910,cast_ms=0,minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),
        source_kind='original_TeamHB_CWC_78910_LOCAL_strike0_rotation')


def _mst_mh_combo(root_id):
    d=mst_mh_resources();root=d['roots'][str(root_id)]['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];phases={1:[],2:[]};own_buffs={};curves=[];buffs=[];delayed=[];damage=[];warnings=[]
        for action in d['actions'][str(sid)]:
            if action['strike']!=0:continue
            events=action['events'];usage=action['usage']
            if action['role']=='mAttackerInfos':
                phases[usage].extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'],height=c['m_fHeight'])
                    for c in events.get('m_vecCurveBeheaviorSet',()))
                phases[usage].extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fDis'],height=0.)
                    for c in events.get('m_vecMoveBehaviorSet',()))
                own_buffs.update((b['m_nBuffID'],round(b['m_fTime']*1000))for b in events.get('m_vecBuffBehaviorSet',()))
                warnings.extend(copy.deepcopy(events.get('m_vecShowAttackAreaSet',())))
            elif usage==1:
                curves.extend(copy.deepcopy(events.get('m_vecCurveBeheaviorSet',())))
                damage.extend(copy.deepcopy(events.get('m_kDamageBehaviorSet',())))
                for b in events.get('m_vecBuffBehaviorSet',()):
                    duration=round(b['m_fTime']*1000)
                    if b['m_fLeftTime']:delayed.append((b['m_nBuffID'],b['m_fLeftTime'],duration))
                    else:buffs.append((b['m_nBuffID'],duration))
        usage=2 if phases[2]else 1 if phases[1]else 0;motion=phases.get(usage,[]);armor_id=1039 if 1039 in own_buffs else 1023
        rule=dict(cast_routine=3,hit_routine=256,self_motion_usage=usage,self_motion=tuple(motion),
            motion_at_hit=usage==1,self_bind_ms=own_buffs[1002],combo_ms=own_buffs[1024],
            armor_id=armor_id,armor_ms=own_buffs[armor_id],target_curves=tuple(curves),
            distance=sum(c['m_fLength']for c in curves),hitup=None,buffs=tuple(buffs),delayed_buffs=tuple(delayed),
            damage_atoms=tuple(damage),warnings=tuple(warnings),
            policy='LOCAL root reach at start, original leaf shape; one logical HP result per leaf, original client display ratios; signed motion and additive parabolic height; next leaf after own motion and commit; original group scheduling unresolved')
        if any(c['height']for c in motion):rule['self_phases']={k:tuple(v)for k,v in phases.items()}
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            # 根已接受；子行NeedsDistance原值保留，LOCAL命中只使用原形状。
            minimum_range=0,maximum_range=float('inf'),original_needs_distance=(f['m_nNeedsDistanceMin'],f['m_nNeedsDistanceMax']),
            cast_reach=dict(minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],target_height=root['m_nSelectHeight']),
            target_height=f['m_nSelectHeight'],group_id=f['m_nCastGroupID'],group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=root_id,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],group_id=root['m_nCastGroupID'],
        group_param=root['m_fCastGroupParam'],launch=dict(stages=tuple(stages)),source_kind='original_MST_MH_LOCAL_phase_rotation')


def _chiliarch_combo(root_id):
    d=chiliarch_combos_resources();root=d['logical'][str(root_id)]['fields'];stages=[]
    for sid in d['roots'][str(root_id)]:
        f=d['logical'][str(sid)]['fields'];chant,impact=d['behavior'][str(sid)]['row']['mBehaviorElements']
        own=chant['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        default=impact['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        target=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        usage=2 if own['m_vecCurveBeheaviorSet']or own['m_vecMoveBehaviorSet']else 1 if default['m_vecCurveBeheaviorSet']or default['m_vecMoveBehaviorSet']else 0
        motion=own if usage==2 else default;binding,=own['m_vecBuffBehaviorSet']
        projection=d['hitup_projection'].get(str(sid));hitup=None if projection is None else projection['input']
        projected=()if projection is None else tuple((int(buff),ms)for buff,ms in projection['buffs'].items())
        delayed=()if projection is None or not projection['delay']else tuple((buff,projection['delay'],ms)for buff,ms in projected)
        curves=tuple(copy.deepcopy(target['m_vecCurveBeheaviorSet']))
        rule=dict(cast_routine=3,hit_routine=256,self_motion_usage=usage,motion_at_hit=usage==1,
            self_motion=tuple(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'])for c in motion['m_vecCurveBeheaviorSet'])+
                tuple(dict(left=m['m_fLeftTime'],time=m['m_fTime'],length=m['m_fDis'])for m in motion['m_vecMoveBehaviorSet']),
            self_bind_ms=round(binding['m_fTime']*1000),target_curves=curves,hitup=copy.deepcopy(hitup),
            distance=hitup['m_fDistance']if hitup else sum(c['m_fLength']for c in curves),
            buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            hitup_buffs=()if delayed else projected,delayed_buffs=delayed,
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),
            policy=d['local_rules'])
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=root_id,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind=f'original_TeamHB_CWC_{root_id}_LOCAL_rotation')


def _centurion_combo():
    d=centurion_combo_resources();root=d['logical']['81070']['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];chant,impact=d['behavior'][str(sid)]['row']['mBehaviorElements']
        own=chant['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        target=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        hitup=target['m_vecHitUpBehaviorSet'][0]if target['m_vecHitUpBehaviorSet']else None
        binding,=own['m_vecBuffBehaviorSet']
        rule=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,
            self_motion=tuple(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'])for c in own['m_vecCurveBeheaviorSet']),
            self_bind_ms=round(binding['m_fTime']*1000),target_curves=(),
            distance=hitup['m_fDistance']if hitup else 0.,hitup=copy.deepcopy(hitup),
            hitup_buffs=tuple((int(buff),ms)for buff,ms in d['hitup_projection'][str(sid)]['buffs'].items())if hitup else(),
            buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
            warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),policy=d['local_rules'])
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=81070,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind='original_TeamHB_CWC_81070_LOCAL_rotation')


def _centurion_ring():
    d=centurion_ring_resources();root=d['logical']['78021']['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];element,=d['behavior'][str(sid)]['row']['mBehaviorElements']
        prefix=sid==78022
        own=element['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        target=None if prefix else element['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
        rule=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),
            self_bind_ms=round(own['m_vecBuffBehaviorSet'][0]['m_fTime']*1000)if prefix else 0,
            target_curves=(),distance=0.,hitup=None,hitup_buffs=(),
            buffs=()if prefix else tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=()if prefix else tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),policy=d['local_rules'])
        if prefix:rule['start_routine']=256
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],no_damage=prefix,
            hit_delay_ms=f['m_fCastGroupParam']if prefix else 0,next_delay_ms=0 if prefix else f['m_fCastGroupParam'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=None if prefix else dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=78021,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=2500,
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind='original_TeamHB_CWC_78021_LOCAL_ring_rotation')


def _centurion_strike():
    d=centurion_strike_resources();f=d['logical']['fields'];chant,impact=d['behavior']['row']['mBehaviorElements']
    own=chant['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    target=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    own_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
    curves=tuple(copy.deepcopy(target['m_vecCurveBeheaviorSet']))
    shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
        angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
        directionOffset=f['m_fSelectDirectionOffset'])
    stage=dict(skill_id=81054,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        shape=shape,launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,self_motion=(),
            self_bind_ms=own_buffs[1002],armor_id=1039,armor_ms=own_buffs[1039],
            target_curves=curves,distance=sum(c['m_fLength']for c in curves),hitup=None,
            buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
            warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),policy=d['local_rules']))
    return dict(skill_id=81054,behavior_id=f['m_nBehaviorID'],cast_ms=0,shape=shape,
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),source_kind='original_TeamHB_CWC_81054_LOCAL_rotation')


def _cangwu_elite_dash():
    d=cangwu_elite_dash_resources();root=d['logical']['79520']['fields'];leaf=d['logical']['79521']['fields']
    own=d['own'];dash=own['dash'];arc,=own['self_curves']
    target=d['behavior']['79521']['row']['mBehaviorElements'][0]['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    entry=dict(skill_id=79520,behavior_id=79520,cast_ms=0,no_damage=True,next_during_motion=True,
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],shape=None,launch=dict(start_routine=256,cast_routine=3,hit_routine=256,
            self_motion_usage=1,self_motion=(dict(left=arc['m_fLeftTime'],time=arc['m_fTime'],length=arc['m_fLength']),),
            self_arc=copy.deepcopy(arc),self_bind_ms=round(own['binding']['m_fTime']*1000),
            target_dash=dict(left=dash['m_fLeftTime'],time=dash['m_fTime'],standoff=dash['m_fDis']),
            distance=0.,target_curves=(),buffs=(),hitup=None,damage_atoms=(),policy=d['policy']))
    hit=dict(skill_id=79521,behavior_id=leaf['m_nBehaviorID'],cast_ms=leaf['m_fCastLength'],
        minimum_range=leaf['m_nNeedsDistanceMin'],maximum_range=leaf['m_nNeedsDistanceMax'],target_height=leaf['m_nSelectHeight'],
        shape=dict(modelType=leaf['m_eSelectModelType'],range=leaf['m_fSelectRange'],width=leaf['m_fSelectWide'],
            angle=leaf['m_fSelectAngle'],height=leaf['m_nSelectHeight'],distanceOffset=leaf['m_fSelectDistanceOffset'],
            directionOffset=leaf['m_fSelectDirectionOffset']),
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_bind_ms=0,
            target_curves=tuple(copy.deepcopy(target['m_vecCurveBeheaviorSet'])),
            distance=sum(c['m_fLength']for c in target['m_vecCurveBeheaviorSet']),hitup=None,
            buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),policy=d['policy']))
    return dict(skill_id=79520,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=(entry,hit)),
        source_kind='original_TeamHB_CWC_79520_delay0_LOCAL_overlap')


def _cangwu_elite_type2():
    d=cangwu_type2_resources();root=d['logical']['79523']['fields'];dash_stage=d['logical']['79524']['fields']
    hit_stage=d['logical']['79525']['fields'];motion=d['observations']['79524']['dash']
    binding=d['observations']['79524']['binding']
    if (root['m_kSubSkillsArray']!=[79524,79525] or motion['m_eType']!=2
        or motion['m_eTarget']!=1 or motion['m_eRefPosType']!=1):
        raise ValueError('心剑苍梧精锐79523原技能链变化')
    target=d['behavior']['79525']['row']['mBehaviorElements'][0]['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
    curves=tuple(copy.deepcopy(target['m_vecCurveBeheaviorSet']))
    buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet'])
    first=dict(skill_id=79524,behavior_id=dash_stage['m_nBehaviorID'],cast_ms=0,no_damage=True,
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],shape=None,launch=dict(start_routine=256,cast_routine=3,hit_routine=256,
            self_motion_usage=1,self_motion=(),self_bind_ms=round(binding['m_fTime']*1000),
            target_dash=dict(left=motion['m_fLeftTime'],time=motion['m_fTime'],standoff=200.,
                original_type=motion['m_eType'],policy='LOCAL type2/ref1 uses a frozen-heading 200cm endpoint proxy; native Dash consumes endpoint-derived distance, while its endpoint producer remains unresolved'),
            target_curves=(),distance=0.,buffs=(),damage_atoms=(),
            policy='LOCAL ground-checked approach; native type2 endpoint production, target/ref selection and final landing remain unresolved'))
    second=dict(skill_id=79525,behavior_id=hit_stage['m_nBehaviorID'],cast_ms=0,
        minimum_range=hit_stage['m_nNeedsDistanceMin'],maximum_range=hit_stage['m_nNeedsDistanceMax'],
        target_height=hit_stage['m_nSelectHeight'],
        shape=dict(modelType=hit_stage['m_eSelectModelType'],range=hit_stage['m_fSelectRange'],
            width=hit_stage['m_fSelectWide'],angle=hit_stage['m_fSelectAngle'],height=hit_stage['m_nSelectHeight'],
            distanceOffset=hit_stage['m_fSelectDistanceOffset'],directionOffset=hit_stage['m_fSelectDirectionOffset']),
        launch=dict(start_routine=256,cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_bind_ms=0,
            target_curves=curves,distance=sum(c['m_fLength']for c in curves),buffs=buffs,
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet']),),
            policy='LOCAL ordered child after verified ground path; original group scheduling and curve consumer remain unresolved'))
    return dict(skill_id=79523,behavior_id=root['m_nBehaviorID'],cast_ms=0,
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=(first,second)),
        source_kind='original_TeamHB_CWC_79523_type2_LOCAL_ground_checked_approach')


def _commander_air_stage(d,source,sid,ordinal):
    f=d['rows'][str(sid)]['fields'];behavior=source['rows'][str(sid)]['row']
    if (f['m_nSkillID']!=sid or f['m_eGroupType']!=11 or f['m_nCastGroupID']!=83300
        or f['m_nCastGroupSN']!=ordinal or f['NeedsStatusFunc']is not None
        or f['PreCastFunc']is not None or f['LogicFunc']is not None):
        raise ValueError('万夫长空中连招原技能契约变化')
    own_motion=[];target_curves=[];own_buffs=[];target_buffs=[];damage=[];hitups=[]
    for element in behavior['mBehaviorElements']:
        for role in ('mAttackerInfos','mDefenderInfos'):
            if role=='mDefenderInfos'and element['mElementUsage']!=1:continue
            for strike in element[role]:
                if strike['m_eStrikeType']!=0:continue
                for case in strike['mBehaviorCases']:
                    atom=case['mBehaviorAtom']
                    if role=='mAttackerInfos':
                        for curve in atom['m_vecCurveBeheaviorSet']:
                            if curve['m_bDynamicCurve']or not curve['mEnable']:
                                raise ValueError('万夫长空中连招自身曲线契约变化')
                            own_motion.append(dict(left=curve['m_fLeftTime'],time=curve['m_fTime'],
                                length=curve['m_fLength']))
                        own_motion.extend(dict(left=move['m_fLeftTime'],time=move['m_fTime'],length=move['m_fDis'])
                            for move in atom['m_vecMoveBehaviorSet'])
                        if atom['m_vecMove3DBehaviorSet']:
                            raise ValueError('万夫长空中连招出现未接入的3D位移')
                        own_buffs.extend(atom['m_vecBuffBehaviorSet'])
                    else:
                        target_curves.extend(copy.deepcopy(atom['m_vecCurveBeheaviorSet']))
                        target_buffs.extend(atom['m_vecBuffBehaviorSet'])
                        damage.extend(copy.deepcopy(atom['m_kDamageBehaviorSet']))
                        hitups.extend(atom['m_vecHitUpBehaviorSet'])
    self_bind,=(b for b in own_buffs if b['m_nBuffID']==1002)
    if len(own_buffs)!=1 or self_bind['m_fLeftTime']!=0:
        raise ValueError('万夫长空中连招自身定身契约变化')
    buffs=[(int(b['m_nBuffID']),round(b['m_fTime']*1000))for b in target_buffs];hitup_buffs=[]
    hitup=None
    if hitups:
        hitup,=hitups
        if hitup['m_nDecoratorID']!=1 or hitup['m_fDeltaFloatingTime']or hitup['m_fDeltaDistance']:
            raise ValueError('万夫长空中连招HitUp零delta契约变化')
        hitup_buffs.extend(((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
            (1004,round(hitup['m_fFloatingTime']*1000))))
    distance=hitup['m_fDistance']if hitup else sum(c['m_fLength']for c in target_curves)
    shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
        angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
        directionOffset=f['m_fSelectDirectionOffset'])
    launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1 if own_motion else 0,
        motion_at_hit=bool(own_motion),self_motion=tuple(own_motion),
        self_bind_ms=round(self_bind['m_fTime']*1000),target_curves=tuple(target_curves),distance=distance,
        buffs=tuple(buffs),hitup_buffs=tuple(hitup_buffs),hitup=copy.deepcopy(hitup),damage_atoms=tuple(damage),
        policy='LOCAL original action timing and terrain paths; HitUp uses zero-delta base control projection; native RealCurve final duration unresolved')
    return dict(skill_id=sid,damage_skill=sid,cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],stop_while_cast=bool(f['m_bStopWhileCast']),shape=shape,
        launch=launch)


def _commander_air_attack(d):
    source=commander_air_resources();root=d['rows']['83299']['fields'];container=d['rows']['83300']['fields']
    frames=root['LogicFunc']['frames']
    if (root['m_nBehaviorID']!=77040 or root['NeedsStatusFunc']is not None or root['PreCastFunc']is not None
        or len(frames)!=1 or frames[0]['conditions']
        or [op['operation_name']for op in frames[0]['operations']]!=['AddBuff','CastSkill']
        or container['m_kSubSkillsArray']!=[83301,83302,83303]):
        raise ValueError('万夫长83299原技能链契约变化')
    buff_args=[a['value']for a in frames[0]['operations'][0]['arguments']]
    cast_args=[a['value']for a in frames[0]['operations'][1]['arguments']]
    if (buff_args[:4]!=['EventSource','EventTarget','2200','3000']
        or cast_args[:4]!=['EventSource','EventTarget','83300','1500']):
        raise ValueError('万夫长83299定身或延迟施法契约变化')
    dash,=(dash for element in source['dash']['mBehaviorElements']
        for role in ('mAttackerInfos','mDefenderInfos')for strike in element[role]
        for case in strike['mBehaviorCases']for dash in case['mBehaviorAtom']['m_vecDashBehaviorSet'])
    if (dash['m_eTarget']!=1 or dash['m_eRefPosType']!=1 or dash['m_fDis']!=200
        or not dash['mEnable']):
        raise ValueError('万夫长83299原冲锋契约变化')
    scope='LOCAL 83299 applies original Buff2200 for 3000ms, then waits 1500ms; 77040 terrain path uses a 200cm target standoff because the original server landing rule is unresolved'
    entry=dict(skill_id=83299,damage_skill=83299,cast_ms=int(cast_args[3]),no_damage=True,
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],shape=None,launch=dict(cast_routine=3,hit_routine=256,
            self_motion_usage=0,self_motion=(),self_bind_ms=0,target_curves=(),distance=0.,
            buffs=(),hitup=None,damage_atoms=(),bind_ms=int(buff_args[3]),
            target_dash=dict(left=dash['m_fLeftTime'],time=dash['m_fTime'],standoff=dash['m_fDis']),policy=scope))
    stages=(entry,*(_commander_air_stage(d,source,sid,ordinal)
        for ordinal,sid in enumerate(container['m_kSubSkillsArray'],1)))
    return dict(skill_id=83299,minimum_range=root['m_nNeedsDistanceMin'],
        maximum_range=root['m_nNeedsDistanceMax'],target_height=root['m_nSelectHeight'],
        cooldown_ms=root['m_fCDLength'],cast_ms=0,launch=dict(stages=stages),
        source_kind='original_TeamHB_CWC_83299_LOCAL_target_standoff_sequence',scope=scope)


@lru_cache(maxsize=1)
def commander_air_chain_attack():
    data=commander_air_chain_resources()
    rows={**data['logical']['MST_G_H']['rows'],**data['logical']['MST_B_D']['rows']}
    f1=rows['26261']['fields'];f2=rows['26262']['fields'];f3=rows['24112']['fields']
    behavior=data['behavior']['rows']['26261']['row']
    own_motion=[]
    bind_ms=0
    for element in behavior['mBehaviorElements']:
        if element['mElementUsage']!=1:continue
        for strike in element['mAttackerInfos']:
            for case in strike['mBehaviorCases']:
                atom=case['mBehaviorAtom']
                own_motion.extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'])
                    for c in atom['m_vecCurveBeheaviorSet']if c['mEnable']and not c['m_bDynamicCurve']and not c['m_fHeight'])
                own_motion.extend(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fDis'])
                    for c in atom['m_vecDashBehaviorSet']if c['mEnable'])
                for buff in atom['m_vecBuffBehaviorSet']:
                    if buff['m_nBuffID']==1002:bind_ms=max(bind_ms,round(buff['m_fTime']*1000))
    if not own_motion or bind_ms!=3000:
        raise ValueError('万夫长26261原动作链契约变化')
    broad=dict(modelType=2,range=2000.,width=0.,angle=0.,height=2000,
        distanceOffset=0.,directionOffset=0.)
    impact=dict(modelType=f3['m_eSelectModelType'],range=f3['m_fSelectRange'],width=f3['m_fSelectWide'],
        angle=f3['m_fSelectAngle'],height=f3['m_nSelectHeight'],
        distanceOffset=f3['m_fSelectDistanceOffset'],directionOffset=f3['m_fSelectDirectionOffset'])
    stage1=dict(skill_id=26261,damage_skill=26261,behavior_id=f1['m_nBehaviorID'],cast_ms=f1['m_fCastLength'],
        no_damage=True,interrupt_target=True,minimum_range=f1['m_nNeedsDistanceMin'],maximum_range=f1['m_nNeedsDistanceMax'],
        target_height=f1['m_nSelectHeight'],shape=broad,next_delay_ms=300,stop_while_cast=True,
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,self_motion=tuple(own_motion),
            self_bind_ms=bind_ms,self_duration=max(c['left']+c['time']for c in own_motion),
            distance=0.,buffs=(),policy='LOCAL original 26261 caster motion; target motion is represented by the control transaction'))
    stage2=dict(skill_id=26262,damage_skill=26262,behavior_id=f2['m_nBehaviorID'],cast_ms=1,
        hit_delay_ms=935.593,next_delay_ms=164.407,minimum_range=f2['m_nNeedsDistanceMin'],
        maximum_range=f2['m_nNeedsDistanceMax'],target_height=f2['m_nSelectHeight'],shape=broad,
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_bind_ms=0,
            distance=0.,buffs=(),target_buffs=((2003,1200),),
            policy='LOCAL original 26262 damage timing, CastSkill24112 delay, and target Buff2003'))
    stage3=dict(skill_id=24112,damage_skill=24112,behavior_id=f3['m_nBehaviorID'],cast_ms=0,
        minimum_range=f3['m_nNeedsDistanceMin'],maximum_range=f3['m_nNeedsDistanceMax'],
        target_height=f3['m_nSelectHeight'],shape=impact,
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_bind_ms=0,
            distance=0.,buffs=(),policy='LOCAL original 24112 impact geometry'))
    return dict(skill_id=26261,behavior_id=f1['m_nBehaviorID'],minimum_range=f1['m_nNeedsDistanceMin'],
        maximum_range=f1['m_nNeedsDistanceMax'],target_height=f1['m_nSelectHeight'],
        cooldown_ms=f1['m_fCDLength'],cast_ms=f1['m_fCastLength'],stages=(stage1,stage2,stage3),
        launch=dict(stages=(stage1,stage2,stage3)),source_kind='original_MST_G_H_26261_26262_MST_B_D_24112_LOCAL_chain',
        scope=dict(logical='26261 CastSkill26262+InterruptSkill(EventTarget); 26262 CastSkill24112+AddBuff(EventTarget,2003,1200ms)',
            runtime='Target interruption occurs when 26261 is committed; Buff2003 follows the original 26262 cast start and expires after 1200ms'))


def _commander_state_two_attacks(d):
    source=commander_state_two_resources();attacks=[]
    for sid in (83311,83312):
        f=d['rows'][str(sid)]['fields'];behavior=source['behaviors'][str(f['m_nBehaviorID'])]['row']
        binding_ms=_ordinary_bind_ms(behavior,usage=2)
        impact,=(element for element in behavior['mBehaviorElements']if element['mElementUsage']==1)
        defender,=(strike for strike in impact['mDefenderInfos']if strike['m_eStrikeType']==0)
        case,=defender['mBehaviorCases'];atom=case['mBehaviorAtom'];hitup,=atom['m_vecHitUpBehaviorSet']
        if (behavior['mID']!=f['m_nBehaviorID'] or f['m_nSkillID']!=sid or f['m_fCastLength']!=1000
            or f['m_fCDLength']!=1500 or f['m_eSelectModelType']!=4 or f['m_fSelectRange']!=4000
            or f['m_fSelectWide']!=1200 or f['m_nSelectHeight']!=2200
            or hitup['mEnable']!=1 or hitup['m_nDecoratorID']!=1
            or hitup['m_fDeltaFloatingTime'] or hitup['m_fDeltaDistance']):
            raise ValueError('万夫长第二状态技能原始契约变化')
        stage=dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=min(f['m_nNeedsDistanceMax'],f['m_fSelectRange']),
            target_height=f['m_nSelectHeight'],stop_while_cast=bool(f['m_bStopWhileCast']),
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_bind_ms=binding_ms,
                distance=hitup['m_fDistance'],hitup=copy.deepcopy(hitup),
                hitup_buffs=((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                    (1004,round(hitup['m_fFloatingTime']*1000))),
                buffs=(),target_curves=(),damage_atoms=tuple(copy.deepcopy(atom['m_kDamageBehaviorSet'])),
                policy='LOCAL original cast, CHANT self binding, reach, rectangle, HitUp direction and zero-delta control buffs'))
        attacks.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],minimum_range=stage['minimum_range'],
            maximum_range=stage['maximum_range'],cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],
            stop_while_cast=bool(f['m_bStopWhileCast']),stages=(stage,),launch=dict(stages=(stage,)),
            source_kind='original_TeamHB_CWC_state_two_LOCAL_attack_rotation',
            scope='Original state predicate and type35 target filter remain unresolved'))
    return attacks


def _ordinary_bind_ms(row,usage=1):
    atom,=(case['mBehaviorAtom']for element in row['mBehaviorElements']if element['mElementUsage']==usage
        for strike in element['mAttackerInfos']if strike['m_eStrikeType']==0 for case in strike['mBehaviorCases'])
    buff,=atom['m_vecBuffBehaviorSet']
    return round(buff['m_fTime']*1000)


def _shield_special_attack():
    d=shield_resources();root=d['logical']['4339']['fields']
    warning=d['logical']['4341']['fields'];strike=d['logical']['4342']['fields']
    def case(sid,role):
        return next(c for c in d['behavior'][str(sid)]['cases']
            if(c['usage'],c['role'],c['strike'])==(1,role,0))['atoms']
    warn_own=case(4341,'mAttackerInfos');hit_own=case(4342,'mAttackerInfos')
    hit_target=case(4342,'mDefenderInfos')
    warning_area,=warn_own['m_vecShowAttackAreaSet']
    warn_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in warn_own['m_vecBuffBehaviorSet']}
    hit_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in hit_own['m_vecBuffBehaviorSet']}
    hitup,=hit_target['m_vecHitUpBehaviorSet']
    delayed=((1001,hitup['m_fLeftTime'],round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
        (1004,hitup['m_fLeftTime'],round(hitup['m_fFloatingTime']*1000)))
    motion=tuple(dict(left=c['m_fLeftTime'],time=c['m_fTime'],length=c['m_fLength'],height=c['m_fHeight'])
        for c in hit_own['m_vecCurveBeheaviorSet']if c['m_fLength']or c['m_fHeight'])
    warning_stage=dict(skill_id=4341,behavior_id=warning['m_nBehaviorID'],cast_ms=0,no_damage=True,
        next_delay_ms=round((warning_area['m_fLeftTime']+warning_area['m_fTime'])*1000),
        minimum_range=0,maximum_range=warning['m_fSelectRange'],target_height=warning['m_nSelectHeight'],
        shape=dict(modelType=warning['m_eSelectModelType'],range=warning['m_fSelectRange'],
            width=warning['m_fSelectWide'],angle=warning['m_fSelectAngle'],height=warning['m_nSelectHeight'],
            distanceOffset=warning['m_fSelectDistanceOffset'],directionOffset=warning['m_fSkillDirectionOffset']),
        cast_reach=dict(minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
            target_height=root['m_nSelectHeight']),
        launch=dict(start_routine=3,cast_routine=3,hit_routine=256,self_motion=(),
            self_bind_ms=warn_buffs[1002],armor_ms=warn_buffs[1023],
            self_evasion=dict(buff=2185,duration_ms=warn_buffs[2185],rate_add=.999),
            policy='LOCAL 4341警示后等待原警示延迟与持续时间；保留原1002/1023；将原2185 EvadeRate +999按本地千分率映射为evasion_rate +0.999'))
    hit_stage=dict(skill_id=4342,behavior_id=strike['m_nBehaviorID'],cast_ms=strike['m_fCastLength'],
        minimum_range=0,maximum_range=strike['m_fSelectRange'],target_height=strike['m_nSelectHeight'],
        shape=dict(modelType=strike['m_eSelectModelType'],range=strike['m_fSelectRange'],
            width=strike['m_fSelectWide'],angle=strike['m_fSelectAngle'],height=strike['m_nSelectHeight'],
            distanceOffset=strike['m_fSelectDistanceOffset'],directionOffset=strike['m_fSkillDirectionOffset']),
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,motion_at_hit=True,self_rush=True,
            self_bind_at_hit=True,self_bind_ms=hit_buffs[1002],armor_at_hit=True,armor_ms=hit_buffs[1023],
            combo_ms=hit_buffs[1024],self_motion=motion,
            target_curves=tuple(copy.deepcopy(hit_target.get('m_vecCurveBeheaviorSet',()))),
            distance=sum(c['m_fLength']for c in hit_target.get('m_vecCurveBeheaviorSet',()))+hitup['m_fDistance'],
            hitup=copy.deepcopy(hitup),buffs=(),delayed_buffs=delayed,
            policy='LOCAL原4342扇区命中；DEFAULT自身前移经地形校验；原HitUp击退路径与延迟控制Buff在命中提交后安装'))
    return dict(skill_id=4339,behavior_id=root['m_nBehaviorID'],
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],
        launch=dict(stages=(warning_stage,hit_stage)),
        source_kind='original_MST_J_L_4339_4341_4342_LOCAL_warning_schedule',
        scope='LOCAL近身优先4330，距离超过250cm或气血不高于35%优先4339；原AI条件302000、5000与特殊GCD未恢复；2185 EvadeRate使用本地千分率换算')


def _cangwu_special(d,sid):
    source=d['skills'][str(sid)];f=source['logical']['fields'];cases=source['behavior']['cases']
    own,=(c['case']['mBehaviorAtom']for c in cases if(c['usage'],c['role'],c['strike'])==(2,'mAttackerInfos',0))
    target,=(c['case']['mBehaviorAtom']for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mDefenderInfos',0))
    curve,=own['m_vecCurveBeheaviorSet'];binding,=own['m_vecBuffBehaviorSet']
    motion=[dict(left=curve['m_fLeftTime'],time=curve['m_fTime'],length=curve['m_fLength'])]
    motion.extend(dict(left=m['m_fLeftTime'],time=m['m_fTime'],length=m['m_fDis'])for m in own['m_vecMoveBehaviorSet'])
    receiving=copy.deepcopy(target['m_vecCurveBeheaviorSet'])
    rule=dict(self_motion=tuple(motion),self_motion_usage=2,self_bind_ms=round(binding['m_fTime']*1000),
        cast_routine=d['phase_mapping']['cast_routine'],hit_routine=d['phase_mapping']['hit_routine'],
        target_curves=tuple(receiving),distance=sum(c['m_fLength']for c in receiving),hitup=None,
        buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
        damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
        warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),policy=d['local_rules'])
    if curve['m_fHeight']:rule['self_arc']=copy.deepcopy(curve)
    stage=dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
        shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
            angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
            directionOffset=f['m_fSelectDirectionOffset']),launch=rule)
    return dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=0,
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
        launch=dict(stages=(stage,)),source_kind='original_TeamHB_CWC_cangwu_LOCAL_motion_schedule',scope=d['local_rules'])


def _elder_combo(d):
    root=d['logical']['84502']['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];cases=d['behavior'][str(f['m_nBehaviorID'])]['cases']
        own,=(c['atoms']for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mAttackerInfos',0))
        target,=(c['atoms']for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mDefenderInfos',0))
        binding,=own['m_vecBuffBehaviorSet'];curves=copy.deepcopy(target['m_vecCurveBeheaviorSet'])
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            # 原组叶NeedsDistance为0；LOCAL在根施距接受后，以各叶原扇形范围判命中。
            minimum_range=0,maximum_range=f['m_fSelectRange'],target_height=f['m_nSelectHeight'],
            original_needs_distance=(f['m_nNeedsDistanceMin'],f['m_nNeedsDistanceMax']),
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,motion_at_hit=True,self_bind_at_hit=True,
                self_bind_ms=round(binding['m_fTime']*1000),
                self_motion=tuple(dict(left=m['m_fLeftTime'],time=m['m_fTime'],length=m['m_fDis'])for m in own['m_vecMoveBehaviorSet']),
                target_curves=tuple(curves),distance=sum(c['m_fLength']for c in curves),hitup=None,
                buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target.get('m_vecBuffBehaviorSet',())),
                damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
                policy='LOCAL root cast range then original leaf shape; DEFAULT own signed Move/binding after hit or miss Store; '
                    'next child after own motion; original target Curve resource with shared ground endpoint; 1051 only StatusBind; one logical hit per leaf')))
    return dict(skill_id=84502,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind='original_TeamHB_QC_elder_combo_LOCAL_group_schedule')


def _chiliarch_leap():
    d=chiliarch_leap_resources();root=d['logical']['fields'];own=d['own']
    dash,=own['m_vecDashBehaviorSet'];curves=tuple(dict(left=c['m_fLeftTime'],time=c['m_fTime'],
        length=c['m_fLength'],height=c['m_fHeight'])for c in own['m_vecCurveBeheaviorSet'])
    binding,=own['m_vecBuffBehaviorSet']
    if ((root['m_nSkillID'],root['m_fCDLength'],root['m_nNeedsDistanceMin'],root['m_nNeedsDistanceMax'],
            root['m_nSelectHeight'],root['m_fLifeDamageFactor'],root['m_nLifeDamageValue'])
        !=(79538,15000,500,1800,200,0,0)
        or len(curves)!=3 or (dash['m_eType'],dash['m_eTarget'],dash['m_eRefPosType'])!=(0,1,1)
        or (binding['m_nBuffID'],round(binding['m_fTime']*1000))!=(1002,1800)):
        raise ValueError('心剑千夫长79538原动作契约变化')
    stage=dict(skill_id=79538,behavior_id=root['m_nBehaviorID'],cast_ms=0,no_damage=True,
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],launch=dict(start_routine=256,cast_routine=3,hit_routine=256,
            self_motion_usage=1,self_motion=(),self_phases={2:curves},self_bind_ms=round(binding['m_fTime']*1000),
            target_dash=dict(left=dash['m_fLeftTime'],time=dash['m_fTime'],standoff=80.,
                original_type=dash['m_eType'],compose_with_phases=True,
                policy='LOCAL frozen-heading type0 endpoint proxy; 80cm standoff, additive overlapping CCurve heights, terrain-checked path; native ref1 endpoint/arbitration unresolved')))
    return dict(skill_id=79538,behavior_id=root['m_nBehaviorID'],minimum_range=root['m_nNeedsDistanceMin'],
        maximum_range=root['m_nNeedsDistanceMax'],target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],
        launch=dict(stages=(stage,)),source_kind='original_TeamHB_CWC_79538_LOCAL_ground_checked_leap')


def attacks(npc_id):
    if npc_id==ELDER:
        d=elder_resources();f=d['logical'][str(ELDER_SKILL)]['fields']
        variants=[]
        cases=d['behavior']['89663']['cases']
        for strike in (0,1,2):
            damage_case=next(c for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mDefenderInfos',strike))
            own_case=next(c for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mAttackerInfos',strike))
            atoms=damage_case['atoms']['m_kDamageBehaviorSet'];stages=[];previous=0.
            for atom in atoms:
                at=atom['m_fLeftTime']*1000
                stages.append(dict(skill_id=ELDER_SKILL,cast_ms=at-previous,
                    damage_ratio=atom['m_fDamageRatio'],no_visual=True,local_strike=strike,
                    minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
                    target_height=f['m_nSelectHeight']))
                previous=at
            binding,=own_case['atoms']['m_vecBuffBehaviorSet']
            variants.append(dict(strike=strike,stages=tuple(stages),
                self_bind_ms=round(binding['m_fTime']*1000)))
        basic=dict(skill_id=ELDER_SKILL,behavior_id=f['m_nBehaviorID'],behavior_strike=0,
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            cast_ms=f['m_fCastLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
            self_bind_ms=_ordinary_bind_ms(d['behavior']['89663']['row']),precast_function_not_executed=True,
            source_kind='original_TeamHB_QC_basic_BHSL_default_strike',
            local_strikes=tuple(variants),
            scope='LOCAL deterministic 0/1/2 strike cycle; original damage ratios, hit delays, total damage and binding retained')
        f=d['logical']['84506']['fields'];cases=d['behavior'][str(f['m_nBehaviorID'])]['cases']
        own,=(c['atoms']for c in cases if(c['usage'],c['role'],c['strike'])==(2,'mAttackerInfos',0))
        target,=(c['atoms']for c in cases if(c['usage'],c['role'],c['strike'])==(1,'mDefenderInfos',0))
        own_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
        stage=dict(skill_id=84506,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,self_motion=(),
                self_bind_ms=own_buffs[1002],armor_ms=own_buffs[1023],distance=0,hitup=None,
                buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
                warnings=tuple(copy.deepcopy(own['m_vecShowAttackAreaSet'])),
                damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
                policy='LOCAL stationary windup and caster-centered geometry; one logical hit; original server targeting/schedule unresolved'))
        sword=dict(skill_id=84506,behavior_id=f['m_nBehaviorID'],cast_ms=0,
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
            launch=dict(stages=(stage,)),source_kind='original_TeamHB_QC_elder_sword_LOCAL_stationary_schedule')
        return [basic,sword,_elder_combo(d)]
    if npc_id==MARTIAL:
        d=martial_resources();f=d['rows'][str(MARTIAL_SKILL)]['fields']
        basic=dict(skill_id=MARTIAL_SKILL,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            cast_ms=f['m_fCastLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
            self_bind_ms=_ordinary_bind_ms(d['behavior']['row']),
            source_kind='original_TeamHB_CWC_npc_array_basic',
            precast_function_not_executed=f['PreCastFunc']is not None,
            scope=d['local_rules'])
        f=d['rows']['78980']['fields']
        element,=d['behavior']['rows']['78980']['row']['mBehaviorElements']
        strike,=element['mAttackerInfos'];case,=strike['mBehaviorCases']
        atom=case['mBehaviorAtom'];dash,=atom['m_vecDashBehaviorSet'];buff,=atom['m_vecBuffBehaviorSet']
        if (element['mElementUsage']!=1 or strike['m_eStrikeType']!=0
            or (dash['m_eType'],dash['m_eTarget'],dash['m_eRefPosType'])!=(0,1,1)
            or any(dash[k]for k in('m_fRotateAngle','m_bVertApproach','m_fVertToTarget','m_bIgnoreBlock'))
            or buff['m_nBuffID']!=1002 or element['mDefenderInfos']
            or f['LogicFunc']is not None or f['PreCastFunc']is not None):
            raise ValueError('苍梧精锐原冲锋契约变化')
        rush=dict(skill_id=78980,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            rush=dict(stop_distance=dash['m_fDis'],delay=dash['m_fLeftTime'],
                duration=dash['m_fTime'],bind_ms=round(buff['m_fTime']*1000)),
            source_kind='original_TeamHB_CWC_target_dash_LOCAL_ground_path',scope=d['local_rules'])
        f=d['rows']['78982']['fields']
        windup,impact=d['behavior']['rows']['78982']['row']['mBehaviorElements']
        buff,=windup['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']['m_vecBuffBehaviorSet']
        curve,=impact['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']['m_vecCurveBeheaviorSet']
        hitup,=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']['m_vecHitUpBehaviorSet']
        if (windup['mElementUsage']!=2 or impact['mElementUsage']!=1 or buff['m_nBuffID']!=1002
            or hitup['m_nDecoratorID']!=1 or curve['m_bDynamicCurve']or curve['m_fHeight']
            or any(f[k]is not None for k in ('NeedsStatusFunc','PreCastFunc','LogicFunc'))):
            raise ValueError('苍梧精锐原击飞契约变化')
        launch=dict(skill_id=78982,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],target_height=f['m_nSelectHeight'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,motion_at_hit=True,
                self_length=curve['m_fLength'],self_duration=curve['m_fTime'],
                self_bind_ms=round(buff['m_fTime']*1000),distance=hitup['m_fDistance'],
                height=hitup['m_fHeight'],floating=hitup['m_fFloatingTime'],falling=hitup['m_fFallingTime'],
                buffs=((1001,1890),(1004,900)),
                policy='LOCAL signed frozen heading; terrain-projected path; zero-delta buff durations'),
            source_kind='original_TeamHB_CWC_HitUp_LOCAL_motion_schedule',scope=d['local_rules'])
        f=d['rows']['78983']['fields']
        windup,impact=d['behavior']['rows']['78983']['row']['mBehaviorElements']
        own,=windup['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']['m_vecBuffBehaviorSet']
        attacker,=(s for s in impact['mAttackerInfos']if s['m_eStrikeType']==0)
        defender,=(s for s in impact['mDefenderInfos']if s['m_eStrikeType']==0)
        a,=attacker['mBehaviorCases'];b,=defender['mBehaviorCases']
        own_curves=a['mBehaviorAtom']['m_vecCurveBeheaviorSet'];curves=b['mBehaviorAtom']['m_vecCurveBeheaviorSet']
        buff,=b['mBehaviorAtom']['m_vecBuffBehaviorSet']
        if (windup['mElementUsage']!=2 or impact['mElementUsage']!=1
            or own['m_nBuffID']!=1002 or buff['m_nBuffID']!=1005
            or any(c['m_bDynamicCurve']or c['m_fHeight']or not c['mEnable']for c in own_curves+curves)
            or any(f[k]is not None for k in ('NeedsStatusFunc','PreCastFunc','LogicFunc'))):
            raise ValueError('苍梧精锐原双斩契约变化')
        sweep=dict(skill_id=78983,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],target_height=f['m_nSelectHeight'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,motion_at_hit=True,
                self_length=sum(c['m_fLength']for c in own_curves),
                self_duration=max(c['m_fLeftTime']+c['m_fTime']for c in own_curves),
                self_bind_ms=round(own['m_fTime']*1000),distance=sum(c['m_fLength']for c in curves),
                buffs=((1005,round(buff['m_fTime']*1000)),),
                self_curves=copy.deepcopy(own_curves),target_curves=copy.deepcopy(curves),
                damage_atoms=copy.deepcopy(b['mBehaviorAtom']['m_kDamageBehaviorSet']),
                policy='LOCAL summed curve lengths; frozen heading; terrain path; one logical damage commit'),
            source_kind='original_TeamHB_CWC_Curve_LOCAL_motion_schedule',scope=d['local_rules'])
        return [basic,rush,launch,sweep,*(_martial_sequence(d,root)for root in(78984,78988))]
    if npc_id==GUAI:
        d=guai_resources();f=d['rows'][str(GUAI_SKILL)]['fields']
        from native_dungeon_heart_sword_jump import attack as jump_attack
        return [dict(skill_id=GUAI_SKILL,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            cast_ms=f['m_fCastLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
            self_bind_ms=_ordinary_bind_ms(d['behavior']['row']),
            source_kind='original_MST_B_D_npc_array_basic',
            precast_function_not_executed=True,scope=d['local_rules']),jump_attack()]
    if npc_id==COMMANDER:
        d=commander_resources();choices=[]
        for sid in (83310,83350,83330,83320,83341,83299):
            row=d['rows'][str(sid)]
            f=row['fields'];sid=f['m_nSkillID']
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset'])
            option=dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],damage_skill=sid,
                minimum_range=f['m_nNeedsDistanceMin'],
                maximum_range=min(f['m_nNeedsDistanceMax'],f['m_fSelectRange']),
                original_maximum_range=f['m_nNeedsDistanceMax'],cooldown_ms=f['m_fCDLength'],
                cast_ms=f['m_fCastLength'],stop_while_cast=bool(f['m_bStopWhileCast']),shape=shape,
                source_kind='original_TeamHB_CWC_direct',precast_function_not_executed=True,scope=d['local_rules'])
            if sid in(83330,83320):
                stages=[]
                for ordinal,child in enumerate(f['m_kSubSkillsArray'],1):
                    prefix=sid==83320 and ordinal==1 and child==6460
                    leaf=(d['sequence_prefix']['row']if prefix else d['rows'][str(child)])['fields']
                    group=(0,1)if prefix else(sid,ordinal)
                    if (leaf['m_eGroupType']!=11 or (leaf['m_nCastGroupID'],leaf['m_nCastGroupSN'])!=group
                        or leaf['LogicFunc']is not None or leaf['PreCastFunc']is not None):
                        raise ValueError('万夫长连招原资源契约变化')
                    if prefix and (leaf['m_nSkillID']!=6460 or leaf['m_nBehaviorID']!=0 or leaf['m_fCastLength']!=0
                        or leaf['m_eLifeDamageType']!=0 or leaf['m_nLifeDamageValue']!=0
                        or leaf['m_fLifeDamageFactor']!=0 or leaf['NeedsStatusFunc']is not None):
                        raise ValueError('万夫长连招无伤害首段原资源契约变化')
                    stages.append(dict(skill_id=child,damage_skill=child,cast_ms=leaf['m_fCastLength'],
                        no_damage=prefix,no_visual=prefix,
                        minimum_range=leaf['m_nNeedsDistanceMin'],maximum_range=leaf['m_nNeedsDistanceMax'],
                        stop_while_cast=bool(leaf['m_bStopWhileCast']),
                        shape=dict(modelType=leaf['m_eSelectModelType'],range=leaf['m_fSelectRange'],
                            width=leaf['m_fSelectWide'],angle=leaf['m_fSelectAngle'],height=leaf['m_nSelectHeight'],
                            distanceOffset=leaf['m_fSelectDistanceOffset'],directionOffset=leaf['m_fSelectDirectionOffset'])))
                first=next(s for s in stages if not s['no_damage'])
                option.update(stages=tuple(stages),cast_ms=stages[0]['cast_ms'],shape=first['shape'],
                    maximum_range=min(option['maximum_range'],first['shape']['range']+first['shape']['distanceOffset']),
                    source_kind='original_TeamHB_CWC_numbered_sequence')
            if sid==83341:
                root_logic=f['LogicFunc']['frames'];next_logic=d['rows']['83342']['fields']['LogicFunc']['frames']
                if (len(root_logic)!=1 or root_logic[0]['conditions']or len(next_logic)!=1 or next_logic[0]['conditions']
                    or [op['operation_name']for op in root_logic[0]['operations']]!=['AddBuff','CastSkill']
                    or [op['operation_name']for op in next_logic[0]['operations']]!=['CastSkill']):
                    raise ValueError('万夫长定身链原资源契约变化')
                buff_args=[a['value']for a in root_logic[0]['operations'][0]['arguments']]
                first_cast=[a['value']for a in root_logic[0]['operations'][1]['arguments']]
                final_cast=[a['value']for a in next_logic[0]['operations'][0]['arguments']]
                if (buff_args[:3]!=['EventSource','EventTarget','2200']or first_cast[:3]!=['EventSource','EventTarget','83342']
                    or final_cast[:3]!=['EventSource','EventTarget','83343']):
                    raise ValueError('万夫长定身链原目标变化')
                stages=[]
                for child,delay in((83341,int(first_cast[3])),(83342,int(final_cast[3])),(83343,0)):
                    leaf=d['rows'][str(child)]['fields']
                    stages.append(dict(skill_id=child,damage_skill=child,cast_ms=delay,no_damage=child!=83343,
                        minimum_range=leaf['m_nNeedsDistanceMin'],maximum_range=leaf['m_nNeedsDistanceMax'],
                        stop_while_cast=bool(leaf['m_bStopWhileCast']),
                        shape=dict(modelType=leaf['m_eSelectModelType'],range=leaf['m_fSelectRange'],
                            width=leaf['m_fSelectWide'],angle=leaf['m_fSelectAngle'],height=leaf['m_nSelectHeight'],
                            distanceOffset=leaf['m_fSelectDistanceOffset'],directionOffset=leaf['m_fSelectDirectionOffset'])))
                option.update(stages=tuple(stages),cast_ms=stages[0]['cast_ms'],shape=stages[-1]['shape'],
                    maximum_range=min(f['m_nNeedsDistanceMax'],stages[-1]['shape']['range']),
                    bind_ms=int(buff_args[3]),source_kind='original_TeamHB_CWC_delayed_bind')
            if sid==83299:
                option.pop('shape')
                option.update(_commander_air_attack(d))
            choices.append(option)
        choices.extend(_commander_state_two_attacks(d))
        return choices
    if npc_id==MELEE:
        d=melee_resources();f=d['rows'][str(MELEE_SKILL)]['fields']
        basic=dict(skill_id=MELEE_SKILL,behavior_id=f['m_nBehaviorID'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            self_bind_ms=_ordinary_bind_ms(shield_resources()['behavior']['4330']['row']),source_kind='original_MST_J_L_direct',
            precast_function_not_executed=True,scope=d['local_rules'])
        return [basic,_shield_special_attack()]
    basics=basic_resources()
    if str(npc_id)in basics['bindings']:
        sid=basics['bindings'][str(npc_id)]['skill_id'];f=basics['rows'][str(sid)]['fields']
        option=dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],minimum_range=f['m_nNeedsDistanceMin'],
            maximum_range=f['m_nNeedsDistanceMax'],cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
            cast_ms=f['m_fCastLength'],stop_while_cast=bool(f['m_bStopWhileCast']),
            source_kind='original_TeamHB_CWC_npc_array_basic',
            precast_function_not_executed=f['PreCastFunc']is not None,scope=basics['local_rules'])
        behavior=basic_behaviors()[str(f['m_nBehaviorID'])]['row']
        if any(element['mElementUsage']==4 and element['mAttackerInfos']
            for element in behavior['mBehaviorElements']):
            option.update(self_bind_ms=_ordinary_bind_ms(behavior,usage=4),routine=0x111)
        else:
            option['self_bind_ms']=_ordinary_bind_ms(behavior)
        if f['m_eSelectModelType']==3:
            option['shape']=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset'])
        if npc_id==20187309:
            from native_dungeon_heart_sword_fire import attack as fire_attack
            return [option,fire_attack()]
        if npc_id==20187308:
            from native_dungeon_heart_sword_blade import attack as blade_attack
            return [option,blade_attack()]
        if npc_id in(20187326,20187328):
            d=martial_extra_resources();f=d['logical']['fields'];behavior=d['behavior']['row']
            windup,impact=behavior['mBehaviorElements']
            own=windup['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            defender=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            hitup,=defender['m_vecHitUpBehaviorSet']
            own_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_length=0.,
                self_bind_ms=own_buffs[1002],armor_ms=own_buffs[1023],
                distance=hitup['m_fDistance'],height=hitup['m_fHeight'],
                floating=hitup['m_fFloatingTime'],falling=hitup['m_fFallingTime'],
                hitup=copy.deepcopy(hitup),
                buffs=tuple((int(buff),duration)for buff,duration in d['hitup_projection']['zero_delta_buffs'].items()),
                damage_atoms=tuple(copy.deepcopy(defender['m_kDamageBehaviorSet']),),
                policy=d['local_rules'])
            attack=dict(skill_id=78901,behavior_id=f['m_nBehaviorID'],
                minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
                cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],target_height=f['m_nSelectHeight'],
                shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                    width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                    distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset']),
                launch=launch,source_kind='original_TeamHB_CWC_78901_HitUp_LOCAL_schedule')
            return ([option,attack,_ranged_strike(),_mst_mh_combo(78904),_mst_mh_combo(78911),_ranged_retreat(),_ranged_rush()]
                if npc_id==20187326 else[option,attack,_mst_mh_combo(78911),_ranged_retreat()])
        if npc_id==20187325:
            d=cangwu_elite_resources();f=d['logical']['fields'];windup,impact=d['behavior']['row']['mBehaviorElements']
            own=windup['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            target=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            curve,=own['m_vecCurveBeheaviorSet'];hitup,=target['m_vecHitUpBehaviorSet']
            stage=dict(skill_id=79522,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
                minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
                shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                    angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                    directionOffset=f['m_fSelectDirectionOffset']),
                launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,
                    self_motion=(dict(left=curve['m_fLeftTime'],time=curve['m_fTime'],length=curve['m_fLength']),),
                    self_bind_ms=_ordinary_bind_ms(d['behavior']['row'],usage=2),
                    distance=hitup['m_fDistance'],hitup=copy.deepcopy(hitup),
                    hitup_buffs=((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                        (1004,round(hitup['m_fFloatingTime']*1000))),buffs=(),
                    damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet']),),policy=d['local_rules']))
            attack=dict(skill_id=79522,behavior_id=f['m_nBehaviorID'],minimum_range=f['m_nNeedsDistanceMin'],
                maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
                cooldown_ms=f['m_fCDLength'],cast_ms=0,launch=dict(stages=(stage,)),
                source_kind='original_TeamHB_CWC_79522_LOCAL_rotation')
            return [option,attack,_cangwu_elite_combo(),_cangwu_elite_combo(79526),_cangwu_elite_dash(),_cangwu_elite_type2()]
        if npc_id==20187330:return [option,_centurion_combo(),_centurion_strike(),_centurion_ring()]
        if npc_id==20187329:
            d=cavalry_resources();f=d['logical']['fields'];behavior=d['behavior']['row']
            impact,=(e for e in behavior['mBehaviorElements']if e['mElementUsage']==1)
            caster,=(s for s in impact['mAttackerInfos']if s['m_eStrikeType']==0)
            defender,=(s for s in impact['mDefenderInfos']if s['m_eStrikeType']==0)
            caster_case,=caster['mBehaviorCases'];native_dash,=caster_case['mBehaviorAtom']['m_vecDashBehaviorSet']
            case,=defender['mBehaviorCases'];target=case['mBehaviorAtom'];hitup,=target['m_vecHitUpBehaviorSet']
            stage=dict(skill_id=79536,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
                minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
                shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                    angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                    directionOffset=f['m_fSelectDirectionOffset']),
                launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=1,
                    self_motion=(dict(left=native_dash['m_fLeftTime'],time=native_dash['m_fTime'],
                        length=native_dash['m_fDis']),),motion_at_hit=True,
                    self_bind_ms=_ordinary_bind_ms(behavior,usage=2),distance=hitup['m_fDistance'],hitup=copy.deepcopy(hitup),
                    hitup_buffs=((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                        (1004,round(hitup['m_fFloatingTime']*1000))),buffs=(),
                    damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet']),),
                    native_dash=copy.deepcopy(native_dash),policy=d['local_rules']))
            attack=dict(skill_id=79536,behavior_id=f['m_nBehaviorID'],minimum_range=f['m_nNeedsDistanceMin'],
                maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
                cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],
                stages=(stage,),launch=dict(stages=(stage,)),source_kind='original_TeamHB_CWC_79536_LOCAL_rotation')
            return [option,attack]
        if npc_id==20187331:
            d=guard_79541_resources();f=d['logical']['fields'];behavior=d['behavior']['row']
            windup,impact=behavior['mBehaviorElements']
            own=windup['mAttackerInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            defender=impact['mDefenderInfos'][0]['mBehaviorCases'][0]['mBehaviorAtom']
            curve,=defender['m_vecCurveBeheaviorSet']
            own_buffs={b['m_nBuffID']:round(b['m_fTime']*1000)for b in own['m_vecBuffBehaviorSet']}
            launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=0,self_motion=(),self_length=0.,
                self_bind_ms=own_buffs[1002],distance=curve['m_fLength'],height=curve['m_fHeight'],hitup=None,
                target_curves=(copy.deepcopy(curve),),
                buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in defender['m_vecBuffBehaviorSet']),
                damage_atoms=tuple(copy.deepcopy(defender['m_kDamageBehaviorSet']),),
                policy=d['local_rules'],buff_slots={1001:'knockdown',1005:'suppression'})
            attack=dict(skill_id=79541,behavior_id=f['m_nBehaviorID'],
                minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
                cooldown_ms=f['m_fCDLength'],cast_ms=f['m_fCastLength'],target_height=f['m_nSelectHeight'],
                shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],
                    width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],
                    distanceOffset=f['m_fSelectDistanceOffset'],directionOffset=f['m_fSelectDirectionOffset']),
                launch=launch,source_kind='original_TeamHB_CWC_79541_Curve_LOCAL_ground_projection')
            return [option,_chiliarch_leap(),attack,*(_chiliarch_combo(root)for root in(79540,79542,79546))]
        if npc_id==20187324:
            from native_dungeon_heart_sword_cangwu import attack as cangwu_combo,chain_attack
            d=cangwu_dash_resources();f=d['logical']['fields']
            element,=d['behavior']['row']['mBehaviorElements']
            strike,=element['mAttackerInfos'];case,=strike['mBehaviorCases']
            dash,=case['mBehaviorAtom']['m_vecDashBehaviorSet']
            return [option,dict(skill_id=f['m_nSkillID'],behavior_id=f['m_nBehaviorID'],
                minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
                cooldown_ms=f['m_fCDLength'],target_height=f['m_nSelectHeight'],
                rush=dict(stop_distance=dash['m_fDis'],delay=dash['m_fLeftTime'],
                    duration=dash['m_fTime'],bind_ms=_ordinary_bind_ms(d['behavior']['row'])),
                source_kind='original_TeamHB_CWC_79501_target_dash_LOCAL_ground_path',scope=d['local_rules']),
                *(_cangwu_special(cangwu_special_resources(),sid)for sid in(79503,79518)),cangwu_combo(),chain_attack(),cangwu_combo(79515)]
        return [option]
    if npc_id not in (ARCHER,OFFLINE_ARCHER):return copy.deepcopy(resources()['npcs'][str(npc_id)]['attacks'])
    d=archer_resources();root=d['rows'][str(ARCHER_SKILL)]['fields'];leaf=d['rows'][str(ARCHER_DAMAGE)]['fields']
    attack=dict(skill_id=ARCHER_SKILL,behavior_id=root['m_nBehaviorID'],
        minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        cooldown_ms=root['m_fCDLength'],cast_ms=leaf['m_fCastLength'],damage_skill=ARCHER_DAMAGE,
        radius=leaf['m_fSelectRange'],height=leaf['m_nSelectHeight'],
        source_kind='original_XJZJ_unconditional_CastSkill',targeting_policy=d['local_rules'])
    if npc_id==OFFLINE_ARCHER:
        attack.update(source_kind='offline_same_template_ranged_basic',
            targeting_policy='LOCAL reuse of NPC 20187310 same-template ranged skill values; stationary 3200 ms windup, 10000 ms cooldown, player-position locked 400 cm circle and 2200 cm height; no original NPC 20187317 skill assignment claimed')
    return [attack]
