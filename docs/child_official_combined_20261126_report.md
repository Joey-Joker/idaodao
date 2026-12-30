# 师妹合击独立交付与接续记录

## 交付范围

- 生产修改：`analysis/codex_takeover/child_combined_combat.py`。
- 独立测试：`analysis/codex_takeover/test_child_official_combined_20261126.py`。
- 本报告：`analysis/codex_takeover/child_official_combined_20261126_report.md`。
- 修改前备份：`analysis/codex_takeover/backups/official_five_20261126/child_combined/child_combined_combat.py`。
- 备份 SHA256：`28cf2c9b945d2e86b8acffb4fa47727ce1706eed155af065a7db2f1d8fc7cc3a`。
- 当前生产 SHA256：`920ced7fe2388436ad3cf80e5afe1e662b75853d984c76a114cf7d293a91b22e`。
- 当前独立测试 SHA256：`c851f8eed0e2e3453fd259db7ba3f1a58772777f1c59aa2660f572b183fd5c85`。

没有修改 world runtime、career_session、NativeChildren、共享总报告或 SISTER_PARTNER_OFFLINE_RULES.txt。没有启动/重启游戏、正式服务或 GM，没有安装依赖；测试仅使用既有 unittest 临时存档和 socketpair。未宣称客户端画面已验收。

## 业务依据与性质

只采用现有端游原资源提取结果。已排除 wangyoushe Ejf2V 手游文章；未从其中导入任何规则。本轮没有自行补充官网数值或发布条件；端游官网 wuxia.qq.com 的文章核对由主代理整合。

三个只读来源：

| 文件（相对 analysis/codex_takeover） | SHA256 | 用途 |
| --- | --- | --- |
| static/companions/companion_skill_lookup_20261123.json | f3f11d32dcf8203330e0a2a2e0065cb01e81c1590ab75aa1d1f6335381abb02b | 560 入口、3000 个声明子技能、CastGroupSN、BehaviorID、原 120000ms 入口冷却 |
| static/companions/child_combined_schedule_20261126.json | 2a888be19f6077544b98126c893bd6188f8bcb4cf4b06541a55fc2eadba24e63 | 74 条原动作资源的角色顺序、默认 Strike 时长、元素序列 |
| static/companions/companion_combat_sources_20261123.json | ad8fb46eed7a146a63ee5f8118c74e9eed34e2520ccc9c483a8a14a12d8155e9 | 门派与合击等级的既有入口映射 |

以下是明确的离线约定，不是原生阶段 producer、原 Server 算法或原生动作调度还原：

1. 一次成功入口的未完成阶段最多存活到该入口冷却结束；到达该时间立即取消。120 秒来自入口原冷却；“以冷却作为阶段寿命上限”是本次离线约定。不是声称原服合击动作持续 120 秒。
2. 入口成功后，第一个阶段在下一次显式 poll 时发送。后续阶段按原 CastGroupSN 递增。
3. 每个元素按 Attacker → Puppet → Defender → Affected 取首个含默认 Strike(type0) 的角色时长；元素时长顺序相加。将这个总时长作为下一阶段的离线等待量。不把 m_fCastGroupParam 当秒数或原生派发间隔。
4. 同一个 SN 只发送一个候选；优先首个正动作时长候选，其余保持原 m_kSubSkillsArray 顺序。唐门第一阶段保留 141311xx（零动作控制分支）和 141312xx（动作分支）供手动请求选择；自动选择后者，避免同阶段重复派发。该选择是离线策略。
5. 每次 poll 至多发送一阶段；迟到后以下发当时的时钟加该动作时长计算下一期限，避免一次轮询或连续轮询把积压动作瞬间发完。
6. 自动包沿用成功入口的 flow、当前链方向和固定入口目标；不虚构 0x172 请求，不推断客户端共享计数 epoch。手动续段仍按原请求 flow 回包，并与自动调度共用阶段进度及当前轮回执。
7. 只有成功入口结算一次伤害、一次入口冷却与既有击杀奖励；阶段始终只产生 0x15f。保持“入口击杀后同代次收尾动画可以继续”的既有约定。

## 三项复现与修复

### 1. 已观察到失效状态，却被错序检查提前遮住

成功入口 17141001 后期待 stage1；把玩家采样改为异层，再发错序 stage2/17141201。备份生产先因 stage 不匹配返回 0x17d，却保留旧链；回到原层即可继续旧 stage1。新增专项对备份运行 1 项失败，17.104 秒，退出码 1，断言处可见阶段仍为 1。

修复把当前状态资格复核置于阶段匹配之前：异层、变场景、切换师妹、技能配置失效、目标代次变化等一旦在请求中被观察到，旧链立即取消。纯错序而资格仍有效时仍只拒绝该请求，不结束合法链。

### 2. 存档一致性失败没有撤销旧阶段

成功入口后修改临时存档 silver，实际触发 PurchaseStore.assert_current_save 的其他会话更新检查。备份生产虽回 0x17d，combined_combat_stage 仍非空。新增专项首轮 2 项均失败中的第 1 项即此问题。

修复在共用资格复核中捕获可预期 PurchaseError，清除阶段并向请求路径传播失败；自动路径清除后无包返回。测试恢复原临时文件后仍不能继续旧链。检查过程中不覆盖其他会话写入的文件。

### 3. 旧链可在下一轮入口冷却边界后继续

成功入口后把虚拟时钟置为 combined_combat_ready_at，续段 17141101 在备份生产中返回 0x15f。新增专项首轮 2 项均失败中的第 2 项即此行为；首轮总时长 21.855 秒。

按本次明确的离线寿命约定补上到期取消。精确边界拒绝，边界前仍可继续；到期不清除成功入口重放保护，新 flow 的合法入口仍可正常启动下一轮。此项是新增离线生命周期契约，不将缺少该契约描述成已证原服缺陷。

## 已实现的自动调度接口与接线方案

`offline_schedules()` 返回各入口按阶段排序的候选 `(spell, duration_seconds)`。`poll(service, world, delivery)` 返回本次到期的至多一条阶段包；没有活动链或资格无效时返回空列表。全部状态仍位于既有 combined_combat_stage 字典，没有新增服务字段或存档格式。

主代理可在 CareerSession._iter_replies 的既有 `packets.extend(self.fashion_summons.poll())` 后接入：

```python
if self.children:
    from child_combined_combat import poll as poll_child_combined
    packets.extend(poll_child_combined(
        self.children, self.world_mobs, self.fashion_summons.child_delivery))
```

这能在召唤投递状态完成本轮刷新后推进阶段；不要额外包裹为 world.accepted/combat 或再调用入口伤害。即使 scene_ready 变为 false，也应让已有链走一次此接口以取消失效状态。实现内部已有 service.lock，调用方无需新增锁或定时线程。主代理应结合共享会话当前改动确定最终位置。

本范围没有修改或 monkey-patch 会话主循环，因此现有真实服务尚不会自动调用此接口。专项直接以真实 CareerSession、WorldMobRuntime 和 Delivery 调用接口验证状态及回包，不能据此声称主循环已经接线或画面能自动播放。

## 实际验证记录

工作目录：`D:/天涯明月刀/analysis/codex_takeover`。以下命令均用指定 Python、`-B`，不安装依赖；测试文件独立进程运行，避免多套资源常驻。

```powershell
& 'E:/Python315/python.exe' -B -m unittest -v test_child_official_combined_20261126
& 'E:/Python315/python.exe' -B -m unittest -v test_child_official_combined_20261126.OfficialCombinedSessionTests.test_out_of_order_request_still_cancels_observed_invalid_layer
& 'E:/Python315/python.exe' -B -m unittest discover -s static/companions -p test_child_combined_combat.py -v
& 'E:/Python315/python.exe' -B -m unittest discover -s static/companions -p test_child_combined_runtime_20261125.py -v
& 'E:/Python315/python.exe' -B -m unittest discover -s static/companions -p test_child_combined_flow_cycle_20261126.py -v
& 'E:/Python315/python.exe' -B -m unittest discover -s static/companions -p test_child_combined_cooperator_binding_20261126.py -v
```

已观察结果：

- 新专项 14 项全部通过：首批 13 项通过，79.364 秒；之后增加的错序资格复核专项独立运行 1 项通过，16.593 秒。最终文件有 14 项，未把分批结果记成一次完整重跑。
- 原 test_child_combined_combat.py：5 项通过，26.194 秒。
- 原 test_child_combined_runtime_20261125.py：6 项通过，43.234 秒。
- 原 test_child_combined_flow_cycle_20261126.py：8 项通过，67.081 秒。
- 原 test_child_combined_cooperator_binding_20261126.py：5 项通过，27.581 秒。
- 共 38 项不同用例通过（14 + 5 + 6 + 8 + 5），不把修改前的预期失败计入通过数，不重复计数。
- 最后删除抽取资格复核后不再使用的一条局部 store 绑定；对最终生产和测试用 compile(source, path, 'exec') 再次复核语法通过，没有生成 pyc。该清理不改变运行逻辑，未重复整套测试。

新增用例覆盖：560 入口/3000 候选的闭包、五毒原动作秒数、唐门同 SN 候选、到期边界、实际临时存档冲突、错序时观察到异层、完整自动链、重复 poll、迟到轮询、手动与自动交错、自动发送前资格复核、入口回执保护和无入口/畸形请求。

对备份复现错序资格缺陷的实用命令如下；只在当前 Python 进程内替换被测模块，不把备份覆盖到生产。此命令实际得到 1 项失败、退出码 1；上述当前生产单项命令实际得到 1 项通过。

```powershell
@'
import importlib.util, pathlib, sys, unittest
p = pathlib.Path('backups/official_five_20261126/child_combined/child_combined_combat.py')
spec = importlib.util.spec_from_file_location('child_combined_combat', p)
module = importlib.util.module_from_spec(spec)
sys.modules['child_combined_combat'] = module
spec.loader.exec_module(module)
from test_child_official_combined_20261126 import OfficialCombinedSessionTests
suite = unittest.TestSuite([OfficialCombinedSessionTests(
    'test_out_of_order_request_still_cancels_observed_invalid_layer')])
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
'@ | & 'E:/Python315/python.exe' -B -
```

## 实际剩余与接续点

1. 主代理接入上述 poll 后，需验证会话 poll 的实际回包路径；本范围不写 career_session 或 world runtime。
2. 原生自动阶段 producer、共享 flow 代次、原 Server 分支选择及阶段定时仍未知；本次停止无锚点扩展扫描，不以离线调度替代原生算法证明。
3. type28/Puppet 协作对象及原 event57 生成规则仍未恢复，包内第二 RID 和协作事件维持现有行为；没有擅自将“当前师妹实体”解释为原生协作对象。已有五项协作边界专项用于防止误改。
4. 未做游戏实机视觉/音频验收；如未来验证发现自动包缺少客户端 pending 或协作上下文，应按具体回包/接收事实修正，不重启无目标 producer 取证循环。
5. 接续时先比对本报告生产 hash 与文件当前内容；多人共享工作区，不把备份覆盖回生产，不改共享总报告或规则文件。
