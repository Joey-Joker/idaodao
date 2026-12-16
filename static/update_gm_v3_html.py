"""Apply the GM v3 presentation once to the deployed page."""
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'gm_panel.html'
s=p.read_text(encoding='utf8')
for old,new in [
 ('GAME MASTER · v2','GAME MASTER · v3'),
 ('等级变更等待游戏退出后执行，下次进入生效。','在线改级即时同步；离线改级下次进入生效。'),
 ('<option value="usable">恢复药品</option>','<option value="usable">恢复药品</option><option value="xinfa">心法</option><option value="jingmai">砭石与石母</option><option value="lingshi">灵势材料</option><option value="jingwei">经纬棋子</option><option value="longzhu">珑铸材料</option><option value="bag">扩展背包</option><option value="identity">身份工具与补给</option>'),
 ('游戏运行时只排队，不强制退出。正常关闭游戏后写入，下次进入生效。','在线角色立即更新；离线角色保存后于下次进入生效。'),
 ('<div class="help">在线角色立即更新；离线角色保存后于下次进入生效。</div>','<div class="help" id="level-mode">在线角色立即更新；离线角色保存后于下次进入生效。</div>'),
 ('<button id="restore-career" data-v2>职业资源</button>','<button id="restore-career" data-v2>职业资源</button><button id="restore-kill-intent" data-v3>补满杀意</button>'),
 ('等级变更必须等游戏退出后执行。','在线改级同步人物面板与资源上限，离线改级下次进入生效。'),
 ('<section class="pane" id="tools"><div class="actions">','<section class="pane" id="tools"><div class="actions"><div class="card tool"><h3>五维与评分</h3><p>显示当前等级、装备、养成与身份效果合成后的属性。</p><div id="attributes" class="resource-grid"></div><div id="ratings" class="hint"></div></div><div class="card tool"><h3>养成与身份状态</h3><p>读取角色当前保存的养成记录。相关操作仍可在游戏原页面中完成。</p><div id="progression" class="resource-grid"></div></div>'),
 ('<div class="card tool"><h3>清除道具冷却</h3>','<div class="card tool"><h3>养成材料与生活补给</h3><p>按当前已接通功能提供材料组合，点击后加入发放清单。使用仍遵守等级、职业及材料条件；绿色化灵还需 25 万碎银。</p><div class="button-row" id="preset-growth"></div></div><div class="card tool"><h3>清除道具冷却</h3>')]:
    if old not in s:raise ValueError('Missing original: '+old[:80])
    s=s.replace(old,new)
p.write_text(s,encoding='utf8')
