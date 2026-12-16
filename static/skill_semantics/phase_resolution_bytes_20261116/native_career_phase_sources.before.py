"""Original unconditional Logic delegation for an already issued Entry leaf.

The existing damage catalog is the source of literal CastSkill edges. Keeping
those functions when overlaying a projected row avoids replacing Lingse's
17106001 -> 17106501 with an empty root. This adds no learned permission and
does not treat declared variant siblings as simultaneous hits.
"""
import copy,pickle
from collections import OrderedDict
from native_dungeon_damage import catalog_from_profile,_raw_node,_resolve


def _special_catalog(controller,row):
    from native_career_sister_combat import source_catalog
    sister=source_catalog(controller,row)
    if sister is not None:return sister
    from native_xueyi_guard_channel import source_catalog as guard_catalog
    guard=guard_catalog(controller,row)
    if guard is not None:return guard
    return None


def _node(controller,row):
    node=_raw_node(row)
    if node is None:raise ValueError('Issued career row prefix unavailable')
    support=row.get('_career_current_support_root')
    if support in(11151101,11150901,14122001,15310001,15311001,15322441,15322450,17110001,11010000,19030001,19300001,11127001,11144068,11144070):
        if (controller.profile.get('_description_semantics_enabled')is not True
            or controller.profile['id']!={11151101:12,11150901:12,14122001:4,15310001:2,15311001:2,15322441:2,15322450:2,17110001:5,11010000:6,19030001:8,19300001:8,11127001:10,11144068:11,11144070:11}[support]
            or row['id']!=(17110101 if support==17110001 else support)
            or support not in controller.profile.get('skills',())):
            raise ValueError('Current utility coefficient override outside exact current support source')
        node.update(has_logic=False,functions={})
        node['fields']=dict(m_eLifeDamageType=0,m_nLifeDamageValue=0,m_fLifeDamageFactor=0.,
            m_fLifeDamageParam=0.,m_fGongLiDamageFactor=0.)
    return node


def _overlay(data,node):
    if node['has_logic']:node['functions']=copy.deepcopy(data['nodes'].get(str(node['id']),{}).get('functions',{}))
    data['nodes'][str(node['id'])]=node
    leaves,notes=_resolve(node['id'],data,None,False)
    return data,tuple(leaf['skill_id']for leaf in leaves),tuple(notes)


def catalog(controller,row):
    special=_special_catalog(controller,row)
    if special is not None:return special
    return _overlay(catalog_from_profile(controller.profile),_node(controller,row))


def resolution(controller,row):
    # Authority-bearing sources are checked on every call, including cache hits.
    special=_special_catalog(controller,row)
    if special is not None:return special[1:]
    node=_node(controller,row);profile_key=pickle.dumps(controller.profile,protocol=5)
    cached=controller.__dict__.get('_career_damage_resolution_cache')
    if cached is None or cached[0]!=profile_key:
        cached=(profile_key,OrderedDict());controller._career_damage_resolution_cache=cached
    rows=cached[1];key=pickle.dumps(node,protocol=5)
    if key not in rows:
        _,leaves,notes=_overlay(catalog_from_profile(controller.profile),node)
        rows[key]=(leaves,notes)
        if len(rows)>128:rows.popitem(last=False)
    else:rows.move_to_end(key)
    return rows[key]


def can_damage(controller,row):return bool(resolution(controller,row)[0])


def coefficient_policy(row):
    current=row.get('_current_xueyi_description')
    if current:return dict(policy=current['policy'],source_leaf=current['source_leaf'],original_callback_restored=False)
    yihua=row.get('_yihua_description_numeric_source')
    if yihua:return dict(policy=yihua['policy'],source_root=yihua['root'],source_leaf=yihua['skill'],original_callback_restored=False)
    current=row.get('_current_conglong_source')
    if current and 'source_leaf'in current:return dict(policy=current['policy'],source_leaf=current['source_leaf'],original_callback_restored=False)
    for marker in('_local_conglong_missing_source','_local_xueyi_dash_source','_local_yihua_missing_source','_local_wanxiang_missing_source','_local_support_damage_source','_original_liuyun_numeric_source','_original_wanxiang_core_form','_original_wanxiang_attack_form'):
        captured=row.get(marker)
        if captured:return dict(policy=captured['policy'],source_leaf=captured.get('source_leaf',captured.get('coefficient_source_leaf')),original_callback_restored=False)
    basic=row.get('_local_basic_attack_damage')
    if basic:return basic.get('policy','LOCAL basic attack coefficient')
    peer=row.get('_local_career_damage_source')
    if peer:return dict(policy=peer.get('local_yihua_policy',peer.get('policy')),source_root=peer['root'],source_leaf=peer['skill'],original_callback_restored=False)
    current=row.get('_current_jifeng_description')
    if current:return dict(policy=current['policy'],source='current original description KNIFE3/.143',original_callback_restored=False)
    return 'original-row'


def caster(controller,caster,row):
    from dataclasses import replace
    data,leaves,notes=catalog(controller,row)
    return replace(caster,learned_skills=tuple(dict.fromkeys((*caster.learned_skills,row['id']))),
        skill_catalog=data),leaves,notes
