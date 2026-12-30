"""已验证机关的只读来袭来源；不授予选中、伤害或控制隐藏目标的权限。"""
from dataclasses import dataclass
import copy
from native_career_target_registry import bind as registry_bind,point
from native_dungeon_units import target

_SEAL=object()


@dataclass(frozen=True)
class Source:
    seal:object
    registry:object
    proposal:object
    actor:int
    node:object
    generation:int
    before:dict
    physical:tuple
    wire:tuple


def bind(registry,proposal):
    from native_dungeon_xingliujian_meteor import MeteorHit
    if type(proposal) is MeteorHit:
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('星流剑陨星绝杀须属于本人话本')
        proposal.validate()
        node = proposal.source
        return validate(Source(_SEAL, registry, proposal, node['actor'], node, id(node), copy.deepcopy(node),
                               point(proposal.origin), point(proposal.origin_wire)))
    from native_dungeon_xingliujian_shadow import ShadowHit
    from native_dungeon_lvxiangchuan import LvHit
    if type(proposal) is ShadowHit or type(proposal) is LvHit and proposal.uses_prop:
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('星流剑幻影或律总管机关来袭须属于本人话本')
        proposal.validate()
        node = proposal.source
        return validate(Source(_SEAL,registry,proposal,node['actor'],node,id(node),copy.deepcopy(node),
                               point(node['physical']),point(node['wire'])))
    from native_dungeon_huawuque_realm import RealmHit
    if type(proposal) is RealmHit:
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('无缺之境来袭须属于本人话本')
        proposal.validate()
        node = proposal.source
        result = Source(_SEAL,registry,proposal,node['actor'],node,id(node),copy.deepcopy(node),
                        point(node['physical']),point(node['wire']))
        return validate(result)
    from native_dungeon_yaoyue_resonance import CloneStrike
    if type(proposal) is CloneStrike:
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('分身来袭须来自当前话本的万寂希声分身')
        proposal.validate()
        node = proposal.source
        result = Source(_SEAL,registry,proposal,node['actor'],node,id(node),copy.deepcopy(node),
                        point(proposal.origin),point(proposal.origin_wire))
        validate(result)
        return result
    from native_dungeon_zhangjing import ZhangHit
    from native_dungeon_weiwuya import WeiHit
    if type(proposal) in (ZhangHit, WeiHit):
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('张菁或魏无牙来袭必须属于本人话本')
        proposal.validate()
        node = proposal.source
        result = Source(_SEAL,registry,proposal,node['actor'],node,id(node),copy.deepcopy(node),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result)
        return result
    from native_dungeon_wanchunliu import WanHit
    if type(proposal) is WanHit and proposal.kind in ('guizong','cup_absorb','cup_explode'):
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('万春流点名/药盅来源须属于本人话本')
        proposal.validate()
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result);return result
    from native_dungeon_jiangxiaoyu import JiangHit
    if type(proposal) is JiangHit and proposal.kind in ('drop','clone'):
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('江小鱼附属单位来源须属于本人话本')
        proposal.validate()
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result)
        return result
    from native_dungeon_yannantian import YanHit
    if type(proposal) is YanHit and proposal.kind=='sword':
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('燕南天剑来源须属于本人话本')
        proposal.validate()
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result)
        return result
    from native_dungeon_azhu_window import AzhuHit
    if type(proposal)is AzhuHit:
        proposal.validate();w=proposal.window
        if(not registry.private or registry.owner is not proposal.controller.r or registry.event_read is not proposal.view
           or w.read is not registry.event_read.window):raise ValueError('阿筑历史来源不属于本事件Registry')
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(proposal.source_view),proposal.physical,proposal.wire)
        validate(result);return result
    from native_dungeon_tujiaojiao import TuHit
    if type(proposal)is TuHit:
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('刺客来袭必须属于本人话本')
        proposal.validate()
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result);return result
    from native_dungeon_zhuque import ZhuHit
    if type(proposal)is ZhuHit and proposal.kind=='jump':
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('朱雀跳跃来袭须属于本人话本')
        proposal.validate()
        n=proposal.source
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),
            point(proposal.origin),point(proposal.origin_wire))
        validate(result);return result
    from native_dungeon_xuewumei import XueHit
    if type(proposal)is XueHit and proposal.channel=='p2'and (proposal.kind=='p2_ball'and not proposal.ordinary_skill or proposal.kind=='p2_blackhole'and proposal.ordinary_skill==235832):
        if not registry.private or registry.owner is not proposal.controller.r:
            raise ValueError('薛无眉飞球来袭须属于本人话本')
        proposal.validate()
        n=proposal.source
        from native_dungeon_units import position as npc_position
        physical,wire=npc_position(n,proposal.at)
        result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),point(physical),point(wire))
        validate(result);return result
    from native_dungeon_liyutang import LiyutangHit
    from native_dungeon_quwuyi import QuwuyiHit
    from native_dungeon_guibuyang import GuibuyangHit
    from native_dungeon_guibuyin import GuibuyinHit
    from native_dungeon_situyin import SituyinHit
    situyin=type(proposal)is SituyinHit and not proposal.ordinary_skill
    from native_dungeon_shichenzhou import ShichenzhouHit
    shichenzhou=type(proposal)is ShichenzhouHit and not proposal.ordinary_skill
    from native_dungeon_jiaowang import JiaowangHit
    jiaowang=type(proposal)is JiaowangHit and not proposal.ordinary_skill
    from native_dungeon_conglongyu import ConglongyuHit
    conglongyu=type(proposal)is ConglongyuHit and not proposal.ordinary_skill
    from native_dungeon_sisters import SistersHit
    sisters=type(proposal)is SistersHit and not proposal.ordinary_skill
    from native_dungeon_tangxuanling import TangxuanlingHit
    sweep=type(proposal)is TangxuanlingHit and proposal.kind=='sweep'and proposal.ordinary_skill==proposal.skill_id
    from native_dungeon_shenguhong import ShenguhongHit
    shenguhong=type(proposal)is ShenguhongHit and(not proposal.ordinary_skill or proposal.unblockable_basic_chain)
    from native_dungeon_conglonghuang import ConglonghuangHit
    conglonghuang=type(proposal)is ConglonghuangHit and not proposal.ordinary_skill
    guibuyin=type(proposal)is GuibuyinHit and not proposal.ordinary_skill
    liyutang=type(proposal)is LiyutangHit and proposal.kind in('bleed','teleport','bomb','flash')and not proposal.ordinary_skill
    quwuyi=type(proposal)is QuwuyiHit and not proposal.ordinary_skill
    trap=type(proposal)is GuibuyangHit and proposal.kind=='trap'and not proposal.ordinary_skill
    if(not(liyutang or quwuyi or trap or guibuyin or conglonghuang or shenguhong or situyin or shichenzhou or jiaowang or conglongyu or sisters or sweep)or not registry.private or proposal.controller.r is not registry.owner
       or not(trap or conglonghuang or sisters or sweep)and proposal.source is not registry.owner.boss):raise ValueError('当前话本机关来袭来源凭据必需')
    proposal.validate();n=proposal.source
    result=Source(_SEAL,registry,proposal,n['actor'],n,id(n),copy.deepcopy(n),point(n['physical']),point(n['wire']))
    validate(result);return result


def validate(source,*,registry=None,check_proposal=False):
    if type(source)is not Source or source.seal is not _SEAL:raise ValueError('只读话本来袭来源凭据必需')
    bound=source.registry;r=bound.owner
    current=registry_bind(r,bound.controller,dict(scope=bound.scope))
    if(current.scope!=bound.scope or current.service_ids!=bound.service_ids
       or registry is not None and(registry.owner is not r or registry.controller is not bound.controller
           or registry.scope!=bound.scope or registry.service_ids!=bound.service_ids)):
        raise ValueError('话本来袭来源场景已变化')
    p=source.proposal;n=target(r,source.actor)
    from native_dungeon_xingliujian_meteor import MeteorHit
    if type(p) is MeteorHit:
        c = p.controller
        if (c.issued is not p or r.document_mechanics is not c.owner or n is not r.boss
                or n is not p.source or n is not source.node or id(n) != source.generation
                or n != source.before or source.actor in current.service_ids
                or source.physical != p.origin or source.wire != p.origin_wire):
            raise ValueError('星流剑陨星绝杀的原单位或落点已变化')
        if check_proposal or p.receipt not in r.context['casts']:
            p.validate()
        return source
    from native_dungeon_xingliujian_shadow import ShadowHit
    from native_dungeon_lvxiangchuan import LvHit
    if type(p) is ShadowHit or type(p) is LvHit and p.uses_prop:
        if type(p) is ShadowHit:
            p.validate()
            selected = p.controller.break_target
        else:
            if p.controller.issued is not p or r.document_mechanics is not p.controller:
                raise ValueError('律总管机关来源已变更')
            if check_proposal or p.receipt not in r.context['casts']:
                p.validate()
            selected = None
        node = p.source
        if (n is not (node if node is selected else None) or node is not source.node
                or id(node) != source.generation or node != source.before or source.actor in current.service_ids
                or source.physical != point(node['physical']) or source.wire != point(node['wire'])):
            raise ValueError('星流剑幻影或律总管机关的原单位或位置已变化')
        return source
    from native_dungeon_huawuque_realm import RealmHit
    if type(p) is RealmHit:
        owner, node = p.controller, p.source
        if (owner.issued is not p or r.document_mechanics is not owner.m
                or n is not (node if node is r.boss else None) or node is not source.node or id(node) != source.generation
                or node != source.before or source.actor in current.service_ids
                or source.physical != point(node['physical']) or source.wire != point(node['wire'])):
            raise ValueError('无缺之境来袭的原单位或位置已变化')
        if check_proposal or p.receipt not in r.context['casts']:
            p.validate()
        return source
    from native_dungeon_yaoyue_resonance import CloneStrike
    if type(p) is CloneStrike:
        owner=p.controller
        node=owner.nodes.get(p.slot)
        if (owner.issued is not p or getattr(r.document_mechanics,'resonance',None) is not owner
                or n is not None or node is not source.node or id(node)!=source.generation
                or node!=source.before or source.actor in current.service_ids
                or source.physical!=point(node['physical']) or source.wire!=point(node['wire'])):
            raise ValueError('万寂希声只读分身身份或本次位置已经变化')
        if check_proposal or p.receipt not in r.context['casts']:
            p.validate()
        return source
    from native_dungeon_zhangjing import ZhangHit
    from native_dungeon_weiwuya import WeiHit
    if type(p) in (ZhangHit, WeiHit):
        mechanic = p.controller
        pending = mechanic.pending
        committed = (pending is not None and pending['hit'] is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        key = 'weiwuya' if type(p) is WeiHit else 'zhangjing'
        saved = pending['before'].travel['instance'][key] if committed else mechanic.saved
        if type(p) is WeiHit:
            owned = mechanic.owns(p,n,saved)
        elif p.kind=='charge':
            spec = saved['nodes']['horse']
            owned = (mechanic.nodes.get(source.actor) is n and spec['actor']==source.actor
                and saved['charge']['status']=='rushing' and saved['charge']['cycle']==p.cycle
                and n is not None and n['row']['template_id']==spec['template'])
        elif p.kind=='horse_fire':
            owned = mechanic.fire.trail.owns(n,saved.get('flow_fire'))
        elif p.kind=='chain_damage':
            owned = 'chain' in saved and mechanic.chain.owns(n,saved['chain']['event'])
        else:
            owned = p.kind in ('basic','fire_ring','quake_bind','quake') and n is mechanic.boss and n is r.boss
        if (n is None or n is not source.node or not owned or id(n)!=source.generation
                or r.document_mechanics is not mechanic or mechanic.issued is not p
                or source.actor in current.service_ids or p.source_actor!=source.actor
                or n.get('service',False) or (p.kind not in ('horse_fire','chain_damage','jade') and not n.get('enemy',True))
                or not n.get('visible',True)
                or saved['token']!=p.token or saved['round']!=p.round or saved['serial']!=p.serial
                or mechanic.saved['serial']!=p.serial+int(committed)
                or source.physical!=p.origin or source.wire!=p.origin_wire
                or not committed and n!=source.before):
            raise ValueError('张菁或魏无牙原来源身份、捕获位置或同Store回执变化')
        if check_proposal:
            p.validate()
        return source
    from native_dungeon_wanchunliu import WanHit
    if type(p) is WanHit and p.kind in ('guizong','cup_absorb','cup_explode'):
        m=p.controller;pending=m.pending
        committed=(pending is not None and pending['hit'] is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        saved=pending['before'].travel['instance']['wanchunliu'] if committed else m.saved
        if p.kind=='guizong':
            event_valid=saved['guizong']['due_ms'] is not None and p.origin==p.position
        else:
            spec=saved['nodes'][p.key]
            event_valid=(not spec['claimed'] and spec['kind']=='cup' and tuple(spec['position'])==p.origin
                and tuple(spec['wire'])==p.origin_wire and p.actors==(spec['actor'],))
        if (n is None or n is not source.node or n is not r.boss or n is not m.boss
                or id(n)!=source.generation or r.document_mechanics is not m or m.issued is not p
                or n.get('service',False) or not n.get('enemy',True) or not n.get('visible',True)
                or source.actor in current.service_ids or p.source_actor!=source.actor or n['hp'][0]<=0
                or saved['token']!=p.token or saved['round']!=p.round or saved['serial']!=p.serial
                or saved['phase']!='fight' or not event_valid
                or m.saved['serial']!=p.serial+int(committed)
                or source.physical!=p.origin or source.wire!=p.origin_wire
                or not committed and n!=source.before):
            raise ValueError('万春流点名/药盅来源身份、捕获位置或同Store回执变化')
        if check_proposal:p.validate()
        return source
    from native_dungeon_jiangxiaoyu import JiangHit, rules as jiang_rules
    if type(p) is JiangHit and p.kind in ('drop','clone'):
        m=p.controller
        pending=m.pending
        committed=(pending is not None and pending['hit'] is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        saved=pending['before'].travel['instance']['jiangxiaoyu'] if committed else m.saved
        spec=saved['nodes'][p.key]
        if (n is None or n is not source.node or id(n)!=source.generation or m.nodes.get(source.actor) is not n
                or r.document_mechanics is not m or m.issued is not p
                or m.token!=p.token or m.saved['round']!=p.round or m.saved['serial']!=p.serial+int(committed)
                or saved['phase']!=('final' if p.kind=='clone' else 'coffins') or spec['claimed'] or spec['actor']!=source.actor
                or spec['kind']!=p.kind or n['row']['template_id']!=spec['template'] or n['hp'][0]<=0
                or n['visible'] is not True or n['enemy']!=(p.kind=='clone') or n['service'] is not False
                or source.actor in current.service_ids or p.source_actor!=source.actor
                or point(spec['position'])!=source.physical or point(spec['wire'])!=source.wire
                or p.kind=='drop' and (point(n['physical'])!=source.physical or point(n['wire'])!=source.wire)
                or point(p.origin)!=source.physical or point(p.origin_wire)!=source.wire
                or not committed and n!=source.before):
            raise ValueError('江小鱼附属单位来源生命周期或锁定地形已变化')
        if check_proposal:
            p.validate()
        return source
    from native_dungeon_yannantian import YanHit, rules as yan_rules
    if type(p) is YanHit and p.kind=='sword':
        m=p.controller
        pending=m.pending
        committed=(pending is not None and pending['hit'] is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        saved=pending['before'].travel['instance']['yannantian'] if committed else m.saved
        spec=saved['nodes'][p.key]
        if (n is None or n is not source.node or id(n)!=source.generation or m.nodes.get(source.actor) is not n
                or r.document_mechanics is not m or m.issued is not p
                or m.token!=p.token or m.saved['round']!=p.round or m.saved['serial']!=p.serial+int(committed)
                or saved['phase']!='swords' or spec['claimed'] or spec['actor']!=source.actor
                or n['row']['template_id']!=yan_rules()['sword_template'] or n['hp'][0]<=0
                or n['visible'] is not True or n['enemy'] is not False or n['service'] is not False
                or source.actor in current.service_ids or p.source_actor!=source.actor
                or point(spec['position'])!=source.physical or point(spec['wire'])!=source.wire
                or point(n['physical'])!=source.physical or point(n['wire'])!=source.wire
                or point(p.origin)!=source.physical or point(p.origin_wire)!=source.wire
                or not committed and n!=source.before):
            raise ValueError('燕南天剑来源生命周期或锁定地形已变化')
        if check_proposal:
            p.validate()
        return source
    from native_dungeon_azhu_window import AzhuHit
    if type(p)is AzhuHit:
        p.validate();p.view.window.target(source.actor,n)
        from native_azhu_party_receiver import Receiver
        member_source=type(p.controller)is Receiver and n is p.controller.boss
        if member_source:p.controller.validate_source()
        if(n is not source.node or not member_source and n is not r.boss or id(n)!=source.generation or source.actor in current.service_ids
           or p.source_actor!=source.actor or p.view is not bound.event_read or source.before!=p.source_view
           or source.physical!=p.physical or source.wire!=p.wire):raise ValueError('阿筑原来源身份或历史视图被改变')
        return source
    from native_dungeon_tujiaojiao import TuHit, DAMAGE_SKILLS
    if type(p)is TuHit:
        m=p.controller
        pending=m.pending
        committed=(pending is not None and pending['hit']is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        saved=pending['before'].travel['instance']['tujiaojiao'] if committed else m.saved
        if p.kind=='ambush':
            spec=saved['nodes'][p.key]
            owned=(m.nodes.get(source.actor)is n and spec['actor']==source.actor
                and spec['status']=='warning' and spec['skill']==p.skill_id
                and spec['due_ms']==p.schedule_ms and spec['direction']==p.direction
                and tuple(spec['position'])==p.origin and tuple(spec['wire'])==p.origin_wire
                and n is not None and n['row']['template_id']==spec['template'])
        else:
            owned=n is m.boss and n is r.boss and (p.kind=='basic' or p.kind in DAMAGE_SKILLS)
        if(n is None or n is not source.node or not owned or id(n)!=source.generation
           or r.document_mechanics is not m or m.issued is not p
           or source.actor in current.service_ids or p.source_actor!=source.actor
           or n.get('service',False) or not n.get('enemy',True) or not n.get('visible',True)
           or saved['token']!=p.token or saved['round']!=p.round or saved['serial']!=p.serial
           or m.saved['serial']!=p.serial+int(committed)
           or source.physical!=p.origin or source.wire!=p.origin_wire
           or not committed and n!=source.before):
            raise ValueError('刺客原来源身份、捕获位置或同Store回执变化')
        if check_proposal:p.validate()
        return source
    from native_dungeon_zhuque import ZhuHit, rules as zhu_rules, resources as zhu_resources
    if type(p)is ZhuHit and p.kind=='jump':
        m=p.controller
        pending=m.pending
        committed=(pending is not None and pending['hit']is p and r.store.state is pending['draft']
            and r.context['casts'].count(p.receipt)==1)
        saved=pending['before'].travel['instance']['zhuque'] if committed else m.saved
        jump=saved['jump']
        if(n is None or n is not source.node or n is not r.boss or n is not m.boss
           or id(n)!=source.generation or r.document_mechanics is not m or m.issued is not p
           or source.actor in current.service_ids or p.source_actor!=source.actor
           or n['row']['template_id']!=zhu_resources()['bosses'][str(r.context['map_id'])]
           or n.get('service',False)or not n.get('enemy',True)
           or saved['token']!=p.token or saved['round']!=p.round or saved['serial']!=p.serial
           or m.saved['serial']!=p.serial+int(committed)
           or jump is None or p.index!=saved['jump_index'] or not 0<=p.index<3
           or p.schedule_ms!=jump['due_ms'] or p.skill_id!=zhu_rules()['jump_skills'][p.index]
           or p.direction!=jump['direction']+zhu_rules()['jump_heading_offsets'][p.index]
           or source.physical!=tuple(jump['points'][p.index]['position']) or source.physical!=p.origin
           or source.wire!=tuple(jump['points'][p.index]['wire']) or source.wire!=p.origin_wire
           or not committed and n!=source.before):
            raise ValueError('朱雀跳跃来源、地形落点或同Store回执已变化')
        if check_proposal:p.validate()
        return source
    from native_dungeon_xuewumei import XueHit
    if type(p)is XueHit and p.channel=='p2'and (p.kind=='p2_ball'and not p.ordinary_skill or p.kind=='p2_blackhole'and p.ordinary_skill==235832):
        m=p.controller
        value=m.saved['p2']
        pending=m.pending
        committed=(pending is not None and pending['hit']is p and r.store.state is pending['draft']
                   and r.context['casts'].count(p.receipt)==1)
        serial=p.serial+1 if committed else p.serial
        phase_ok=m.saved['phase']in('p2','closed')if committed else m.saved['phase']=='p2'
        status='missed'if committed else'flying'
        blackhole=p.kind=='p2_blackhole'
        from native_xuewumei_protection import source_record_valid
        record_valid=(source_record_valid(m.p2,p,committed)if blackhole else
            any(b['actor']==source.actor and b['status']==status for b in value['balls']))
        from native_dungeon_units import position as npc_position
        if(n is None or n is not source.node or id(n)!=source.generation or n!=source.before
           or r.document_mechanics is not m or m.nodes.get(source.actor)is not n
           or not phase_ok or m.saved['serial']!=serial
           or n['row']['template_id']!=(20252405 if blackhole else 20252422) or n['hp'][0]<=0
           or n['visible']is not True or n['enemy']is not False or n['service']is not False
           or source.actor in current.service_ids or p.source_actor!=source.actor
           or not record_valid
           or tuple(map(point,npc_position(n,p.at)))!=(source.physical,source.wire)):
            raise ValueError('薛无眉飞球来袭来源或原事件位置已变化')
        if check_proposal:p.validate()
        return source
    from native_dungeon_guibuyang import GuibuyangHit
    trap=type(p)is GuibuyangHit and p.kind=='trap'and not p.ordinary_skill
    from native_dungeon_conglonghuang import ConglonghuangHit
    conglonghuang=type(p)is ConglonghuangHit and not p.ordinary_skill
    from native_dungeon_tangxuanling import TangxuanlingHit
    sweep=type(p)is TangxuanlingHit and p.kind=='sweep'and p.ordinary_skill==p.skill_id
    owned=(p.controller.traps.get(source.actor)is n and n is not None and n['kind']=='trap'and n['visible']is True and n['service']is True and n['enemy']is False)if trap else((n is r.boss or conglonghuang and p.controller.nodes.get(source.actor)is n)and n is not None and not n.get('service',False)and n.get('enemy',True))
    from native_dungeon_jiaowang import JiaowangHit
    if type(p)is JiaowangHit and not p.ordinary_skill and p.controller.flight:
        owned=(n is r.boss and n is p.controller.boss and n is not None
            and not n.get('service',False) and p.controller.phase==1
            and p.controller.jobs.get(p.job_id,{}).get('kind')=='waterfall')
    if sweep:owned=(p.controller.nodes.get(source.actor)is n and n is not None and n['kind']=='vajra'and n['row']['template_id']==20185501 and n['visible']is True and n['service']is True and n['enemy']is False and n['counterable']is False)
    from native_dungeon_conglongyu import ConglongyuHit
    from native_dungeon_sisters import SistersHit
    if type(p)is SistersHit and not p.ordinary_skill:
        owned=(n is not None and not n.get('service',False)and (n is p.controller.boss or p.controller.nodes.get(source.actor)is n and n['kind']=='companion'))
    serial=p.controller.hazard_serial if type(p)in(ConglongyuHit,SistersHit)else p.controller.serial
    if(n is not source.node or not owned or id(n)!=source.generation or n!=source.before
       or source.actor in current.service_ids
       or n['hp'][0]<=0 or r.document_mechanics is not p.controller or serial!=p.serial
       or p.source_actor!=source.actor):raise ValueError('话本来袭来源生命周期或快照已变化')
    if check_proposal:p.validate()
    return source
