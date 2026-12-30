"""Write reviewable235-Boss presentation coverage, no native or save access."""
from pathlib import Path
import json,hashlib
from native_all_dungeon_content import content,supported_maps
from native_dungeon_presentations import plan
HERE=Path(__file__).resolve().parent

def main():
    maps=[];counts=dict(maps=0,bosses=0,original_cameras=0,offline_cameras=0,born_actors=0,born_steps=0)
    text=['Boss登场表现规则与覆盖清单（2026-11-01）','',
        '范围：全部65张话本地图/难度变体、235个当前离线首领战斗条目。',
        '有精确原始目标关联且函数安全的镜头，沿用原客户端函数；缺少证据时用明确标注的离线聚焦镜头。',
        '保留可证的原出生技能、出生延迟及内部表现；未恢复完整原服务端触发图和剪辑排程。',
        '父子技能的选择/先后与有界等待采用已标注的离线规则，不声称等同原服务器。',
        '不把原霸体、隐身、晕眩等出生Buff当动画补发，不猜测任意表情适配所有Boss模型。',
        '', '行为：同一角色/本次话本实例中，每位首领只演示一次；重复加载或死亡重试不重复演示。',
        '进入首领附近开始演示；期间暂停该首领攻击和受伤，结束后恢复。不会为了演示提升血量或攻击。',
        '原镜头可能暂时隐藏界面和限制部分操作，可按ESC跳过。镜头最多15秒，断开或丢失心跳亦会清理。',
        '退出、切图、死亡及播放失败会取消后续表现；通过原镜头收尾流程恢复视角和界面。',
        '完整出生步骤最多30秒，镜头与动作计时分开，不能为了镜头限时截掉后面的原动作。',
        '', '测试边界：自动测试验证协议、目标绑定、时序与清理，不代表235个模型都已人工观看。',
        '实机验证结果单独记录，不能把资源引用或发包成功写成动画已正常显示。','']
    for mid in sorted(supported_maps()):
        c=content(mid);plans=[];text.append(f"{mid} {c['name']}")
        for row in c['bosses']:
            p=plan(mid,row['boss_id']);plans.append(p);counts['bosses']+=1
            counts['original_cameras' if p['mode']=='original' else 'offline_cameras']+=1
            counts['born_actors']+=bool(p['born_steps']);counts['born_steps']+=len(p['born_steps'])
            label='原始镜头' if p['mode']=='original' else '离线聚焦镜头'
            birth='；原出生表现'+str(len(p['born_steps']))+'步' if p['born_steps'] else '；未证实专用出生动作'
            text.append(f"  {row['boss_id']}. {row['name']}：{label}{birth}；镜头{p['camera_duration']:g}秒，完整表现{p['hold_duration']:g}秒")
        maps.append(dict(map_id=mid,name=c['name'],plans=plans));counts['maps']+=1
    result=dict(schema='all-boss-presentation-coverage',version=1,summary=counts,maps=maps,
        manual_validation='pending actual client playback',original_server_trigger_restored=False,
        source_policy='offline-born-and-scoped-camera-v1')
    path=HERE/'static/dungeons/intro/all_boss_appearance_coverage.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    (HERE/'BOSS_APPEARANCES_OFFLINE_RULES_CURRENT.txt').write_text('\n'.join(text)+'\n',encoding='utf8')
    print(json.dumps(dict(**counts,sha256=hashlib.sha256(path.read_bytes()).hexdigest())))

if __name__=='__main__':main()
