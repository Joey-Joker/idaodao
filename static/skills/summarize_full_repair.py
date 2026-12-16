"""Retain release evidence; no game control or role-save writes."""
from pathlib import Path
import hashlib,json,math,time
HERE=Path(__file__).resolve().parents[2]
TOKEN='d5b25e2b37fe497d9410e294a071417e'
def read(name):return json.loads((HERE/name).read_bytes())
def payload(row):
    v=row.get('event',{})
    return v.get('payload',v)
def samples(doc):return [v for r in doc['events']if(v:=payload(r)).get('kind')=='npc_player_sample']
motion=[]
for label,request in [('forward_roll','31202cd0f53a4b71b733c0fe7a6f3304'),('soar_stage2','83250150b5e54ea58a05dd887f6865a0'),
                      ('soar_stage5','8190443691a94eb6be5f34a5c5f300c1'),('backward_roll','da7a86d2fb544b37aa9d7e0adeecafae')]:
    name=f'static/skills/{TOKEN}_{request}_live.json';d=read(name);s=samples(d);xyz=[r['physical_position']for r in s]
    if len(xyz)<2:raise ValueError('Missing native physical samples')
    offset=d['source_offsets']['hook'][0]
    with (HERE/f'offline_sessions/{TOKEN}.hook.jsonl').open('rb')as stream:
        stream.seek(max(0,offset-65536));prior=stream.read(min(65536,offset)).splitlines()
    previous=[]
    for line in prior:
        try:v=json.loads(line).get('payload',{})
        except ValueError:continue
        if(v.get('kind')=='npc_player_sample'and v.get('actor')==str(d['actor'])and v.get('scene')==d['request']['scene']):previous.append(v)
    start=previous[-1]['physical_position']if previous else xyz[0]
    motion.append(dict(test=label,evidence=name,start=start,start_source='last native sample before dispatch log offset'if previous else'first post-dispatch native sample',end=xyz[-1],peak_z=max(p[2]for p in xyz),
        rise_cm=max(p[2]for p in xyz)-start[2],xy_distance_cm=math.dist(start[:2],xyz[-1][:2]),
        synthetic_c2s=d['synthetic_c2s'],keyboard_validation=d['keyboard_validation']))
combat_path=f'static/skills/{TOKEN}_dragon_entry_live.json';combat=read(combat_path)
hits=[payload(r)for r in combat['events']if payload(r).get('kind')=='dungeon_player_hit']
freeze=read('static/learning/skills_release_freeze.json')
bad=[n for n,h in freeze['sources'].items()if hashlib.sha256((HERE/n).read_bytes()).hexdigest()!=h]
if bad:raise ValueError('Source changed: '+repr(bad))
result=dict(schema='full-skills-release-evidence-v1',created=time.time(),session=TOKEN,
    source_manifest='static/learning/skills_release_freeze.json',source_sha256=hashlib.sha256((HERE/'static/learning/skills_release_freeze.json').read_bytes()).hexdigest(),
    source_count=len(freeze['sources']),compiled=freeze['compiled'],source_mismatches=bad,
    live_qa_runtime_freeze_sha256='f35fd9723b8ef90490ed8dbc4c557b968c1940153ba1a7e5269a86750dfcbfc4',
    post_live_focused_fixes=['scene-reset entry replay cache','QA flow selection avoids Entry seen cache',
        'terrain-blocked air marker cleanup preserves existing landing lease','instance return point prefers fresh owned physics'],
    motion=motion,combat=dict(evidence=combat_path,hits=hits,debug_positioning=combat['debug_positioning'],debug_defeat=combat['debug_defeat'],
        defeated=combat['instance_after_combat']['dead'],final_scene=combat['final_scene']),
    focused_regressions=dict(learning=93,skill_control=7,native_autoselect=5,entry_families=11,common_motion=7,entry_world=4,travel=10,instances=7,flow_cache=1),
    limits=['Synthetic normal C2S,not physical keyboard verification.','Live Boss QA used explicit original-ground positioning fixture,not normal traversal.',
        'Live damage and rewards use reconstructed offline rules; official full server is absent.',
        '217/227 source routing audit is not live rendering verification of every skill.'])
(HERE/'static/skills/full_repair_release_evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
text='''2026-11-02 技能修复交付记录

本轮范围：剩余78个技能入口、职业技能强化连招、轻功武学、通用武学，以及缺少主线任务时的学习补偿。已完成实现及自动回归。

已修复
1. 78入口按原职业/原技能资源接入普通施法、独立子阶段、资源消耗、冷却、伤害/治疗/支援状态；同一请求不重复结算。切图清理旧去重缓存和旧阶段授权，允许客户端重新使用施法序号。
2. 强化只作用于角色实际选中的强化及对应技能叶，连段/窗口按原可证参数接入，不覆盖快捷栏手动编辑。融合保留155级和本派已学条件，130级不直接赠送全部融合。
3. 130级角色按职业/来源/等级获得15项补充轻功及通用技能。缺失主线的学习门槛由明确离线补偿替代；没有伪造主线完成。等级、身份、书本及可证装备/PvP条件仍保留。
4. 翻滚保留原70内息、延迟与方向；打坐可切换和被动作取消；自绝按原3秒后死亡。上/下马保留真实坐骑装备检查。内息仅在在线、存活、场景有效时按原字面参数自然恢复。
5. 轻功支持原请求声明的蓄力段、真实升空和所属场景地面返回。失败地形路径清理本轮蓄力标记，保留已有有效升空租约。原本地预测跳跃不再补第二条路径。
6. 话本进入时优先用当前角色新鲜原生位置建立返回点，避免技能位移后旧缓存导致退出落到地图原点。

自动测试结果与边界
- 全14职业的78入口、217引用/227投递审计见 static/combat/entry_reconstruction_release_checklist.json；条件拒绝与被动/支援技能独立记录，不能全部算伤害技能。
- 本轮 Learning93、控制7、自动选角5、Entry11、Common运动7、公共怪物4、传送10、进出话本7及flow缓存1项检查通过。测试使用临时存档。
- 现有五毒yuan1实机：翻滚实际移动约300厘米；二段轻功实际升高约391厘米、五段约1667厘米，随后落地；打坐后可取消并翻滚。
- 实机普通17102001的一段对9406血谢晋造成2549伤害，后续17120001造成6857伤害并击杀，奖励正常结算。未修改Boss血量/攻防，没有调试击杀或注入奖励。
- 自动战斗使用临时定位将角色放到原生地面查询出的Boss位置，再走正常172施法流程。属于synthetic C2S自动测试，不是物理键盘、完整导航或全部技能模型逐项验证。未命中/距离拒绝与失败轮次均保留。
- 实机证据对应f35fd972版；之后四项收尾修复（切图去重、QA序号避让、失败升空清标记、返回点快照）以最终源码回归验证，不冒称整轮实机在最终源码上重跑。
- 临时QA选角授权交付前归档；普通启动恢复手动角色选择。禁止synthetic320进入：该旧测试曾崩溃，失败证据保留。

明确的离线重建差异
- 缺失完整官方服务端，伤害与部分Boss/技能调度仍为已授权离线规则，不能声称完整还原官方公式。
- 四项缺原轨迹职业位移采用向前300厘米；翻滚300厘米；Soar使用已证A/B偏移、参考速度650及独立1.2秒落地租约。原动态缩放/完整碰撞时序未完全还原。
- Ascend/Slide缺失语义采用独立标注的前300/上280厘米；Smash使用当前原生地面。轨迹终点不当真实坐标存档。
- 部分支援状态采用场景租约；神刀特定爆发10秒攻击+20%，万象特定支援8秒定力吸收至少20%，均不改基础面板/原零伤害系数。
- 无念仍需玩家目标，水云劲仍需水中及原比拼条件；这些不应对Boss无条件放行。尚未证实的内部17111101分支、部分唐门特殊类别触发不宣称全部原生条件闭合。

证据：static/skills/full_repair_release_evidence.json；真实报告与失败记录在 static/skills；源码编译与SHA见 static/learning/skills_release_freeze.json。最后普通启动与返回点恢复回执由 IDENTITY_SHARED_WINDOW_CURRENT.json 及对应会话记录保存。
'''
(HERE/'static/skills/SKILLS_REPAIR_RELEASE.txt').write_text(text,encoding='utf8')
(HERE/'SKILLS_FULL_REPAIR_20261102_CURRENT.txt').write_text(text,encoding='utf8')
water='''StatusWater只读镜像：当前已接入TerrainBridge并完成实机采样。
原生StatusWater枚举24，完整MainPlayer根+15A8；稳定空指针按原CPU语义为false。
原树查找规则、六个原代码guard、RID/actor/scene/map稳定性、64节点/16KiB边界保留。
不可读/变化/越界/超时返回unknown，不作false或满足条件处理；不调用会插入缺省键的原生getter。
当前单次20毫秒预算，500毫秒采样，同作用域age<=600毫秒。Frida适配器用Memory.queryProtection逐页检查可读权限，局部页缓存；只读，不改保护或调用原生函数。
历史4毫秒/Process.findRangeByAddress版本在实机超时，保留失败报告。当前d5会话所核688样本均known。
原生PE/CPU5项和纯Node13项覆盖指针来源、空树/未知、边界、树序/循环、代码/RID/快照变化等。原始proof历史说明不替代当前部署实现。
接口：__offlineStatusWaterReader.sample(io,moduleBaseBigInt,completeMainPlayerRootBigInt,expectedActorDecimalString)；io.read/readable/now；指针BigInt。
API参考：https://frida.re/docs/javascript-api/#memory
'''
(HERE/'static/learning/STATUS_WATER_READER.txt').write_text(water,encoding='utf8')
common=HERE/'static/learning/COMMON_SKILLS_CURRENT.txt'
old=common.read_text(encoding='utf8')
marker='\n2026-11-02 最终实机补充（以下更新优先于上文早期检查点）\n'
old=old.split(marker)[0]
common.write_text(old+marker+'''Root已接入Common物理运动；1101700原sequence_id可精确选择声明蓄力子段，旧sequence0采用独立离线窗口。
当前Soar原A/B升空端点已实测二/五段上升和落地；落地复用已接受Soar行为+原31垂直返回，旧1106000 carrier实测无效，已弃用。
落地租约1.2秒后查询新鲜地面，最大5秒/3次，角色/场景/死亡撤销，新升空替换；不追加资源消耗/伤害，不保存预测终点。
轻功失败路径清理新建11007/11008/11053及蓄力cursor，保留既有有效升空；地形阻挡仍拒绝，不穿地形。
Common运动7与Learning93回归通过；现有角色实机翻滚/二五段轻功/打坐取消结果见full_repair_release_evidence.json。
原始PvP/水中/装备条件保留；上文未证实的模型或所有UI键盘表现仍未自动升级为通过。\n''',encoding='utf8')
print(json.dumps(dict(evidence='static/skills/full_repair_release_evidence.json',source_sha256=result['source_sha256'],motion=motion,hits=hits),ensure_ascii=False))
