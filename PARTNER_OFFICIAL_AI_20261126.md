# 伙伴 AI 选招与协攻独立交付报告

第二轮最新结果：旧协攻套件 **17/17 通过**，独立 AI 回归 **23/23 通过**，此前 5 项失败及 mock 选择器的冷却测试均已处理。下文 12/17 和待整合说明保留为第一轮历史，第二轮细节见文末。

本报告供主代理合并。文件名沿用用户指定的 20261126 批次。实现是端游原资源约束下的离线选招，不是原生服务端 AI、条件枚举或伤害算法还原。

## 交付与写入范围

- 新增 `native_partner_combat_ai.py`：共享伤害候选选择、按实际技能 ID 的冷却提交。
- 修改 `native_partner_summons.py`：仅 `PartnerSummons.attack_profile`。原资源提取 `_attack_profiles`、发送队列、实体生成、跟随、退场、恢复等生命周期代码均未改动。
- 修改 `native_world_mob_runtime.py`：仅 `_stage_partner_assist`、`_poll_partner_engagement`、`_install_hit` 的伙伴协攻部分。
- 新增 `test_partner_official_ai_20261126.py`：23 项独立用例。
- 新增本报告。未写共享总报告、`SISTER_PARTNER_OFFLINE_RULES.txt`、师妹合击、装备成长、晋升、召唤队列与生命周期代码。装备效果 API 的接线交主代理。

原生产文件已分别在修改前复制到：

```text
backups/official_five_20261126/partner_ai/native_world_mob_runtime.py
backups/official_five_20261126/partner_ai/native_partner_summons.py
```

备份原文件 SHA256：

```text
native_world_mob_runtime.py
7f4210ce7e8f8561315f7bf6c3e37daf9e482dc7dfeeaa432218068ee806507a4
native_partner_summons.py
fd0e74c8be678ba5710f72729e3ad12cd17f322e6525add08d710dd947e38a88
```

`native_partner_combat_ai.py` 为新增生产文件，创建前确认不存在。没有覆盖已有备份。共享目录没有可用 Git 仓库，未使用 reset、checkout 或整文件回退。

## 已复现的问题

1. 自动攻击拿到 `(skill_id, reach, cooldown)` 后丢弃 cooldown，仅用 4 秒离线节流；60 秒冷却技能在第 4 秒再次造成伤害。
2. `_attack_profiles` 保留了原技能最小/最大距离，但施法触发协攻绕过技能选择，直接使用统一 600 距离计算伤害。例如 400 射程技能对 500/550 距离目标仍协攻。
3. 自动选择先按直接伤害/一般行为/复合入口分类，然后比较优先级；较低优先级的直接伤害会压过更高优先级、已证实含伤害子技能的入口。实例如 NPC 20211004：旧选 22211408（22），新选 22211404（23）。
4. 旧的死亡保存失败路径已保护世界状态和统一节流，不应删除。新增逐技能冷却也必须遵守同一提交边界。
5. 零伤害自动攻击仍更新交战过期时间，能够延长未造成伤害的交战。本次只在确有伤害安装后续期。

修复前先运行旧测试 `test_offline_attack_interval_ignores_original_skill_cooldown`：1/1 通过，确认旧实现确实容许该行为。随后新增期望正确行为的 3 个测试并执行，3/3 失败，分别复现冷却、跨分类优先级及协攻射程问题。

修复前复现命令（在 `analysis/codex_takeover` 执行）：

```powershell
& 'E:/Python315/python.exe' -B -m unittest test_partner_official_ai_20261126.PartnerOfficialAIRuntimeTests.test_per_skill_cooldown_replaces_repeat_every_four_seconds test_partner_official_ai_20261126.PartnerOfficialAIRuntimeTests.test_priority_compares_direct_and_composite_damage_candidates test_partner_official_ai_20261126.PartnerOfficialAIRuntimeTests.test_cast_assist_rejects_skill_outside_its_own_range -v
```

该命令在修复后的工作区应通过；复现失败结果来自生产文件修改前，不需要回退共享工作区重演。早期调试时曾用非原最大血量导致 `npc_original_pool_mismatch`；已将测试改为原 112 最大血量，并用固定伤害保持目标存活，避免以被拒绝的施法制造假通过。

## 使用的端游资源与离线约定

复用既有 `_attack_profiles` 的原资源提取结果，没有重新扫描包体、重新猜测枚举或改写提取资源：

```text
static/companions/companion_combat_sources_20261123.json
SHA256 ad8fb46eed7a146a63ee5f8118c74e9eed34e2520ccc9c483a8a14a12d8155e9
static/companions/partner_ai_skill_resources_20261124.json
SHA256 2e1cac58ac48e95d3e796b585c816ec8ec771822dec752da03e11064e5103bb5
```

后者保留了 `SFC/TableBin.sfc` 的表索引、表帧、解密内容和技能记录来源信息。本次直接使用其 `m_nNeedsDistanceMin`、`m_nNeedsDistanceMax`、`m_fCDLength`，以及 AI 动作的 `group_priority`。

官网范围仅认可 `wuxia.qq.com`。已排除用户指出的 wangyoushe Ejf2V 手游文章；本分工未取得可支持具体自动选招算法的端游官网条文，因此没有将官网内容冒充本次算法证据。主代理核验的端游官方文章可另行整合。

明确的离线约定如下：

1. 将已有提取器确认的直接伤害和有伤害子技能的复合入口合并，以 `group_priority` 降序选择；同优先级继续沿用技能 ID 降序的确定性顺序。没有证实伤害的纯行为、治疗或增益候选不作为伤害技能。
2. 实际施放必须满足伙伴最后已发送坐标与目标的三维距离，包含最小/最大边界。层级、部署有效性仍由原 `combat_stats` 检查。协攻不再因统一 600 限制错误地拒绝自身 900 射程内的有效技能，也不会把 400 射程技能用于 500 距离。
3. 冷却采用 `now + cooldown_ms / 1000`，存放在当前部署实体的 `combat_skill_ready_at` 字典中，按实际技能 ID 隔离。施法触发协攻与轮询自动攻击共用该字典；某招冷却中可改选其他就绪候选。
4. 候选选择不写状态。只有 `_capture_deaths` 成功并安装伤害后才提交冷却。保存失败、重发、选招预估、射程不符、无伤害均不扣冷却。
5. 无距离的 `attack_profile(entity)` 是静态能力查询，不因当前所有技能正在冷却就隐藏攻击能力；实际施放传入距离与运行时单调时钟。
6. 保留原有 4 秒伙伴整体节流、16 秒交战窗口、玩家距目标 600 的轮询追击约束、原反击/受伤和既有离线伤害计算。零冷却技能仍受整体节流。暂时无可用技能仅重试，不延长既定交战截止时间。
7. 冷却是当前部署实体的临时战斗状态，未加入角色真实存档或持久化结构。旧实体冷却不会污染新实体。未为此改写召唤、重连、死亡、恢复生命周期。

## 测试与检查

所有测试均使用 `E:/Python315/python.exe -B`；存档由测试夹具在 `TemporaryDirectory` 中创建，连接用本地测试 socketpair。没有启动或重启游戏、正式服务、GM，没有安装依赖或写真实角色存档。不同测试文件采用独立 Python 进程。

独立回归命令：

```powershell
& 'E:/Python315/python.exe' -B -m unittest test_partner_official_ai_20261126 -v
```

结果：**23/23 通过**。覆盖技能冷却、毫秒换算和恰好就绪的边界、最小/最大射程、跨候选分类优先级、冷却中改选、两条攻击路径共享冷却、保存失败后重试、施法重发、实体隔离、全技能冷却/零伤害不续期、无资源/纯非伤害行为不凭空造招、能力查询不被临时冷却隐藏。

旧协攻套件命令：

```powershell
& 'E:/Python315/python.exe' -B -m unittest static.companions.test_partner_world_assist -v
```

结果：**17 项中 12 通过、5 失败**。未修改该文件，失败必须由主代理按新离线规则处理，不能报告整套通过：

| 旧测试 | 观察到的差异及原因 |
| --- | --- |
| `test_active_partner_attack_uses_other_original_action_when_primary_is_out_of_range` | 第二次攻击从 22211601 改为 20211601；前者的 18 秒冷却未结束，旧用例仍要求 4 秒后重复同 ID。当前提取器保留多状态技能变体，见剩余边界。 |
| `test_attack_profile_selects_highest_priority_candidate_inside_range` | 距离 601 时选优先级 3 的复合入口 22211603，而不是优先级 2 的直接伤害 22211601。 |
| `test_cast_triggered_assist_uses_shared_partner_reach` | 550 距离超过 400 射程，目标仅受玩家伤害，血量为 75/112；旧预期为协攻击杀。 |
| `test_partner_profiles_prefer_damaging_actions_and_keep_composite_fallbacks` | NPC 20211008 的静态首选改为更高组优先级复合伤害入口 22211801；旧用例要求直接伤害分类永远优先。 |
| `test_range_cooldown_and_session_rebind_do_not_reuse_an_assist` | 伙伴与目标相距 800、技能射程 900 时协攻成立；旧预期用统一 600 距离拒绝。该测试后续重绑断言未执行到，不能将整项表述为重绑已通过。 |

旧套件中的保存原子性、奖励只结算一次、未发送/已撤回实体不协攻、缺失玩家样本、伙伴死亡与真实协调器路径等用例均通过。名字包含“ignores_original_skill_cooldown”的旧测试依然通过，是因为它 mock 掉了整个选择入口，直接返回技能；冷却是否生效应以独立回归中 mock 原候选数据的用例判断。

额外检查：4 个 Python 文件 AST 解析均通过（使用 `ast.parse`，不生成 pyc）。对两份生产文件与备份逐方法比较：召唤文件差异只有 `attack_profile`；世界运行时差异只有上述 3 个伙伴协攻相关方法。

## 实际剩余与接续

- 原生 AI 状态转换、条件枚举、概率、延迟动作、原生连段执行仍未还原。本次沿用旧提取器跨 AI 状态合并候选的行为，未推测某技能变体属于哪个等级、阶段或原生条件；不同技能 ID 仍按不同技能计时。这也意味着冷却时可能选到其他状态中保留的变体，属于明确的离线候选约定。
- 伤害数值继续使用现有离线公式；原技能倍率、治疗、增益、控制及复合入口的逐段数值没有在本分工中实现。NPC 20211011 只有未证实伤害的行为候选，选择器不会为其伪造伤害。
- 装备效果 API 接线归主代理；本分工不改装备效果/成长或其他智能体负责的模块。
- 旧测试的 5 项预期冲突仍需主代理整合，生产修改已完成，独立回归已绿。
- 接续入口：新选择函数为 `native_partner_combat_ai.select_attack(entity, distance, now)`，提交函数为 `commit_attack(entity, profile, now)`；对外既有入口为 `PartnerSummons.attack_profile(entity, distance=None, *, now=None)`。新增状态仅为实体内 `combat_skill_ready_at`。不要在预估/报价阶段提交它。

后续若只接装备 API，可复用本独立测试和现有备份，无需重新启动游戏或重复静态取证。

## 第二轮：仅修正旧测试的新契约预期

本轮仅修改 `static/companions/test_partner_world_assist.py` 的六个测试方法及本独立报告。未修改生产 `native_partner_summons.py`、`native_world_mob_runtime.py` 或 `native_partner_combat_ai.py`，也未修改独立 23 项回归文件；`attack_damage` 的装备效果接线继续由 Sagan 负责。

修改前测试文件已复制到 `backups/official_five_20261126/partner_ai/round2/static/companions/test_partner_world_assist.py`，原文件 SHA256 为 `f007b05886b5898b3ad271eba610490cb68b0640b61cab1b76821d0a07bf96b0`。

六项修正：

1. 直接伤害和复合伤害入口按原资源组优先级共同排序，保留明确技能 ID、射程、冷却断言，并核对 NPC 20211004 的原候选优先级 23 高于 22。
2. NPC 20211006 的 601～650 距离选原复合入口，651 后选较远技能；最小射程测试改用 NPC 20211001 的真实候选和真实冷却状态，不再 mock 合成候选。
3. 原 `test_offline_attack_interval_ignores_original_skill_cooldown` 替换为 `test_original_skill_cooldown_blocks_early_retry_and_releases_at_deadline`。从真实伙伴目录反查 NPC 20211004 对应的伙伴，而非假定伙伴 ID 与 NPC 尾号相同；使用原 22211408 的 60000ms 冷却，仅把其他真实候选预置为冷却中。验证 4 秒重试无伤害、冷却不移动、交战不被续期、59.99 秒不可选、60 秒可选，以及原交战过期后新交战可再次攻击。没有 mock 选择器或候选资源。
4. 400 射程技能在 550 距离不协攻、仅产生玩家伤害；随后实际同步伙伴位置到 200 距离，重新施法并验证真实伙伴协攻击杀。
5. 重绑测试的初始远离距离按真实候选的最大射程再加 1 设置；保留并实际执行整体节流、旧施法绑定旧实体、重绑后旧实体不再协攻和冷却不污染新实体的断言，并增加新实体在后续有效施法中成功协攻的验证。
6. 较远原技能 22211601 的首次攻击后验证 18 秒冷却已记入状态；4 秒后应选真实就绪候选 20211601，并验证两个技能的独立冷却截止时间。

没有删除测试或加 skip。测试总数仍为 17；改动仅限六个测试方法，其余 11 个测试及夹具与备份 AST 一致。六项测试中的 assert 调用由 44 个增至 80 个。奖励只结算一次、保存失败原子性、真实会话协调器、未发送/撤回实体、伙伴死亡恢复等原验证均保留。

最终分别在独立 Python 进程执行（工作目录为 `D:/天涯明月刀/analysis/codex_takeover`）：

```powershell
& 'E:/Python315/python.exe' -B -m unittest static.companions.test_partner_world_assist -v
# Ran 17 tests — OK；17/17 通过
& 'E:/Python315/python.exe' -B -m unittest test_partner_official_ai_20261126 -v
# Ran 23 tests — OK；23/23 通过
```

最终共 **40/40 通过，0 失败、0 跳过**。最初整文件验证时发现测试错误地把伙伴 ID 4 当成 NPC 20211004；已改为从真实目录反查，随后整文件 17 项重新验证通过。全程仍使用临时存档；未启动/重启游戏、正式服务或 GM，未安装依赖，未写真实存档。

本轮测试范围内剩余失败：**无**。原生状态、条件枚举与数值公式尚未还原等业务边界仍沿用第一轮说明，不因测试通过而扩大实现声明。
