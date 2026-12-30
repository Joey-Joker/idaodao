# 话本机制资料对应修复

目标：将用户提供的 PDF 与 XLSX 中的话本首领机制对应到本地离线游戏，保留原资料明确的时间、血量、处理方式；缺失参数由离线规则补齐并单独记录。

验收：逐条资料有对应地图/首领/机制与来源；机制进入实际战斗调度、状态和结算；边界与集成检查通过；准确区分自动检查和实机验证。

## 当前接续点（2026-11-29）

最新已安装：绝智傀儡组合技、天龙路径、挑战十三箭及统一事件时刻。`juezhi_puppets_combined_release_ready_20261129`正式34方法和七阶段通过；部署`juezhi_puppets_combined_deployment_20261129/deployment_1795945664350838300`已核22目标；`juezhi_puppets_combined_post_release_20261129/production_smoke_1795945779805178500`生产六方法九场景通过。台账`juezhi_puppets_combined_ledger_20261129/r_1795945942337645700`已安装，计数332 partial /107 offline tested client pending /278 phase pending，整体未完成。

下一项：薛无眉普通/挑战第六首领12条。Lorentz准备`juezhi_xuewumei_source_20261129`资料包及独立`juezhi_xuewumei_p1_implementation_20261129`P1/85%候选；Arendt准备绝智十三箭两个未直接覆盖的来源倒地/速度死亡尾段专项。均只写候选；主线程串行实跑和发布。仙鹤规则沿用户确认保护友方傀儡，首领50%喝药后60秒击败首领。原F/多人扩展、其他职业、客户端地形/视觉/实机边界未通过处继续保留；既有客户端/UAC/REA阻碍无新证据不重复尝试。

以下是保留的历史执行记录，旧“运行中/未安装”描述以本节和文末更新为准。

## 2026-11-28 雷藏公共入口首轮


第六层P4倒计时13方法`1795854085947195300`已结束，12项passed、妹妹方法在创建临时socket连接setUp超时，整体failed但source_stable=true、changed/unproven空。机器当时可用物理约6.4GB、虚拟约5.4GB，其他本地任务也在执行测试，保留原60秒连接超时。CR已绑定P2 integrated第七层7文件（manifest SHA2245cd63b34247ae16ec36f4143749d0cca99445a5c8e8dcb92722c07b8466f9），首批5方法串行运行，含妹妹重跑、六式纯规则2项、普通个人和共享公共入口。P2两处文本重叠5个冲突已逐段审查，保留P4路径并修warning重试白字。


P4离线攻击11方法已全部分批来源稳定通过，首2项`1795853794331550700`、余9项`1795853911749155500`均passed/source_stable=true，汇总final_offline_attacks_result_20261128.json。覆盖安全区躲避、四点真实地形及路径、个人写盘原提案重试、截止复起清理、多人突进本人Store、死团长后继续AOE/突进、截止退休未提交来袭、Source篡改拒绝和miss预约释放。生产仍未部署雷藏，P2/P3待集成实际验证。P2发现预警Store失败后重试遗漏白字，已交集成稿修复并准备公共回归。


P4离线攻击第六层首轮`1795853629093106200`真实入口在emit重复event参数失败，主线程改4处payload字段为receipt，保留原emit契约并同步1项观察断言、manifest和patch。修正后`1795853794331550700`两项passed/source_stable=true，覆盖两图作用域、挑战普攻/AOE/真实地形突进，以及双成员AOE本人Store提交/受方写盘重试。余九方法开始串行运行。P2原7文件6方法已冻，Lorentz在独占leizang_p2_integrated_20261128将其三方合入当前第六层，原稿保留。P3实现与公共回归分别由Bernoulli/Bacon推进。


SF第五层下原龙首14项在`1795853255811127900`全部passed/source_stable=true，changed/unproven空。Bacon交付P4离线攻击5文件和11项公共回归稿，主线程已静读并纳CR第六层；AOE/突进参数与234380单一普攻选择均标LOCAL，正式业务执行尚待本轮。CR复用同一已存基线/输出校验支持有序mechanic_overlays，无新增runner。


共享P4死团长后成员真实猛虎破跨阶段在`1795853119221080000`passed/source_stable=true，计时从成员伤害提交起算，团长保留一次原NPC死亡，队员到期失败一次。前置失败定点记录确认NPC追击路径越过团长、队员变成最近目标，已用真实位置输入让队员远离后再回场施法。与已付款phase取消通过记录合为shared_final_damage_result_20261128.json。原龙首14项开始在SF第五层下复验，后续P2/P3/P4离线攻击继续独立准备。


原出生/硬失败兼容12项已分批通过，10项见`1795851957769153700`，慕容英复活2项见`1795852689029520200`，均source_stable=true，汇总spawn_failure_result_20261128.json。复活测试除统一时钟外，改为按原REVIVE共享组实际到期推进后施法，未修改业务。后一报告新增共享P4已付款phase跨截止取消也passed，团长先死再由队员触发P4用例仍在等待团长自然死亡的前置失败，正在采集目标选择/站位/来袭提交记录定位。


共享P4第五层下单人P4完整八方法在`1795851472560345300`全部passed/source_stable=true。12项原出生/硬失败兼容`1795851957769153700`已有10项通过，余慕容英复活两项在施法前共享冷却拒绝，未到达复活断言。原夹具Runtime/Entry推进测试时钟，fashion_summons仍使用实际时钟，现以独立测试副本统一时钟并保留原冷却检查，待复验。Arendt新增共享P4死团长后成员起算、已付款队列跨截止取消两项公共回归已接管，准备串行运行。

共享P4新层下P1边界6项全部分批通过，普通`1795850965599741300`、挑战`1795851196848634200`均passed/source_stable=true、changed/unproven空，汇总shared_edge_result_20261128.json。完整单人P4八方法开始在第五层硬失败抽取实现下回归。

共享P4新层下普通P1边界3项在`1795850965599741300`全部passed/source_stable=true，断线后该成员Store调用0且磁盘不变，离队后无后续雷击写入，真实队员猛虎破跨80%后所有已点名成员本人Store解麻痹，后续不再复劈。挑战对应3项开始运行。

共享P4第三项`1795850798515707500`passed/source_stable=true，两个os.replace尝试保持同一硬失败提案，妹妹死亡清理安装一次，全员五秒后回满血并换NPC代次，随后实际普通攻击扣血与新HP一致。首次`1795850618421492500`仅在复起多poll后误要求仍满血失败，改为检查复起提交及之后实际受击，业务未改。三方法汇总shared_final_boundary_result_20261128.json。普通共享P1跨阶段/离队/断线三项开始在共享P4新层下串行回归。原用户明确允许不明参数离线补齐，已撤回把原P4每个技能参数确证当成实现先决条件，后续以明确LOCAL规则补AOE/突进。

共享P4六文件修复的两项原失败已分别来源稳定通过。`1795848006994529600`双方存活到期各失败死亡一次；`1795850451179531200`团长提前普通NPC死亡后，原deadline到期仍使存活队员失败死亡一次，团长死亡不重复。两份changed/unproven全空，汇总shared_final_boundary_result_20261128.json。妹妹同Store失败重试与五秒共享重置开始串行验证。前次中断preflight的`1795849727436603900`保留interruption.json，业务未启动。

原龙首14项兼容`1795845913917348200`全部passed/source_stable=true。共享P4六文件冻结实现已纳CR独立第五层，原COMBINED11文件保留。首轮修复后测试`1795846239382330900`三项在setUp发生TimeoutError/MemoryError，child已failed，parent进程在goal续接后不存在，来源稳定收尾未完成，记录interruption.json。系统恢复后可用物理约16GB/虚拟9GB，确认无Python进程，单方法重新运行`1795848006994529600`。原四智能体已resume，继续共享伤害截止、发布wrapper、原F协议及P4攻击来源任务。

共享P4两项P1已实际复现。`1795845553672537100`初次运行在测试误用entry:凭据前缀中止，改为原shared:phase:前缀后，`1795845667375462300`两项均失败且source_stable=true、changed/unproven为空。双方存活到期时只团长失败死亡、队员仍1亿HP；团长先被普通NPC击杀时，到期队员97391214HP不变且无人收到document-failure。Lorentz继续独立准备共享P4修复，未部署。原龙首14项兼容正在运行。

共享妹妹生命周期4项已在同11文件业务下分两批通过，普通`1795845155247627400`、挑战`1795845305939886900`均passed/source_stable=true，changed/unproven为空。汇总`leizang_combined_runner_20261128/lifecycle_result_20261128.json`绑定报告与测试SHA。两图均验证本人受击、团长麻痹后NPC终死同Store清妹妹、leave/buffremove一次，以及团长死亡后存活队员继续受击。仅修测试当前首领坐标摆位，业务未改。共享P4两方法开始实际复现，session8973。

共享妹妹生命周期首轮`leizang_combined_validation_1795844598662449100`四项均在目标普通攻击前置超时，来源稳定，尚未到达死亡清理断言。定点诊断`1795845045783467600`测得召唤后NPC已从出生点前进约600单位，测试仍按出生点摆位，导致实际近远目标颠倒。测试改按当前NPC physical摆位，并经本人poll发布快照、断言实际selected租约。普通模式两方法正在`1795845155247627400`复验，业务源码未因该问题修改。

共享P1八项已在同11文件合并业务下分批全部通过，汇总`leizang_combined_runner_20261128/shared_mechanics_result_20261128.json`逐项绑定SHA。两图owner封存/受方写盘重试4项在`1795843970312074300`通过，救援跨层测试补正常poll发布位置后`1795844441489601500`两图均passed/source_stable=true。救援真实Portal经历queued→committed→executed，目标写盘失败重试不重复解除；原F协议仍未确证。共享妹妹生命周期4项开始运行，session21886。

共享凭据修复后`leizang_combined_validation_1795843756761061500`两图首雷/复劈方法通过，source_stable=true，changed/unproven均空。实际普通4连接选3人与挑战6连接选5人，各成员本人线程Store写入，原防御流水线扣HP并设置麻痹，下一次复劈使用原封存目标。当前余6项owner封存写盘重试、受方写盘重试、Portal救援实际运行，session93918。生命周期4项、原龙首兼容14项和共享P4仍未执行。

组合首轮`leizang_combined_validation_1795843064545847000`实跑共享8方法，source_stable=true，均在第一次雷击stage_hit报重复凭据。原ActionOwner.with_document_receipt已在effects草稿加入同一event，stage_hit却以未提交草稿判断重复并再次append。主线程只改combined_overlay/native_leizang_shared.py，改为检查runtime.context已提交casts，移除第二次append，保留原ActionOwner唯一写入。runner增加明确runtime_corrected记录以区分实测修复与三方合并，全部基线/共享来源/输出SHA核对保留。预检`1795843671883441100`在旧合并类型契约停止，业务0项。两图首雷/复劈现在实际复验，session49790。共享P4两项静态P1已交Lorentz独立实现，当前不得把单人P4通过视为多人通过。

m0381当前六文件候选的完整8方法验收`leizang_final_validation_1795842565975248600`已passed/source_stable=true，changed/unproven均空。真实截止前/恰好/之后终杀、到期唯一失败、5秒原复起、复起写盘重试、快速第二轮重新计时与三种离场恢复全部通过。汇总`leizang_final_runner_20261128/final_runtime_result_20261128.json`绑定报告SHA。共享P4失败范围与原三类攻击集合仍待实现/验证。

m0381实际验收由`leizang_final_runner_20261128`执行。首轮`1795841584816452300`全部在测试FLOW=538100越过16位范围中断，已改53810。`1795841789613271200`跨P4计时与跨阶段Store重试通过，截止用例的测试浮点比较改为原纳秒精度。`1795841907715674200`离场失败/加载超时恢复/离场成功/超时Store重试4项通过，复起暴露StoryDungeon与YanwuRuntime未透传store_draft，已在final_overlay加入两层转发。`1795842214381022400`确认二次Cast被测试中未统一时钟的原共享冷却拒绝，现fashion_summons使用同一测试时钟。`1795842357431292400`截止前/恰好/之后的终杀方法全部通过，复起后快速跨P4缺初始leizang记录。主线程已在stage_boundary的实际伤害草稿内补建已完成P1的记录，保留同场恢复token；当前final六文件全8方法正在复验，session65588。所有上述报告source_stable=true。

共享机制冻结稿11文件已与final层完成三方合并，目录`merge_tmp/leizang_combined_overlay_20261128`，两重叠Python无文本冲突并定点审阅，其他9文件原件SHA吻合。合并已保留准入admission修复、单人P4计时、复起转发与快速跨P1记录修复。合并层manifest SHA `3be4826c2f4beb3ff3ed58aa7a50529c0f161bacbeeb80b30e1a959a5b79ab04`，等待Arendt组合runner与实际多人测试。Lorentz另核查共享P4截止失败范围，Bacon另核查P4三类原技能集合。

共享准入修复后`leizang_admission_validation_1795841275112697200`10项全部通过，source_stable=true，changed_origins/changed_physical_inputs/unproven_loaded_modules均为空。覆盖普通/挑战两图的提前准入拒绝、入场Store失败重试、本人Store与唯一NPC、重入独立退场、完整socket交付门禁。汇总`leizang_multiplayer_admission_20261128/admission_runtime_result_20261128.json`绑定报告SHA。生产雷藏尚未部署，共享雷击/救援与m0381继续验证。

共享准入余6项报告`leizang_admission_validation_1795840757297641600`来源稳定。两图入场写盘失败重试通过，两图同连接重入原共享实例后的自动退场失败，另外两图完整发送门禁在返回场景时缺`fashion_multi_solo_original.json`中断。已确认重入仍使用相同退出token，Travel把它视为已完成。候选`native_instances.py`为共享雷藏保存原reservation token到admission，`travel_state.py`精确允许两组雷藏map/plane的已有凭据格式，测试新增重入凭据不等断言。MP输入补原fashion_multi_performance.source实际读取的15份固定SHA资源。十项完整复验`leizang_admission_validation_1795841275112697200`正在运行，生产未部署该修复。

接续时核对第二次预检记录`leizang_validation_1795838615327502000`，该轮在读取status=failed的快照时停止，业务测试执行0次。快照`baseline_snapshot_1795838429448167400`因Windows长路径复制失败，不能用于验收。正在改用游戏根目录下的短路径快照，须实际完成封存及来源校验后再运行。

短根快照`D:/天涯明月刀/lzb_1795838516267693900/manifest.json`已完整封存，2443文件，manifest SHA `74f6b115011648f007b2aaf12743b9cbe6e63019c7c7a3e1129fa29457a52232`，plan来源全部匹配。实际3方法验收`leizang_validation_1795839047994839400`来源稳定，麻痹施法/移动限制及原守势免控两方法两图通过。流血方法两图在初态校准断言失败，裸技能报价遗漏原猛虎破总攻击10%加成。校准已复用原`damage_values`和modifier报价，并新增实际primary与校准伤害相等断言，测试新SHA `4836ceb9319cf1e2739ed697f7bcd178246dbd47bf3bbd5a44b98c662f321058`。流血及Phase速度方法正在串行复验，生产雷藏仍未部署。

`leizang_validation_1795839433049567600`两方法两图实际通过且source_stable=true，changed_origins/changed_physical_inputs/unproven_loaded_modules均为空。真实猛虎破暴击流血跨普通80%/挑战90%时已清麻痹，Tick完整安装、live/Store HP一致、cursor与周期next推进。丐帮原倒提壶速度租约在真实普攻跨P1后保持并完成Phase/Speed安装。已应用`leizang_runner_extensions_20261128`三份准备文件，LZ仅补Windows原stdlib socketpair窄许可，多人runner复用完整基线快照，详见该目录application.json。妹妹在场的原NPC致死用例开始实际执行。

多人独审`multiplayer_integration_review.json`静态确认3项P1，未宣称运行复现。共享首次雷击未建立受方Source、共享Incoming封存后才清理雷藏状态、共享攻击误用团长妹妹入口。Bernoulli在共享机制独占稿统一修复，Lorentz独立准备共享妹妹生命周期公共回归。准入十项通过本身不足以关闭这些问题。

妹妹首轮`leizang_validation_1795839614487816200`来源稳定失败，原召唤实际读取的`xueyi_sister_original_row.xml`不在隔离清单。按原源码固定SHA补row/config/AI三份XML，新明确依赖独立校验并带入，2443份原快照保持封存。后续`leizang_validation_1795839824244717200`两图真实socket召唤/ACK、麻痹后原NPC终死用例通过且source_stable=true，changed/unproven均空。保留原11141017重生被动，终杀前HP>10%，同Store清麻痹并安装妹妹退场，真实leave与presence buffremove各一次。LZ runner当前SHA `b5b65b8e69592602434d84012fbe8f30bf61c58913984658093bf609c93bee06`。首次点名、写盘重试、持续雷击致死三方法正在回归。

`leizang_validation_1795839936513062400`首次点名/复劈、原os.replace失败重试、持续雷击致死三个方法两图均通过，source_stable=true，changed/unproven均空。现单人公共八方法两图已分批全部通过，同11文件业务overlay一致，汇总`public_boundary_results_20261128.json`逐项绑定报告SHA。仅记录自动公共入口结果，生产雷藏未部署，客户端未观察，多人接线继续待验。

多人runner已同步冻结基线与三份妹妹XML。第一轮`leizang_admission_validation_1795840430747204400`10项均在原LongshouPartyCase.setUp缺`offline_world_mob_rules.json`停止，来源稳定，业务准入未到达。主线程按原夹具第107行补该确切配置依赖SHA `36aeef3a6ab575eb03e41f75e64476cc501479f68566a7f08e054b313eddf97e`，通过原fixture_dependencies来源校验带入，正在复验10项。

第二轮`leizang_admission_validation_1795840530159537800`来源稳定，两图的“团长未到boss3不可加入”通过，其余8项在原奖励领取读取`items_candidate.manifest.json`处失败。已按原背包资源读取补SHA `0bf0de3d9d4e6759660f968a27a2f4e378b06f0d3d63ef24bc7386b7f57c63e9`。第三轮`leizang_admission_validation_1795840679473941400`两图真实成员加入/唯一NPC/独立scene及本人Store/不复制团长进度奖励/Portal共享显示全部通过，source_stable=true、changed/unproven均空。余6项入场写盘重试、离队返回、完整socket交付门禁正在串行执行。

续接后按LZ-RUNTIME-001将阶段收尾前置到原Tick最终草稿、Phase最终伤害/奖励草稿和Incoming妹妹/速度子提案封存之前，LZ overlay现11文件。8方法测试准备已冻结SHA `1e9f18bb8175c0fcfd48a4ebfb770eb67693cefb74053dcd312a7aac9a77e3c5`，新增真实速度租约跨P1、妹妹在场普通NPC致死，并补强原流血P1提交事件/live HP/cursor断言。第三轮`leizang_validation_1795837938417580100`在preflight因共用session测试夹具SHA漂移停止，tests_run为0，尚未验证修复。Arendt正恢复与原发布SHA相同的依赖并固定完整基线快照，部署前仍需另核对当前生产增量。

共享雷藏准入准备稿位于`merge_tmp/leizang_multiplayer_admission_20261128`，独立实体runner位于`merge_tmp/leizang_multiplayer_runner_20261128`。准备覆盖真实两socket、团长原boss3实例、成员本人Store、独立scene、唯一NPC owner、完整发送后交付以及Portal共享首领展示，10项尚未运行。多人雷击、救援、原F及首领1至3连续共享尚待实现。下一机制m0381挑战雷藏P4六十秒限时准备稿在`merge_tmp/next_mechanic_20261128`，仍未合入和运行。

原F协议核查打开了真实dx12文件（SHA e551b796...），REA的IDA上游返回fetch failed，已关闭REA会话。Shell定点检索仅发现相关交互字符串和原台词`藏之缚！`的chat140019/audio60797，尚不能确定救援消息号/目标字段。证据为LZ内`original_f_probe_20261128.json`、`original_f_table_search_20261128.json`，不把静态字符串当作运行协议证据。

第二轮`leizang_validation_1795822983379060000/validation_result.json`运行余4方法，整体failed、source_stable=true、changed_origins=[]、changed_physical_inputs=[]。修正断言后的两图雷击致死与同Store目标清理通过。另三方法仍在received前置合击入口因缺`static/companions/companion_combat_sources_20261123.json`停止，正在集中核对完整前置依赖。独审`runtime_review.json`静态确认LZ-RUNTIME-001，Runtime._commit在原Tick封存后改变leizang草稿会导致写盘后安装拒绝。候选已增加原Tick准备阶段的收尾调用，公共P1方法正补运行态HP、提交事件及cursor断言，尚未复验。

雷藏独立实体候选已按5份原基线SHA应用准备补丁，共9份overlay，生产未部署雷藏。`merge_tmp/leizang_implementation_20261128/leizang_validation_1795822239834749900/validation_result.json`执行6方法，整体failed、source_stable=true、changed_origins=[]、changed_physical_inputs=[]。两图首次点名与复劈同Store、真实os.replace失败原提案/flow/RNG保留重试两方法通过。三个received施法方法各两图因实体清单缺少`static/mall/sumeru_dresser_interaction_original_20261120.json`未继续到目标断言。死亡用例两图失败在旧断言把feedback_damage等同HP差，实际原pipeline保留致死攻击全额反馈并将HP扣至零。已只修测试为`hp_after=max(0,hp_before-feedback_damage)`，保留原死亡清理断言，测试SHA更新至c59b65f8；补依赖及复验尚未完成。

多人接线只读设计在`merge_tmp/leizang_implementation_20261128/multiplayer_design.json`。原RaidTeam/龙首山共享NPC、本人Store来袭与串行战斗队列可复用，实际共享准入及救援尚未实现。四个智能体继续分别准备共享准入、隔离依赖、runtime独审和下一机制，重测试由主线程串行执行。

## 2026-11-28 阿筑发布验收与部署

阿筑生产部署已经完成。`release_validation_1795818790141263400`在最新dungeon_journal.py下来源稳定通过，随后部署前又出现fashion_youyu_cast.py、native_fashion_spatial_cast.py增量，仍在写入前停止。runner增加`--run --deploy`将原完整验收与原部署核对顺序连接，保持全部SHA门禁。最终`release_validation_1795819849873057200`七阶段来源稳定通过，`deployment_1795820361618967600/deployment.json`为applied_verified，157文件全部应用、pending=null、rollback=[]，1634份冻结来源核对完成。

部署后生产真实入口复验`production_smoke_1795820459496975900/smoke_result.json`为passed、source_stable=true、changed={}。2个方法覆盖启用生成器与两图拾投扇公共流程，移除原测试启用patch后仍由生产factory自动绑定；实际resources与生产azhu.json一致。全程生产写入0、正式角色访问0、边界拒绝0，原临时角色目录已清理。客户端保持关闭，client_observed=false。

八条阿筑资料已更新生成器并生成台账，见`merge_tmp/azhu_ledger_update_20261128/application.json`。只变更m0357–m0360、m0372–m0375的status/evidence/remaining，其他709行相同。717总计现为294部分实现、107离线行为已测待客户端、316机制待实现（其中4条尚无最终runtime绑定）。共享多人、原F与普通2人/挑战4人燕无继续待实现，goal_complete=false。

继续使用原四个智能体。候选现153份文件，生产覆盖台账106条。蝙蝠原零时长取消与共享来源修复后，`test_result_1795802890089390700.json` 的24项中23项通过，余一项仅拒绝原因断言需兼容真实共享冷却顺序。修正该断言后，单项与镇派9项共10项在 `test_result_1795803030854576100.json` 来源稳定通过。新增9项真实共享冷却来源、合法续段与写盘失败重试在 `test_result_1795803082946811400.json` 来源稳定通过。

完整实体发布 `cloud_body_review/release_validation_1795803150547578500/validation_result.json` 已通过，2432份实际来源、7个阶段完成，source_stable=true、changed_origins=[]、changed_deployment_targets=[]。覆盖启用数据1项、两图公共入口3项、wire76项、合同69项、发布11项及career closure和原freezer；冻结1634份来源，4份待部署产物均为本次真实生成。游戏及客户端显示尚未验证。

部署脚本模拟最初因测试临时目录264字符失败，尚未写目标。确认实际部署最长路径224字符后，撤回主线程临时增加的备份短名逻辑，只缩短测试夹具目录。成功、OSError和KeyboardInterrupt回滚三情景均通过，见 `cloud_body_review/deployment_script_checks_20261128.json`。默认计划为157份目标，`deployment_1795817352202332300/deployment.json` 为计划记录。正式apply前发现唯一生产来源 `dungeon_journal.py` 新增量，检查阻止全部写入；当前生产尚未部署。已启动当前生产完整复验，日志 `cloud_body_review/release_journal_refresh_20261128.log`。

雷藏准备稿位于 `merge_tmp/leizang_implementation_20261128`，6个公共入口方法已准备但尚未执行或合入。真实单人点名与复劈、麻痹和HP同Store属于准备范围，共享同实例多人、普通3人/挑战5人、队友近身救援和原F仍待接入。其runtime_enabled=true仅为隔离准备稿，生产未启用。717总目标和client_observed继续为false，当前不提高完成数量。

## 2026-11-28 生产增量合并与妹妹边界回归

本轮继续使用原四个智能体。40份已识别生产差异已按原 production_snapshot 三方逐段合入阿筑候选，保存生产原件、候选修改前字节、逐段diff和人工冲突解决。28份无文本重叠170处改动见 `merge_tmp/nonoverlap_apply_1795795076109622100/merge_manifest.json`，余12份含原两处partial接口见 `merge_tmp/overlap_review_1795795062391929500`。妹妹follow/runtime/incoming三份覆盖及道法、苍龙调息逻辑时间两份覆盖已登记，latest_production_merge.json共93条；本轮实际核对这93条生产SHA无剩余差异。性别延迟队列保留原boundary、观察和received fallback，驱影隐式和光/撤退等待同步原单步认证。

妹妹原follow/incoming兼容8项在 `test_result_1795794422247893700.json` 来源稳定通过。合并后新增4项在 `test_result_1795796008322735900.json` 中3项通过，整体1失败且 source_stable=true、changed={}。通过项为Incoming与Proposal嵌套内容篡改拒绝，以及跟随真实IO超时保留原动作后忽略迟到答复并恢复新任务。失败项的action.at+30期限已经通过，最后测试只执行了发送入队，未继续poll。补足原发送轮询后，延迟妹妹致死单项 `test_result_1795796091743168200.json` 来源稳定通过，处理晚1.46秒，ready_at仍为原action.at+30，leave实际一次。

合并后的131项驱影/目标位移/妹妹兼容断言全部通过，见 `test_result_1795796492129022700.json`。该轮生产 cultivation_state.py 从5f785cca变为e1cea775，source_stable=false，保留为不稳定整组。随后115项原兼容在 `test_result_1795796671707526000.json`、余16项驱影动作边界在 `test_result_1795797103326516600.json` 均来源稳定通过。挑战11618无prebind真实首次召唤、两图死亡原子重试及移动跟随4项在 `test_result_1795796773718824900.json` 来源稳定通过，挑战首次received绑定1次、四点、spawn/sendall1次、ACK安装1次，连续4个花伤窗口12次各5000结算。发布计划2290来源文件检查通过，完整发布验收尚未执行。

随后完整隔离发布验收 `cloud_body_review/release_validation_1795797753272007500/validation_result.json` 完成76项机制审核、69项合同测试、11项发布测试和career_closure，原freezer因缺少藤原安圣4份分身原始NPC资源失败。该轮整体status=failed，尚未执行最终来源稳定校验。发布视图清单已补入4份确切XML，完整复验待后续执行。道法重查/撤退/同边界写盘重试3项在 `test_result_1795797452658970400.json` 断言全部通过，但生产cultivation_state.py运行中变化，source_stable=false，正按当前来源串行复验。93条ledger再次核对时仅生产travel_state.py出现新差异，正在保存三方合并准备稿。

道法三项第二次整组复验 `test_result_1795798423076052500.json` 断言全过，生产achievement_progress.py漂移，仍保留为来源不稳定记录。改为独立方法后，连续重查/单次撤退、同boundary原job与ticket写盘重试、真实地面超时分别在 `test_result_1795798552839894800.json`、`test_result_1795798676563401800.json`、`test_result_1795798729515056900.json` 来源稳定通过，三份均passed=true、source_stable=true、changed={}、details=[]。

travel_state.py新增生产震木状态/预约体力校验已在核对三份原件SHA后逐段合入，原阿筑active/pending旧档迁移完整保留。准备稿及应用证据在 `merge_tmp/travel_state_review_1795798230985397100`。合并后震木存档、真实入场重试和阿筑旧档兼容11项在 `test_result_1795798809469319400.json` 来源稳定通过。

妹妹在场与QLS组合两图分别在 `test_result_1795799023621080000.json` 和 `test_result_1795799250973659900.json` 来源稳定通过。临时雪衣初始HP/max30万、合法8级QLS及预先安装的高防御面板，原NPC仍报价结算。65秒原扇伤触发主人25%HP复起，同刻后续3次命中保护，一次os.replace故障后原提案2次尝试、1次成功/安装。妹妹实体、presence buff及生命代次保留，后续9个公共历史窗连续。挑战首轮 `1795799159591353500` 断言通过但identity_state生产漂移，保留为来源不稳定记录。

候选生成器与azhu.json已准备启用单人公共入口，candidate的runtime_enabled=true、client_observed=false，生产仍为false。准备/应用证据在 `merge_tmp/azhu_enable_candidate_20261128`，完整发布将使用这份实际启用数据，并在物理隔离视图验证原生成器一致性。共享同实例多人、原客户端F交互及普通2人/挑战4人燕无点名仍待接入并验证。最新生产Entry共享冷却增量已逐段合入，历史动作门禁及安装沿ActionRead.at，普通入口保留原时钟，见 `merge_tmp/native_entry_runtime_review_1795799270981508600/application.json`，兼容正在运行。latest_production_merge.json现95条。

启用数据与生成器单项在实体发布视图 `release_validation_1795799689150850900`、`release_validation_1795799878267296700` 均通过，后续wire审核因原隔离Runtime夹具缺少新增共享组依赖fashion_summons失败，两轮整体均failed。已按确切非零组收窄无关技能的服务读取，并给原副本/公共地图测试夹具绑定真实FashionSummons及同一时钟。中间13项 `test_result_1795800017324497400.json` 来源稳定失败，4个subtest均为公共地图夹具尚未补齐的同一原因。补齐后13项 `test_result_1795800146715601500.json` 来源稳定通过。18项共享组及阶段组合 `1795799635182281300`、4项定向 `1795799857345967400` 断言均全过，但分别cultivation_state/identity_state漂移，保留来源不稳定记录。发布runner现同时执行真实文件中的两图公共入口65秒金扇拾取/投掷。第三轮启用发布正在执行，日志 `cloud_body_review/release_enabled_fixture_fixed_20261128.log`。ledger现97条。

实体发布 `release_validation_1795800204285107200` 的启用数据阶段通过，公共入口登录因隔离视图缺少掉落池资料 `all_normalized_pools.json` 失败。随后按两图真实公共入口跟踪全部读取，`test_result_1795800450835979300.json` 为passed=true、source_stable=true、changed={}、details=[]。实际依赖见 `cloud_body_review/wire_input_trace_1795800451590976000.json`，已纳入发布runner，当前计划2427份实际来源。历史共享冷却两图首次验收 `test_result_1795800621050573200.json` 来源稳定失败，均在测试读取拒绝结果不存在的reason字段时抛KeyError，原Store失败重试和历史冷却安装断言此前已通过，正在修正测试断言。生产native_entry_runtime.py又有新增量，已交由原智能体按三方基线准备。

生产Entry又新增全部正时长组0门禁及普通技能组0安装，已按三份SHA逐段合入候选，见 `merge_tmp/entry_increment/1795800779127823100/application.json`。保留ActionRead原时刻及仅存在绑定时访问共享服务。合并后职业条件13项 `test_result_1795801001119195200.json` 来源稳定通过。部署差集53份独审确认47份新文件、6份覆盖文件，6份生产增量均已核对并补入ledger，现103条，证据 `cloud_body_review/deployment_overlay_review_20261128.json`。阿筑模块顶部过时禁用说明已按现有实现纠正。

原三舞及复起测试已完成可移植调整，ReplaySession使用夹具同目录DAT，原复起流程现覆盖11617/11618，原人工终死边界初态保留。实体发布 `release_validation_1795801104819049000` 正在执行启用数据、两图公共入口拾取/投扇、完整三舞至165秒换轮、两图复起重锚及后续wire/closure/freezer。部署脚本 `cloud_body_review/deploy_candidate_release.py` 已准备SHA核对、逐文件备份、原子替换与错误回滚，尚未执行部署。

实体发布 `release_validation_1795801104819049000` 的启用数据及3项两图公共流程均通过，覆盖拾取/投扇、165秒第二轮、人工终死边界后的死亡复起和17点重锚。随后76项职业审核来源稳定失败20处，原始完整共享冷却拦住已有连招/早激活，另有4项测试在新增公共冷却未结束时请求下一招。按真实组0截止推进夹具后4项 `test_result_1795801654298088900.json` 来源稳定通过。

候选原FashionSummons增加实际共享组来源记录，private/world沿已有真实recast租约，仅对本root安装且截止/总时长匹配的非0/9完整CD组保留续段，不重新安装其长冷却。两受影响职业模块46项 `test_result_1795802102514322600.json` 来源稳定通过。两图历史共享冷却4项 `test_result_1795802212543273500.json` 来源稳定通过，真实15309001付款失败后同boundary重试，15314001历史请求仍在组0/9内被拒，墙钟已过期也不提前放行，后续真实历史时刻到期后一次成功。

原蝙蝠掠夜及镇派合计33项 `test_result_1795802581195045900.json` 中镇派断言通过，蝙蝠取消9项失败，整轮生产native_hair_palette变化，source_stable=false。已核对原17103101取消行的cdLength=0、gcdGroups=[0]、gcdLengths=[0]、gcdFactors=[0]，候选复用已提交护盾的取消资格，取消沿零共享组且不重装开启时的400ms/23秒冷却。蝙蝠原模块正单独复验。当前候选152文件、ledger105条。原件在 `merge_tmp/shared_cooldown_recast_20261128`。

部署脚本独审指出并已修复4处实际恢复问题，验收现在封存生成产物目标的原SHA或不存在状态，deploy核对输入清单artifact哈希，记录采用原子写入，持久记录pending并在中断或单文件恢复失败时继续回滚。原件在 `merge_tmp/deploy_review_fix_20261128`。尚无通过所有阶段的完整启用发布记录。

本批未部署和实机验收，717条机制完成数不因上述局部回归上调。游戏继续保持关闭，测试使用原临时角色夹具。

## 2026-11-25 至 26 日阿筑隔离候选接线与四路核对

当前工作目录为 `static/dungeons/reference_mechanics/azhu_integration_20261125`。所有本批修改位于其 `candidate/`，阿筑 `runtime_enabled=false`，尚未部署或实机验收。游戏按用户要求关闭，本批检查使用临时角色。总目标仍 active，717 条机制台账完成数未因局部回归上调。

11月26日续接完成旧档首窗口恢复修复。合法started旧档初始化地面等待期间保持机制暂停，Timeline、事件时间映射和Replay共用原职业窗口捕获时刻，后续仍从已提交cursor连续推进。`test_result_1795675536080629900.json`单项来源稳定通过，验证11618恢复后100ms产生原5000花璇伤害、首窗安装和重复poll不重结算。`test_result_1795675203944669300.json`中复起生命周期单项通过，但整组因首窗测试旧identity字符串断言失败，不能记整组通过。

普通11617同刻多扇耗盾与实际os.replace失败重试已由正常Coordinator、真实ReplaySession蝙蝠请求和原Timeline验证，`test_result_1795676579150099600.json`单项来源稳定通过。隔离角色初始HP1亿、气30000；71000ms同刻8扇，首扇吸收21000并耗尽气，后续7扇沿用零气扣HP。失败后Store、HP/气、盾、Entry、机制和cursor均保持，原封存提案只成功写入并安装一次，后续poll不重结算。两图化剑/蝙蝠防御四场在`test_result_1795672587352346800.json`断言通过，该轮生产native_achievements漂移，未记为来源稳定整组。

挑战11618同一正常入口多扇耗盾及失败重试单项也来源稳定通过，见`test_result_1795677496240363900.json`和`cloud_body_review/public_shield_retry_11618.log`。两图各自同刻8扇、replace两次尝试中仅一次成功写入和安装，汇总为`cloud_body_review/public_shield_retry_acceptance.json`。首次成就条件同步的原登录/重新选角单项在合并后来源稳定通过，见`test_result_1795677425046340200.json`。后续为实体发布收集依赖时同项再次通过，见`test_result_1795678432461486600.json`。

普通11617真实QLS保命原子重试单项来源稳定通过，见`test_result_1795679494987659600.json`。临时初态为合法8级QLS、9000万HP，正常采样到自然扇伤致死，复起为25%HP，同刻后续扇伤和花璇均由原神王保护免除。一次os.replace失败后原HP、QLS、Entry、Store、机制及cursor保持；同一封存提案仅成功安装一次，随后三轮公共poll未重复复起。前一轮`1795679187631781200`因测试误要求同刻均为fan而失败，已改为保留实际全部fan/flower来源；业务实现未因该夹具改动而变化。

普通11617两次自然花璇命中之间的职业/NPC接续已来源稳定通过，见`test_result_1795679580393513900.json`和`cloud_body_review/public_interleaving.log`。25200ms花伤后经ReplaySession收到龙吟三破，25621ms一次付款、26041ms原阶段命中，30871ms原NPC攻击造成51127伤害，30900ms后花伤沿前次Store及cursor结算。挑战11618同一路径在`test_result_1795680945544886900.json`来源稳定通过，原NPC伤害65058。首轮挑战断言通过但story_opening生产源码漂移，保留`1795680747989985500`为不稳定记录。伙伴周期仍待验。

挑战11618的QLS同刻复起保护与原子重试在`test_result_1795680057067207700.json`来源稳定通过。自然87000ms致死后同刻fan/flower共5次受保护，replace两次尝试、成功写入与安装各一次。

雪衣career11即使尚未召唤妹妹，也会在首次自然25100ms花伤被原EventRead的伙伴来源检查拒绝。`test_result_1795681256142627300.json`稳定复现，拒绝前后Store、Entry、cursor保持，未写入伤害。候选已接入原SisterOwner生命周期捕获、历史时刻事实和终死同Store退场，后续验收见下。此前`1795680836591229200`仅为测试在初始化清空采样后未提供新样本的前置失败，已用原TerrainBridge输入修正。

上述雪衣来源修后5个独立单项均已来源稳定通过，每次报告均为passed=true、source_stable=true、changed={}，范围为普通11617临时200级雪衣。未召唤与真实received召唤、四点地形、sendall一次及原ACK后，分别连续提交12次自然花伤。召唤在场的25100/25200ms两击同窗扣10000，os.replace失败后原边界及提案重试，2次写入尝试中成功1次、安装1次。致死用例隔离初始HP/max为5000，服务建立前经sync_shenbing_profile将fight索引5、10、96、97、159各设为2147483647，原NPC报价与调度继续执行。25100ms花伤5000致死，妹妹移除token同Store提交，death包1次、leave实际sendall1次，后续3轮poll保持唯一结算。其余4项初始HP/max为1亿。首次正常绑定用例prebind=false，原Coordinator绑定1次后连续6次花伤接续通过，见`test_result_1795684803449447000.json`。各次报告、日志数值、来源SHA及前置失败已汇总。[妹妹历史验收汇总](D:/天涯明月刀/analysis/codex_takeover/static/dungeons/reference_mechanics/azhu_integration_20261125/cloud_body_review/sister_history_acceptance.json)

真实follow移动已在`test_result_1795792771127499400.json`单项稳定通过。原四点地形一查询一答，移动Store两次尝试成功一次，原移动sendall及ACK各一次，历史续窗通过。日志记录原NPC技能233002与233012分别对妹妹扣6135、8180，HP从1亿连续降至99985685并沿跟随到点安装保留。

普通11617与挑战11618主人自然花伤致死的同Store妹妹退场失败重试，已在`test_result_1795793637221013600.json`两项稳定通过。两图均于原Timeline 25100ms花伤致死，隔离初始HP/max为5000，沿用上段防御面板，致死前实际HP为4997。每图真实os.replace失败一次后，同boundary、原伤害draft与原移除提案重试成功，两次写入尝试成功一次，事件及移除各安装一次。失败时状态与cursor保持，成功后cursor推进原batch.after。真实socket中主人death、妹妹leave及presence buff_remove各一次，后续3轮poll保持唯一结算。

原`static.skill_semantics.test_career_sister_follow`及`test_career_sister_incoming_production`合计8项兼容回归，在`test_result_1795794422247893700.json`稳定通过。上述follow、两图死亡重试及8项兼容报告均为passed=true、source_stable=true、changed={}、details=[]，报告与日志SHA及运行来源已登记。待补验范围为挑战11618无prebind首次绑定及召唤存活后的连续自然花伤、follow原NPC妹妹受击的定向回执及主人HP断言、妹妹在场与QLS复起组合。717台账本次完成增量为0。

另稳定复现初始化期间真实物品到期提交后，非法商城请求解码异常留下旧Store基线，见`test_result_1795676732283042500.json`，该通过结果表示缺陷复现成功。候选initializing_request改在finally同步同一初始化请求已成功提交的角色状态，原异常继续传播、出生草稿保留。修后异常路径、既有初始化用药3项及原历史切窗5项共9项来源稳定通过，见`test_result_1795677224133374800.json`。

候选发布仍在实际验收。实体视图`release_validation_1795679622994891000`已通过76项机制审核、69项合同测试、11项发布测试及原career closure，实际生成23发布行、5held。原freezer随后拒绝神兵catalog中指向生产目录的两项绝对来源路径，正在修复路径与生成器。完整冻结尚未通过。从龙蒲牢武曲11111024原字段64减冷却3000ms一次及失败重试两项来源稳定通过，见`test_result_1795676994743845100.json`。最新生产首次成就condition_values增量已逐段合入career_session/native_cultivation，备份位于`merge_tmp/achievement_initial_1795677298905480100`。

候选已接普通施法阶段、MP/轻功资源、原位置与地面观测应用、商城购买、移动停止、唐门伙伴发送/ACK/原阶段/镜像ACK、逐笔奖励及首领位置/警戒/攻击/追击/脱战。Store失败保留原动作边界；脱战动作完成后缓存回执，生命周期写入重试不会重复执行动作。原日志磁盘写入失败改为可见错误记录，避免已提交死亡事务被日志异常截断。完成回执现在同时核验目标集合、对象身份和全部字段。

已完成且来源稳定的专项证据如下。测试范围有重叠，不合计为独立机制覆盖。

- `test_result_1795620101466788500.json` 唐门11项通过，包含两次Store失败后同job重试，阶段预算与原身份保留。
- `test_result_1795620098655190900.json` 职业Tick6项通过，含两图延迟执行、同边界未到期、Store失败、原pending保留。五毒首段优先与普通Coordinator接线仍在验证。
- `test_result_1795619787282733400.json` 真实Actions队列脱战失败后重试通过，已完成动作不重放，首领只重置一次。
- `test_result_1795620037978900000.json` 调度资源顺序与失败重试两项通过。旧测试固定轮询次数已改为等待完整NPC动作序列，并保留一次结算断言；职业Tick接入后正在重跑。
- `test_result_1795618591533211200.json` 移动停止及SkillFacts五项通过。日志故障与普通阶段九项在组合运行中通过，但该组合的旧调度断言失败，不能记为整组成功。

截至 11 月 26 日，导航离场已在等待历史/地面动作前执行，原经验结算门控保留。阿筑初始化与动作地面查询各自保留原 8 秒期限，桥清除过期 ticket 后仍能结束等待。Portal 及日志故障 14 项来源稳定通过，证据 `test_result_1795620829352771500.json`。两图初始化超时、超时后的离场共 4 项来源稳定通过，证据 `review_boundary/test_result_1795621735577188800.json`。

云体等待恢复已接入新的真实 PollBoundary，原收到请求的观测保留，恢复使用新边界封存的 Air/height。修复高空规则读取不到顶层观测的问题，以及 Gameplay 拒绝后遗留 preflight 预约的问题。匹配原请求的失败或提交前异常会回收新预约，并恢复旧同 key 对象和满 256 项时被逐出的首项。云体 6 项来源稳定通过，证据 `cloud_body_review/fixed_4_stable.json`。职业 Tick 与拒绝收尾 12 项断言通过，但生产 `native_career_description_selection.py` 在运行中变化，不能记为来源稳定整组，见 `test_result_1795623764488008100.json`。

普通阶段生命周期 8 项来源稳定通过，见 `test_result_1795623594489808300.json`。调度 12 项在 `test_result_1795623470893711600.json` 中全部通过且来源稳定，该命令误带不存在的 `test_entry_lifecycle_boundary` 名称，整次报告仍为失败，随后按正确模块名完成前述 8 项验证。Buff 到期及临时技能 9 项断言通过，见 `test_result_1795622969139116500.json`，该轮有 4 个生产依赖发生变化。完成回执独审 14 项断言通过，见 `review_boundary/test_result_1795622728953859800.json`，该轮同样有来源变化。

四路智能体已交付重施放窗口到期、血衣/天香引导清理、原阶段重试及镇派刷新。接线顺序为 retry→tick→sequence→expiry→channels→entry→town。原 retry 有可执行阶段或尚存等待行时跳过本轮后续 Entry 步骤，town 仍在尾部执行；全部失效行被清除时同轮继续。五毒首段保留先于周期、窗口到期和 Buff 清理执行的优先规则，镇派尾部按原 Skills.poll 顺序运行。

- retry 12 项来源稳定通过，见 `test_result_1795625466565551200.json`。包括原阶段只结算一次、逻辑时刻与 IO 退避分离、Store 失败同边界/同 row 重试、取消与过期、同 key 替换保护、空包但实际执行的 retry 仍占用本轮、全部失效后同轮继续和 town 尾部顺序。
- 血衣/天香清理 7 项来源稳定通过，见 `test_result_entry_channel_cleanup_7_1795625575883843100.json`。真实引导来源、两图血衣期限、天香已提交中断与 Store 失败均覆盖，清理零 Store 写入，后续阶段无误发。
- 重施显示窗口 8 项断言通过，见 `test_result_1795624892642327600.json`，该轮调度接线及两个生产依赖变化。原 Views 提案用于精确认证显示租约撤销与冷却回包。
- 镇派 8 个方法分轮通过，结果逐项见 `cloud_body_review/TOWN_RESULTS.md`。首轮 5 项通过、2 个方法夹具失败，修正夹具后的 4 项定向检查来源稳定通过，包含真实 Buff 到期后的面板刷新、重复轮询及五毒首段后的真实调度顺序。
- 新顺序的主调度 12 项断言通过，见 `test_result_1795624949719355200.json`，运行时仅生产 `fashion_wenxin.py` 变化。最终调度与 Buff 到期组合 21 项断言通过，见 `test_result_1795625696329231800.json`，运行时生产 `native_social.py` 与 `native_player_combat_relation.py` 变化。真实 Coordinator 职业 Tick 定向 1 项通过，见 `test_result_1795625665112205500.json`，该轮生产 `native_social.py` 变化。这两轮均未记为来源稳定整组。

六种天气技能的原 IsInMap 条件均禁止阿筑 11617/11618，针对两图的全部原条件求值来源稳定通过，见 `test_result_1795625371464520900.json`。真实已成功天气施法经原 transfer_scene 清除的用例也已通过。该天气轮询分支在本场准入范围内没有可保留状态，无需为阿筑新增天气 owner。

普通背包移动/分堆与两种即时恢复药品已接入隔离候选 ActionRead。沿原 Items、Inventory、BagTransfers 和 ItemEffects 计算草稿，原 Store 成功后安装物品、资源、冷却与 GUID 分配器。真实 ReplaySession 请求入口 6 项来源稳定通过，见 `test_result_1795626710782068800.json`，覆盖两图 HP/MP 恢复、原请求时刻的冷却、重复使用拒绝、移动/拆分/合并/交换、同槽与无效数量、存档失败后同 boundary 重试。前轮 `test_result_1795626535421228200.json` 同样全部断言通过，生产 `native_sailing_quests.py` 发生变化的记录保留。

神刀风火原已付款来源、单 job 预算与 Store 失败恢复已接公共动作，原专项及入口共 12 项来源稳定通过，见 `review_boundary/review_entry_fenghuo_12_1795627009158703600.json`。新增真实 Actions 队列失败重试用例已在组合检查中通过，包含天香旧失败的该组合未记为整组成功。

天香伞首次 DEFAULT 等待、伞地形恢复、目标拉动地形重新报价已接原动作。原 5 项专项来源稳定通过，见 `test_result_1795627984966787600.json`。完整 Coordinator 路径复现并修复了旅行模块在动作队列外写入本地角色 Store 的缺口。旅行落点保存现使用本次历史位置，成功写盘后安装，失败保留原位置、查询结果和动作边界。旅行 2 项与天香 6 项共 8 项来源稳定通过，见 `test_result_1795629188924248300.json`，包含两图落点保存、同边界失败重试、真实 received→两次地形→一次命中。目标运动后续修复及验证已完成，见下方持续目标位移交付记录。

妹妹/傀儡召唤等待已接公共请求和轮询。7 项全断言通过，见 `test_result_1795629519082866000.json`，运行中仅生产 `story_opening.py` 漂移。原初次等待测试误把环境 drain 回包算作施法回包，现精确比较环境包与原动作回调包，首次等待回调仍要求空包。蝙蝠、真武驱影、血衣逆骨尘公共槽位已接，完整调度和部分手动入口仍在补验。

远端镜像在阿筑当前正常准入路径中不可达。两连接正常入本创建不同实例，原 Delivery.wanted 限定同实例，真实转场清理旧 pending/retry/queue。证据见 `cloud_body_review/IMAGE_RESULTS.md`、`image_reachability_2.json`、`image_scene_reset_1.json`。正常双连接7项断言通过但生产依赖漂移，真实场景重置1项来源稳定通过。该结论不构成共享阿筑入场支持。

11 月 26 日继续补齐自身位移、反击地形及专用后台步骤。苍龙等自身位移在每次恢复时重新认证原阶段、状态和目标，只复用地形并保留原 IO 期限。真实成功安装、存档失败同边界重试、移动重查、取消、超时、同 key 替换与太白飞燕顺序共 11 项来源稳定通过，见 `test_result_1795632531729231600.json`。公共目标选择保留 ActionRead，历史 wire 坐标统一整数，修复成功位移恢复和真武驱影插值位置的原合同错误；驱影插值专项来源稳定通过，见 `test_result_1795631924019000400.json`。

反击地形等待现在保留原 PendingAction、boundary 和已推进的环境窗口，恢复时重报原攻击，逻辑时刻与地形 IO 期限分别使用原动作时刻和现实单调时钟。上善及爆魂超时仍结算原反击并省略退步，Store 失败保留原 job、攻击槽和 RNG。补齐守势定力保护及爆魂入站最终 HP 的阿筑事务封存，真实物品背包签名改用原 dataclass 内容。新增反击 5 项、原反击 9 项、NPC 调度 14 项和死亡退出 11 项共 39 项断言通过，见 `test_result_1795633114399937600.json`；该轮仅目标位移源码发生变化，未记为来源稳定整组。两项原爆魂来袭专项来源稳定通过，见 `test_result_1795631927015042900.json`。generic 目标来袭位移的真实可达来源尚未证明，不计为已验收。

重登录脱战测试已迁移到正常 ReplaySession/Coordinator 调度入口，保留首领重置、计时与实体清理及历史 epoch 全部断言，单项来源稳定通过，见 `test_result_1795632823658326100.json`。旧测试直接调用已退出活场调度的 Runtime.poll，不再能覆盖实际脱战步骤。NPC 等待用例继续验证其他 owner 不消费反击地形，原攻击步骤现在允许恢复同一 pending。

两种持续回复药品 9554005/9554006 已接原使用请求与后台单步。首次 50%、15 秒后 50%继续沿原药品规则，持久化期限使用 ActionRead.clock_pair 推导的历史墙钟，冷却使用动作单调时刻。原 Store 成功后安装背包、资源及冷却，OSError 保留原边界供队列重试。专属与原药品回归共 15 项来源稳定通过，见 `test_result_1795633071121654300.json`，正常 Coordinator 后台槽已覆盖。

真武窗口、五毒专用 Buff 到期及五毒 marker 尾部已接公共 Skills 原顺序。当前 15 项专用断言通过，见 `test_result_1795632345248862000.json`，该轮目标位移源码变化。飞雀 landing 已接 NPC position 后、engage 前，每动作处理原一个 pending。丐帮 XP 与旧 Skills.pending/真武 driver_tail 的本轮结果见后文，其他非施法 Store 请求仍须继续核对。静态真实 profile 检查 `skills_fallback_reachability.json` 显示关闭描述语义时六种 CT_POSTPONE 仍走旧 pending。

持续目标位移独审的两个缺陷已修复。路径准备和安装前完整核对原目标集合、身份及嵌套状态，拒绝额外 HP/攻击期限/定义变化；真实新施法取消路径时按原动作边界插值并发送精确 Stop，Store 失败保留旧路径供同边界重试。双方方向均缺省的同点地形可以恢复，已有终点经过原 Tick Store 后完成去重；血衣妹妹真实召唤、发送 ACK、逆骨尘、落地 Tick 和非零 150cm 目标运动均已通过。最终 9 项及原兼容 4 项、重绑 1 项分批来源稳定通过，见 `cloud_body_review/TARGET_MOTION_FIX_RESULTS.md`，四份交付于北京时间 2026-11-26 03:08:26 复核 SHA 冻结。

旧 Skills 六种 CT_POSTPONE 已通过真实 received、延迟单次命中、晚执行目标插值、取消、越界空段及原 Store 失败同 boundary 重试。13 项来源稳定通过，见 `test_result_1795635976089196400.json`。真武 Window 三方法及 admission/arm/impact_reason 已使用动作时钟，Window 单项和 description=false 的三项调用分批稳定通过，见 `test_result_1795651694474213900.json`、`test_result_1795652560397847000.json`。完整 20 项断言通过，见 `test_result_1795652802257327800.json`，该轮飞雀源码变化，未登记为来源稳定整组。主调度新增接线后的 12 项来源稳定通过，见 `test_result_1795634852637437500.json`。飞雀已有 10 项来源稳定通过，见 `test_result_1795634759006950500.json`，关闭描述语义时的旧飞雀首次请求和完整后台正在补验。

物品到期已接公共后台槽和请求前同 boundary 的独立步骤，已穿装备调用原 profile 准备与安装。普通物品原动作 5 项及原普通调用 2 项分批稳定通过，见 `cloud_body_review/CULTIVATION_EXPIRY_RESULTS.md`；公共请求、后台和已穿属性接力仍在验证。实际复现的旧后台缺口是到期删除已写盘后，职业历史窗拒绝 Store/属性变更。

装备到期后的神威已付款状态清理暴露了首次 DEFAULT 被拒绝时的完成凭据缺口。候选现精确认证一次原阶段发放及随后原取消，核对阶段字段、取消计数、普攻组合清理和原 Store/目标不变量。神威真实 received 后完整 Coordinator 轮询单项来源稳定通过，见 `cloud_body_review/cultivation_expiry_paid_status_fixed_1.json`。新增首次拒绝及阶段/状态额外改动拒绝两项来源稳定通过，见 `test_result_1795655217066879000.json`。原发放、retry 和生命周期 21 项断言通过，见 `test_result_1795654782977733000.json`，运行期间 story_opening、achievement_events、native_key_boxes 生产依赖变化，未登记为来源稳定整组。

商城动作原处理捕获 OSError 后返回失败包，导致请求队列过早结束。候选在原 handle_request 增加仅供动作调用的 IO 异常透传，普通调用保持原错误反馈。正常请求同边界 Store 失败重试及原普通调用兼容两项来源稳定通过，见 `test_result_1795653619882349900.json`。

本轮已逐段合入 native_cultivation 的心法事务及 native_dungeon_runtime 的羽林宫断线死亡恢复生产增量，保存于 `merge_tmp/1795655417881699200`。真武 shadow 原件与当前生产逐字节一致，已补登记 `latest_production_merge.json`。天香已安装目标路径在到期属性安装期间的 profile 身份中间态另在复验，当前允许范围绑定确切准备能力、已成功 Store 和原安装回调。

丐帮 XP 完整 16 项断言通过，见 `test_result_1795655981188217900.json`，运行期间仅生产 achievement_events 变化。原伤害提案与完成核验现在共用一次 death_at，修复真实击杀跨墙钟秒时奖励 travel 草稿不符；包含十阶段、旧语义正常入口和失败同 boundary 重试。较早整组因临时角色清理延后发生 MemoryError 的失败报告保留，夹具已在每场后释放角色和循环引用。

关闭描述语义的飞雀首次 received 已接原 Wudu 调用、付款完成点及 CompletedRequest。同 raw 重复收到时沿 Skills.seen 原去重分支执行，外层 dispatch_cast_request 回收本次未付款预约。最新五项来源稳定通过，见 `test_result_1795656690154996900.json`，包含低于 50% Custom0 只返回一次失败、重复请求无预约残留、原直接落地、两图正常 Coordinator 落地、Store 同 boundary 重试及超时单次退休。此前 adapter 重算与未付款预约残留失败报告均保留。

上述公共接线后的普通 Action 集成与 Coordinator 两槽共 6 项断言通过，见 `test_result_1795655680485198700.json`，该轮六个生产依赖变化。独立审查的原 target registry/motion 四项来源稳定通过，见 `review_boundary/test_result_1795655405020990800.json`。到期 callback 内进一步替换同内容的新 Entry profile 曾稳定复现认证遗漏，见 `review_boundary/test_result_1795656202080532000.json`。ProfileChange 已封存旧 profile 对象并校验其身份。修后两项 callback 内外及两侧 profile 身份回归断言全过，见 `review_boundary/test_result_1795656399908451100.json`，该轮仅生产 story_opening 变化。

天香目标取消后的原 Stop 曾在完整两轮 Coordinator 中仍未出队，稳定复现见 `cloud_body_review/cultivation_expiry_target_delivery_4.json`。原因是阿筑拆分调度遗漏原 _poll_entry 的清理反馈槽。现按原等待条件和 _bianfu_cleanup→_career_cleanup 顺序出队，经 accepted_combat 后发送，位置位于常规蝙蝠/Tick 之前。完整发送与后续轮询不重发单项通过，见 `cloud_body_review/cultivation_expiry_target_delivery_5.json`，该轮 runtime 与 story_opening 变化。另有一次 MemoryError 和一次生产成就模块并发导入冲突均发生在目标用例开始之前，记录保留。

最新合入生产 travel_state 的羽林宫锻造积分存档迁移和 native_cultivation 的背包整理事务保护，快照位于 `merge_tmp/1795656700415565800`。阿筑旧 active/pending 存档迁移与新开战状态两项来源稳定通过，见 `test_result_1795656729727328200.json`。衣柜收藏到期已稳定复现原后台直接刷新 profile 对象后，下一个 puppet-bind 动作的历史凭据失效，见 `test_result_1795656755211839100.json` 和 `cloud_body_review/fashion_expiry_boundary.json`。真实临时唐门经原学习2020146、收藏6100967和保存搭配入口建立条件，Store没有写入，profile指纹相同但对象换代且revision增加。当前已接公共后台/请求前fashion_expiry槽与ActionRead容器，独占adapter及profile安装能力正在实现，此接线尚未验收。

共享 ProfileChange 已扩展衣柜原效果完成凭据入口，仍保留 action.before 和旧 profile 确切对象，成功安装后才封存新窗口。原神威已付费状态清理、合法属性中间态及同内容新 Entry profile 拒绝共 3 项来源稳定通过，见 `test_result_1795657585127224000.json`。独立审查确认原物品到期分支契约保留，衣柜 effects 的签发、安装前状态和安装后来源校验继续由专项实现及验证。

师妹三个后台 owner 的源码核对发现 poll_care、poll_lessons、poll_quests 会直接写本角色 Store，其中 lessons 内嵌 care，care/lessons 可更新资源及 profile。证据 `review_boundary/review_children_background_store_1795657176966.json`。真实领养后跨日界的单项复现来源稳定通过，见 `test_result_1795659914376430400.json` 和 `cloud_body_review/children_background_reproduction.json`。原 care 仅推进 care_updated，零回包、一次 Store 写入，profile 和职业状态均不变，后续 skill_facts 仍因历史 Store 失配中断。公共已接 care→lessons→quests 独立步骤及完成凭据容器，原 owner/adapter 和修后验收正在实现。

两图新增完整轮询路线来源稳定通过，见 `test_result_1795658756294210600.json`，单方法覆盖 11617/11618。临时开启真实 factory，原 Coordinator 自动进战，持续原位置/地面输入推进约 65 秒至三舞金扇，再经原导航 HTTP command 队列拾取、投掷及等待到达，原首领 HP 与 Store 均减去现有离线值 500000，操作回执各一次。普通 NPC 轮询同时运行，未直接调用 drain/perform/控制或手工写机制状态。角色初始高血量与位置、地形回复属于测试输入，客户端图示及原特效尚未观察。

衣柜首两项修后检查记录保留。`test_result_1795660136358424700.json` 发现完成摘要试图序列化 document owner，已改为封存 owner 身份及原值。后续 `test_result_1795660273237605300.json` 中普通收藏到期接力通过，骑乘用例在原1108001准入处被 NeedsStatusFunc 拒绝，尚未到期效果安装；该轮生产 story_opening 漂移。骑乘来源继续核对。独立审查发现原临时技能差分使用执行时刻，已改为动作 at，相关晚执行验证待完成。

师妹 adapter 已封存同 boundary 的原结算草稿及随机结果供 Store 失败重试，原三个方法与完成凭据已落盘，尚待修后运行。独审发现并修正了失败重试前旧 profile 身份/版本遗漏，以及临时固定实际墙钟影响冷却序列化的问题。实际 writer 保留自然时钟，原成就纯准备使用 Store 副本。生产新增 quests 退避从墙钟改为单调时钟的两行已合入，原件及新快照分别保存于 `before_children_background` 和 `merge_tmp/1795660965562221500`。

本批另逐段合入生产 palette 查询及 affix 操作的事务保护、天香当前说明范围选择入口，快照位于 `merge_tmp/1795660302836267400`。生产来源与候选仍分别登记，尚未部署。

师妹六个后台验收方法已分轮通过，汇总为 `cloud_body_review/children_background_acceptance_result.json`。首轮 `test_result_1795661657629267600.json` 的零回包照料、修行属性安装与失败重试身份校验、课程末段结算三项通过，另三项的夹具未正确区分后续环境 Store 或缺少延迟执行后的新位置样本，已修正。定向 `test_result_1795661912843285100.json` 三项全部通过且来源稳定，覆盖旧未到期边界、原毕业与任务奖励唯一结算、写盘失败跨一天后沿原边界重试。首轮两个生产成就依赖变化的记录保留，没有记为六项来源稳定整组。

随后逐段合入生产商城限购查询事务及空结果处理、旧经脉升级凭据补成就、普通师妹赠礼存档校验，原件与候选修改前快照位于 `merge_tmp/1795662046576232400`。装备操作0x496事务锁和经脉成就补记的新公共计算进一步合入，快照位于 `merge_tmp/1795662995146415000`。

普通师妹兼容三项全部通过且来源稳定，见 `test_result_1795663023836613000.json`，覆盖照料先于课程、照料保存失败阻断课程、任务重试使用单调时钟。首次运行因生产天香模块并行编辑出现缩进错误而未进入用例，失败报告 `test_result_1795662945608452100.json` 保留；生产修正后重试通过，本任务未改该天香文件。共享属性三项回归也全部通过且来源稳定，见 `test_result_1795663092034462700.json`，覆盖神威已付款状态清理、原合法属性安装中间态与同内容新Entry属性对象拒绝。

衣柜八项已分轮通过。首轮 `test_result_1795662274247986800.json` 中五项通过、三项夹具问题，运行期间两个生产依赖变化；两项修后检查 `test_result_1795662462223538000.json` 来源稳定通过，最后琉璃身历史边界单项 `test_result_1795662713149928500.json` 来源稳定通过。没有登记为八项来源稳定整组。下一步通过正常Coordinator继续验证两图金扇终杀唯一奖励及生命周期清理。

衣柜最终逐项汇总为 `cloud_body_review/fashion_expiry_boundary_results.json`。其中失败重试注入点为原Store等值提交分支的 `_read_purchase_bytes`，实际覆盖存档一致性读取OSError后同boundary重试。当前到期只更新Entry投影或同步包，正常同步库存下无草稿内容改变，未从本组得到实际写入/替换失败证据。

进一步合入生产羽林宫wood提交校验，以及师妹普通poll_lessons先照料后检查课程进度和退避、face/feed存档校验，快照为 `merge_tmp/1795665035663045200`。师妹 action 分支仍独立执行照料，沿原历史时刻判断。

两图真实导航金扇终杀各一项通过，测试期间来源稳定。证据 `cloud_body_review/gold_terminal_11617_1795665222661168300.json` 和 `gold_terminal_11618_1795665196542117800.json`。原20M/30M首领满血开场，临时神威以校准的测试攻击面板通过原伏龙枪请求压到400000，正常轮询观察春、夏及第三舞后由导航拾取和投掷终杀。原stage_hits和Store记录只有两次HP变动，死亡簿、死亡包和奖励领取各一次，重复HTTP命令拒绝，后续40次轮询无重发。高角色HP、攻击面板与位置/地面回复为隔离输入。

新增公共复起重锚单项 `test_result_1795665282873083500.json` 来源稳定失败。花璇终死、五秒复起、新generation、旧nonce拒绝及旧owner隔离均已执行通过，随后新场17点地面回复进入poll_initialize时报原Store/场景变化，正在定位初始化等待期间的写入；不能将该单项记为生命周期完整通过。两图完整三舞及165秒下一轮刷新检查已新增，尚在执行。

两图完整三舞及下一轮已实际通过，见 `test_result_1795665580755300000.json`。原Coordinator按位置/地面输入推进至65秒春舞、79秒夏舞、93秒第三舞和165秒第二轮，核对18波完成、原首领身份/HP保留、四把金扇换代、导航几何与存档一致。该轮导入的原full_cycle测试类也被unittest收集，合计两方法断言通过，生产story_opening在运行中变化，因此退出1且未记来源稳定。随后仅将测试的类导入改为模块导入以消除重复收集，已运行版本保存于 `before_cycle_repeat/test_azhu_cycle_repeat.py`。

发布来源候选已沿原release收集机制补入50个确切模块及azhu.json，其中39个新增runtime模块，5个新增native_career模块沿原family覆盖。原件和逐项引用位于 `before_release_closure`，候选已登记latest_production_merge；本轮只做AST/语法/路径验证，实际import、closure和正式freeze仍待后续验证。

复起初始化中断已定位为普通Skills尾部的native_career_tick_owner.commit写入内容相同的新Store对象，复现 `test_result_1795666025112156000.json` 的fields为空、scope/boss身份相同。公共Coordinator现在在Azhu初始化期间保留原离场优先门控，仅沿原Runtime消费地面与位置初始化，成功后下一轮进入Actions。原Store身份判断保留。生命周期单项 `test_result_1795667017141724900.json` 来源稳定通过，覆盖无地面时不写Store、同内容外部Store替换仍拒绝、新nonce/17点重锚和旧场清理。初始化/退出四项 `test_result_1795667209768131200.json` 全部断言通过，但两个生产剧情模块漂移，未登记为来源稳定整组。

生产native_entry_runtime的default已完成阶段去重前移增量已合入，快照 `merge_tmp/1795667374395123300`。新舞前终杀检查两图已通过一次HP提交、唯一死亡簿/奖励、后续40次轮询与下一首领推进，但最后死亡包数量出现两份，正在区分实际重复发送与测试收集原因；相邻失败重试和finished_default两项通过。该舞前终杀检查尚未验收完成。

舞前终杀的两份死亡包已定位到原 Entry finish_phase 与阿筑 finish_targets 同时发送。候选仅由历史金扇窗口补发死亡包，普通伤害沿原攻击 owner 发包。两图舞前技能终杀和两图金扇终杀共三方法来源稳定通过，见 `test_result_1795668864596092900.json`，死亡包、死亡簿和奖励均一次，后续40轮无重复。验收汇总为 `cloud_body_review/pre_dance_terminal_acceptance.json` 与 `gold_terminal_acceptance.json`。

最新普通师妹增量的四项兼容检查来源稳定通过，见 `test_result_1795670233117538700.json`，包含真实Coordinator首次后台轮询前的空课程查询照料、照料先于课程、照料保存失败阻断课程以及任务的单调时钟退避。已有课程退避期间仍正常照料的单项补验也来源稳定通过，见 `test_result_1795670418191066000.json`。

初始17点地面等待期间的普通received用药已在两图稳定复现独立缺陷，见 `test_result_1795669985671474200.json`。该报告通过表示成功复现，药品原入口已扣药回血，但下一次初始化仍引用旧Store而报错。候选正在修复原请求与初始化草稿的衔接，尚未取得修后验收结果。原测试和两份修改前源码保存于 `merge_tmp/initialization_requests_1795670196758987800`。

初始化received衔接已通过三项修后检查，见 `test_result_1795672160967871400.json`。正常药品请求成功后，初始化只继承该原请求的新角色状态，保留待提交的原首领instance草稿、17点查询、期限和nonce。初始写盘失败会回滚尚未提交的位置首锚，保留地面回答，再按新位置重试；未将旧请求时间改为重试时间。普通两图用药、重复请求、初始化写盘失败后用药、药品自身写盘失败均已覆盖。此前尝试把首锚失败后的请求排入Actions，会在空窗封存时报捕获时刻晚于原请求，稳定失败报告 `test_result_1795671050613900700.json` 保留，该分支已撤回。

同份 `test_result_1795672160967871400.json` 还包含两图公共Coordinator自动开战后的首次无伤害窗口写盘故障检查。原os.replace失败时，Store、elapsed、位置cursor、资源和动作队列保持原样；下一轮沿同一个已封存草稿成功提交一次，窗口serial及sample_sequence各增加一次。合计五方法全部通过且来源稳定。原初始化、退出、五秒复起等四方法此前也来源稳定通过，见 `test_result_1795670707439329800.json`，该轮早于首锚失败回滚调整。

生产师妹心法操作 `_progress_skill` 的统一Store存档校验一行增量已合入候选，快照 `merge_tmp/children_skill_save_1795670852488196500`。发布依赖首次实际验证已进入原closure，发现隔离文件视图缺少原启动所需 `static/mall/empty_actor_codec/basic.bin`，正在补齐真实输入；尚无完整freezer通过结论。

阿筑继续禁用，本批候选未部署，717 条台账不因上述局部检查提升，总目标未完成。

生产目录仍有其他任务修改。已三方保留 `native_career_action_owner.py` 的真武增量，以及剧情和 Coordinator 增量。11 月 26 日先合入 7 个文件的生产改动，包含物品写盘失败恢复、羽林宫奖励期限和双月桥剧情，快照为 `merge_tmp/1795624207636331500`；随后合入 Coordinator 鱼视图注册及 native_travel 羽林宫断线恢复，快照为 `merge_tmp/1795630737224879400`，归一换行后均无三方冲突。上述合并仅写候选，逐文件生产来源和最新快照见 `latest_production_merge.json`。继续合并应使用上次生产快照，禁止整文件覆盖生产或重跑会覆盖人工修复的旧 rebase 脚本。

谢晋独立核对见 `xiejin_review_20261125/REVIEW.txt`。三图禁跳、三段腾空规避、驱散、打断及失败事务共23项通过，未发现新的单角色离线缺口。原膝撞精确资源绑定、客户端显示及多人路径仍未验收，此次没有重复修改生产。

## 2026-11-24 伙伴AI技能冷却接入

伙伴出战攻击已将AI技能资源中的`m_fCDLength`接入本地世界战斗调度，按毫秒换算后控制后续攻击间隔，保留原4秒最低间隔和首次出手节奏。交战超时随预定攻击时间顺延，并保留原4秒攻击周期对应的16秒超时；玩家协攻的4秒限制未改。

伙伴专项12项及静态伙伴回归146项通过。回归覆盖60秒技能冷却期间维持目标交战，到期后继续命中。此记录对应本地代码与离线测试，不代表客户端实机验收。

## 2026-11-21 蛇王三闪离线判定部署

三图11512/11517/11520的蛇王m0712「落雷（三闪）」已接实际攻击轮转。HP≤20%沿原阶段入口，前两段无伤害，第三段沿原系数、范围、职业防御和Store事务结算；当击时刻真实腾空或半秒内成功提交的原翻滚可规避。每闪间隔1秒、翻滚窗口0.5秒是原资料缺失部分的离线补值。原76580名为「匝地入口」，邻接天雷喊话仅支持关联线索，不声称已经恢复原客户端三闪时序、闪光效果或多人共享遭遇。

候选与部署后生产各60项全过且源码稳定。包含真实翻滚资源/动作/Store回执，前两闪零伤，第三闪一次结算、写盘失败重试，腾空/落地/unknown，退出/死亡/重生及近处已召唤师妹；三闪不被伙伴入口错误接管，普通招式保留伙伴路径。三闪接入后60秒离线轮转：11512与11520各21→27次命中，11517为22→28；这是当前规则下怒斩加速的测量，不覆盖旧版本历史数据。

安装前对最新生产重基，保留并行心剑逻辑和既有成就条件修复；成就修复并非本轮部署。另一次测试虽60项行为通过但源码被外部修改，已保留失败记录并重跑稳定通过。用户要求暂存的陈烽两处测试夹具仍未安装、未重新提交审核。

发布经原构建器实际复核：审核75项、契约68项通过且来源稳定；编译935份Python文件，冻结1241份来源，真实角色存档未变。启动器清单SHA为66786dfad735a0112fdddc1aa0ba0ce733fb5b664458dbed2dc1fa08d19fa111，已逐项回读。证据static/dungeons/reference_mechanics/shewang_thunder_20261121，备份backups/shewang_thunder_20261121。

717条台账仅m0712由阶段映射转为部分实现：83条离线行为测试通过待客户端验收、284条部分实现、346条仅阶段映射、4条来源找到但未绑定。游戏未启动；空气墙可见/碰撞与卡死实机复验仍未完成，阿筑整体候选仍禁用，总目标保持active。

## 2026-11-17 蛇王怒斩等待节奏部署

游戏继续保持关闭。本轮仅将雨夜镇天牢三图11512/11517/11520蛇王m0713「怒斩·索命」接入实际出招调度；存活且HP≤20%时，出招等待及连段间隔减半。XLSX第713行写<20%，阶段表写20%进入P3，采用阶段表边界；原资料未给倍率，等待减半是明确离线补值。原读条、单招冷却、移动速度及控制截止保留，重生无需清理额外标记。m0710夺命伞、m0711辰星坠/风卷狂龙、m0712三闪仍未完成。

原PDF/XLSX SHA和三图原NPC/AI/位置来源已核对。候选8项及部署后实际生产8项全部通过、源码稳定；包含三图阈值、真实伤害与Store失败边界、重生、实际移动和陈烽醉酒半速。三图各60秒实际离线轮转均从22次命中增至29次，不声称最终频率翻倍或客户端已验收。既有回归68项中66通过，另1失败1错误在未改生产基线同样复现：陈烽旧fixture混用map/plane、妹妹固定墙7断言被陈烽复用；保留原失败与基线日志，没有弱化生产墙校验。

发布使用原构建器实际重验：审核75项、契约68项通过且来源稳定，编译590个Python文件、冻结887份来源，真实角色存档未变；安装后逐项回读验证。启动器manifest SHA为6b3ce2b17c3da0d81c58d09917a30587c40d915db3009a0fa22e42b936bb8fda。证据static/dungeons/reference_mechanics/shewang_rage_20261117，备份backups/shewang_rage_20261117。

717条台账仅m0713改变：83条离线行为测试通过待客户端验收、283条部分实现、347条仅阶段映射、4条来源找到但未绑定。总目标仍未完成；空气墙可见和碰撞、用户卡死的实机复验及阿筑整体接线仍待处理。本轮没有启动游戏。

## 2026-11-17 单人退出异常与发布重验

2026-11-17 单人退出修复已部署：真实Coordinator/SoloTeam进入浪客营后，原退出链访问仅RaidTeam具备的team.c并抛AttributeError。最小修复仅对精确RaidTeam读取共享会话，保留原退出Store成功后关闭shared顺序。候选13项通过；部署后同13项再次全过，源码稳定。覆盖11617/11618离线退出、10940原4e2f/5079/cab以及真实双socket RaidTeam队长退出和成员返回原位；物品、货币、修为、周次数没有额外增加。没有把该异常声称为用户所有卡死的已证根因。

生产证据static/dungeons/barrier/solo_instance_exit_20261117；源码备份backups/boss_barrier_20261117/solo_instance_exit_before。原发布证据在补丁前已过期，按原构建器重验：75项审核通过；68项契约测试首次通过但因并行改动native_career_incoming.py/native_player_combat_incoming.py拒绝出证，保留首轮日志；重跑68项通过且稳定后生成契约，原freeze编译581个Python文件、冻结878来源，真实角色存档未变。部署后contract()实读23行，878来源逐项回读无变化。启动器同步指向该完整新manifest SHA 48a5a9f829d38fcd79a7cd70edcfce5135cc5cef0745182441345c0961801fca。全程未启动游戏；freeze只证明来源一致，不提升机制完成条数。

阿筑仍为隔离候选：已实际通过两图17点地面+位置anchor同Store初始化、点名异步落地后的花璇真实职业/QLS窗口、初始化及退出Store故障重试、原接收姿态7项、历史队友离渊37项组合检查、真实伏龙枪跨3秒连段到期及移动边界的一条动作接力。尚缺原Coordinator全动作调度、金扇完整链/多源伙伴与生命周期总集成；不得把上述局部测试视为8条机制或客户端显示全部完成。运行开关仍关闭；空气墙可见/碰撞未解决；717条台账仍82/283/348/4，总goal active。游戏继续按用户要求保持关闭。

## 2026-11-17 通信登记和历史终死事务部署

2026-11-17：游戏已按用户要求退出，当前未重启。29a会话之后另观察到b633会话，其服务端在收到1D6C裸响应前16字节时将其误解为402653184长度并断连；完整24字节入站回声和客户端0xc0000005原生因果未证实。随后b475会话由原启动器-Stop关闭，complete、replay restored、firewall complete、cleanup_errors=[]，相关PID消失。

生产已有并行加入的1D6C完整同连接单次回声处理，本轮复用它，仅修复发送成功后才登记统计回声资格。当前统计producer走普通bytes；保留共享NPC等其他owned发送行为。生产原27项和额外5项检查复现发送失败提前登记，候选35项全过且源码稳定；已备份部署。证据static/dungeons/barrier/statistics_echo_send_20261117，尚未真实客户端命中复验。

阿筑前置统一历史环境最终死亡事务已备份部署9文件。完整职业→BF→QLS后HP0才终死，历史时刻纯准备职业/护盾清理，一次Store后安装并唯一死亡反馈，复起按成功安装时+5秒；保留职业/BF/QLS冷却、Rose、其他来源Buff。Store失败同封存提案可重试；关闭描述语义时基础连击也先在草稿内清理。保留并行shared_npc桥改动。69不同测试分次覆盖通过（原2错为候选loader加载旧map/plane夹具，修loader后定向通过），独立14职业与BF2项通过；部署后实际生产12项专项全部通过，源码稳定。证据static/dungeons/reference_mechanics/langke_azhu_audit/terminal_20261117。

下一步已经转入阿筑两图真实接线：原请求接收时刻/动作提交接力、Timeline→typed环境来源→真实职业同Store、异步地面续算、无伤害窗口、金扇原奖励、factory/生命周期和可见操作。具体接口与验收见terminal_20261117/runtime_next/next.md。runtime_enabled仍false；空气墙可见/碰撞仍未解决，不把发包等同实机成功。717台账仍82/283/348/4，freeze不变，总goal active且未完成。
生产随后并行加入真武自身请求处理；保留该改动后再次执行同一12项终死专项，全部通过且测试期间源码稳定（148.124秒）。复核证据current_recheck_20261117；历史初次部署证据保留。测试结束后native_entry_runtime.py继续被其他任务修改，因此这份结果只证明报告所列源码版本，不宣称后续改版已复测；测试后变化另存post_test_changes.json。


## 本轮实际断线与小胖修复（2026-11-16晚）

用户实机确认下马可用、无念消失，但空气墙仍不可见。29a057cf2d11496f834d191d37c3b78a在10940谢晋实战完成击杀、奖励及474B/C发送；许季鹰开战后张小胖辅助创建在emit重复kind参数处抛TypeError，服务端关闭连接。客户端退出码0xc0000005单独保留，原生栈未取得。会话complete、回放和防火墙恢复、无cleanup错误，未重启游戏。

龙首山和蛟王同类两处日志字段冲突已备份修复部署；改为auxiliary_kind/subject_kind，生产事件kind保留。真实日志签名夹具复现旧故障；龙首山15项通过，蛟王14项先通过，另1旧map/plane不一致夹具按准入目录修正后通过。30不同方法分次通过，旧失败与后续定向结果均保留。来源、SHA、diff、日志与部署证据见static/dungeons/barrier/auxiliary_emit_fix_20261116；实机复验仍待完成。

挑战三次失败已确认在孟长风交互距离：打开菜单后翻滚至331.441厘米，超300厘米；重新靠近后入的是单人本。原挑战function/map/plane正确，最小复现已到入场流程，不因本次反馈放宽范围。墙仍须下一次consumer/visual/collision实测；未将发包视为可见成功。717条台账82/283/348/4保持，总goal未完成。

## 本次通信与取消骑乘修复（2026-11-16晚，已部署待实机）

用户已确认通信修复后的“打开面板正常”；c666会话9次1965/10次1966后继续通信，无error或断开，未出现完整echo消费事件。该会话6次1108002仍为unsupported，属于下马修复前事实。c666已正常关闭，回放/防火墙恢复完成，无cleanup错误。

1108002现按完整原定义和原11017/type41替换来源接通；仅已学1108001且当前自有有效原生11017有资格。保留自身目标、原Needs/PreCast/Logic与付款事务，成功清除骑乘/飞行并恢复速度，已授权后续阶段完成，新请求仍需重新校验。12专项、9独审、2野外动态验证通过；62既有方法中61通过，career4/root14101001在未改基线同样缺_career_cast_owner，未掩盖该既有错误。

首次部署被生产SHA变化拦截，未写生产；最终在最新native_entry_runtime上精确保留共享谢晋并行改动再合并、定向复验。证据static/movement/mount_cancel1108002_20261116/production_validation.json及merge_latest_report.json，原件/备份/原始失败日志均保留。下一步实际下马、攻击谢晋、观察墙与碰撞及退出；尚未实机验收。717条台账82/283/348/4不变，总goal未完成。

## 最新实机故障与墙绑定复核（2026-11-16晚，59图209场）

新增7项已接入：10190三场、10191前两场、11620/11621第五首领。来源分类现为171项原AI、7项同场共享、31项LOCAL原区域，共59图209个owner、176个地图墙key。17项剩余区域定界核对有60个来源SHA、56条DYC记录、17项正负几何断言通过；独立复查此前24项与新增7项，未发现已接绑定的Fence错位。10191第三场错位、10192/10193区域重合、10899缺同位面Fence/RegularArea均不接；另13项跨场景模板仍未闭合。

16项实际回归通过（181.599秒），包含既有墙协议/Coordinator生命周期及全65图运行循环：235条首领记录、231个实际owner，209次474B和209次474C，所有绑定来源分组吻合，无3301。证据：static/dungeons/barrier/expanded209_wall_validation_20261116.json、expanded209_all65_wall_lifecycle_evidence_20261116.json。此为离线临时Store测试，不能替代物理阻挡实测。备份：backups/boss_barrier_20261116/expanded209_wall_before。

实际session db87c6041ad246d8aedfa87aab29476a于19:24启动，加载当时202绑定版本；本轮7项不影响其龙首山映射。10940实际入场就绪并显示位面/退出按钮。用户后续实际进入10924，谢晋已生成；全session没有首领命中、仇恨开墙事件或474B/C/D包。10924的23次施法主要是自身/轻功/骑乘；选中谢晋后的三次1108002被判unsupported。原Buff11017/行为11028确有1108001→1108002替换事件，但1108002完整定义缺失，尚不能直接别名。最近采样三维距离1086.6273，高于1000仇恨阈值且处于骑乘物理模式；未据此修改首领Z。

19:45:31最后一次1965请求后返回259字节1966，47.83毫秒后FrameReader把入站16字节前缀00000103000019660000196601050000按小端长度解释为50397184并主动断开；随后session记录客户端0xc0000005。完整259字节入站回声与访问冲突因果均未证明。正在准备仅同连接已发1966完整逐字节匹配、一次消费的定向修复；不吞未知包。限时空气墙probe已在用户开战操作之前到期，不能把consumer日志缺失当作没有执行。用户反馈“未看见墙且游戏闪退”，当前实机验收未通过。

session现complete，Get-Process已确认游戏不存活，replay_cleanup=restored、firewall_cleanup=complete、cleanup_errors=[]。自动选择/墙probe临时flag已移除。UI已由用户Esc停止，后续只进行代码、日志与已授权启动器操作，不自动点击游戏。本轮正式717条台账仍82/283/348/4；总goal未完成。

## 当前入场与地图空气墙修复（2026-11-16，57图202场战斗接线）

用户已实机确认职业技能恢复、可以正常退出。当前优先故障是进入Boss战出现无念而没有空气墙。原始技能2110001“无念模式”使用Buff3301，旧BossBarrier向玩家添加3301的做法错误，已移除；旧11月11日61项测试只验证发包/生命周期，不能证明实机封场语义。

现已使用原地图墙474B/474C，将生产范围从龙首山三图扩至57图202个战斗owner、169个去重墙key。来源分别为171项原AI明确绑定、7项原同场共享绑定、24项LOCAL唯一原区域映射。后24项已核实实际首领模板/坐标、RegularArea唯一严格包含、原Fence和DYC；原服务器启闭未恢复，按用户授权使用同一离线仇恨规则。ID取原AirWallFence.mAreaID，尾参数为当前地图ID；原消费者分别调用动态导航网格启闭和墙体显示。仇恨且双方存活开墙，死亡/脱战/换首领/成功转场清墙，是明确的离线启闭规则。原固定几何不随首领移动；同图未绑定首领不发墙、也不使用3301代替。

原始来源已定向回读：216份原DYC、484条目标记录、432份AI/Fence/DYC来源SHA均匹配；142个key都含有效0x02网格位，7670段Fence端点有限且非零长。terrain+225=false使用预载DYC；另一模式使用单墙CaptureNavFlagBit文件，两者不能混为一谈。0x02的导航切换语义已核实，尚未以实际角色穿越证明阻挡恢复。

全65图235条首领记录、231个实际战斗owner的离线循环通过：当前202场均实际输出474B及474C（171/7/24分组与独立来源一致），地图/位面/owner/墙编号与独立目录一致，无3301。双姝由第三首领统一持有战斗与墙，第四首领不伪造独立生命周期。测试使用临时Store及合成攻击/地面/时钟，不是客户端画面观察。

独立审查复现了实际leave_offline失败提交边界：before_leave提前清墙记录但删墙包没有返回。已将墙清理交给现有提交后transfer_scene，通过统一_with_scene_cleanup排在3FD前；不改其他退出清理。15项协议/生命周期、实际Coordinator4项、贺楼机制/生命周期18项均通过；4e2f、5079和默认Portal的定向独立复验也通过。扩展31项后另跑全图2项和受影响2项专项，全部通过。贺楼旧测试夹具只改map未改plane，已按原准入目录修正，不修改生产位面约束。

实机状态：b7ebbc0065444e2aa4517edf9e958709已结束，record=complete、replay_cleanup=restored、firewall_cleanup=complete、cleanup_errors=[]，已核实owner/game身份句柄不存活。该会话只观测原visual_clear及terrain+225=0，没有本次话本入场/首领仇恨记录。墙可见、角色受阻、无念消失和战后解除仍待实际复验。已提出一次手动复验请求，未重复启动等待；游戏窗口截图返回无关前台内容，未计作证据。限时诊断flag已移除，默认不加载。

此前64条未绑定记录中，31个新owner已接线；另3个双姝副体共用现有owner3的墙，不增加独立owner。剩余30条原记录分为13条跨场景移植模板和17条语义未闭合。11611尚无当前位面原墙证据，不借用挑战地图几何。来源全部另存addendum，既有v3保持不变。

追加原资源：24项LOCAL新增使用41份原DYC、24key/84记录；苗氏共享新增使用4份原DYC、3key/12记录，各自原路径与字节二次核验通过。上述文件与既有216份可能重叠，不直接相加为独立文件总数。

既有Portal切图丢包现已真实复现并修复：自动绑定的fashion_youyu Owner会在切图提交后关闭，原逐包generator只交付首包。真实临时Coordinator/Store/Registry/RaidTeam/Casts及本机socketpair中，入场19条只发1条，退出20条只发1条1392、没有3FD；不要求学习或使用有鱼技能。career_session现通过Owner.dispatch整批执行Portal/Travel并先带上scene_cleanup，关闭后停止旧场景普通poll；无owner仍保留原顺序。经验/阅历pending时跳过场景控制，由原poll恢复，恢复成功的下一轮再切图。

最终入场19/19、退出20/20逐包字节一致，带墙退出21/21也有独立复验；5项新增专项及34项既有传送/导航回归全部通过，包含真实Travel超时回私图、pending门控和恢复延迟。独审无阻断，原Owner门控/队列/暂停恢复与技能→NPC顺序保留。未启动客户端、未修改正式角色或外部网络。

批次修复基线career_session SHA131133b3…，最终b4709194…；基线比早期墙验证a2489dc6…多出的377字节next_skill_poll_delay已按原字节独立核实。保留各阶段真实源码与报告，不回滚并行既有改动、不把不同源码版本混为一次验证。最终报告static/dungeons/barrier/wall_and_scene_batch_final_validation_20261116.json；Portal专项与独审见lss_original_airwall_20261116/portal_youyu_scene_batch_fix_summary.json及portal_scene_batch_final_independent_review.json。

证据：static/dungeons/barrier/all55_original_dyc_20261116、native_wall_consumer_20261116、native_nav_cache_20261116、expanded202_all65_wall_lifecycle_evidence_20261116.json及expanded202_wall_validation_20261116.json。修改前备份：backups/boss_barrier_20261116/all55_map_wall_before及exit_commit_wall_before。新验证记录独立保存；旧失败日志、原报告、原件及存档保留。717条正式机制台账仍82/283/348/4，goal_complete=false；本轮不增加机制完成数。

## 话本入场立即闪退诊断与修复（2026-11-16）

失败会话 `offline_sessions/f569c86a0b0742bb91692d30358ccf68.server.jsonl:2961-2995` 在地图10940切图时收到120字节 `0x3a6a` 裸回声，旧读取器将其解释为小端长度2013265920并断开。`native_local_server.FrameReader` 现只忽略本连接完整匹配、单次使用的 `0x3a6a` 回声；未知裸帧仍拒绝。120/64字节样本、任意分片、粘包、重复、跨连接、篡改、标准外层帧和真实socket均由 `static/test_native_local_server.py` 覆盖。

2026-11-16 用户授权后通过普通离线入口复测：角色成功登录，且 `offline_sessions/f44f2384e0704df0924898cfc045de93.server.jsonl` 记录地图10940 `instance_scene_ready`，没有旧的非法长度错误。因此原先“点进入后立即断开”的协议路径已越过切图。龙首山（地图10940）入口坐标为(205675,139585)，第一首领坐标为(180684,134681)，相距约25468厘米；`native_dungeon_runtime._poll_replies` 只在玩家距首领不超过20000厘米时生成。该会话首领于进图约100秒后由服务端生成并发送NPC包，但日志不能证明客户端实际显示。会话没有原生退出包 `0x4e2f`/`0x5079`/`0xcab`，也没有导航页 `leave` 命令，因此不能声称已实测客户端退出。

为解决进图时看不到首领和不清楚退出入口的问题，当前场景提示现显示下一首领地图坐标、靠近触发说明和根目录 `打开离线话本导航.cmd` 的退出路径；该源码变更尚未在新游戏进程中显示。全65图生命周期、话本导航、原生传输和准入共38项测试通过。复测会话最终记录进程退出码 `0xc0000005`，`cleanup_errors` 为空；客户端视效和导航页退出仍待重启后实机确认。

2026-11-11：当前修复在进行中，**总目标未完成，不能标记 complete**。尚未重启/部署本轮代码，未进行实机验证。

## 当前用户优先项：接入游戏与Boss战外围屏障（2026-11-11）

用户将当前goal改为“先把已有成果对应到游戏中，进入战斗后，boss战外围会出现屏障”。已接原Runtime仇恨/HP/场景生命周期及原Buff3301 selector2空气墙，半径沿原追击范围，击杀/倒地/重置/离场清除；演武区不启用。原协议解码及真实Coordinator/65图/战斗/幽夜4图重置等最终61项通过。已有启用机制沿原入口运行，阿筑尚未完成的实际调度仍禁用，717条台账未提升。

普通离线游戏已启动并返回原角色列表；窗口读取被权限系统拒绝，已请求用户允许访问或手动进入Boss战确认。当前没有屏障实际可见/阻挡的观察，goal保持active。完整修改、验证、备份及继续步骤见`BOSS_BARRIER_REPAIR_CURRENT.txt`与`static/dungeons/barrier`。统一freezer另因其他活动任务修改career_session.py导致既有审查契约过时而拒绝，未覆盖该契约。

## 第四十六轮接手增量：历史环境职业链与单Store安装（2026-11-11）

历史环境伤害已接原`Controller/Builder/ActionOwner/incoming pipeline`，每击读取认证视图中的同一事件时刻、职业状态、属性、资源及逻辑目标图，下一击继承前一结果。没有替换真实clock或权威Entry。原`Entry.controlled/modify_combatant`及Buff期限显式支持事件视图；已迁移相关事实/来源读取。原目标对象和代际保留，原`TargetPatch`推进逻辑目标，因此花间控制后的下一击读取已停止位置，不继续旧路径。

原ActionOwner新增`prepare_event_batch`，从每次原报价重新回放，核对气血/资源/剩余伤害/反馈/包及状态、serial、冷却、目标闭合，再封存一个常规原ActionsProposal。调用方唯一Store成功后一次安装职业状态、Buff序号、目标、冷却和来袭回执；失败不修改任何真实状态或历史cursor，同提案可重试。已测14职业开启描述被动的中性连续受击及一次提交、真实付费花间只消费一次、天香低血被动一次触发与原1004事件期限、神威真实背水资源/HP与原单击逐次提交对照。

新`test_azhu_career_chain.py`13方法；最终**防御256项（100.828秒）、扩展职业183项（139.910秒）、位置/话本110项（56.060秒）、共享72项（129.853秒）全部通过**，合621项，JS实际recv/tick mock通过。四组源码稳定，全部受测源/日志收尾回读匹配；两份WorkBuddy原件、三个真实角色、5份原技能/诀要/神兵资源、正式freeze与717条台账未变。均为真实原控制器与临时Store，位置/时钟/原始伤害为隔离输入，不是阿筑typed来源或客户端观察。

扩展职业初轮183项1错为旧天香Coordinator夹具缺`dungeon`；修改前天香融合代码+未修改Coordinator独立复现，仅补测试`c.dungeon=w`，原失败和基线日志保留。新增链最初漏继承primitive目标patch，已复用原patch修正。封存诊断还复现了同时改最后Incoming.after/工作HP/Store草稿可放行的问题；原逐击回放现拒绝气血、职业资源及剩余伤害篡改，未靠最终自洽值替代实际计算。

证据`langke_azhu_audit/career_chain_validation_20261111.json` SHA `29c8de2c7d25213afbe1dea1c3a0b133a1e7d6f6b1dbf620825b770e09d52864`。20份生产源码原文件备份、夹具原文件及早期诊断均保留；当前接线契约与下一步详见`career_chain_handoff_20261111.md`。

**未完成统一尾链：**当前窗口只接环境职业stage，历史普通招式/朝向/反击、BF/QLS/破军poll、伙伴和队友历史、最终死亡仍待合并；已发布队友/绑定伙伴来源明确拒绝，不补当前快照，career-only致死不能独立提交。接下来将原职业stage置于`DefenseSequence`同一次pipeline的盾/QLS之前，统一资源、Buff序号、目标副作用与唯一最终安装，再接真实请求排序、阿筑typed机关来源及Timeline/poll/反馈。阿筑factory仍未启用、未部署；正式台账仍82/283/348/4，总717，goal_complete=false。下方“只读层无安装权限/完整Controller拒绝全部视图”是上一阶段记录，已由本段明确的环境职业路径推进。

## 第四十六轮接手增量：已付费防御来源的历史读取（2026-11-11）

新增`native_career_event_read.EventReadWindow`：在事件前捕获原Entry/Store/资源、技能状态、已付费cast与issued凭据，再绑定本场TerrainBridge实际pending位置窗口。只签发捕获后且位置覆盖的只读事实，不回填捕获前状态、不替换clock或权威Entry。格挡、反击与离渊来源可读取事件时刻；自然过期与实际撤销分开检查，旧时刻读取仍须原凭据有效且未换代。目标几何复用原保留路径，不拿当前姿态补缺失历史。原Store内容、资源、Entry/施法凭据、冷却、目标或位置代际变化会拒绝对应读取。

已测试真实付费花间/从龙/雪衣格挡、五职业原反击来源、万象格挡、离渊及原实际签发的有限期阶段；原单次入口继续使用真实当前时刻。新12方法均开启职业描述被动，含14职业中性状态读取、精确到期、运动目标、伪造/篡改视图、已撤销来源、状态与Store变更、捕获后新施法不得覆盖旧命中、位置批次消费后旧视图失效。**中性状态读取不是14职业被动完整受击验收；本层没有连续伤害/状态消费或提交权限。**完整`Controller`仍明确拒绝此视图，避免其余仍读live状态的helper与历史位置混算。

最终**防御243项（89.972秒）、位置/话本110项（56.438秒）、共享72项（127.858秒）通过**，合425项；JS实际recv/tick mock通过。全部受测源码、日志及保护输入收尾SHA匹配；两份WorkBuddy原件、三个真实角色、5份原技能/诀要/神兵资源、正式freeze与717条台账未变。首轮新增12项的1失败/1错误来自夹具误选无限期根阶段、离渊夹具缺原影子组件；已改用真实已发有限期子阶段及原CareerPuppet初始化，生产未加兜底。

证据`langke_azhu_audit/career_read_validation_20261111.json`，交接`career_read_handoff_20261111.md`，修改前15份相关源码及SHA保存在`career_read_before_20261111`。正式台账仍82/283/348/4，总717，goal_complete=false；阿筑factory未启用、未部署或观察客户端。

**下一步：**将其余`mechanic_facts/owner_facts/target_conditions`、Entry控制/属性与各职业/团队helper迁到认证事件视图；随后在原ActionOwner内封存逐击继承的职业状态/资源和一次最终安装。必须保留真实凭据及原CAS，不能把只读来源层直接当完整incoming。伙伴周期、团队来源历史、最终死亡、真实请求接收排序及阿筑typed机关来源/Timeline驾驶仍待完成。

## 第四十六轮接手增量：破军周期与来袭同批结算（2026-11-11）

`DefenseSequence.append_poll(event_id, at=...)`已接原护盾owner的过期/破军周期。原`quote_drain/quote_periodic/quote_expire/quote_clear`抽出显式state/at计算，公开单次入口仍用原真实状态和时钟。周期与受击按调用方已排列的实际事件顺序继承同一未提交资源，阈值回血不把受击盾消耗算入；每次实际poll至多一跳、迟到不补发。同刻先poll再受击与先受击再poll得到不同且正确的剩余盾量，不能任意交换顺序。无效果poll也保留批次内时间水位和重复事件检查。

纯poll没有QLS阶段，不借用墙上时间、不初始化/改写独立QLS/Rose状态；15秒边界先过期再判周期，原171090盾和171091恢复Buff在成功Store后一起移除。原白花受治疗来源随批次锁定并在原Store前再核对，按原0.7先缩放再封顶。写盘失败保留全部真实Entry/盾/神兵/资源/回执及文件，同一完整提案可重试。倒地后拒绝周期回血，最终死亡全清理仍待外层统一批次。

最终**防御209项（67.716秒）、位置/话本110项（55.686秒）、共享72项（126.151秒）通过**；新破军专项12方法覆盖阈值、耗盾/耗资源分离、同刻顺序、迟到不补跳、过期、空资源、失败重试、倒地拒绝、原单击/实际poll对照、白花与独立神兵状态。新专项使用原真实付费Entry、控制器与临时Store；来袭数值/时钟为隔离输入，不是客户端观察。实际受测源码、三组日志、原件、三真实角色和5份原技能/诀要/神兵资源SHA均已收尾核对，资源仍匹配既有正式release。原件和真实角色未变。

证据`langke_azhu_audit/pojun_periodic_validation_20261111.json` SHA `d7611f7be7555878f6575f5698e4bca91d1b79d7eb476f0f9ba8088193c93a6a`。修改前4份源码备份在同目录`pojun_periodic_before_20261111`。正式台账仍82/283/348/4，总717，goal_complete=false；没有启用阿筑factory、部署或修改正式freeze。

**下一首要接线点已调查：**`native_career_incoming.Controller`仍用`entry.fresh_state`作为每击基线，`_facts`及guard/owner_facts/target_conditions等仍读live `entry.state/clock`；`native_career_action_owner`的真实位置校验仍只接受当前样本，多个原提案不能分别在同一最终Store后安装。须为完整顺序批次显式携带每事件只读职业状态/时刻/历史位置，并在原ActionOwner内封存一次最终状态及回执；保留真实Entry/cast/registry身份，不能复制owner/Entry、替换clock、跳过CAS或把开关关闭的测试当职业已接通。职业被动/真实格挡、伙伴周期、队友来源生命周期、最终死亡、真实请求排序和阿筑typed来源/Timeline驾驶仍待完成。

## 第四十六轮接手增量：真实护盾/潜龙顺序批次（2026-11-11）

新增`native_incoming_defense_sequence.py`，保留真实Entry/owner、原BianfuShield及ShenbingCombat，复用原算法逐击继承未提交资源与状态；同刻破盾后复活、后续无敌及各自精确截止已测。墙上/单调时钟以实际成对读数作明确LOCAL映射，不替换真实clock；原QLS策略、盾取整和Rose命名空间保留。原公开单次接口沿用同一份计算，存档仍v25。

武曲原范围控制与破军原恢复Buff移除已复用Bianfu桥合入单Store批次；历史玩家位置必须来自本场原TerrainBridge当前pending窗口，NPC采用保留路径的事件时刻位置，控制后停在该点。原Store失败不安装Entry/目标/盾/QLS/powers或推进cursor，同提案可重试。逐击回放核对终值与副作用闭合后才封存，实际成功后一次安装；反馈保持事件次序。

最终**防御188项（45.027秒）、位置/阿筑110项（56.896秒）、共享72项（126.723秒）通过**。新顺序专项14方法含真实付费Entry、原盾/神兵/辅助桥及临时Store，来袭数值为隔离输入且职业描述被动开关明确关闭，不代表新批次已覆盖14职业被动。3组路线与原真实单击控制器逐次提交结果对照一致。证据`langke_azhu_audit/defense_sequence_validation_20261111.json` SHA `be0ddefbe84f8b66d6a4d6b1fe0925311be886cf410d9b525011bebf6cb9f9fe`；完整交接见同目录`defense_sequence_handoff_20261111.md`。

首轮188项4错为旧私有夹具用无时间字段的step占位；修改前原BF/QLS/辅助桥在独立进程同样复现4个KeyError:begin。仅改为合法静止路径，保留原冲突/合并断言，11项夹具组及最终188项全过。v20迁移测试也修正为移除v21/v23/v24新增字段的合法旧输入，生产解码器未变。初轮失败/基线复跑记录均保留。110/72报告完成后只改了其未执行的这份夹具，最终审计逐项记录该差异并由最终188项覆盖，未重复未受影响检查。

**仍未接阿筑factory或实机**：真实职业被动/付费格挡/队友来源、破军与伙伴周期、最终死亡、真实请求排序和typed机关来源尚待统一完整批次。不能把该防御尾链直接当完整incoming使用。正式台账仍82/283/348/4，总717；原件与三个真实角色输入不变，正式freeze与台账未更新，goal_complete=false。

## 第四十六轮接手增量：阿筑位置历史按动作时刻截取（2026-11-11）

本次接手时源码已是生产存档v25，阿筑状态/重登、真实位置桥和禁用Timeline模块已落地；下方早期“实际仍v24”属于此前过程状态。本轮核对用户本次WorkBuddy路径的两原件，SHA与sources.json一致，并实际回读阿筑XLSX八条及PDF66/68/69页。阿筑仍runtime_enabled=false，未计入正式已实现台账。

新增`PositionHistory.prepare_until(received_ns)`：等待夹住动作时刻的实际右样本，按明确LOCAL线性规则截取窗口；插值点记录原两端来源，不冒充新接收样本、不消费右端sequence。可在同一实际区间多次截取；保留后续运动、原100ms tick网格、失败后原窗口重试。右端同刻全部样本仍须通过坐标一致性/来源序号/500ms间隔检查。旧prepare完整窗口接口保留。

`Timeline.run_history(batch)`将实际接收窗口投到唯一Store内已提交elapsed后，供原花璇/连续飞扇算法使用；去除同刻相同实际位置的零时长段，sample_sequence明确为机制消费窗口序号。普通/挑战两图整段与三次动作截取的花命中、飞扇接触及易伤相同，原Store失败无伤害/游标部分提交且可同窗口重试。伤害仍为明确隔离输入；此入口不发行真实职业来袭或防御时间权限，不能称已修好历史护盾问题。

修正全65图实际Coordinator测试的过时集合等式：YanwuRuntime合法包含65话本加11610演武区，门户仍仅65图。此前诊断证明接手前即如此；本轮仅改测试，不改地图目录或生产玩法。修正后真实Coordinator的65图进入、原HP与返回循环通过。

最终**专项110项（54.813秒）、共享72项（122.959秒）及JS实际recv/tick mock通过**；全部实际受测源码、日志和保护输入SHA在收尾再次回读匹配。证据`static/dungeons/reference_mechanics/langke_azhu_audit/action_cut_validation_20261111.json`，SHA `ee65fffa528a0b57eb120673eccfba434a98364d846bfcf9b8396f936cbc9eac`。新历史专项5方法含真实TerrainBridge/临时PurchaseStore，但不是职业集成或客户端观察。

首轮action_cut报告109/72测试均0失败0错误、源稳定，因旧正式角色哈希不匹配而passed=false，保留未覆盖。659/660两角色最后修改时间为本次goal开始前的04:47:47/04:34:41 UTC，当前输入哈希分别985ba760…/25d6d1f4…；本轮前后均未变。验证器v2保留历史哈希和差异，另保护本轮开始时的实际存档，没有回滚角色或改写旧正式证据。

正式台账仍**82/283/348/4，总717，goal_complete=false**；没有改正式freeze、部署、启动客户端或修改真实角色。下一步必须实现真实请求接收时刻排序与同刻顺序职业/Bianfu/神兵单Store批次，随后接Azhu.poll、原输出/机关来源、地面查询与反馈。不能以循环现单事件incoming、临时替换真实clock/Entry或当前防御回填旧时刻来代替该接线。现有只读阻断与接口调查见`langke_azhu_audit/incoming_batch_source_review_initial1.md`。

## 第四十五轮正式状态（2026-11-11）

贺楼明月四图boss2的10条m0331–335/m0346–350已启用共享离线运行并正式计partial。总账为**82条离线测试后待实机、283条部分实现、348条仅阶段映射、4条资源找到未绑定**，总717，goal_complete=false。两个原件和三个真实角色存档保持不变，未启动客户端或部署。

最终47项专项、全图8项、共享回归935项（644.175秒）、发布68项+16项（含构建内75项）通过，源码/输入/日志SHA均已核对。独立来源18方法含无Entry存活/普通致死/第三伤，三项各覆盖四图；21份共享diff与3新模块无阻断，29文件hash稳定。builder42检查、47受保护输入不变。连续7路线含四图成功、挑战虚弱自然过期后重新累计15次，以及两挑战三伤硬死；生命周期20场景。

冻结508模块/782来源，SHA `6b51c731552d22f9030e7bbd52596443ccd39b5246cd1b1dae36fe5b385180b1`，已同步通用freeze；正式`heloumingyue_validation.json` SHA `df66726537340e49d65cfebe44bafc558d3f82eed2d2ae566dbe15aeb511e4cf`。双姝/从龙/蛟王正式历史报告及冻结未覆盖。正式收尾回读全部实际受测源、原件、存档与23行发布契约。

已修太白真实风雷专用饮血分支锁血、处决各命中/反馈与总伤害不一致、P4共享提示索引、P3锁HP仍削DP，以及无Entry来袭误读entry.fresh_state。职业来源必须真实学习付费且匹配flow/generation/scope/profile；F仅通过现机制面板登记该次attack尝试，真实来袭成功才计数，不称原F协议恢复。第三层硬死先于同批反击/处决/奖励，真实妹妹/傀儡死亡清理、DOT与孔雀终杀故障同输入重试已测。

保留原普通25M/挑战50MHP和DP20000；89/59/19、葬剑2秒末0.3秒、四圈间隔、单人15不同来袭、太白4秒/10秒风雷窗、非太白1.5倍收尾、普攻0.5秒预备/2.5秒周期明确LOCAL。原14技能/15Buff完整链、原F/缩圈/单挑客户端表现与多人协作仍缺，十条均partial。机关状态仅本进程；重进/重建/复起为原HP新场，不称跨进程续关。连续路线使用100M玩家HP/高攻击、平地与0.1秒位置采样≤500cm/s，无NPC状态注入或战中治疗，不称正常配装实机通关。

历史enabled1共享935项虽过但源码运行中变化，报告source_stable=false并保留。固定源码generic_entry_fixed有1项唐玄灵木桩测试失败：独立固定UUID30两进程复现，测试起点落入另一随机桩，生产正确裁停。仅改该测试选择最左侧活桩，确定布局1/3/30/42和11方法通过；最终fixture_geometry_fixed共享935项全过。旧失败记录、未稳定报告和早期全图缺provider/无Entry失败均未覆盖。

## 第四十六轮进行中：阿筑（2026-11-11）

普通11617:1/挑战11618:1的8条m0357–360/m0372–375已完成原件56项、来源提案514项、主智能体独审150项；实际回读PDF/XLSX、34TableBin切片及本图坐标，并目视66/68/69页。无HP阶段，65秒前及舞中允许正常击杀，原20M/30MHP、DP20000和奖励6950/6953保留。提案SHA `95c3371a3fb03c148dbbdb5ed24f0137ecf384470a0ffde7cc8a1073496f2402`；独审SHA `d7208046c79833649cfd5fcab43cb9f729efab5a4b40d90b1b4c0d7cebab2ff3`。

禁用候选v1共24方法通过但独审10方法有2缺陷：垂直下落进入飞扇高度漏算，异常退出遗留文件锁。v2新增XY/Z时间区间求交和Windows内核字节锁，29方法通过；独审17方法复验原缺陷、真实双进程唯一奖励、replace前/后崩溃恢复及两图211秒两轮36波分区一致性，其中15通过、2同刻顺序失败：新生扇/换层接触未先于金扇终杀，正在新增v3修复。v1/v2冻结和全部失败证据保留，未接生产、未计台账。

生产持久方案已只读调查：唯一PurchaseStore新增travel.instance严格机制槽，不复制原HP/角色资源/dead/奖励；正式版本迁移必须保留pending.previous_instance。root在audit内新增persistence_candidate.py，8方法通过（0.960秒）：原PurchaseStore写盘、失败回滚、原atomic_replace前后子进程退出、旧v24与pending回滚迁移、双图两轮有界状态；仅audit ProposedStore覆盖新decode/validate并patch版本25，不代表生产已升级。实际生产仍v24。

现JS真实采样200ms，Python只保留latest且新鲜度1秒；不能称已有100ms实际历史。独立历史缓冲候选正在开发，以真实接收序列/时刻和场景代际保留历史，点间100ms花tick按明确LOCAL插值；原Travel重登清instance、career_session初始instance_id=0与D47接线均须按阿筑单场恢复最小修改。20Buff缺定义、66401/233023/233331缺原声明；233352原直接伤害0，金扇500000属于LOCAL，不称原值。

## 第四十四轮正式状态（2026-11-11）

血衣双姝四图boss3/4共6条m0328–330/m0343–345已启用共享离线运行并正式计partial。总账为**82条离线测试后待实机、273条部分实现、358条仅阶段映射、4条资源找到未绑定**，总717、goal_complete=false。两个原件和三个真实角色存档保持不变。

最终40项专项、全图8项、共享回归917项（661.251秒）、发布68项+16项通过且源码/输入稳定。独立职业12方法、事务/来袭/连续22方法、生命周期6方法/68场景、实际磁盘迁移失败重试1方法/8场景通过；有重叠不合并计数。两次builder41检查一致，75原件/历史/存档受保护。独审15基线、31源码/数据、67原件与提案指纹、109检查无阻断。全图仍65图/235首领记录，双姝合并后为231实际战斗场次。

冻结505模块/778来源，SHA `235074ac9963fad9fbed680797b28c6750ac79e61a147d988b9c38423fe99ee6`，同步通用freeze。正式`sisters_validation.json` SHA `86f4cd3a5a0f51106077c6b421c95c029720985d51dd6ec1469845556c188aa0`，已回读全部受测源/日志、原件、存档与23行发布契约。从龙、蛟王旧正式报告与冻结未覆盖。

原薛桃普通12.5M/挑战25M、DP20000，薛杏普通1.5/2.5/3.5M及挑战4/5/6M、DP10000保留。LOCAL89/74/59/29、4秒显形/60秒选择/2秒重开、10%回血；六面具、九格及红白阵眼按真实位置操作，跨阶段第三次失败同Store硬死；三次薛杏真实击破才解锁薛桃最终一次3/4结算。四图各19点地形分别核验；原18技能/42Buff、原F/完整内外场及客户端表现仍未恢复，保持partial/client_observed=false。

真实DOT最终死亡重复预判、职业11妹妹/职业12融合傀儡的主人致死清理签名顺序、配对后错误单独生成boss4已修。重进/Runtime重建恢复原HP新场并清旧辅助池；旧版3已死4未死存档接回配对，保留旧3战绩及奖励，只新增4；正常已完成配对自然进5。实际os.replace失败保留原Store、磁盘、对象和RNG，同原输入重试一次成功。

连续6路线包括四图真杀、九格自然超时和跨三阶段第三错硬死；四图胜利55.6–60.9秒，各8真实付费施法/14机关操作/4原来袭实际扣血，3756个0.1秒样本。显形时仅记公开snapshot，翻转后按记忆选点；玩家1B攻击/100MHP、平地与≤600cm/s采样为夹具，无NPC HP/阶段/计时注入或战中治疗，不称正常配装或客户端通关。机关状态仅本进程内存，不称跨进程续关。

## 第四十三轮正式状态（2026-11-11）

从龙·宇11611:5/11613:5普通、11612:5/11614:5挑战共6条m0322–324/m0336–338已启用共享离线运行并正式计partial。总台账为**82条离线测试后待实机、267条部分实现、364条仅阶段映射、4条资源找到未绑定**，总717、goal_complete=false。原件与三个真实角色存档不变；未启动客户端、部署或修改真实角色。

最终专项53项、全图8项、共享回归917项、发布68项+16项通过，受测源码及输入稳定。独立职业22方法/57场景、连续6路线及共享接入6定向测试通过，无已复现阻断；专项间有重叠，不合并计数。builder36项、143原件/历史/存档不变。冻结503模块/775来源，SHA `d71a87b0d4ccc17912fbd61ef68fe6e407e4abd7e86d50b7e0419790e0fc45a2`；正式`conglongyu_validation.json` SHA `2df439068e4e2f5bdf28e8025c4026005ad1d00d0d0ebfed66fd9c7c6fa97e8e`已回读当前来源、日志、原件、存档和23行发布契约后更新台账与通用freeze。蛟王既有正式报告及冻结未覆盖。

保留原本体30M/60M、三梦普通9M/5M/3.5M与挑战18M/10M/7M，以及180/120/60秒。训话5秒计入期限、火刑几何/倍率与裂缝均明确LOCAL；七点分别核本图地形。当前巨刃未真实破定前梦最低1HP，同批破刃后须下一真实命中终杀。超时只重开当前梦，保留完成梦、角色资源/CD/HP与永久裂缝；第三梦最后真实伤害同Store完成本体死亡和唯一原奖励。

镜像终杀读取已验证退休终值且保留原死亡凭据；神刀反击receipt保留提交前epoch；孔雀脉冲同批处理梦/刃。四图真杀连续路线各38.1秒、7真实付费施法和15次真实来袭；另测挑战第二梦超时147.6秒与普通踩缝硬死33.9秒。固定玩家1B攻击/100MHP、平地/时钟/0.1秒位置采样为夹具，无战中治疗或NPC HP/DP/阶段/计时注入，不称正常配装或客户端通关。原视觉、实际地面与多人未观察；状态仅进程内，不称跨进程续梦，六条保持partial/client_observed=false。

## 第四十二轮正式状态（2026-11-11）

蛟王四图7条已启用共享离线运行并正式计partial。总台账为**82条离线测试后待实机、261条部分实现、370条仅阶段映射、4条资源找到未绑定**，总717、goal_complete=false。两个原件和三个真实角色存档SHA不变；未启动客户端、部署或修改真实角色。

最终deadline_fixed专项97项、全图8项、共享职业回归917项、发布75/68/16项与6条连续路线全部通过，实际加载源及输入稳定。builder51项两次一致；独立最终审查688源/输入与7日志SHA，无阻断。冻结500模块/771来源，SHA `62633fe765e64c9d2cb4a522cb83d268aef3867afbfbe26eee303207ed77fd5a`，已同步通用freeze。正式jiaowang_validation.json SHA `40256e1c8699e2c3b979c923f32f6b9bbeecafeb4e61f5e948affd74c3011c56`。

45/60秒截止前成功击杀可取消失败；截止后project锁本体HP，进入原Store前再次拒绝跨截止的旧伤害报价。真实付费技能、周期、自身镜像与失败重试7方法19场景独立通过；边界为原Store前准入检查，不声称磁盘返回后回滚。四图附件25M/50M、九波水瀑、真实前后破定、十秒虚弱、四墙与硬失败路线已测。原12技能/9Buff完整链及完整红圈/飞天/海浪视觉未恢复，全部七条保持partial/client_observed=false。连续路线的100M玩家HP、攻击校准、平地/nativeAir与0.1秒位置采样仍是明确夹具，不能称正常配装或客户端通关。

### 第四十二轮过程记录

11日截止专项发现并修复真实抢杀窗口：45/60秒已到但机制poll前，职业付费攻击/持续伤害/自身镜像原可先杀Boss取消失败。当前project到期锁本体HP、原Store入口前拒绝跨截止的HP变化，7方法19场景独立通过，含截止前/等于/超过、失败跨截止重试及报价到提交跨截止。截止边界为进入原Store前检查，不声称磁盘返回后回滚。新deadline_fixed全图8项及6条连续路线已通过且源稳定，专项/共享回归/发布验收进行中。原enabled/phase_reference_fixed报告保留历史，不能作为修复后的冻结依据。

蛟王11611:1/11613:1普通、11612:1/11614:1挑战的7条m0325–327/m0339–342已启用共享运行，runtime_enabled=true、七条partial，尚未正式验收或计台账。原件53项、来源提案57项、独立原件101项及提案独审34项通过，五页PDF已目视。采用附件普通25M/挑战50M，保留本地原20M/40M属性证据；四图出生/Store/NPC/旧HP同比例迁移已在真实共享夹具核对，三套地图位置不混用。启用后两次builder51项一致、50个原件与历史报告不变。

候选实现79/49与89/69/29阶段、一次3+6波飞天水瀑及落地、原定力800/1600与真实后向破定10秒虚弱、四墙和真实Store时起45/60秒期限。1.5倍虚弱、锁向和450厘米击退为LOCAL。真实职业七项初步通过：正面仅扣HP、背面破定、Store失败原包重试、跨P2不破坏原目标CAS、跨29%读取提交前虚弱且迟到poll不改截止。统一伤害七项、相关旧职业49及35项过程检查通过。以上为开发检查，尚非稳定源码最终验收。

已实测真实玩家与姐姐/傀儡/影子/镜像击退、定力-only与固定孔雀、14职业水瀑来袭及同Store死亡清场。独立实体115项通过；职业边界28项通过，真实唐门、长生和历史毒DOT均按实际来源，周期快照不重复削定/击退或弱化倍率。隐藏Boss原source拒绝及默认target阻塞职业Tick已修；远端镜像保持源方已验证快照，避免同号本地Boss误投影；自身镜像距离与误触击退的两处真实复现已修，正在补最终边界验证。

六条开发连续路线已通过：四图真杀与11614的45/60秒硬失败，各走完九波并有真实水瀑扣血。原100M玩家HP、逐阶段攻击校准、平地/nativeAir和0.1秒位置采样为隔离夹具；失败路线开场给盾资源、截止前真实开盾，无战中补给、NPC HP或阶段注入，不代表正常配装/客户端通关。45/60秒硬失败沿原事务清场，护盾/无敌不能延长截止；先成功提交Boss死亡则取消。启用首轮6路线通过，旧候选fixture重复创建Boss导致26隔离专项初始化失败，正在直接复用真实工厂owner，失败记录保留。

当前共享生产源码已变化，上一轮释沉舟freeze保留为历史证据，不代表当前源码冻结。总台账仍82/254/377/4，总717，goal_complete=false；未启动客户端、部署或修改真实存档。

## 第四十一轮正式状态（2026-11-10）

释沉舟11608:4/11609:4的8条m0302–305/m0318–321已启用共享离线运行并计partial。台账为**82条离线测试后待实机、254条部分实现、377条仅阶段映射、4条资源找到未绑定**，总717，goal_complete=false。原件与三个真实角色存档SHA不变；未启动客户端、部署或修改真实角色。

最终delivery_fixed专项63项、全图8项、共享回归496项、发布68项+16项全部通过，实际加载源码与输入前后稳定。两次builder21项一致，原件/历史78文件不变；独审无剩余阻断。冻结496模块/766来源，SHA `3dac6731c5eae29ea3c37ed67d0e2987e9276175679fec9e79e27de840ac1059`，已同步通用freeze。正式`shichenzhou_validation.json` SHA `8f568378ef4bd9f91594d83e99f90982c598ba2dda2ddfab6ad63d8c1c85f5fe`回读全部受测源、日志、原件、独审和23行发布契约后更新台账。

保留本体18M/36M、首黑10k/200k、常规分身120k/225k。标记与实际花色分开，真实踩花本人对相反色分身总伤害5:1；真实付费周期倍率一次，独立协作caster不继承花色。错花普通10%/挑战15%最大HP，护盾全吸收仍消费；失败原事件重试。69/39按已提交HP立即封闭旧阶段伤害、交互和地形回调，下一poll清场转段，失败保留原状态重试；P3原防御乘5、2秒DoT，无锁血或100秒硬期限。

真实范围反击本体/分身同死原HP报价与清场合并冲突已修，终局封存只允许当前owner/token/epoch/scope与真实伤害；原死亡owner准备凭据保留。原counter每目标death receipt不同于持久主receipt，不误要求每项都写casts；未实际可达的Wudu退休分支已撤回。

独审实测发现稀疏poll饿死圈伤和地形移动提交后被后续Store失败吞包，均修复并新增3项独立测试及实际扫掠反例。P2轮流处理圈伤、续段移动和到期普攻，无任务跳过空轮；失败circle保留原job重试。转段、地形回包、退场、预警和四圈整批移动提交后先返回。每3秒轮询也同时推进伤害/运动/普攻；服务器交付不等于客户端收到或呈现。初轮enabled成功报告及中间失败记录保留为历史，不作为最终源码证据。

双档原HP连续路线普通70.2秒、挑战75秒；两色分身真实死亡、圈至少4段且实际扣血、P3实际DoT后终杀，一次原奖励与清场。玩家100M HP与攻击校准、平地/nativeAir/0.1秒位置采样≤600厘米每秒为隔离夹具，无战中治疗或NPC HP/阶段注入，不称正常配装或实机通关。原花/圈空外观、44项Buff/7项skill缺完整原声明、原F上行和真实多人协作未恢复，八条均partial/client_observed=false。

## 第四十轮正式状态（2026-11-10）

久蚩11608:3/11609:3共7条已启用共享离线运行并正式计partial。台账为**82条离线测试后待实机、246条部分实现、385条仅阶段映射、4条资源找到未绑定**，总717，goal_complete=false。两个原件及三个真实角色存档SHA不变；测试全用临时Store，未启动客户端或部署。

启用后专项124项、全图8项、共享回归496项、发布68项+16项均通过且受测源码稳定。连续3条路线（普通/挑战原HP通关、普通末法自然超时重开）稳定通过。真实generic终止16项及迁移后的真武3项通过；迁移原日志LF/CRLF哈希差异经字节审计核实，旧失败日志保留。独审无阻断。最终冻结495模块/764源，SHA `9638e66061367e4aaabe784db1b375f5fc1222ebb4bca6a09837cee2a27ebfd7`；正式`jiuchi_validation.json` SHA `883156a551d20291403d68e860aa6a9c594b1f36ffd51368cfaa854942d21428`回读当前受测源、日志、23行发布契约、原件与存档并同步通用freeze。

共享机制覆盖逐impact开场判定与幸存者回血，原职业primary/周期/镜像/反击/伙伴，同Store死亡退场、真实解控和运动限制、水圈DA3与职业速度组合、脱战和离线重连整场原HP重开。原本体1700万/3400万、法相100万/200万、冰3万、世界怪20万保留；24%成功Store起100秒计时。真实路线修复世界怪退休后的旧HP读取、最终phase3标签越界及同XY不同高度追击除零；generic伤害/奖励RNG现成功写盘后才安装，失败原包可重试。

原FX、可见冰体、头顶倒计时和多人配合未恢复；F自救、逐只清世界为单人适配。连续路线使用100M玩家HP与攻击校准，平地/nativeAir/0.1秒采样夹具，无战中治疗或NPC阶段HP注入，不称正常配装或实机通关。native45/55仅验证受控阻断，水圈原生轨迹未还原。七条保持partial/client_observed=false。

## 第三十九轮正式状态（2026-11-10）

唐玄灵11608:2/11609:2的6条已接共享离线运行并计partial。正式台账为**82条离线测试后待实机、239条部分实现、392条仅阶段映射、4条资源找到未绑定**，总717，goal_complete=false。两原件及三个真实角色存档SHA不变，所有测试使用临时Store。

最终control_terrain_fixed专项53项71.924秒、全图8项37.651秒、共享回归414项207.806秒、发布68项55.382秒+15项14.359秒通过且受测源稳定。独立运动/解控/控制与地形边界60项通过；最终独审核15报告/913当前来源，无阻断，SHA `f00bee7e3bcc45918073e0e70789a7c7200ebc49ae7543efaa60d4fc3af6141a`。冻结491模块/759来源，SHA `361b3caf4da392f3fa5dc92dc38df35e274e12af063143dd87e20527e6331479`，已同步通用freeze。正式`tangxuanling_validation.json` SHA `3093441884733422b2946abb7df566ffe1c6e9fd77cb028b07c9d073116e2992`回读全部冻结源/受测源/独审报告/日志、23行发布契约与原件/存档。

两档连续路线普通147.8秒、挑战288.9秒；本体原16M/32M、巨怪30M、小怪50k，原太白10880HP与基础双防600，实战职业buff可变化，最低/最终HP均10880。普通实际清4小怪/6桩；挑战14小怪/9桩与两巨怪，各出生32.6/23.2秒后真死，两轮3秒对掌完成。0.1秒采样≤600厘米每秒，攻击校准/平地/nativeAir/位置为夹具，不注入HP/阶段/治疗，不称正常配装或实机。失败路线的桩旁徘徊与临近吸引过早开始对掌，最终通过真实回风清桩、留足对掌窗口和检查真实无痕CD解决。

原113504零预警普攻明确补0.8秒，保留原伤害/周期；借用木桩外观、扫圈实心圆及70秒/3秒等补值单列。真实移动逐段物理/wire裁剪、纯Z、地形变高低、13职业清控及移花二段免控、真离渊控制、玩家受控对掌均已验证。原F/完整视觉、木桩视线遮挡与多人协作尚未恢复；六条保持partial。

### 第三十九轮过程记录

唐玄灵11608:2/11609:2的6条机制已接共享、runtime_enabled=true，尚未正式计台账。原件47项及PDF56/58/59目视、独立原件48项、原源1176项通过。普通仅59%、挑战79/59/39；木桩已约束普通移动/滚翻/职业位移/反击/强制位移，物理与线上高度配对裁剪，纯竖直撞柱已修。中央大杵为不可选服务来源；真实13职业清控和移花二段免控经已提交职业动作核验，普通踏雪不冒充解控。

原113504预警0、6500×3单击可击倒原血量角色，已明确离线补本体/小怪0.8秒预警，保留原攻击与周期。上一批45专项/414回归/8全图/发布75+14均通过；后续独审发现控制状态与地形回包后穿桩，现已补检查，待真实职业专项及最终重验。原16M/32M本体、30M大怪、10880HP太白和基础600双防的挑战路线已真杀两只大怪、完成第一轮3秒对掌，第二轮途中自动路线在木桩旁绕行后被扫圈击倒；正在修正实际清桩和寻路，不计连续路线通过。攻击校准、平地/nativeAir/位置采样为夹具，无HP/阶段/治疗注入。

久蚩11608:3/11609:3共7条附件54+独立59、来源1052项与提案独审已过；停用候选23项通过，接线预演发现需要完整命中批次与职业ActionsProposal同Store预合成，尚未apply共享接线。释沉舟11608:4/11609:4共8条开始原件/原资源/离线提案预审。总目标active，未启动客户端或部署，正式台账仍82/233/398/4。

## 第三十八轮正式状态（2026-11-10）

司徒引11608:1/11609:1的7条已接入共享离线运行并计partial。台账为**82条离线测试后待实机、233条部分实现、398条仅阶段映射、4条资源找到未绑定**，总717。原两附件及三个真实存档SHA不变，全部测试使用临时Store。

最终专项32项58.581秒、全图8项58.437秒、共享回归273项312.332秒、发布68项84.638秒与14项17.469秒通过且生产源稳定。独立职业11项39.560秒通过，独审核11报告/140来源无阻塞，SHA `94d9309f409e7916837b2422c2ebbb6a3aa3a42d6d0a058ef8eebb515d776d29`。冻结489模块/756来源，SHA `73118629eb91ccf67249cfdfde1ddf5353161f888bbb84f61c30a1a008b28a3e`，已同步通用freeze。正式`situyin_validation.json` SHA `383404dafdd8178ecef109577f99f1d5a487c34843f125c83ee8dc6e33aea87b`回读全部冻结源/受测源/独审报告/日志、23行发布契约和原件/存档。

入座20秒25%只按本人actor对当前本体统一投影一次，三常规入口严格正增量、14职业饮血、反击、五毒周期、神兵复活、妹妹独立伤害与唐门/雪衣致死清场均核。原F/金阵/倒计时完整FX和真实多人洗髓仍缺，保留partial。双档连续路线普通174.6秒/最低7166HP、挑战201.9秒/最低5918HP；原玩家10390HP/600防、本体15M/30M和佛像600k/1M。每.1秒连续采样≤600cm/s，实际六佛像死亡与三轮洗髓、挑战六次导航；无HP/阶段/治疗注入，攻击校准/平地/nativeAir/位置夹具明确，不称正常配装或实机。

### 第三十八轮过程记录

最新接入进展：司徒引来源/提案独审通过，8文件共享接线与runtime_enabled=true已启用，尚未计入正式台账。入座收益改为本体按真实攻击者的单一投影，在统一伤害公式职业/事件倍数后截断前乘1.25；其他实体不继承。共享多点首领路径已复用unit_position；到达场心后leash以核地形中心和原5500半径判定，保留原出生点重置，正常外圈/5501越界专项通过。两档完整连续路线通过：普通174.6秒/最低7166HP，挑战201.9秒/最低5918HP；原玩家10390HP/600防，原本体1500万/3000万及佛像60万/100万，6佛像真实击杀、3轮洗髓、挑战6次导航入座。≤600厘米每秒/.1秒采样，无HP/阶段/治疗注入；攻击校准、平地与位置夹具明确，未实机。职业独审与最终回归进行中，正式台账仍82/226/405/4。

唐玄灵停用候选20项已通过，原件/提案独审也通过；runtime_enabled=false、未共享接入。木桩100k及复用20184208线报模板取得外观是明确离线适配；原F/吸引到达与70秒真杀30M大怪完整路线未验收。下一位久蚩11608:3/11609:3共7条原件与来源预审并行进行。

司徒引11608:1/11609:1共7条m0297–299/m0310–313：原件50项/PDF55/56/58目视、原源988项、停用候选20专项22.155秒已通过。候选保留本体1500万/3000万和佛像60万/100万，80%为原AI支持的离线补足、39%以附件优先；三批1/2/3真杀、金阵阵外掉血与六佛座洗髓已形成候选。候选仍runtime_enabled=false，正做独立原件/提案审查；8文件共享接线脚本仅dry-run未应用，真实职业入座增伤和完整受击链尚未接入。正式台账82/226/405/4，不计候选完成。

唐玄灵6条附件47检查/PDF56/58/59目视已完成，原源和离线提案并行预审；普通只有59%小怪和金刚杵/木桩，不能把挑战79%吸人/39%法观界90秒自动移植。总目标active，未启动客户端或部署。

## 第三十七轮历史状态（2026-11-10）

沈孤鸿四图11604–11607:4共15条已接入共享离线运行并正式计partial。台账为**82条离线测试后待实机、226条部分实现、405条仅阶段映射、4条资源找到未绑定**，共717。原件及三真实存档SHA保持；未启动客户端或部署，总目标active。

最终`medicine_swap_fixed`专项34项66.716秒、全图8项38.673秒、共享回归433项246.745秒均通过且源稳定；65图/235首领/665阶段。发布68项56.741秒和14项13.935秒通过；冻结488模块/754来源，SHA `f5376fba38574befd40f64b4d84695a940dd4d2b083b998c3eaa494891947e15`，已同步通用freeze。`shenguhong_validation.json` SHA `d6f11d1a7e11b906cf4bddd1431ea7b5bf1292e6d1df949e951021a186937cee`回读全部冻结源、受测源、独审报告/日志、23行发布契约、原件与三存档。

独立career9/边界7/真实轻功越浪2/影卫饮血2和双路线通过；最终review SHA `958b9a356f56634b7f307a2d5a0c62ab0d6a089541d568c19a46104603aaa4d4`核14份报告/93个源，blocking_findings为空。固定语义token与rng41后普通189.3秒、最低/最终8726HP，挑战231.8秒、最低/最终3738HP；原玩家10390HP/防600、≤600厘米每秒每0.1秒连续采样。各真杀14影卫，普通2飞龙2浪，挑战3飞龙2浪4轮毒、四药全用及13条实际采药解毒提交；普通只吃8升腾，挑战8升腾+4毒，0浪/剑气/本体命中。攻击为校准合成值、平地/位置为夹具，无HP/阶段/治疗注入，不是正常配装或实机结论。

换药支持400范围内改采另一种，丢弃旧余量、保留旧冷却、新药2次/35秒；换药补值和全部失败路线保留。真实五连不可格挡修正职业预报价及万象/从龙正面格挡分支；无痕真实反击请求改从registry选择可攻击Target，无额外伤害猜测。14付费解控、职业保护/盾/复活、普通格挡回归、Store失败重试和死亡清理均核。原音乐治疗入口、缺失Buff/技能、原完整FX与多人交互仍未恢复，全部15条保持partial/client_observed=false。

### 第三十七轮过程记录

沈孤鸿四图11604–11607:4共15条m0257–m0263/m0277–m0284已完成来源/提案独审并接入共享运行，仍待独立职业边界和挑战完整路线验收，尚未加入正式台账。总目标active，正式台账仍为82已离线测试待实机、211部分实现、420阶段映射、4资源未绑定。

原件87项及PDF49/50/52/53目视、独立原件75项、来源3190项、构建24项通过。换药补值已独审并生成data SHA `4ba24540ce294b02eff0ac0b4a373f337c2d748bcf01fb07c069e070f926cf7f`：允许在400范围内换另一种药，明确丢弃旧药余量、保留原药冷却，新药仍2次/35秒；同种重复采和错药拒绝，成功Store后才安装。旧35秒强等待与挑战失败轨迹保留。普通连续路线189.6秒已初步通过；挑战当前仍在修正测试寻路穿浪/走入本体普攻范围，不宣称挑战验收通过。所有运行使用临时Store，未启动客户端或部署。

共享接线覆盖project、生命周期、来袭来源、控制、死亡清场、描述和发布闭包。真实五连复现职业预报价100%格挡与原报价0%冲突；现从已验证的沈孤鸿来源派生不可格挡事实，原公式前覆盖0%。万象与从龙职业还曾依正面受击触发免伤/格反，现仅这两个格挡分支排除不可格挡攻击；受击资源、其他保护保留。4项真实付费格挡专项通过，普通雪衣/万象格挡及反击仍有效，失败Store保留原状态后可重试。挑战原五连首段对万象10720HP的16000入射可致死，按机制死亡清破势，未为测试降低原攻击。

真实付费太白无痕曾触发只读来袭Source被当作反击Target的共享错误；现在仅真实反击请求成立后从当前registry重新选择攻击目标，仍拒绝隐藏/服务/跨场景目标。无痕保留零额外伤害契约，实际神刀反击可扣本体HP。

最终`medicine_swap_fixed`专项34项66.716秒、全图8项38.673秒、共享回归433项246.745秒通过且源稳定；全图65图/235首领/665阶段。发布检查68项56.741秒与14项13.935秒均通过。独立career9、边界7、轻功越浪2、14职业普通影卫饮血2检查已通过；完整挑战路线和最后独审未完成，尚未冻结或更新正式台账。沈孤鸿原空模型、缺失Buff/技能及弹琴治疗入口尚未恢复，保持partial和client_observed=false。

下一位司徒引7条候选控制器正在停用状态验收；唐玄灵6条附件预审已通过47项并目视PDF56/58/59页。普通仅金刚杵/木桩和59%小怪；挑战79%吸人、39%法观界90秒不得混用到普通。两位均尚未计入台账。

## 第三十六轮历史状态（2026-11-10）

从龙·荒四图11604–11607:3共11条m0252–m0256/m0271–m0276已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、211条部分实现、420条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署，两原件与三个真实存档SHA不变。

- 原普通1200万/挑战2400万HP与正确中心105291/138773保留；普通50、挑战69/40主阶段，50刀灵独立。附件89/79/69/59转场、84/74/64/54投刀覆盖原AI不同阈值，跨阈值八事件顺序排队，不锁本体HP。实际核地形转场、3秒锁玩家位置、500厘米每秒刀刃扫掠，先撞人或先撞中央按真实接触时刻；失败伤害Store保留接触归属，移动后重试不丢伤害。
- 中央原12万/15万HP、未破盾所有真实伤害入口0伤，实际引刀扫过才可杀。50后每30秒两端刀灵、旧怪保留，存活16秒后完整3秒预警，各自30000入射；本体首25秒、间35秒、预警4秒。真实沈逆风400厘米内领取24k盾8秒/25秒CD、立即30%恢复与每2秒6%共5跳，容量经职业保护后、五毒和神兵前同Store消耗。挑战40四怪4秒依次到场、3秒落地前无敌、各自增伤与真死撤贡献。
- 完整路线实测原120度远扇在0.8秒内不可侧离，改为明确离线远12度/近120度，原350/6000范围、系数1.5与预警时长不变。原10390HP/防600、最高600厘米每秒双档侧移专项通过，旧失败轨迹保留。援护、半径和缺失时间为单人补值；原完整FX与多人治疗/点名未恢复，后两图布局移植明确记录。
- 真实职业入口发现并修复：控制器提前安装附属HP导致饮血后取活目标失败；位移afterStore校验硬取本体而误拒附属；多目标收尾向末目标Phase传首目标primary；飞雀落地距离误用本体。当前HP仍由战斗拥有者安装，位移核原actor/实体/当前几何，批量额外效果消费逐目标已捕获凭据；飞雀按原选目标当前距离、保留本体遭遇scope。14职业饮血同Store一次恢复、真黑雾周期、飞雀真实报价、失败写盘重试及重复零Store通过。

最终feique_aux_fixed专项29项49.838秒、全图8项42.012秒、共享回归617项589.776秒通过且源码稳定；全图65图/235首领/667阶段。发布68契约、14检查通过，487模块/752来源冻结。`conglonghuang_validation.json` SHA `e949e754bd77d4973ee077c96dfcfda0ff4730c047ae2b3600b9774c9cf76562` 回读全部冻结源、受测源、日志、独审、23行发布契约、两原件和三真实存档。命名冻结文件为`conglonghuang_release_freeze_feique_aux_fixed.json`；通用`static/learning/skills_release_freeze.json`也更新为本轮相同生产源码的只读冻结。

原件70+64项、来源1908项、builder37项；独立职业9、边界5、饮血4、周期2、飞雀2及双档连续路线全部通过。普通138.3秒/1383采样、最低4003HP、终5251HP；挑战139.5秒/1395采样、最低1390HP、终2875HP。两档四移四刀、两波魂，挑战四潮；原本体HP、玩家10390HP/防600保留，实际援护领取恢复，无直接注入HP。攻击按本体50M/附属2M校准且逐cast记录，地形/位置为夹具，不声称正常配装或实机表现。

下一位沈孤鸿四图11604–11607:4共15条m0257–m0263/m0277–m0284，原件87项/四页目视和独立原件75项已核。原资源61记录/39NPC/8AI/254组/29状态，15条绑定与候选控制器已准备；数据仍disabled，尚未共享接线或计入台账。四波影卫、八影九格、90秒升腾、不可格挡五连、飞龙/沧浪与四药解毒正在专项验证。后续生产改动使本轮冻结成为历史。

## 第三十五轮历史状态（2026-11-10）

鬼捕·阴四图11604–11607:2共7条m0268–m0270/m0290–m0293已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、200条部分实现、431条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署，原件与三个真实存档SHA不变。

- 保留原普通1200万/挑战2400万HP；普通60%、挑战70/40主阶段，39%独立少数决。挑战共用机制行60与标题70/40冲突明确保留。刺髓用原112149两秒/1000×400/系数2候选，实际地形击退600厘米与0.8秒僵直；命中成功Store后完整两秒接段预警，原112150总系数4分三段各1/3、0.65秒间隔。首段两秒可解束缚，miss不接、P2取消旧链，迟poll不压成同帧连伤。
- 拔刺原112130系数0仅载体，离线12%最大HP；仅真实付费、同scope有效superarmor可避，普通immune_control不授免伤。地刺固定中轴左右交替，完整1.5秒预警、10%伤害并与其他特殊技错峰。落石约45秒三击、每次9000入射、4/3/3秒预警、600/650/1200厘米圈，三跳与穿云只有实际离圈才避伤。
- 少数决三名可见友好NPC实际2:1站位，玩家到少侧成2:2安全；多数20%、未选40%并叠层，第4层单次1000%替代通常惩罚，成功Store清层。四原问题轮换、12秒判/30秒周期属单人补值。判题凭据并入职业Action同Store，修复额外receipt的CAS冲突；核玩家当前XY/layer当地地面，修复斜坡按标记高度误罚，缺有效地形不假判。
- 真实唐门傀儡/雪衣妹妹致死检查复现写盘HP0后再取活体事实报错、以及妹妹退场receipt与Action的casts冲突。提交前仍完整校验，提交后Batch只复核其实际使用的scope/资源；妹妹真实remove提案经拥有者验证后在Store前合并封印。唐门、雪衣、长生融合傀儡的失败Store不变→重试致死→重放零Store均通过，修前备份重现证据保留。

最终owned_lethal_ground_fixed专项26项52.331秒、全图8项35.075秒、共享回归546项488.689秒通过且源稳定；全图65图/235首领/667阶段。发布75来源、68契约、14检查通过；486模块/750来源冻结SHA `a49a30101a4dcfbf3e1be1f8577aea526a623be22b57ca7d6cd625daacd13c93`。`guibuyin_validation.json`SHA `a62907743ed4ef75a1e531d0f46275a5f59d9f2529699069a3676fa62670ca26`回读全部冻结源、受测源与日志、独审、23行发布契约、原件与三存档。

原件51+48、来源2023、builder31、机制16、职业10、边界3及双档连续路线通过。普通106.1秒/1058采样、6次落石、两次真三跳穿云，最低9143HP；挑战186.85秒/1864采样、9次落石、三次真三跳穿云、四题2:2安全，最低7896HP。玩家原10390HP/防600、地面速度不超600厘米每秒，全程无回血；每次轻功107真实资源费用，按实际四点路径插值。初版挑战方向字段偏移导致路径向+X的测试问题已按真实解码修正并保留失败轨迹。攻击校准、平面地形/nativeAir/位置fixture明确保留，不称实机或正常配装。

下一位从龙·荒四图11604–11607:3共11条m0252–m0256/m0271–m0276，原件70项/PDF48、49、51、52目视已核，原字节与离线提案独审进行中。候选控制器正在实施，尚未共享接线或计入台账。保留原12M/24M、正确中心105291/138773、原挑战阈值与附件89/84等差异；50刀灵独立于挑战69/40主阶段。原3万梨花不暗减，24k/8秒援护盾与付费实际交互是明确单人补充候选，待完整连续路线验证。后续生产改动使本冻结成为历史。

## 第三十四轮历史状态（2026-11-10）

鬼捕·阳四图11604–11607:1共9条m0264–m0267/m0285–m0289已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、193条部分实现、438条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署，原件与三个真实存档SHA不变。

- 普通保留1200万HP；挑战按附件3000万优先原2400万，出生前内容、Store、NPC和报文一致，旧部分血池同比例迁移。60%回中固定，59%是挑战独立双犬事件；直接跨两阈值只出双犬，先60后59保留旧单犬三夹契约。P1真实朝向身后300厘米地形移位与1.5秒矩形预警；P2原112352/2000厘米/180度/1.87秒/系数3，实际本轮付费第三跳且仍Air可避。
- 华英犬原5万HP/600厘米每秒地形追逐，3秒出生宽限，可真实击杀且无首领奖励；扑咬8%与6秒可解束缚，面板3次至少间隔0.2秒挣脱。普通3夹、双犬8夹，每只按3/4个不同夹死亡；人踩25%与夹子消耗同Store。连续扫掠选最早接触，同刻玩家优先；失败Store保留接触归属并优先重试。挑战每30秒新波，旧犬保留，新夹完整2秒预警、活夹身份不改。可见30102005友好服务代理无攻击权限。
- 独审复现移动犬控制两层缺陷：原入口假定单段start/end导致KeyError；primitive先清step又未更新坐标导致停回旧起点。共享位置读取现支持已提交单段和多点折线，私有目标范围取当前点，控制同Store写physical/wire再清路径，停止报文一致。真实天香12105001→12106001、神刀19290001、移花20011001均停在已移动120/126厘米处，后续不走不扑；失败Store保留原路径、位置、技能状态及磁盘。犬trap_actors由set修为list，恢复职业状态封印可序列化。

最终control_position_fixed专项32项90.961秒、全图8项38.884秒、共享回归463项395.480秒通过且源稳定；全图65图/235首领/667阶段。发布75来源、68契约、14检查通过；485模块/748来源冻结SHA `c7d4d0738d29d66fd6b226c851a9e71a0504ebfff411f9c72132a23f1e3dc49c`。`guibuyang_validation.json`SHA `06030f690b9fa0cdb973593a57f76e5899b6d177c715b41d5de348431c380261`回读全部冻结源、各专项和独审报告/日志、23行发布契约、原件及三存档。

独立原件57+53、来源1633、builder30、机制19、职业7、边界7及双档连续路线均通过。普通43.5秒一犬三夹真死；挑战122.1秒/3波6犬，其中两只各4个不同夹真死，其余在实际范围终杀时清场。原玩家10390HP/防600、移动不超600厘米每秒，全程无回血、无人踩夹，挑战最低7894HP。攻击校准及平面地形/位置fixture明确保留，不称实机或正常配装。

下一位鬼捕·阴7条原件51+48与来源2023项已核，提案独审通过。新控制器、数据和14项专项已准备，尚未共享接线或计入台账。普通12M/60%、挑战24M/70与40主阶段、39另开少数决；刺髓接段、拔刺真实霸体、三次落石与实体投票将逐项实测。后续生产改动使本冻结成为历史。

## 第三十三轮历史状态（2026-11-10）

唐青枫11602:4/11603:4共9条m0221–m0224/m0238–m0242已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、184条部分实现、447条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署，原件与三个真实存档SHA不变。

- 原本体900万/1800万HP；80/40主阶段，88/68/48依次召三方向傀儡，50%杏仁。桑叶原80万/160万、600厘米每秒真实追逐；20秒后扩刃12秒，小圈300厘米、大环400–1400厘米，内400安全，6%气血每秒；可真杀，20秒重生。三方向6秒周期/1.2秒矩形预警；齐出前早杀者8秒复生，齐出后首杀起15秒连清，否则仅复生死者。杏仁真实每2秒治疗本体1%，死后停止。
- 普通40%桑叶连三方向实际点/尸体点，完整3秒预警、有限线段、连续扫掠、同层高度检查，同次多线仅一次6%伤害；桑叶死断线、重生再预警。挑战40%四远程保留同模板活体当前HP；每20秒增伤25%并加速，45秒开八极，45秒内全清延至60秒；延迟poll仍给完整3秒。原完整线/扩刃FX尚未恢复。
- 修复同一真实范围招式同时击杀首领与附属导致CAS失败及清场后KeyError：先核验并暂存全部受击HP，后附属死亡、最后Boss清场；尾包使用该次已提交真实结果，不重建已清HP。实际双杀、Boss终杀而附属未死、失败Store精确重试与一次奖励均验证。
- 扩展共享回归发现远端镜像周期误读Selection为本地NPC，进一步确认镜像快照遗漏锁血值；现在发布本体hp_floor，原主段继承，接收周期/混合按当前真实floor结算并同步ACK。独立真实曲无忆又复现Tick与混合本地直接Store造成locked未及时更新，两处私有图改走原Runtime._commit。修后真实双socket4项通过，原主段/周期/本地及远端混合均1HP立即锁血，无死亡奖励；Store失败与重放检查通过。原失败375项日志与中间466项通过版本均保留。

最终tick_notify_fixed专项17项66.307秒、全图8项60.921秒、共享回归466项508.219秒全过且源稳定；全图65图/235首领/667阶段。发布75来源、68契约、14检查通过；484模块/746来源冻结SHA `ab5975e3b6435fc07b1c627edc2c347363df268de57f39fc5fbc2de0b850001a`。最终`tangqingfeng_validation.json`SHA `345248f70bd3499f7687898a8946a3fddf8550ac1b09855431fe1dd74a8dd541`已回读全部冻结来源、日志、独立报告、23行发布契约、原件与三存档。

独立原件61+51检查、原资源1346、builder21、career6、边界12及普通/挑战连续路线通过。路线原玩家10390HP/防600、速度不超600厘米每秒，原敌HP不变；普通60.4秒、挑战110.8秒，最低9142HP；三方向分别12.0/10.1秒连清，实际八极54.2/104.9秒，挑战四远程真实升级与全清延后均观察。攻击校准与地形/移动fixture明确保留，不称实机或正常配装。

下一位鬼捕阳四图11604–11607:1共9条。附件/资源/离线提案独审已通过；候选控制器及16机制检查已准备，尚未启用或计入台账。共享接线脚本已dry-run未执行。挑战HP按附件3000万优先原2400万，60主阶段/59独立双犬，原5万HP/600厘米每秒犬、真实三四夹与可挣脱扑咬、友好可见30102005兽夹代理。鬼捕阴7条原件及资源预审和离线草稿已建立，尚未实施。后续改动将使本次冻结成为历史。

## 第三十二轮历史状态（2026-11-10）

曲无忆11602:3/11603:3共9条m0225–m0228/m0243–m0247已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、175条部分实现、456条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 保留原本体450万/900万、蜃影500万/1000万HP；初始南普通北星辉，真实身份/玩家当前半场/目标当前半场须一致才可伤害。场中250厘米内手动切身份；错区每秒3%最大HP。任一双子50%开启顺时针120秒旋转与四象，附件50优先原挑战70；本体1HP表示0血锁血，正确先本体锁血、再真杀蜃影、最后真实饮血终结。14饮血职业实际阶段资格，少林第二段；提交前直接取新鲜位置再校验。提前杀蜃影保留永久错误顺序并本体伤害2倍，仍可锁血后饮血取胜是明示离线裁定。
- 四象仅P2：12秒首轮、30秒周期、3秒公开预警、原七星阵点，星辉身份实际踩阵可提前消除；朱雀2%/2秒、青龙1.5秒落雷/8%、玄武50%减速8秒、白虎实际地形退300厘米与3秒可解束缚，保持真实付费职业保护与速度组合。分界原空资源由两个可见端点标记，61点圆周地形验证与2秒对齐；地形失败不再暂停实际分界伤害/转段/四象。
- 挑战任一双子40%另启斗转；四原阵位置、单球原20秒寿命与450厘米/秒，真实地形追逐及扫过XY/高度时间交集，正确/错阵/超时仅一次结果。错阵25%/超时40%最大HP、30秒循环属离线补值；原31470–31473 Buff实际添加/移除。球颜色、阵与线专用FX未实机观察。Boss终杀同Store清全部附属HP/dead，奖励仅Boss一次。
- 修复三个真实共享问题：无显式目标的自用技能/tick错误选中不可攻击Boss；真实反击/饮血杀蜃影时控制器抢先改写nodeHP；脱战重置删辅助StoreHP后旧机制又读蜃影HP。当前HP安装仍由原战斗入口负责；_spawn提交明确不通知即将淘汰的旧控制器，成功Store后再清理，失败保留完整旧状态。旧路径通过实际poll脱战复现KeyError；修后两难度重置与第二次Store失败保持状态均通过。

最终controller SHA `9dd1935c266f2af89296d719199b3b2d5d955f6dce753171f40c28ed291d471b`，data SHA `30c9a1831433d1003320fd8064e26ed939f07aa2fc7cab7d9b9b0ff692b2f3a1`。最终reset_fixed专项30项94.480秒、全图8项62.424秒、共享回归238项357.453秒，均通过且源稳定；全图65图/235首领/667阶段组合。原先counter夹具未初始化半场与未走完整重置生命周期的失败日志保留，最终已移除提前cleanup绕行，用真实初始化/共享修复通过。

独立职业14项、边界6项与双档连续路线均稳定通过；普通112.9秒/1129采样、挑战113.2秒/1132采样，各4轮四象全清，挑战至少3次正确引球，实际本体锁血→蜃影死亡→饮血终结。原玩家HP10390/防600、最高600厘米/秒运动、全过程无回血且HP10390；攻击为校准合成值、地形与位置为fixture，不作为正常配装或实机证明。旧报告/日志已保留pre_reset；独审无阻断。

原件57项/PDF42、44、47目视、原资源1047项、builder21项与确定性重建通过。发布75来源/68契约/14检查通过；`quwuyi_release_freeze_reset_fixed.json`冻结483模块/744来源，SHA `c4228726cbde1ec0bccc0b69d9890e39dc1cbbc8389d5e090cdfa7e4a34a3cfc`。`quwuyi_validation.json`回读所有冻结源、三项独立测试与独审报告/日志、实际23行publication contract、两原件与三真实存档，SHA `df05668be823183092c7eeba31dc63d9246b4b50a4c0d01969b9a0006730ea2e`。本轮root测试会话全部已结束。

下一位唐青枫11602:4/11603:4共9条m0221–m0224/m0238–m0242：原件61项/PDF43、44、46、47目视、原资源1345项已核；主80/40，88/68/48三傀儡、50杏仁与挑战P3四远程20秒升级/45秒开线正在实现。15秒单人连清、全清延后15秒等为明确离线补值，需真实路线验证。鬼捕·阳9条原件57项及PDF50、51、53、54已核，仅下轮审计尚未实现。后续生产改动使本冻结成为历史。

## 第三十一轮历史状态（2026-11-10）

叶知秋11602:2/11603:2共11条m0216–m0220/m0232–m0237已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、166条部分实现、465条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 原900万/1800万HP、75%/50%阶段保留，无强制锁血。55秒本人心魔分身，真实所有权隔离与20秒到期爆炸；7秒明月碎仅蓄劲窗口开放原650/1200定力，真实技能破定取消伤害，8秒虚弱沿用既有总1.25倍伤害。手动月光须圈内实际静止10秒，真实付费技能/位移打断，完成清个人心魔并按离线援助恢复30%HP；不清Boss吸收魔气。
- P3实际地形回到原中心XY(18758,383636)，最近追击龙卷15/30秒、最远脚下永久漩涡，真实单人是唯一候选；500厘米每秒路径与XY/Z接触时间交集处理斜坡碰撞。八魔傀每只原HP、150厘米每秒走向中心；实际死亡不能吸收，每吸收+3Boss魔气，伤害倍数按单波吸收上限2倍并保留历史最大值。两波各吸4只仍为1.5倍。挑战Boss魔气30层解锁魔行天下，附件存疑及原31差异保留。
- 预警、寿命和调息从成功Store后计时；失败写盘不吞机会。真实5秒可解定身、14职业付费解控/保护/复活及天香反击终杀检查通过；非伤害付费技能真实受理后也打断调息，旧cast重放和未支付不算。最终首领死亡同Store清全部附属，持久HP/dead精确仅Boss。

最终controller SHA `784af3566bc67de1b1ff2a0b3548bab44871f3350c3fcc841f3e8c58c264c5ca`，data SHA `87a14fcc83150e8366e43e54b27f898362747b574ab7892d366751844345c9b1`。专项20项41.669秒、全图8项43.865秒、共享及相邻回归129项149.965秒通过且来源稳定；全图65图/235首领/667阶段组合。独立10项边界和双难度连续路线通过，最终只读复核blocking_findings为空。

连续路线普通251.2秒/2512采样、挑战243.8秒/2438采样，玩家原HP10390/防600、最高600厘米每秒运动；各杀2只本人分身、经过2轮水机制、击杀两波16魔傀，0吸收/0魔行/0明月碎失败。普通4破定/9调息、挑战3破定/7调息，最低HP均8258；每次回血有实际调息凭据。原BossHP未注入、阶段/附属HP未注入；攻击为校准合成值，地形与位置为fixture，不作为正常配装或实机证明。

原件64项/PDF43、45、46目视、原资源1183项、builder21项与确定性重建通过。发布75来源/68契约/14检查通过；`yezhiqiu_release_freeze_frozen.json`冻结482模块/742来源，SHA `f07c5cd3d63ad09be09262fb52428d370dd9531b3df99533580ff71291505a3b`。`yezhiqiu_validation.json`回读全部冻结来源、独立报告及真实日志SHA、23行publication contract、两原件与三真实存档，SHA `7efbe7f8cd99febed5a0e1d129e709c55397d6494f0549f28738a6ae9b52099b`。所有root最终测试会话已结束；旧倍率契约、斜坡漏判、非伤害施技打断、路线战后轮询夹具修正证据保留。

下一位曲无忆11602:3/11603:3，共9条m0225–m0228/m0243–m0247。原件57项/PDF42、44、47目视已核；原HP本体450万/900万、蜃影500万/1000万，挑战原AI支持40%斗转星移与四阵。星辉分区、50%旋转、先本体锁血再杀蜃影并真实饮血终结正在核对原资源与共享入口，尚未计入实现。后续生产改动使本冻结成为历史。

## 第三十轮历史状态（2026-11-10）

离玉堂11602:1/11603:1共7条m0229–m0231/m0248–m0251已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、155条部分实现、476条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 保留原普通900万/挑战1800万HP，原AI支持60%黑衣阶段；挑战50%另启双段分摊，不新增第三阶段、不设锁血或强制八杀。按附件八名干扰怪分四批盾兵/投刃，首批2秒、以后从真实生成起12秒，跨60%继续；额外精锐采用原36万/40万HP，隐藏弓手20184412仅为逻辑载体。普通109029刀气使用原系数1.5与20米×7米；附属攻击有实际预警/位置判定。
- 背刺以实际新鲜朝向和地形落在玩家身后180厘米，3秒预警，命中才有10秒五跳流血；晚poll欠跳逐次成功Store偿付。传中使用原中心XY(251272,241114)，真实路径与到达后0.8秒控制结束才给完整5秒手动显形；离到达位30厘米即失去机会，state观察与poll均经Store永久记录。显形25秒保留本体和精锐实际HP，原F用面板操作替代。
- 两名真实友方NPC为明确单人补充，各最大HP等于玩家最大HP；4米内手动疗伤30%加10秒五跳各6%、15秒CD，不复活。500厘米/秒实际地形集合。挑战50%首轮4秒预警、爆弹90%接实际首段提交后0.35秒瞬影90%，每段重新数同层3米内玩家与存活助手；助手伤害、死亡/离场和玩家在同Store结算，45秒后再轮，不给圈外免伤。
- 实复现并修复隐藏Boss导致流血/传送/双段受击被职业事实拒绝：新增只读来袭来源，仅允许当前离玉堂这四类提案，核对scope、对象、快照与序号；普通目标选择、范围伤害与权限验证不变。14职业隐藏流血、旧来源拒绝及隐藏Boss不可攻击均实测。助手HP0现有实际死亡离场包；天香反击终杀、神威真实免控、付费盾、复活和失败Store重试均检查。

最终controller SHA `b965ec37637e9add2499ffde21854511b92df2cdd3d8788f925d83f086b97c59`，data SHA `633826eb0f4da265bd41fca8ff14c3f6e92e4ada86b3d2e9edbe8908d8ca69ae`，只读来源 SHA `4c30e682e03cba671bbaf15b3a0706678884cef26aa7c8f5ceb4ddeddf852161`。专项26项103.834秒、全图8项44.127秒、共享回归452项470.733秒通过，源稳定；独立16项78.285秒/28文件稳定，共享边界5项通过。全图65图/235首领、667阶段组合。

独立连续路线普通106.2秒/1062采样、挑战118.8秒/1188采样，玩家原HP10390/防600、600厘米每秒运动；八名怪均出招、额外精锐真杀、两次背刺十跳流血、两条实际非零传中路径及两次显形通过。普通两次疗伤最低4778HP；挑战两轮双段分摊/两次集合/四次疗伤最低4781HP，助手存活。每次HP增加均有疗伤/HoT凭据，终杀持久HP/dead精确仅Boss。攻击为校准合成值、地形和位置为fixture，不是正常配装或实机证明。

原件44项/PDF45、47、48目视、原资源1366项、builder21项与确定性重建通过。发布75来源/68契约/14检查通过；`liyutang_release_freeze_frozen.json`冻结481模块/740来源，SHA `7c98cd2b6bf7b6a2ca8f2b866eeb3c02e799237a041979776c99b1e4629abad0`。`liyutang_validation.json`回读全部冻结来源、独立报告、23行publication contract、两原件和三真实存档，SHA `56a0754c78618516635a7d42e4ee6c43cdf7c346334d1158a34a0db9d16b446d`。所有最终root会话已结束；旧缺visible、隐藏来源拒绝、错误免控夹具和路线预警/路径断言证据保留。

下一位叶知秋11602:2/11603:2，共11条m0216–m0220/m0232–m0237。原AI两难度支持75%/50%而非旧catalog70%/40%；原HP900万/1800万、定力650/1200、力竭8000毫秒。原件和资源审计位于`donghai_yezhiqiu_audit/`，实际要求为55秒心魔分身、明月碎破定、10秒月光调息、最近水龙卷/最远永久漩涡、八魔傀与挑战30层魔行天下，尚未计入实现。后续生产改动使本冻结成为历史。

## 第二十九轮历史状态（2026-11-10）

挑战叶开11562:5的3条资料m0136–m0138已接入共享离线运行，均保留partial。台账为**82条离线测试后待实机、148条部分实现、483条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 保留原20182500/1080万HP及70%/40%主阶段，无HP地板；15秒起13对白黑刀，原20182900/20182904实体，北东南西各3对再末北。白刀300厘米/秒向原中心外5米离线刀位飞，实际同时近当对刀位与白刀各150厘米才可接取；面板先实际选中当前刀，再手动接。独立坐标复核发现旧实现第3次20厘米、第4–13次60厘米脚下抢接，已补真实双距离门槛并保留旧通过报告为缺陷证据。原刀Avatar为空，单独原20184014剑标记随同路径/停刀/移除，不冒充原黑白刀体已恢复。
- 6秒仅限未接刀；5.9秒接到仍有完整黑刀2秒预警、250厘米/秒真实接近、刀尖1米内实际停刀后0.8秒手动转刀窗口。返刀600厘米/秒实际回Boss才完成，不伪造Boss伤害；早转/漏转实际错刀沿锁定玩家位置飞，漏接落点2秒预警后3米爆炸，均120%HP并保留职业保护。13对单人串行、面板代Tab/F、几何/节拍为明示离线补充；70%后已开始整轮继续。
- 开战20秒以截止前成功Store的真实HP快照为准，严格剩余<30%跳飞镖，恰20秒提交有效、恰30%不跳、20秒后/25秒迟poll不可回填；正文优先于时间列“打掉30%”。当前接转刀完整结束才开启实际30秒飞镖，每2秒12刀、原地2秒预警后600厘米/秒四段地形/相对扫过碰撞、每刀一次20%HP，波间转15度。期间可继续攻击，结束续接刀。
- 首次实际伤害Store降到41%开启一次5秒飞剑预告，真杀取消，否则90%HP并保留职业保护，存活继续；41%不替代40%主阶段。普通刀气原69554伤害系数、2秒锁向25米×8米可横移；69505万流归宗有原Chat确证，69545/69519仅候选载体，缺失69521/22/41与8Buff及编译Logic未执行。最终Boss死亡同Store清附属hp/dead，真实奖励保留。

最终controller SHA `270f271d0ba5d1cb8f12fcea0e567b802d7c9dfb30a76eefce8219296753ccc6`，data SHA `aebc792fa61403445f611ecae4236c4b264ae4680de359d1bdebecafede17faa`。专项14项29.324秒、全图8项44.272秒、共享回归370项415.041秒通过且源稳定；65图/235首领/667阶段组合。14职业实际普通/环境事实、天香保护/五毒付费盾/神兵复活和失败Store已测。独立9项17.343秒、21文件hash稳定；共享边界7项通过。额外以首领1HP隔离夹具实复现天香反击终杀后重复pop已清空招式的KeyError；已改为成功Store后实际死亡立即取消收尾，新增失败Store重试、唯一死亡奖励和无残留检查通过。修前探针保留。

完整慢路线138.2秒/1382采样/600厘米秒，原角色HP10390/防600、不回血、每样本HP不增，13次真实刀位/选刀/接刀/接触转刀、26唯一刀实体、180飞镖及完整30秒阶段，飞剑90%后1039HP存活，最终真杀清理精确通过。前13对和飞镖不攻击Boss，之后实际职业技能用合成攻击校准压血/终杀；地形/运动仍为fixture，不冒充完整正常配装或实机。

原件28项直接核对/PDF30目视、原资源381项、builder23项与确定性重建通过。发布75来源/68契约/14检查通过；`yekai_release_freeze_counter_fixed.json`冻结479模块/737来源，SHA `2f9f8ee683477ebec9bd869581c6fa9472b4a81bdcedcbea392c8fd520fe9cc6`。`yekai_validation.json`回读全部冻结源、独立21文件、实际23行publication contract、两原件与三真实存档未变，SHA `7e690ecba9754ada116cebf7e2b9755cd734fa2d911bdfe7c5fa31114c690f4c`。最终root日志均用`*_counter_fixed`，独立用`lethal_counter_fixed`；旧方向KeyError、测试重试契约/浮点比较修正、脚下接刀不足与反击终杀错误证据均保留。所有本轮root测试会话已结束。

下一位东海会四盟离玉堂11602:1/11603:1，共7条m0229–m0231/m0248–m0251。原件44项/PDF45/47/48目视已核；原AI和精锐位置交叉支持场地中央XY(251272,241114)，不得用Boss出生点(249849,241111)冒充中心，Z须实际查地形。八名分批干扰怪、P2额外精锐、实际背刺10秒流血、传中锁定后显形、挑战50%爆弹接瞬影分摊正在原资源与单人契约审计，尚未计入实现。后续生产改动会使本冻结成为历史。

## 第二十八轮历史状态（2026-11-10）

明月心11600:4/11601:4的18条资料已接入离线运行，全部保留partial。台账为**82条离线测试后待实机、145条部分实现、486条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 保留原普通720万/挑战1440万HP，正文90%四剑/60%七叶，挑战另80%与60%两波悲煞/50%强化。90%事件不限制首次爆发，实际低于89%可跳过开场10秒蔷薇；四剑实际生成才锁当前HP。原四剑普通40万/挑战100万及点位、3米每秒1总层/每层实际全攻击+5%、10层清层触发四元素；两花每20秒/2秒预警/本次真实三跳和当前Air双判。原变形Buff只有符号，80853花魂等名称绑定是明确离线候选，缺失Logic未执行。
- 心剑从四剑真实生成15秒后起，每15秒2秒预警；漏挡60%最大HP、易伤每层+50%并续30秒。独立审查纠正旧离线30秒影侍CD造成的必吃伤害：现每次预警须手动命令影侍轮换挡一剑，同job拒重复、失败Store保留机会，连续三发实测通过。原多人挡线以手动影侍替代，原红线/F/易伤Buff仍partial。
- 七叶3秒锁向、原30米×3米、120%HP并保留职业保护，实际完成/避过才加愤怒，后续伤害线性1+0.1×层。正常周期0秒起七叶/3秒判定/6秒风刀/16秒全屏/21秒扇形，21–36秒完整安全窗清风刀停攻，36秒束缚1秒，40秒下一七叶；迟poll保留完整预警及15秒安全窗，跳过过期40秒槽。原风300厘米/秒、12刀600厘米/秒四段地形与扫过碰撞，P2停止心剑/花/新剑意层。周期冲突、比例及刀数是明示离线裁定。
- 七个独立地形阵眼，80厘米交互、前六眼200厘米间距/末段600厘米，每眼续1.3秒、总7秒/CD40秒；第六眼后须原翻滚地形路径实际成功提交，再实际到第七眼。实测推翻“免费即无位移”：合法穿风免费变体有4点600厘米路径，正常允许；真实地形拒绝虽DEFAULT done有凭据仍不可解末眼。共享native_entry_motion仅在实际成功Store/路径发出后写翻滚时刻与scope；无位移、失败Store不写，未放宽原移动权限。
- 悲煞两波各原400万HP，30秒从实际生成Store算、两次实际死亡Store差≤2秒；实际受伤后近合击点守恒对齐HP，300厘米/秒四段地形集合，真范围技能同Store双杀。尸体位置来自真实死亡时路径，强化七叶须尸体在Boss至玩家中段、同层、横距≤250厘米/插值高度≤150厘米；铁舞/离开普通线不能代替，无遮蔽硬失败。最终Boss死亡同一Store清全部附属hp/dead，通关持久记录精确只剩四名Boss，旧全图断言未削弱。

最终controller SHA `9237cfc92c46deac68bd047c3c18833d9a29582358a48332b5b46ebfb246d2eb`，data SHA `f5fcfa33e7225137c846a206dcfbb18aae4de23de073993c484e8958fc64b745`。专项21项38.056秒、翻滚16项15.905秒、全图8项37.437秒、控制回归349项377.135秒均通过且源稳定；65图/235首领/667阶段组合。独立15项25.079秒和共享15边界通过；连续路线普通63.05秒626采样/挑战95.4秒945采样，500厘米/秒、0.1秒采样、两次七眼各3.2秒、两轮悲煞真同刻死亡、强化真尸体掩体及最终击杀均通过。角色攻击/HP与地形/Air为合成fixture，不冒充正常配装或实机。

原件102项直接核对/9页目视，原资源1535项/技能载体52项、builder52项及确定性重建通过。发布75来源/68契约/14检查通过；`mingyuexin_release_freeze_frozen.json`冻结478模块/735来源，SHA `893b215b2215716c912b2a1b9598fa783f8f84d4b48401710ee9ad2d52b29096`。`mingyuexin_validation.json`回读全部来源、独立22文件、原件与三真实存档、实际23行publication contract，SHA `0f8d671a5f5b903703f9d1522eec374330f7c5ce71cd0f96edd4515e3e8a6b78`。初期runtime门禁夹具未接/最终附属残留失败、旧源变化回归与翻滚错误推断的更正均保留，不算最终证据。最终日志用`*_frozen`。

下一位挑战叶开11562:5、m0136–m0138三条。原件28项/PDF30已核；原1080万、AI20181900与70/40阶段保留，正文20秒真实剩余<30%优先于时间列“打掉30%”，41%一次飞剑预告不设锁血地板。13对白黑串行四方各3+末1、实际选中/接/刀尖相碰再转和实际飞镖扫过正在实现；原刀NPC为空模型，专用可见刀体Buff未恢复，需明确离线标识而不声称原视觉已完成。当前明月心冻结在后续共享生产改动前有效。

## 第二十七轮历史状态（2026-11-10）

傀儡·萧四无11600:3/11601:3的13条资料已接入离线运行，全部保留partial。台账为**82条离线测试后待实机、127条部分实现、504条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 普通20184003/720万、挑战20184006/1440万原HP保留。普通90%丝线、65%飞刀分身、40%点穴；挑战另70%/30%阴阳搜魂。三次实际完成或躲过80551圆弧后80590全屏，取消不计；全屏规避须本次预警后的真实付费第三跳且当前原生Air。四无实际命中加层、护盾全吸仍计、每次刷新120秒，第四层在同一次受击Store中硬死亡。原80551编译Logic尚未恢复，使用原系数和明确离线几何/调度，不冒充原逻辑执行。
- 三圈十二原丝线端点、实际连边/穿越/死亡断线；500cm/s飞刀沿真实地形移动并切线。65%至40%四名原8万HP分身每20秒补一波，旧活怪保留，每只每存活10秒增防10%；40%清怪但保留防御层。点穴实际传送到达才封穴，导航两名离线助手按穴名顺序解救；挑战五个独立阴阳眼须阴阴阳阳阴，技能封禁保留实际付费跳跃和翻滚。仪式暂停普攻/飞刀/分身增防，丝线仍有效；原F、多人数分工与专用表现仍partial。
- 修复三个已实际复现的共享技能问题：等待地形期间仅追加机关Store凭据导致DEFAULT丢失；100厘米合法移动加真实NPC来袭被错误拒绝；旧GroundJob释放后Python复用id，被revoked/rebased误判为旧作业。当前缓存持有并核对真实对象身份，各最多256；仅纯几何阶段可重查，保留实际incoming证明、600厘米/高度/最多两次重查/原截止限制。原262版12档连续路线捕获一次挑战末击失败，空Store/state/pose/target差异及真实分配释放探针证明id复用原因；旧失败日志全部保留，未放宽原整场终杀断言。

最终motion owner SHA `8b90e3cf6538a0bf1ea8264319baf4da76da6966ca346062c5c0f443f346433b`。专项41项111.563秒、移动62项36.674秒、控制回归308项305.775秒、全图8项41.758秒全通过且源稳定；65图/235首领/666阶段组合。另6次原连续整场测试共12档全部真实击杀，248.179秒且源稳定；对象身份两项各270次覆盖缓存上限与释放，修后真实地址复用正常受理。独立13组运行审查与双档原HP完整路线此前通过，角色攻击/HP为合成值，不当作正常配装实机。

原件98项直接核对/11页目视，原资源1029项、数据358项及确定性重建通过。发布75来源/68契约/14检查通过；`puppet_xiaosiwu_release_freeze_resolved.json`冻结477模块/733来源，SHA `90cf53592af1be19ece49cdb40ba652bca232f276bbe3976f6a4f2d55d6c5b21`。`puppet_xiaosiwu_validation.json`逐一回读733来源、实际23行contract、三真实存档与上轮一致、两用户原件未改。最终日志均为`puppet_xiaosiwu_*_resolved.log`；旧verified失败证据没有覆盖。本轮测试会话均已结束。

下一位明月心11600:4/11601:4共18条m0172–m0179/m0200–m0209。原件102项/9页目视、原资源1535项/载体52项已核；新独立控制器与数据初稿完成，正在接共享运行入口。普通90%四剑/60%七叶，挑战80%及60%悲煞、50%强化七叶；原720万/1440万保留。资料同步击破补2秒单人窗口、实际死亡尸体掩体及七眼接力均需完整入口验证，**尚未计入台账实现数**。后续生产改动使本轮冻结成为历史。

## 第二十六轮当前状态（优先于以下历史；2026-11-10）

冶儿11600:2/11601:2的14条资料已接入离线运行，全部保留partial。台账为**82条离线测试后待实机、114条部分实现、517条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署。

- 新`native_dungeon_yeer.py`保留普通720万/挑战1440万本体HP和五孔雀原HP/定力/点位；正文90/70/50/30/10五轮依次留火金木土水，四破后15秒行动，四错/五全破/120秒破定超时硬失败。已开启玄磁先结算，四段地形600cm/s实际回中后才召孔雀，解决真实连续路线中Boss追远导致吸溃不可达。阶段表和原AI冲突保留；第五水傀儡真死才开阵，25%备选不跳过第五轮。
- 玄磁首12秒、后18秒，每次完整3秒：同极吸溃8米内，异极荆棘12–35米，高差3米内；真实切极与位置同时满足，过期不能切极或补杀。导航代F，原头顶标志与多人目标未恢复。火4秒捕获实际脚下后查地形落火，2米每秒15%HP；金15秒以真实成功死亡Store时刻判定，早死不生轮、等于或晚死仍生。原金遗骸近3米可补轮/CD15秒，防快杀金导致后续割木缺轮，为明确离线补充。
- 金轮300cm/s、水250cm/s，四段地形/每程至多6米/同层有限高/2秒查询/段差80cm；XY和高度接触时间交集判断，金轮按实际路段碰撞时间先割木再入火，先入火则停止。轮水每源每秒10%HP；木4米定身3秒、5秒再触发，真实14职业付费解控与免控保留。土每5秒一层、6层实际含属性攻击减半；木先清土再定身，割木残桩仍可清土；土每6秒清6米内水。频率/半径/伤害及残桩为离线补值。
- 第五水真死开五行阵、清现机关；携真实收集属性到原眼3米内依次点亮锁存，90秒、错属性/超时本体回满并重开五轮；五眼完成解除最终击杀门禁。单人锁存代替真实五人同时占位，原F/Buff/专用FX仍缺。所有机关和附属死亡无Boss奖励，激活同Store清4隐藏孔雀持久HP，完成清剩余活跃HP/dead；实际死亡5秒复起后重新读取Store无旧孔雀残留。

最终数据SHA `f027ee70576a6055246f073d78a811ed3a19111cc3fe5af6ceddc80201cd40b8`，专项38项72.821秒、全图8项32.953秒及前后hash稳定；控制回归270项178.273秒。全图65图/235首领完整循环、664阶段组合通过。独立33项65.373秒、17组运行审查通过。两档原HP完整runtime连续500cm/s、0.1秒采样，普通333.8秒/35次技能、挑战325.1秒/34次技能，各18次玄磁、五轮破定/真死与五眼终杀均通过；合成攻击2亿/HP1亿，非正常配装实机。一次accepted未产命中已留失败证据，路线改为据真实HP/命中回执并按CD补合法技能，不注入阶段/HP。

原件75项直接核对、7页目视；原54记录/320AI组/17技能共873来源核验、数据128项及确定性重建通过。发布75来源/68契约/14检查通过；独立冷启动`yeer_release_freeze.json`冻结476模块/731来源，SHA `27c5cf387f27a505dbd0df58bc6cffeff97167053e49e2669ccbe79bafc059ab`。`yeer_validation.json`逐一回读731来源、实际23行contract、3真实存档与淳于末迪冻结一致、两份用户原件未改。本轮测试会话均已结束。

下一位傀儡·萧四无11600:3/11601:3，13条m0166–m0171/m0193–m0199，`chaotian_puppet_xiaosiwu_audit/`原82记录、331Born符号、两图各48布局点、15技能共1029来源检查通过；正文90丝线/65飞刀小怪/40点穴，挑战另70/30搜魂；阶段表90/70/30、原AI普70/40与挑75/40/丝线95冲突已留证。原三圈12端点、500cm/s飞刀和移穴名/锚点已找到；四无120秒续期、单人点穴解救及五阴阳眼尚待实现。此冻结在下一次生产改动后成为历史。

## 第二十五轮历史状态（2026-11-09）

淳于末迪11600:1/11601:1的12条资料已接入离线运行。台账为**82条离线测试后待实机、100条部分实现、531条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。普攻/拉人4条待实机，其余8条保留partial；未启动客户端或部署。

- 新`native_dungeon_chunyumodi.py`保留普通20184001/720万、挑战20184004/1440万原HP；两档按文件90%召鹰/60%熔岩，挑战原90鹤/70鹰/50末段冲突保留。90%四段查地形后600cm/s真实回中、到达提交才生成普通100万/挑战150万鹰；原鹰可独立攻击真死，无Boss奖励，不要求杀鹰才能过60%。鹰北8米、双风东西±12米为补点，原鹰普通啄击技能缺失，当前只承担召风。
- 74001原系数1.5、1秒锁向120度7米扇形；74012四子原系数1/1/2/3，首子补1秒预警、后3子0ms/通用0.35s隙、20秒CD，原9米×5米矩形固定初始方向。矩形(900,250)角落原径向预筛误拒已实复现修为包含矩形与高差的包围球，最终inside仍严格水平几何，原5/10米径向差异留证。
- 鹰出现18秒后每18秒两风、最多12股，300cm/s、每程最多6米四段地形，同层/有限高/2秒时限/每段高差80cm；追本地唯一玩家，每秒每股2.2米内10%HP。两风距离2.5米且高差3米内相撞消失，计算各物理段上XY接触时间区间与高度时间区间交集，支持粗poll交叉和斜坡相遇。原最近XY点漏斜坡已实修；60%清现风/停召但鹰仍可击杀。原风技能/Buff视觉和多人最近目标仍缺。
- 鹰出现8秒首次吸附，其后从实际开招起25秒；1秒预警、50米内查地形拉至Boss外3米、0.8秒原可解控制，与零HP伤害同Store；实际吸附提交后2秒7米锁圈80%HP。14职业真实付费解控通过，真武解控控制Boss可取消，其他仍须出圈；发路径不当作实际抵达。60%原中心岩浆+23原magma点逐步生成，原无名模板采用明示环境显示名；4米起每秒20cm至30米、130秒铺满，安全环带(r,30米]，外30米危险。每秒30%HP、铺满同层120%且无高差/Air豁免，保留职业保护；几何是针对原文外扩/合拢冲突的离线选择，原连续FX未恢复。
- P3真实地形生成后45秒首发，后45秒槽、原3.5秒预警，迟poll开足预警并跳过逾期槽。下蹲74034原系数4/100米/高差5米，转成有明确原算术来源的环境提案，不制造普通反击事实。真实quote hit=True且Store成功灰+1，盾吸收仍叠、miss不叠；每层内外攻防+10%线性，实影响NPC伤害和玩家打Boss，固定比例风/拉/浆不乘灰。单人每次最多一层、原BuffID/多人计层未恢复。
- 原付费第三跳接1103200穿云、当前授权DEFAULT/同owner/恰下一generation/当前nativeAir、第三跳3秒内/穿云1.5秒内且实际前移≥4米/横偏≤2米可避下蹲；旧包/落地/仅跳无效。控制取消专招；地形/写盘失败不装进度、提交报文先返回、致死环境也提交机制状态。

最终专项32项39.467秒（独立27+职业5）、控制回归238项140.474秒、全图8项34.079秒通过。全图实际覆盖65图/235首领完整循环与662阶段组合；本轮采用针对性全图8项，不误报旧53项套件。来源前后hash稳定。独立运行11组通过，包括真实五毒17103001护盾全吸仍+灰、失败Store不吞盾；固定状态灰0/3耗盾24528/31886，符合×1.3。双难度原HP完整runtime+真实17101001三次按15秒CD、500cm/s/0.1秒采样均30.5秒击杀，鹰仍活；合成攻击2亿/HP100万，首轮下蹲前完成，不能当正常配装或全机制单一路线。另双风连续路线4.41245秒相撞、吸附后真实步行出圈、实际三跳穿云分别验证；原始失败记录保留。

原件63项直接比对、7页目视；原43记录/21NPC/10AI/92组/23技能共529来源核验，缺11技能/44Buff定义精确保留。数据192项及确定性重建通过，最终JSON SHA `56c60a7e5fa748e84017d5f265abf0e512d12797750834148363230e4afa5587`。发布75来源、68契约、14检查通过；`chunyumodi_release_freeze.json`冻结475模块/729来源，SHA `3a04f3e742a6d7ffb2a52ab9962aff2a870044fd972be96412a009fffea6ae9c`。`chunyumodi_validation.json`逐一回读729来源、实际调用23行contract，3真实存档与路小佳冻结一致，两用户原件未改。本轮全部测试会话结束。

下一位傀儡·冶儿11600:2/11601:2，m0159–m0165/m0186–m0192共14条，在`chaotian_yeer_audit/`进行原件和原资源只读审计。五次孔雀节点90/70/50/30/10与阶段表普通90/70/50/30、挑战85/70/55/40有冲突，25%五行阵与第五10%先后待明示裁定；吸溃贴身/荆棘远离、3秒切磁极、4秒火、15秒金、木土水相克链尚未实现。此冻结在后续生产改动前有效。

## 第二十四轮历史状态（2026-11-09）

路小佳11562:4的5条资料已接入离线运行。台账为**78条离线测试后待实机、92条部分实现、543条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。m0144–m0146保留partial、m0147–m0148待实机；尚未启动客户端或部署。

- 新`native_dungeon_luxiaojia.py`保留原20182400/1080万HP、田/水肥药种子/七虫点/4×4花生阵和分身点。资料明确无血量分段，实际按成熟度→六轮推进；`thresholds()`为空，catalog早期50%只保留历史提取，51%仅玩家可选跳杀窗。
- 种下水肥43、每次+2；每10秒肥−1、水旱−2/常−1/雨+1，每20秒换天气；41..45且无虫计一次成长，六次成熟，低值停长、>45腐烂重种，重种保留天气和虫。6米取用、原料距田约18米；虫20秒首生/烧死后20秒再生、七原点循环；药可复用，每喷最多7米、300cm/s四段查地形，必须多次送入田西7米离线火点1.5米内。实高/同层/2秒查询/段差80厘米/驾驶者漂移60厘米校验；时序、数值、个人交互为明示补充。
- 成功技能或翻滚实际Store后才丢手持物；ACK、只扣根技能费用、拒绝DEFAULT、失败Store不丢。六轮坏花生1/1/2/3/3/3，等量分身；每轮六好、最多五次有效喂Boss，余一用于引爆。好喂+1，坏喂Boss回5%HP但不计数；坏投50米内分身真实死亡无Boss奖励。好邻接引爆好/坏，坏沿同排同列跨空格连锁并杀十字分身，原Common/文件差异列明。
- 五次有效喂食+实际引爆+全分身真死后3秒下一轮；retry同轮3秒补供但保留本轮/全场喂数，不能刷早轮。第六轮先布阵、近田启动金；实际生成提交后完整12秒，坏实际爆炸或30颗中断，否则120%最大HP环境伤害且保留原职业保护。30颗永久虚弱/停普攻/取消金/放开致死，仍须玩家真杀。原20182407/68693金载体、黑=坏、手动起金为明示离线对应；多人/F/专用外观仍partial。
- 恰5508000HP时真实付费原1101091/1101291/1101391跳跃DEFAULT提交可开最长3秒窗，后续跳不刷新；普通后续技能generation可变，实际落地/显式取消/身份场景变化关闭。失败后最低1HP继续原机制，成功可后续真实职业爆发击杀。原51%前最低51%，从未要求只能第三跳。

最终数据SHA `b4cc14da61ed5d19fda627e901ed23fed6dbfb4325ec18d43bf613734ef6c3b5`下专项28项25.687秒通过且source_stable；旧独立25项证据原SHA保留，另`final_data_revalidation.json`绑定最终数据。控制回归173项108.585秒、全图53项43.414秒通过，覆盖65图/235首领及662阶段组合。独立运行10组通过。连续500cm/s、0.2秒合成采样且用6米交互边缘的种植166.027秒/全六轮257.350秒；第六轮五喂6.104秒、真首跳后职业爆发0.35秒击杀均通过。保留原BossHP但角色攻击/地形/Air为合成fixture，不是正常配装实机证明。

原件32项直接核对/4页目视、原56XML/179AI组/172Born绑定/62点/24技能共673来源核验、数据153项及确定性重建通过。发布75来源/68契约/14检查通过；独立冷启动冻结474模块/727来源，`luxiaojia_release_freeze.json` SHA `38f763e76c289c3e5ff4fba57136f6e37263392d766913d4d71dfedb96888d53`。`luxiaojia_validation.json`逐一回读727来源并实际调用23行contract；3真实存档与韩莹莹冻结一致、两用户原件未改；本轮测试会话全部结束。

下一位淳于末迪11600:1/11601:1，m0180–m0185/m0210–m0215共12条：原件63项直接比对、7页目视；资料两档90%鹰王/60%岩浆和约45秒下蹲、龙卷相撞、拉人红圈、命中灰层已确认。原挑战90鹤/70鹰/50末段与附件冲突，按附件覆盖并保留证据。`chaotian_chunyumodi_audit/`继续原资源与构建，运行实现进行中；后续源改动使本轮冻结成为历史。

## 第二十三轮历史状态（2026-11-09）

韩莹莹11561:1/11562:1的9条资料已接入离线运行，全部保留partial。台账为**76条离线测试后待实机、89条部分实现、548条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。未启动客户端或部署本轮代码。

- 新`native_dungeon_hanyingying.py`接真实战斗、导航、地形、附属实际死亡、原生付费跳跃/穿云与环境职业保护。原普通20181100/540万、挑战20182100/1080万保留；普通70%/40%，挑战50%进P2、420万天龙和240万断龙枪为P2内部事件，后续全屏与增援不断档。
- 四批盾×2、弓×2、骑×2，末批普通盾弓骑各1、挑战小盾×2加弓骑各1；真死后独立提交掉落、近6米拾取，清批3秒后再出。拾取本场永久解锁，激活30秒/CD35秒。盾3秒挡完整35%HP箭雨/CD5秒；弓20米每发扣骑兵50%最大HP/CD2秒且真实死亡；骑6米四段查地形与原移动包/CD3秒，必须观察实际移动，小盾100专门定力每次穿过180厘米减50。高频50×12厘米样本按累计前进≥40厘米判定，每目标每次只减一次；异常速度/偏离/高度/层拒绝。原变身模型、技能栏、F和专用FX未恢复。
- 原天龙普通20181106/挑战20182114、115000HP；实际生成/锁位后完整5秒，30米直线1800厘米/秒、宽400厘米/高差300厘米、120%HP，四段地形和标准step字段保留。实际扑空结束才起独立完整5秒攻击窗，窗外普攻拒绝，超时重扑。原六断龙枪20181108各575000HP，离线半径15米布局，实际结算后4秒再起手、2秒预警、三小一大；小圈8米35%HP、真实重叠120%，大圈12米120%，须本次真实第三跳及当前原生Air避伤；死枪停止贡献。
- 挑战红毯为首领出生点相对x±25米/y+23至29米，实际点与路段穿越120%HP。50%入段与即时60%HP全屏同Store；之后固定45秒锚、3秒预警、当前原生Air可避，迟poll跳过逾期槽不追赶/漂移。每22.5秒加两原增援弓20182111、旧兵保留；8秒后起手、2秒锁脚下12米圈，每实际重叠源40%HP。离圈或真实三跳接穿云、当前Air且实际向前位移≥4米可避；近盾骑小盾每8秒5米15%HP/源。
- 实际1103200穿云成功Store/落点owner安装后才记录motion时间/原点/方向/作用域，DEFAULT是1103001、70MP/CD6秒。第三跳与穿云均查当前授权原报文；下一次穿云允许恰下一generation且第三跳首次取消原因new_entry，显式取消/外owner/旧包/仅ACK/失败Store不能防伤。`cancel_reason`仅首次合法取消写入。机关伤害使用精确环境子类与15F，提交反馈先返回，保留实际职业保护和原行动receipt组合，不给附属首领奖励。

专项`hanyingying_targeted_final.log`36项13.167秒（33机制/移动集成+3职业含14职业）、全图`hanyingying_runtime_final.log`53项46.082秒通过，覆盖65图/235首领与662阶段组合。两图真实门禁路线普通15击、挑战17击通过，保留原HP；合成攻击1e9、显式位置样本，只证明门禁可达，不是正常配装连续实机路线。独立运行12组、原生移动12项及18项Common回归通过。

首轮控制回归137项有4失败/7错误；独立内存精确重建阿暖冻结两个生产文件且SHA相同后，同8项GroundRepair复现相同失败，证明旧夹具缺角色/map/scene与native_air原生来源字段。只补共享测试夹具，原断言保留；新旧两版本各8/8、完整翻滚16/16通过，原137项重跑`hanyingying_control_regression_final.log`97.065秒全过。原失败日志和四组对照保留，生产校验未放宽。

用户原件50项直接比对、6页目视；原53记录（21NPC/16AI/14chat/2Buff）、96AI组/16技能共427项来源核验，数据201项及确定性重建通过。发布75来源重验、68合同构建、14检查通过且source_stable；`hanyingying_release_freeze.json`冻结473模块/725来源，SHA `12238f13a7f646eac92da731a2637a366efb62bc065c8fb83b8c9c7f5814f43e`。`hanyingying_validation.json`逐一回读725来源SHA并实际调用23行`contract()`，3真实存档与阿暖冻结相同，两份用户原件未改；本轮测试会话已结束。

下一位路小佳11562:4、m0144–m0148共5条已核原文与资源：原Boss1080万，种植田/水肥药种子/虫/火/4×4花生与分身布局保留；原件明确按成熟度与六轮推进、无血量分段，早期catalog离线50%须由实际事件阶段取代，51%只作玩家起跳至落地前的可选击杀窗。六轮坏花生1/1/2/3/3/3、金12秒、30颗永久虚弱优先原件；原Common好引爆坏/坏十字与附件好好连线有差异，金/好和黑/坏配对、每轮好花生数、天气周期缺值需明确离线裁定。`kaifeng_luxiaojia_audit/`继续证据审计与数据构建，尚未接入运行。

## 第二十二轮历史状态（2026-11-09）

阿暖11561:3/11562:3的8条资料已接入离线运行。台账为**76条离线测试后待实机、80条部分实现、557条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。大风车2条完成离线行为检查，喂鹰/倒数/解穴6条保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_anuan.py`接实际战斗、导航、地形、职业来袭/原生付费解控、原报文和发布来源。保留普通20181300/540万、挑战20182300/1080万，60%/30%对应324/162万与648/324万；文档830/415万冲突留证，按阶段表100→60→30→0，机制表P1/P2/P3交叉标签不颠倒顺序。
- 原鼠/兔/貂、三夹、三肉、20182517–19鹰和20182514–16 Meat_Place均保留；三鹰主召唤链与相关11–13模板分开。宠/夹半径12/18米、鹰北12米为离线布局；原Meat_Place群组锚点仅作离线白圈，不冒充原实际圈。全部机关不可攻击、无首领奖励，不执行原Born/AI。
- 近宠3米且站其相对夹子背后至少30厘米，导航赶宠；四段地形检查同图层/坐标/有限高度、段差≤80厘米，查询限2秒、驾驶者移动≤60厘米。实际原BC_MOVE发送起点+四点，200厘米/秒沿分段物理高度推进，动物出生和补回额外DA3/type11设置200速度；原鼠/兔/貂200/300/400战速作为原证据保留。路径到同类夹1.5米内才产一份肉，近6米拾取，每类最多1份，拾后宠补回。不是客户端碰撞已实测。
- 五轮单鹰按鼠兔貂鼠兔，各从实际显鹰提交后计45秒，近鹰6米投肉；错肉消耗首份、超时触发60%最大HP啄人，每次失败实际伤害提交后才令后鹰伤害线性增加25%。失败不直接硬失败，五轮尝试全部结算后才可过60%门禁，成功数另计。原神射手/鹰肉偏好配对/投掷协议未恢复，单鹰与上述时序/数量/导航明确离线补充。
- 60%两轮鼠/兔白圈，备对应肉且近圈6米后启动实际5秒/10秒倒数；仅首份消耗，正确肉在最后1秒[due−1,due)才成功。早/错/晚无法用第二份覆盖，在due按120%HP乘怒层啄人，保留天香/真实付费蝙蝠盾/神兵复活；两轮实际结算后才可过30%。按时投成功晚poll不失效，慢Store不吞5/10秒窗口。手动准备和原群组锚点代白圈属于单人规则，原飞行/F/多人首份竞争仍缺。
- 30%实际转段提交后120秒内须真杀；按貂→兔→鼠解穴，三步前至少1HP。错序重置三步，零HP环境命中施原可解控制直到本段截止；14职业实际扣费accepted解控可清控制，但不代三步、不延时，原免控保留，正确三步可清本机制误序控制。到期实际伤害投影冻结当前HP，先preflight后逾时accepted不能补杀；按时已真杀晚poll仍成功。原神庭/太渊/涌泉与动物精确配对及原穴位界面未证，保留partial。
- 全程首次从实际场地提交后20秒开风车，此后从实际开招计20秒；1秒前摇、原候选6.5米圆/高差3米、四次每秒25%HP。原68819为25秒CD/零直伤且中文身份未证，文档20秒覆盖及伤害/持续明确补值；控制取消，迟到poll不集中追赶。实际普攻两图各阶段仅68806；已捕获68905未进入原安全直伤目录，作为未启用候选保留，不声称远距普攻恢复。

独立34项机制测试通过，包含原HP和连续600cm/s移动、17100001真实冷却、7次赶宠取肉、5次正确喂鹰、两次倒数和三解穴：普通127.10秒/7次实招、挑战129.10秒/11次实招，末段各5.80/2.00秒并实际击杀，普通实例complete、挑战仍有后续首领所以active。角色双攻1000万等为合成fixture；连续路线仅poll机制、不含普通NPC AI普攻，不是客户端实测。独立15组运行审查通过。

最终`anuan_targeted_final.log`40项18.245秒（34机制+6真实职业）、`anuan_control_regression.log`168项223.525秒、`anuan_runtime_final.log`54项44.445秒全部通过，含65图/235首领真实门禁完整循环、662阶段组合。首轮原圈模板无名称阻断、环境伤害缺15F、风车错误从地形请求开始计时、四点地形高度被丢弃、慢Store导致新窗口缩水均已实复现修正，初次日志/探针保留。原免控/致死进度/伤害与控制同Store/失败重试/清理均实测；全部本轮会话已结束。

用户原件50项直接核验、7页目视；原35记录（20NPC/4AI/11chat）、74AI组/17技能共264项来源重核通过，缺13技能/17Buff精确保留。数据171项检查及确定性重建通过。发布75来源重验、68契约构建、14发布检查通过，`anuan_release_freeze.json`冻结472模块/723来源，SHA `9c4f33324cc6f23246c3601f8f64e8de8e1c6a22e1226e6776af26ce3f52df03`。`anuan_validation.json`逐一回读723来源SHA、实际调用23行`contract()`，3份真实存档与蓝奉月冻结相同，两份用户原件未改。

下一轮已按catalog确认韩莹莹普通11561:1 m0133–m0135与挑战11562:1 m0153–m0158共9条，原NPC20181100/20182100、HP540万/1080万；`kaifeng_hanyingying_audit/`分别进行原件与原NPC/AI/技能/布局核对。普通70/40、挑战50及挑战末段240万冲突待明确处理；盾弓骑/小盾链、5秒扑月、六红圈与45秒全屏尚未接入。本轮冻结在后续生产改动前有效。

## 第二十一轮历史状态（2026-11-09）

蓝奉月11561:2/11562:2的9条资料已接入离线运行。台账为**74条离线测试后待实机、74条部分实现、565条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。扇形→爆魂决2条通过离线行为检查，蛊/点灯/鬼阵/附身7条保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_lanfengyue.py`接实际战斗、原职业来袭/付费解控、导航、地形、附属真实击杀和发布来源。原普通540万/挑战1080万HP保留，40%=216万/432万；文档550万冲突留证。祁劾/绝情原HP100万/200万，两者真死且40%后进阶段，挑战追加顺序斩鬼；四附身鬼真死前最低1HP。
- 六灯离线半径18米、双影东西6米；原AI动态召唤无固定Designer点，全部明确补点并查地形。蛊初始1层、2秒一层、10层硬失败；近6米传入承蛊灯，3秒后接回，两方都继续涨层，转移重置1层。本人持蛊才能点灯，正确显蜃影10秒；错灯仅活刀影回80%最大HP、不复活死刀影，连续三错硬失败。承蛊灯/文字方向代单人队友/笑声，原F/多人传递保留partial。
- 挑战保留原五条报序，选子→寅→辰→午→申→戌；六鬼60000HP，实际显示成功起2秒、实际隐藏成功后4秒再显，慢poll不追赶日历、不攻击未显示鬼。真实死序推进，错序/同次伤害事务杀多鬼失败；不同事务按序连杀可在一次poll推进。prepare_death只改原伤害草案，进度另poll写盘，失败不吞已经提交的伤害报文。
- 百鬼使用原挑战20182211/120000HP；普通缺独立四鬼链，明确复用。四鬼绑0/1/3/4灯，近6米验出后须真杀；错验永久逃走。第三次实际完成扇形仍未清齐即硬失败，控制取消不计数；第三次后伤害不能补救，按时杀完晚poll仍成功。原多人附身/F未恢复。
- 扇形2秒锁向、90度25米、高差3米、40%HP；实际完成8秒后爆魂决起手，1秒后55米80%HP。当前原生Air或此次爆魂起手后实际扣费accepted解控可避；旧解控无效。0.8秒原生可解控制与地形核验拉至3米；补精确环境命中15F反馈修复原吸附缺包。原69242/68242与69360/68360仅候选视觉，完整名称/回调未证；8秒来自文档，不误认原刀影Born8000ms。双影静止、3秒原普攻使用各自原攻防，是离线替代。
- 独立36项机制测试含两难度完整连续路径：合成双攻1000万、原NPC HP/防御、17100001每秒一次、600cm/s按0.1秒连续移动，原生Air为测试合成事实；普通40.60秒11击、挑战69.50秒25击，全部门禁与最终真杀通过。不是实际配装或客户端人工可玩性证明。

最终`lanfengyue_targeted_final.log`42项18.963秒、`lanfengyue_control_regression.log`126项206.074秒、`lanfengyue_runtime_final.log`54项45.385秒通过；全图65图/235首领完整循环、662阶段组合，实际完成蓝奉月各门禁。独立16组运行探针通过。初始缺15F、进度二次Store吞包、隐藏鬼可提前打、晚显窗口不足及phase2标签越界均已复现修正并保留初次证据。全部本轮测试会话已结束。

原件47项直接核对、原50记录/21NPC/11AI/183组/42技能共251项来源核验通过，缺51技能/69Buff精确保留；数据73项核验和确定性重建通过。发布实际75来源重验、68契约构建、14发布检查通过；`lanfengyue_release_freeze.json`冻结471模块/721来源，SHA `898513ca17bd0f3f4f9deab73fb965d899c1808a8c4cd4777ddd274b9e68c53d`。`lanfengyue_validation.json`逐一回读721来源并实际调用23行`contract()`；3份真实存档与琴魔冻结相同，用户PDF/XLSX未改。

下一位阿暖11561:3/11562:3、m0129–m0132与m0149–m0152共8条已开始原件/原资源核对。阶段按100→60→30→0，原HP540万/1080万对应324/162万与648/324万，文档830/415万冲突留证；五轮喂鹰、5/10秒倒数、20秒风车、120秒击杀与貂→兔→鼠解穴待接入。后续源改动会使本轮冻结成为历史。

## 第二十轮历史状态（2026-11-09）

六指琴魔16004:1的6条资料已接入离线运行。台账为**72条离线测试后待实机、67条部分实现、574条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。锁血/普攻计数2条已通过离线行为检查；听音/迷阵/重奏/接力4条保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_qinmo.py`接实际战斗、导航、地形、辅助目标、原生控制/付费解控和发布来源。仅原16004:1、NPC20121505/AI20121800、800万HP；原四琴20121410及其点位、琴童20121414/52500HP/10000防御保留，不执行原Born/AI。
- 进战0.5秒后三层锁血，实际伤害报价也查时间，未poll不能穿透；0.5秒内真实击杀保留。文件无琴魔HP血线，三层对应三轮听音→迷阵→5/7/9音重奏，每完整轮扣原最大HP10%、至少保留1HP并解一层；三层解完仍须玩家实际击杀。三轮/扣血关系为明确离线补充。
- 听音15秒，近正确原琴6米选正确音，错琴/错音/到期硬失败；15/10秒争议保留。原95123/24交替、1秒锁向/3秒冷却，完成动作命中或避开均计数，控制取消不计，跨阶段累计9/18/27进入同一迷阵，每九次重复为离线解释。
- 原2/3/4琴童、20秒限时：字童真实攻击击杀，叉童HP伤害为0、须近原琴选择对应音，2秒逻辑飞行后真实死亡且无Boss奖励。20/10秒争议采用20秒；原独立音球/F/多人字叉分组未恢复。修复最后字童逾时击杀后all-dead误通过：真实投影期限后伤害为0，期限前preflight而期限后accepted也无效；按时击杀但晚poll仍成功。迷阵结束同Store清HP/dead记录，离场不重复发leave。
- 5/7/9音流式报音，报音和实际输入各至少0.5秒；慢poll不在同一时刻追赶报多音，实际末音公布后才开始3/2/3秒尾窗。按时弹完后晚poll保留成功。P3第三报音后零HP环境来袭与1.2秒原生可解控制，12秒内换另一原琴，暂停报音后接续剩余音；真实付费解控不代替接力。固定时点/暂停/换琴为单人补充，原四人接替/回换、音频/原输入界面保留partial。
- 独立完整路径使用合成双攻200万/HP2147483647、600cm/s连续移动、原琴童HP/防御/点位与真实技能冷却；迷阵分别5.5609/11.7869/15.4304秒，实际普攻计数9/18/27；解锁后12次真实17106001耗尽剩560万HP。此为明确fixture可达性，不是未配装角色或客户端人工可玩性证明。原未配装fixture每击56点无法证明20秒输出达标，已如实保留。

最终`qinmo_targeted_final.log`35项通过（31独立机制+4实际职业），`qinmo_control_regression.log`91项通过，`qinmo_runtime_final.log`54项通过，包含65图/235首领完整循环、662阶段组合。旧全图fixture未注入扩展攻击服务导致琴魔范围判断失败，按真实career入口为16004注入实际provider；未添加生产fallback。初次失败日志保留。独立8组运行审查全部通过，审查及31项独立测试证据见`qinmo_audit/`；所有本轮测试会话已结束。

原件直接核对20项、原38记录/20NPC/116AI组/14技能再次核验；缺10技能和23Buff定义精确保留，不冒称原回调已恢复。发布实际75项源验证、68项契约构建、14项发布检查通过；`qinmo_release_freeze.json`冻结470模块/719来源，SHA为`6d8e553f864b79832e9d7d25fbcdbf5391e54207bf0cf5f0fd03bf1399c87da6`。`qinmo_validation.json`逐一回读全部来源SHA并实际调用23行`contract()`；3份真实存档与百晓生冻结一致，PDF/XLSX未改，构建器重建字节一致。

下一轮已按catalog确认开封会八荒蓝奉月：普通11561:2 m0125–m0128、挑战11562:2 m0139–m0143共9条。`kaifeng_lanfengyue_audit/`正核原资源与文档；40%按原540万/1080万对应216万/432万，550万原文冲突保留；两附属真实击杀、挑战顺序斩鬼与百鬼阶段顺序正准备实现。此处仅表示调查开始，尚未记入新增运行机制。

## 第十九轮历史状态（2026-11-09）

百晓生仅挑战16002:5的5条资料已接入离线运行。台账为**70条离线测试后待实机、63条部分实现、580条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。周期全屏、圆形/封盘、49%认输窗口3条完成离线行为检查；八波多人落子和黑白数字2条保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_baixiaosheng.py`接实际入口、普通轮转、导航、地形、环境来袭和发布来源。原挑战NPC/AI20121506、540万HP保留；普通16001只有四首领，不虚构普通百晓生。全部机关只用原模板作不可攻击的视觉载体，不执行原Born/AI，不领取额外首领奖励。
- 原六组计数链和两数字布局支持离线八波4/7/10/4/8/9/8/8；文件只列部分人数且明确第五波9人为错，原iType44/target17/filterBuff完整语义未恢复。前六波同色球取子、近2米导航取放、实际已落数量封盘，少/多均清八波；球3秒再生且必须离开超过3米才能再取。单人期限300秒、近棋位手动提前封盘为补值：原90秒不足，第3波静态最短往返80479.184cm按300cm/s需268.3秒；独立连续600cm/s合成移动保留全屏调度完成六局，但非实机速度测量。
- 先六局且HP不高于49%进入两数字残局，白4/7/12/15、黑1/9/10/13分别累加，近1米碰对应原棋童精确结算；错数/180秒超时重置全部。每局4预填加4数字补位=8席，末两局属于八波内。原黑2/9/17/18依文件覆盖；白7/2667与黑9/2660原点未被对应原组激活，明确离线额外生成。真实黑白两队/共享计数、原F与专用FX仍缺。
- 开战10秒出首圆、2秒后按锁定首领中心20米/高差3米/50%HP结算；周期全屏从开战锚定30秒、提前3秒提示，封盘另有严格2秒后全屏，两者80%HP且只认当前身份合格原生Air，三跳历史落地仍受击。三种效果可并行，全部保持环境伤害和实际职业保护；伤害、范围、预警及候选91002/91018/91070载体均标明离线对应。封盘时起5秒可请求下一波，首领受控取消当前特技但不延棋局期限。
- 八波全解且实际HP严格低于49%才开8.5秒完全停手窗；窗外至少1HP，窗内须玩家真实击杀。过窗保留残局，下一次周期全屏实际结算后再开，受控取消的全屏不解锁。文件490万对应千万模板而本地原540万，49%=2646000；原50%/255秒条件冲突留证。实际完整八波preflight/accepted击杀和重复flow不重奖已验证。
- 地形2秒有效、异图/层/坐标/非有限高度拒绝；Store后才安装实体、交互进度、来袭和窗口。独立真实runtime复现出生成功后普通攻击第二Store失败吞包，已改该机制有反馈先返回，复测出生轮仅一次Store且7出生包返回，下一轮才普通攻击。付费蝙蝠盾/天香/神兵保护、14职业环境事实、原生Air、受控取消和各类写盘失败重试均通过。

`baixiaosheng_targeted_final.log`41项（35机制+6职业）19.642秒、`baixiaosheng_control_regression.log`116项118.879秒、`baixiaosheng_runtime_final.log`54项44.319秒全部通过。全图实际覆盖65图/235首领完整循环、662阶段组合，百晓生真实走完八波取放、数字补位、封盘和输出窗；套件有交叠，不相加作机制数。独立另7组运行探针通过，原生Air与合成排程各自证据分开。

79原XML/33NPC/34技能raw/112Designer点及八计数链已再次核验，16缺技能/29缺Buff定义保留；builder内存重建逐字节相同。发布实际75来源重验、68合同构建、14发布检查通过且source_stable；`baixiaosheng_release_freeze.json`冻结469模块/717来源，SHA `c6b71905a128efd76e8a72a0f7c664e232786a07dbad0798921489ee2726429f`。`baixiaosheng_validation.json`逐一回读全部来源SHA、实际再验contract()23行，3份真实存档与巨魔人偶冻结相同、用户PDF/XLSX未改；全部本轮测试会话结束。

下一位六指琴魔16004:1、m0119–m0124六条正在`qinmo_audit/`静态核对，实际NPC20121505/AI20121800/800万HP。PDF27–28与XLSX六机制/三时间轴行已直接回读；阶段血量表没有琴魔，不能把3/6/9人数或三层锁血臆造为已证HP阈值。原AI锁血、阶段和成功扣血链仍在调查，尚未接入运行时。

## 第十八轮历史状态（2026-11-09）

巨魔人偶16001:3/16002:3的10条资料已接入离线运行。台账为**67条离线测试后待实机、61条部分实现、585条仅阶段映射、4条资源找到未绑定**，共717；总目标active、未完成。30秒普攻和60秒停手4条完成离线行为检查，炮台/冰甲/连线怒技6条保留partial。未启动客户端或部署本轮代码。

- `native_dungeon_jumorenou.py`接入口、普通轮转、导航、地形、环境来袭及发布来源。原HP270万/540万保留；按文件70%/40%，普通原60%/20%及挑战700万/400万备注冲突留证。原四炮模板与Designer锚、火面/冰面均核地形后生成，不可作为可杀Boss或奖励来源；挑战冰晶群复用普通AI/冰晶链如实保留。
- 四炮近6米导航、每门3秒冷却；首领初火、15秒换色，同色+25怒/异色−25，双颜色各发一次才能开放当轮火雨。发炮不直接伤Boss，颜色节拍及怒气数值为明确离线补充；原F/弹药/真实双人控炮仍缺。
- 火雨锁角色点，冰圈偏移4米；原火/冰面成功Store生成后2秒冰甲成型、3秒落雨。6米火区内无4米冰甲保护承受120%HP，提前站冰后等成型有效，走出火区安全但不给成功窗口；高度/层以实际落地火面为准。冰甲成功30秒仅原39/67普攻，炮台及特技暂停；两玩家共享层/专用FX未恢复。
- 3秒锁线给零伤原控制，导航挣脱或14职业真实付费解控均保留锁定路径。冲撞30米/18米每秒/5米宽，每150cm地形核验，命中60%HP、1.2秒可解控制、可行地形外推6米。满怒2.8秒后45米120%HP横扫；中心25米圆内减向前偏10米同半径圆为背面月牙。几何/伤害/除文件外的时间为离线补值；真实最远队友、原线/F与月牙FX未恢复。
- 40%且当轮冰甲成功进入60秒完全停手，截止后不回血，重做两色炮和冰甲。低血1HP门禁阻止跳过循环，进入虚弱才可击杀。原挑战末段仍攻击按文件覆盖。Boss受控取消当前特技/冲撞，已开启30/60秒窗口不延长。
- 职业专项复现冲撞/怒技击退缺少15F承载包导致70子组合错误，精确JumorenouHit路径增加反馈后原测试全部通过，仍为环境伤害，不伪造普通反击事实。普通移动无wire_start、地形高度引用、原点变化重查死循环、零长路径及先提交出生后再失败吞包均修复。Store失败不得提前写进度/控制/窗口、真实解控费用重试均验证。

`jumorenou_targeted_final.log`36项（27机制+9职业）99.637秒、`jumorenou_control_regression.log`130项87.882秒、`jumorenou_runtime_final.log`54项41.704秒全部通过。全图实际覆盖65图/235首领完整循环与662阶段组合，并真实完成炮台/火雨/虚弱门禁。旧通用说明文案断言失败保留为`jumorenou_runtime_description_first.log`，更新断言检验逐项接入后的实际说明；首轮职业70错误日志保留。套件有交叠，不相加作机制数。

48原XML/27NPC/51技能raw、两Designer/Common与原文档再次核验，14缺技能/26缺Buff仍记录。发布实际75来源重验、68合同构建、14发布检查均通过且source_stable；`jumorenou_release_freeze.json`冻结468模块/715来源，冷启动1个未选角Coordinator。`jumorenou_validation.json`逐一回读715来源SHA、再验contract()，3份真实存档与鹤王冻结相同、用户两文档未改；全部本轮测试会话结束。

下一位百晓生确认仅挑战16002:5，5条资料，原HP540万。`wanxue_baixiaosheng_audit/`静态预备已核79原记录，原六组计数加两数字布局支持候选八波4/7/10/4/8/9/8/8，原黑数字2/9/17/18与文件1/9/10/13冲突，白4/7/12/15一致；原50%/255秒条件与文件49%也不同。仍为静态预备，后续开始接线会使本轮冻结成为历史。

## 第十七轮历史状态（2026-11-09）

鹤王16001:4/16002:4的10条资料已接入实际离线战斗调度。台账为**63条离线测试后待实机、55条部分实现、595条仅阶段映射、4条资源找到未绑定**，共717；目标仍active，未完成。箭雨/怒技4条完成离线行为检查；传火/感电/黑墙6条保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_hewang.py`接入入口、普通招式筛选、导航交互、环境来袭与发布来源闭合。保留原普通270万/挑战540万HP，45%黑墙优先文件，原挑战40%条件留证。普通原AI/Designer只有四柱，但普通六模板均存在；采用本难度六模板及挑战六点布局，全部先查地形。龙头、球与墙均为不可攻击机关，不作为额外首领奖励来源。
- 六柱初始顺邻，近6米导航依次切换顺邻/逆邻/持续朝首领/朝外，1秒冷却、token/轮次/command防重复与实际角色受控门禁均检查。初始模型方向与传递方向一致，朝首领模式按当前首领插值更新方向；方向反馈仅在整次轮询成功返回时更新缓存，失败不吞下次同步。原F回调、原初始角和单次转角未恢复，四模式是离线补充。
- 单球从六柱轮换，火雷交替、结束12秒再生、700cm/s、24秒寿命。每段最长350cm、四点查地形；无效/过期/移动首领旧目标答复拒绝。任意球路进入当前首领中心400cm、高差300cm以内增1蟠龙，墙按1200cm长/100cm半宽胶囊碰撞；同段按最早接触结算，恰同点墙优先。球接触玩家每秒火15%/雷10%HP，冷却前旧轨迹不能重扣；到期先退场，不补结算旧球路。所有这些尺寸、速度、伤害为离线补值，原动作参数700/180的语义未证，不冒称原速度。
- 感电真实雷球命中含天香1HP零伤保护仍计层，2层后2秒落在当时玩家脚下，50%HP并清层；后续命中不重置期限。箭雨按0层90秒、1–2层70秒、3层以上50秒，从开战或上次完成计算，3秒读条80%HP全场；只有当前身份合格原生Air避伤，三跳命令历史无效。90/70/50有原AI字面证据，层档为离线裁定，真实队友600cm溅射与原玩家标记/落雷回调仍缺。
- 每柱朝首领贡献50%怒，两柱即触发3.6秒锁向怒技；采用45米180度半场、120%HP，降到不足两柱才可重触发。文件摘要“两根50%”与正文冲突采用正文，原40米圆/系数8明确由文档半场覆盖。45%生成北侧三面原墙锚、沿相邻柱弦方向，玩家可穿，火/雷撞墙全场120%；原NPC半径40cm没有误作墙尺寸。首领受控取消当前箭雨/怒技，保留球与已标记落雷；只用六柱和三墙生成门禁，不强迫等90秒或故意中招才可通关。
- 已修复并验证球到达写盘失败时提前推进扫掠原点、邻柱路径穿首领不加层、移动首领旧坐标、方向缓存早写、过期球接触及冷却后旧轨迹重伤等边界。每次成功产生反馈的提交后先返回，避免后续Store失败吞前笔已提交出生/伤害包；成功球伤害同时保留已观测终止接触，下次单独提交，首领随后移走和写盘失败重试都只结算一次。天香、真实付费蝙蝠盾、神兵保护、环境伤害不伪造普通反击事实均验证。

`hewang_targeted_final.log`41项（33机制+8实际职业）、`hewang_control_regression.log`64项、`hewang_runtime_final.log`54项全部通过。全图回归覆盖65图/235首领完整通关和662阶段组合，实际完成六柱/三墙生成后才击杀；首轮因夹具把生柱和切阶段当成同一poll失败，已改为实际下一poll，门禁断言保留，失败日志另存。套件存在交叠，不相加成机制数量；所有本轮测试会话已结束。

原51份XML逐段回读、34技能raw、2Designer重新核验，18缺技能/62缺Buff定义保留。实际75项来源重验、68项合同重建、14项发布检查均通过且source_stable；`hewang_release_freeze.json`编译467模块、冻结713来源，冷启动只有1个未选角Coordinator。`hewang_validation.json`逐一回读全部713份SHA并实际再验`contract()`，3份真实角色存档与释楼云冻结相同，用户PDF/XLSX未改。原球空模型、球/墙专用FX、原F及真实多人协作仍明确未完成。

下一位巨魔人偶16001:3/16002:3的10条证据已存`wanxue_jumorenou_audit/`，仅静态预备、runtime_enabled=false。已核27NPC/48XML/51技能raw、两份Designer/Common及原文件SHA；两侧四炮点与真实冰炮/非冰炮、火面/冰面/冰晶模板齐全。下一轮保留原270万/540万HP并按文件70%/40%，普通原60%/20%与挑战700万/400万备注冲突分别留证；14技能/26Buff缺口、挑战冰晶群复用普通AI及原末段仍调度攻击均不可当已恢复。

## 第十六轮历史状态（2026-11-09）

释楼云16001:2/16002:2的8条资料已接入离线运行时。台账为**59条离线测试后待实机、49条部分实现、605条仅阶段映射、4条资源找到未绑定**，共717；总目标active且未完成。本轮4条全屏/停手完成离线行为验证，4条性别连线/随机双人牢笼保留partial。未启动客户端或部署本轮代码。

- 新`native_dungeon_shilouyun.py`已接实际地图/首领入口、普通招式轮转、状态展示、伤害与控制事务。保留普通270万/挑战540万原HP，按文件85%/70%/50%/20%阶段；400万与当前模板冲突，依文件千万模板对应40%一次全屏。正文P1全屏与阶段表P4、正文P2笼与表P3、开场计时与越血线10秒冲突均留证，采用正文越85%停手后锁链双笼。
- 单人同伴投影明确替代真实两玩家：同性12秒内拉开12米，未拉开每秒5%HP；异性6秒首次结算时贴近4米，否则80%爆炸，18秒后交替换组。异性恰在截止4米原先永久悬挂已复现修复；5.999/6/6.001秒均检查。投影不进入可攻击集合，须真实走位，不提供按钮直接完成。
- 两类连线成功且85%阶段后，准确10秒停止首领移动与原攻击，旧连线继续结算；锁链1秒预警、地形核验拉至首领外3米，零直接HP伤害但原控制持续1.2秒，可14职业实际付费解控。首领在查询等待中移动则丢弃旧路径重查；路径报文已发送不等于玩家实际到达。1.5秒后8米内60%HP爆发与两笼并行，首领受控取消未完成爆发但保留囚犯。
- 两笼以原杀生/偷盗柱模型承载主T/治疗离线同伴，普通10万/挑战20万HP，仅覆盖生命属性并停用柱原Born/AI/无敌。真实单攻与实际太白群攻击笼结算，双笼死亡共享Store且无Boss奖励；囚犯各自每秒掉5%生命，击破救援，一人死亡不影响另一人、不强制玩家死亡。两笼结算后至少25秒再拉；双人均救过才解除70%门禁。原须弥山掌笼身份/FX与真实随机两玩家尚缺，不称原柱为原笼。
- 40%一次全场3秒预警120%HP环境伤害，保留天香、蝙蝠盾、神兵等保护；判定时使用当前身份合格原生Air采样，真实腾空免伤，已完成三段跳但落地仍受击。两类连线/双笼营救/全屏分别约束85%/70%/40%门禁。投影/牢笼地形答复超过2秒有效期拒绝，异场景/错坐标/非有限高度拒绝，Store失败均不提前安装进度。

`shilouyun_targeted_final.log`25项（17机制+8实际职业）通过；`shilouyun_control_regression.log`91项通过；`shilouyun_runtime_final.log`67项通过，包含65图235首领完整循环、662阶段组合、旧运行/剧情/导航。全图通关实际完成连线、拉人/双笼与原生Air规避，没有绕过门禁。先前8项全图日志与两份初次边界/测试夹具失败日志均保留，测试套件有重叠，不相加成机制数量。

原37XML、10表头、54搜索字节段、76技能、2Designer/2Common重新回读验证；来源仍缺27技能/46Buff定义。发布闭合实际跑75项源验证、68项契约构建、14项发布检查，通过后`shilouyun_release_freeze.json`冻结466模块/711来源；`shilouyun_validation.json`再次逐一回读SHA、运行`contract()`，3份真实存档与上一轮一致，PDF/XLSX哈希未变。所有本轮测试会话结束。

下一轮鹤王16001:4/16002:4的10条资料正在只读审计。已核Boss原HP270万/540万；普通原AI仅召4柱且Designer无1050/1051，但原普通第五六柱模板存在；可明确离线采用完整普通六模板与挑战六点布局。文件45%黑墙与原阶段40%字面不同、火球/雷电称谓及每头50%怒气与摘要2头50%冲突正在分别留证。新审计尚非运行时接入。

## 第十五轮历史状态（2026-11-09）

本轮已将药师16001:1/16002:1的8条资料接入离线运行时。台账为**55条离线测试后待实机、45条部分实现、613条仅阶段映射、4条资源找到未绑定**，共717。药师8条均留partial，真实多人/手杖配色/独立毒雾FX与背包解毒药尚缺。目标active，总目标未完成；未启动客户端或部署运行会话。

- 新`native_dungeon_yaoshi.py`接统一运行、导航、附属目标、控制、地形及原职业来袭。保留普通270万/挑战540万HP；200万分别是74.07%/37.04%，与正文70%不符，明确采用70%/40%。普通原主要40%分段、挑战70/40%以及“本人三毒/三人各一毒/原每色两人”冲突全部保留，本轮采用正文本人同时三毒。
- 原药人普通20111710/11/12、7.5万HP，挑战20121712/13/14、15万HP与Born保留。隐藏10秒期间真实服务端伤害报价拒绝，成功提交显形后才可攻击；原300速度经四点地形追人。生后20秒或近2.5米停留1秒自爆，被杀同样留雾；整批退场后严格5秒补刷，即使正吸血/传毒也不阻塞。退场无Boss奖励，群攻三药人的HP/死亡同Store。红绿紫配属败血/尸僵/迷心、4米60秒雾及每圈每秒4%HP为离线补值；独立原雾/爆炸Logic未恢复，使用原同色药人模型作视觉载体，不冒用药蜂或地面弹药。
- 药人退场取当前服务器拥有路径插值点，Store失败不先改坐标/死亡/云；这不是客户端死亡瞬间的观测。迟到地形遇死/退场/到期/原点变化拒绝且不写Store。独立真实真武离渊在两图证明控制producer提交时清step、药人停止、退场毒雾同点，不因只看插值循环而增加不必要控制补丁。
- 拉人采用原84105/93105零直接伤害候选载体，1秒后地形核验拉至3米并0.8秒可原解控制；查询期间Boss移动会丢弃旧路径重查。6秒内近6米导航传要求色，成功消费该色、须回雾补回；错色/超时80%毒爆并丢要求色。错色为精确事件子类，不预先修改状态。真实最远玩家/指定队友传毒/手杖颜色/F仍未接，当前唯一角色和导航承毒机关是明确单人替代。
- 吸血四次、每秒35%最大HP；本人三色齐全免疫，四次均免疫后虚弱5秒、防御剩20%。阶段单调，不被Boss回血退回P1。`native_dungeon_yaoshi_lifesteal.py`将保护后实际生命损失按1:1回给活Boss，与玩家扣血同Store；不把复活后净HP当伤害、不计护盾/免疫吸收、不超过原生命池、不复活已被同事务反击杀死的Boss。最终回血包提交前编码，提交后在旧反击HP包后输出。实际drain是环境伤害不可普通反制，正吸血+人工加入反击仅为窄Action合并契约检查。
- P3每12秒预警2秒全屏25%最大HP，实际角色落点查地形后留下6米/60秒紊乱区；每圈每秒+1层，离区保留，伤害(2+新层)%最大HP且单tick最多100%。本场一次导航解毒剂清紊乱、保留三毒，不伪称原背包药物消费。具体时序/距离/伤害均为离线补充。取得三毒且传毒、完整免疫吸血、一次末段毒爆分别解锁70%/40%/1HP；全图通关测试实际执行这些步骤，没有关闭机制过测。
- 真实公孙雨落+天香素手派生暴露旧casts补丁冲突；初次统一提前receipt又使专用付费反制21个子用例失败，失败日志保留。最终所有反制组合完成后由ActionOwner把文档receipt写入最终草案，保留真实store_patch_base；runtime先合并Action，再为无Action路径补凭据。不放宽冲突门禁，满256队列、无Action/空Action/无痕/素手、IO失败重试均验证。两份历史盾/神兵测试更新为真实EntrySkills/付费蝙蝠盾/原生scene reset，保留断言，未改旧overlay builder或生产门禁。

最终`yaoshi_targeted_final.log`36项通过（20机制+5实际职业+11吸血事务），另`test_yaoshi_movement_control`1项覆盖双难度真实控制。`yaoshi_mechanics_regression.log`同一311项回归全通过；`yaoshi_lifesteal_counter_regression_final.log`109项通过；`yaoshi_runtime_final.log`96项通过，含65图/235首领完整循环、662阶段组合和旧剧情/导航/控制。各套件相互重叠，不相加作机制数量。所有本轮测试会话已结束。

原41XML、35NPC头部原偏移字节、25技能raw、6药人构建字段、2Designer及原2.505GB表整体SHA已由主任务再次核验，原PDF/XLSX未改。最终`yaoshi_release_final.log`实际75项来源重验、68项合同重建、14项发布/目录检查全部通过且source_stable；`yaoshi_release_freeze.json`编译465模块、冻结709来源、冷启动创建1个未选角Coordinator。11份本轮必需源码/数据在冻结中，709份来源逐一回读SHA一致，`contract()`实际再验通过；3份真实角色存档与公孙剑冻结完全相同。汇总`yaoshi_validation.json`，运行/吸血/移动边界见`wanxue_yaoshi_audit/`三个review。

下一位释楼云16001:2/16002:2原证据预备完成于`wanxue_shilouyun_audit/`：8需求、37原XML、76技能raw、2Designer/2Common与原表/文档SHA核验通过，runtime_enabled=false。原HP270/540万；文档85/70/50/20、40%全屏、P2/P3关笼与原AI冲突已记录。原罗汉/戒律柱不能冒充文档牢笼，独立笼模板/连线回调仍未证；27缺技能/46缺Buff精确采集清单保留。下一轮按文件接四机制，仍保留717完整范围及全部partial/待实机项。

## 第十四轮历史状态（2026-11-09）

本轮继续实质修复公孙剑10530/10531第5首领8条资料，其中三剑/双剑4条保留原分身复杂AI与同时Buff链缺口。台账现为**55条离线测试后待实机、37条部分实现、621条仅阶段映射、4条资源找到未绑定**，总数717，目标仍active，不以天峰五首领已具离线机制称全部严格完成。未启动客户端、未部署运行会话。

- 新`native_dungeon_gongsunjian.py`接统一战斗、导航、控制、地形、原职业来袭与附属目标。原普通230万/挑战460万HP保留；250万大于普通总HP且为挑战54.35%，依正文60%拔第一剑、30%增第二剑。挑战原五剑仅抽用户列出的云台/雁回/朝阳三种，原NPC落雁/原Common燕回与文件雁回差异保留。
- 原符号直接证实雨落89610、飞燕89650、超级飞燕89669、冲锋89608。雨落2叶89611/12（挑战90611/12）、云台24220→89687/90687三叶、五云候选89613六叶89614..19保留，未按名字删除第六叶。完整雨落/剑芒/五云/落剑各+1层，剑芒实际命中额外+1（两发命中共4层）；每层仅投影内外攻+10%，不改原表。原24202具体Buff倍率及完整加层回调未恢复，这些触发细则为列明离线规则。
- 原第三段1101391 DEFAULT只在成功Store且accepted=True后由`native_entry_motion.committed`写`native45_committed_at`；已复现旧receipt+done在拒绝阶段也存在，不能当成功。公孙只认当前controller/generation/实际cast+对应第三段receipt+该字段，2秒内仍须原生IsAir=True才避剑芒；1/2段、HOP、费用ACK、拒绝DEFAULT或IO失败均不成立。此证明第三段命令成功且当前在空中，不冒称第三次物理跃升已观测。最后补查复现落地再腾空会沿用2秒内旧记录，已在实际原生落地采样和本轮剑芒完成时清除，新增真实回归。
- 无痕采用原`native_career_counter_owner.guard`验证当前真实付费root/lease/issued generation；在本招蓄力窗口内、近5米实际16102001或已学当前16130002反制来源才取消雨落/风雷，旧cast/未付费/失败Store不提前完成。原五云命中1.5秒锁定，可14职业真实已付费解控取消余下追击；云台原3叶命中各附3秒冰冻，保留实际原伤害，不偷换成0。
- 三柄原大剑模板20111959/60/64与两难度Designer点/Born保留，是不可选机关，不作可杀小剑；拔取时原机关离场。朝阳使用独立原影分身20111925/20113425，普通MAX240万/INIT96万、挑战MAX480万/INIT192万，原定力攻防与Born24206两秒/其余persist0保留；当前生2只、300原战速四点地形追人、62105普攻是离线替代，原复杂分身技能/寿命未恢复。意剑为20111966/20113466、7万/11万HP、原战速0静止；活45秒回授1层为原45秒施90804的明确离线映射，击杀阻止回授，原<=10%清除与90804完整效果未恢复。两类均真实战斗目标，多目标HP/死亡同Store，不发Boss奖励。
- 风雷2秒锁前方，四点地形确认后1800cm/s冲锋，最大30米/宽5米；命中0伤控制1.5秒，1秒后落点4米内120%最大HP乘剑意倍率追斩。侧移绕背、真实无痕、格挡止追斩、原解控走开及天香/蝙蝠盾/神兵复活均保留。原名称/完整Logic未恢复，89609最快一剑候选和上述时序/数值为离线补充。地形失败、查询期间原点变化或受控均不发未验证路径。
- 末段同时持两种来源，当前每18秒交替施两种效果；原同时Buff组合未恢复，留partial。>=5层触发五次各0.8秒重新锁位/地形确认的连续追击，使用原普通/强化末叶89646/89672或90653/90672；完成消耗5层、25秒冷却为离线补值。两种剑效分别完整施放后才解除最终1HP门禁，不强迫完美规避者故意积5层。
- 四类基础招与第一剑生成前锁60%，第一剑效果/风雷处理前锁30%，末段两种剑效都施过前锁1HP。全65图原高伤通关检查实际躲招、落剑、拔剑、风雷侧移和双剑轮转后才击杀，无关闭机制过测。
- 独立审查四类问题已修：剑芒55米/原选取20米与云台矩形角/标量半径不一致卡招（Gongsun报价用原完整形状包围距离，实际命中形状和系数保留）；迟到地形从变化原点发未验路径；旧意剑答复因当前mode误报朝阳完成（query绑定summon_for，fall_spawn保留未决召唤）；Boss已受控仍出招（机制入口和提案重验，单Store取消、无伤无加层、后续不重复写）。原探针与新增边界测试均通过。

最终`gongsunjian_targeted_final.log`40项通过（基础22+实际职业14+native45成功事实4）。`gongsunjian_mechanics_regression.log`334项通过；该大回归后补第三跳落地清理，最终40专项与之后运行时覆盖此修复。`gongsunjian_runtime_final.log`50项通过，含65图/235首领循环、662阶段组合与旧剧情。原跳跃/HOP/IsAir独立12项另记air_parry_review，不与重叠套件相加。新角色/普通路径测试仅用临时Store，实际分身死亡/派生群攻和失败原子性、14职业控制与反制均有实际Entry证据。

原35XML/85技能raw/2Designer及原表整体SHA由静态审计核验，详见`tianfeng_gongsunjian_audit/validation.json`、mechanism_bindings.json、runtime_static_review.md。第一次来源冻结通过后补发现的落地旧记录问题，旧记录保留`gongsunjian_release_prelanding.log`及prelanding_freeze，最终再次完整执行`gongsunjian_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查，全部通过且source_stable。最终冻结463模块/706来源，冷启动创建1个未选角Coordinator；9份本轮必需源码/数据均在冻结中，所有来源回读SHA一致，`contract()`实际再验证通过。3份真实角色存档与笑道人冻结完全相同，两原用户文档未改。父任务还重新核对35原offset字节/85raw/2Designer与source_files；汇总`gongsunjian_validation.json`。所有测试进程已结束，目标未完成。

下一位喋血万雪窟药师按实际首领顺序16001:1/16002:1预备。已核普通NPC/AI20111500、HP270万；挑战20121500、540万；三药人普通20111710/11/12、挑战20121712/13/14为动态召唤。原边缘药蜂不能冒充药人；预备`wanxue_yaoshi_audit/`保留8需求、35原记录、25技能raw、11实体与原AI/Born、2Designer、3Common来源验证。普通原主阶段40%，挑战70/40%；召药人原CD12/3秒与文件自爆后5秒补刷不同。原紊乱台词需三类携毒者各两位，与文件人数不同；手杖颜色/最远传毒/吸血回调及12个引用技能仍待核实。runtime_enabled=false，仅预备，不增加运行覆盖计数。

## 第十三轮历史状态（2026-11-09）

本轮为实质进展：新增笑道人普通10530/挑战10531第4首领8条资料，离渊2条离线测试后待实机，归玄/分摊/地雷、四象、黑球6条留partial。台账现为**51条离线测试后待实机、33条部分实现、629条仅阶段映射、4条资源找到未绑定**，总数717，目标继续active。未启动客户端或部署运行会话。

- 新`native_dungeon_xiaodaoren.py`接统一运行时、受击、控制、导航与血量投影。保留普通230万/挑战460万原最大HP；文档208万/78万隐含260万，与当前模板不同，按正文80%/30%=普通184/69万、挑战368/138万切阶段，完整冲突保留。
- 归玄普通20111970虽然显示笑道人，原symbol_guixuan和89410召唤链确证；挑战20111956。3秒点名后按实际角色位置锁点，地形确认后生成原模型/Born效果入口，半径6.5米、60秒、本圈每秒10%最大HP、25秒再放为离线补值。原persist0按本场实体生命周期承载，不伪称实机FX已验。
- 和光同尘的精确原名称与分摊回调仍未知。采用原剑气链20111971→89405作为两难度离线视觉载体，不误用直接关联四象的89535/89538。4秒内在标记处导航借阵并留4米内，原基础120%降30%最大HP，代真实队伍人数分摊；不借/离开原全额。天香濒死免疫、五毒付费蝙蝠盾、神兵复活沿实际来袭结算。地雷原身份未证，明确复用本难度归玄实体成三枚随机方向地雷，2秒布防、3米触发一次40%HP、60秒到期；这些均列partial，不称原分摊/雷已完整恢复。
- 四象原普通20111976..79少阴/少阳/太阴/太阳和挑战20111934/35/36/37的中文标签、各难度Designer点保留。原普通Buff23000/失败11000，挑战Buff30000/失败15000，与文档不同；本轮严格从地形生成成功起22秒。单人预填三眼、本人补最近一眼，固定同卦残影作避让障碍，错误补位/物理接触/超时普通60%挑战80%环境爆炸；近眼出生时残影侧移避免直接压在本人或目标上。原玩家多标记补全/互碰与头顶字未接，单眼/残影规则为离线补充。
- 文档“不要翻滚/位移”是规避建议，不把已付费翻滚直接判失败。当前只读`r._sample()`真实物理位置进入3米残影才爆炸；不拿`MovementState`预测终点或两采样点连线猜碰撞。真实1107005已扣70内息、下发地形核验路径但物理点未触影不失败，后来真实样本触影才按60/80%结算。200ms常规桥采样、缺完整轨迹的限制保留在movement_review.md。
- 黑球普通20111973/挑战20113401、共同25128及原Born全部接线。普通19秒清效果+1秒移除接近20秒；挑战原60秒按文件覆盖20秒。350cm/s每段四点查地形追本人、半径3米每秒8%HP为离线补值；拒断崖、当前插值距离判接触，20秒到期才提交离场/完成标记，迟到移动答复不复活黑球。真实多人最近目标与多人接触未接。
- 离渊普通20111996/挑战20111957、原Born89595保留；2秒点名后锁角色位置，半径10/16/22米递增、本场持续，前两次每秒12%HP与1.2秒定身可原解控，15秒间隔为离线补充。第三次落地按文件本轮必败，跳过职业免死/神兵复活；硬失败单Store包括真实师妹/长生融合傀儡清理，真实队友付费复活被拒，5秒后原重试重置。生成提交与失败提交是两个事件；若第二笔写失败，count3和已生成实体保留，下一poll优先重试失败，绝不生第4次或回滚已完成Store。
- P1归玄/雷至少出现且和光一次结算前锁80%，四象正确补位与一次完整20秒球结束前锁30%，首离渊落地前锁1HP；不改原攻防/HP。全65图原高伤通关测试实际做引位、借阵、补卦、追球等待、首离渊后才杀Boss，没有关闭门禁。

`xiaodaoren_targeted_final.log`22项全套通过（基础14+实际职业8，包含双难度14职业四类伤害与解控、owned清理、队友付费复活边界）。`xiaodaoren_mechanics_regression.log`291项通过；`xiaodaoren_runtime_final.log`50项通过，含65图/235首领完整循环、662阶段组合及旧剧情。24项既有运动检查单列movement_review，不与重叠套件相加。首跑职业一处队伍切图夹具漏同步travel.location被真实外来目标门禁拒绝，修夹具后最终22项通过，生产门禁未改。

独立静态审查未发现新增确定缺陷；实际探针验证移动答复跨四象状态不改其期限、黑球到期写失败不提前清球。原来源107记录/51技能raw/2Designer已静态核验，主任务又回读107原offset字节与SHA、来源文件SHA一致。精确关联/原计时冲突与和光、地雷缺口见`tianfeng_xiaodaoren_audit/mechanism_bindings.json`。最终`xiaodaoren_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查均通过，源码稳定；`xiaodaoren_release_freeze.json`编译462模块、冻结704来源、冷启动创建1个未选角Coordinator。8份本轮必需源码/数据均在冻结中且回读SHA一致，`contract()`实际再验通过。三份真实角色存档与上一轮唐青容冻结一致，原PDF/XLSX未改；汇总`xiaodaoren_validation.json`保留6条partial及2条待实机，所有本轮测试进程已结束。目标仍未完成。

下一位公孙剑8条预备证据已存`tianfeng_gongsunjian_audit/`：两难度NPC/AI20111902、20113002外键一致，原HP230/460万，26份原记录、83技能raw、7附属剑/分身属性/Born与坐标已核验。普通落雁20111959/云台20111960/朝阳20111964，挑战另莲花/玉女；文档雁回与原落雁名字差异、250万超过普通总HP且为挑战54.35%不等60%均保留。原24202计数5–9→89650/90650、10→89669/90669；飞燕名称、每层10%、风雷/无痕需继续深审。当前runtime_enabled=false，未经实现验证不增加覆盖计数。

## 第十二轮历史状态（2026-11-09）

本轮继续实质修复：补齐白花三项已知特殊恢复producer，并接入唐青容普通10530/挑战10531第3首领8条资料的单人离线行为。台账当前**49条离线测试后待实机、27条部分实现、637条仅阶段映射、4条资源找到未绑定**，总数717，目标仍active；唐青容全部8条留partial，不把离线替代当真实多人/F/原墙体已完成。未启动客户端、未部署运行会话。

- 白花蔷薇被动、破军蝙蝠盾周期回血及原Entry负Life cost已在原始正治疗金额生成后、上限截断前乘0.7；不事后改封装HP，不改原ICD/serial/drain_steps/资源花费。真实Entry/legacy/non-Entry Rose与付费破军盾、失败重试、摘白恢复原量已验证。负Life分支当前14职业加载资源无具体实例，因此仅真实解释器合成帧契约测试，不能称原技能端到端。专项9项、旧回归112项通过；旧passive_entry历史stage要求VERSION21导致初始化阻断，未计入通过，详见special_healing_review.md。
- 新`native_dungeon_tangqingrong.py`：生死5秒到期硬失败，5秒复起重置；本人持死印，到出生点东6米半径4米承印区导航转移，或真实已付费、具备原owned傀儡前提的唐门14111001自替身消除。原90756挑战生死强绑定、普通按文档补用；开场3秒/每30秒为离线时序。真实另一位生印玩家、F互转及头顶字未接。
- 儡丝使用原90755；另一端为出生点单人锚点，6–14米安全，危险位置每秒4%最大HP并1.2秒定身，20米拉断或原解控解除。距离/伤害/持续时序为离线补充；两难度14职业原解控实际收费、唐门傀儡/血衣师妹前置均验证，真实两玩家连丝未接。DOT与控制沿单Store职业来袭事务，写盘失败不推进状态。
- 飞盘采用原追踪催花折叶镖普通20111910/挑战20111917及各自Designer点，不误用独立天雷旋刃20111911。已接原Born10060/2511及普通24317/挑战25416效果入口，原persist0按实体存活期承载，真实渲染仍待验收。600cm/s直行、每5.5秒定向；接触每0.5秒8%最大HP，近6米导航向远离本人方向弹盘、3秒冷却。原完整墙体未恢复，采用出生点52米方形离线场界反弹，逐75cm地形采样拒断崖/无效地形；不称原墙碰撞已完成。
- 独立审查复现盘旧采样点距550cm、当前插值距850cm仍能弹开的错误；已统一纯`_disc_pose`供UI与交互验距，commit后才停盘/改向。原探针重验：850cm拒绝，Store失败时位置、方向、路径、轮次及磁盘全不变。新增专项同时验证5.5秒定向与两难度实际0x161原Buff目标/ID。
- 拔钉区为出生点北8米半径4米，每轮可取一次2枚；大招普通89850读4秒、挑战90749读3秒，保留原CD45/30秒、首轮12秒为离线补充。读条时同次投2钉代双人同时投掷，提前乱投每次耗1钉且当轮不补。失败120%最大HP全场环境伤害仍保留天香免疫/五毒蝙蝠盾/神兵复活，非必败硬判。原Common称八方俱灭、文件八荒俱灭；原描述从队友身上拔钉与文件场地机关差异保留，未虚构原取钉NPC。
- 死印与儡丝各完成一次前锁60%，盘实际发出移动前锁40%，成功双钉打断一次前锁1HP；保留普通230万/挑战460万原最大HP。全65图通关检查真实执行转印、拉断、盘地形移动、取钉打断后击杀，未关闭门禁。

最终专项`tangqingrong_targeted_final.log`33项通过（唐基础16+真实职业8+白花特殊9）。相关机制回归`tangqingrong_mechanics_regression.log`267项通过；该回归后补原盘Born，最终专项包含其实际报文验证。`tangqingrong_runtime_final.log`50项通过，含65图/235首领通关与662阶段组合、旧图和剧情。套件有交叠，不能相加作为独立机制数量。

原来源29记录/49技能raw/2Designer已回读SHA和原offset核验，文件矛盾/未恢复回调见`tianfeng_tangqingrong_audit/mechanism_bindings.json`；独立审查与真实职业证据分见runtime_static_review.md、runtime_review.md。首次冻结发现直接延迟导入的`native_bianfu_local_bridge.py`未入清单，已补EXPLICIT；来源guard正常拒绝旧合同，随后完整重跑`tangqingrong_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查均通过且来源稳定。最终`tangqingrong_release_freeze.json`编译461模块、冻结702来源，实际创建1个未选角Coordinator；本轮13份必需源码/数据全部在冻结清单中且回读SHA一致，`contract()`实际再验证通过。三份真实角色存档与上一轮白鹭洲冻结完全一致，原PDF/XLSX未改。汇总`tangqingrong_validation.json`保留8条partial和白花解释器测试限制；所有本轮测试句柄已结束。

下一位笑道人8条资料预备到`tianfeng_xiaodaoren_audit/`：普通NPC20111905实际AI20111915，挑战20113005；69份原记录、44技能raw、37关联NPC与坐标保留。208万/78万隐含260万最大HP，与当前230万/460万冲突，按文档80%/30%应184/69万、368/138万；下一轮处理归玄/和光/雷、22秒补卦、20秒黑球及第三离渊。这里仅预备证据，runtime_enabled=false；完整717范围继续保留。

## 第十一轮历史状态（2026-11-09）

上一轮属于实质进展。本轮补白鹭洲10530/10531第2首领8条资料，其中三花/传花4条仍有真实多人/F与少数治疗源缺口。台账现为**49条离线测试后待实机、19条部分实现、645条仅阶段映射、4条资源找到未绑定**，总数717，目标仍active，不将单人自动测试称全机制完成。

- 新`native_dungeon_bailuzhou.py`按文档白/蓝/紫约30%减益、三色每秒4000；旧core红蓝黄/35%/三色即死未使用。颜色与减益具体配属未公开，离线明示白减受治疗、蓝减内外防、紫减内外攻，各乘0.7且幂等，不永久写profile。原三花20111834/35/36两难度共用，当前原Designer第一套3点分别查地形后生成；开场随机给一种，导航到花源沾色/归同色区去其他色（5秒冷却）为单人替代，真实队友碰撞传染未接。
- `native_dungeon_healing.py`只缩放明确受治疗量，不事后改净HP；真实owner的facts注入纯Draft正HP增量、自heal_target、原legacy治疗叶、天香/万象队友接收、普通HP药和四类专用饮血奖励。为避免超量治疗先clamp再减造成错扣，天香/万象当前自己治疗在减益后才截满血；队友以receiver花色决定，source白花不削别人的治疗。血衣师妹牺牲回血依同来源重验，原转移/增益/冷却保留。复活、最大HP修改、角色载入/复起恢复都不算治疗。药80000→56000，MP200不变。普通药callback由真实Coordinator绑定，不创建独立存档写者。
- 白花仍未覆盖神兵蔷薇被动回血、蝙蝠破军quote_drain回血、原CostExtra负Life返回路径；这些显式留partial，不称所有治疗都已减30%。新增特殊饮血检查为原DrinkingHit封装+显式1HP精英边界+临时Store，不能扩大成白鹭洲本体就是精英或四职业完整击杀实机。
- 琴剑绝鸣原名称/链确证，普通89262内圆1000、89263外圆3000宽1000；挑战90492/93伤害系数4，普通2。modelType8按环形解释、四次内外交替/每1.5秒/再20秒一轮是离线时序；边界内<=10米/外>10至30米，不同时安全，真实伤害沿原系数/攻防/职业保护。
- 伞舞原名称与吸附Logic未证，选择中段原89244/90476为0伤吸附载体、89245/90477为爆发动作；地形四点拉至首领外3米、0.8秒可解控制、1.5秒后10米内最大HP基础伤害（离线补值）。后续伤害重新读真实样本，不假称发路径就到达；拒地形/断崖不发穿墙路径。原89246/90478末叶0伤结束消息不冒充爆炸。
- 末段普通林挽阳20111840、左梁雨20111832、谢巧樱20111833各55000HP；挑战20113301/02/03各110000，原攻防定力/本难度Designer坐标保留，没用P2临时440000模板。未传对应色时HP倍率0，导航同色传花后永久去免疫并消费该色，真实Entry范围/反击正常命中。三师妹在同一Store处理多目标伤害/死亡，死亡不发Boss奖励。每10秒增攻5%层为离线补充；控制时暂停近身普通攻击。
- 原AI师妹已有色后要求24406/07/08三色齐全才清24427/28，与用户“对应色破盾”不同，本轮优先用户文件、林左谢固定白蓝紫映射，完整原条件保留。芳华原父CD15秒与文档30秒不同，按30秒，每轮增1层，基础10%最大HP+每层2%为未公开伤害补值，原伤害叶89322/90537动作在成功提交后播放。
- 当前花源创建、完成一次琴剑/伞舞、击败三师妹分别约束80%/30%/1HP门禁；全图原高伤测试改为实际内外圈避位、伞舞离开、三色取传/杀师妹后杀Boss。测试实证发现传完最后色导致重新锁开场血线，已改门禁依已生成花源而非当前持色；补针对性测试。统计死单位也改为原Boss actor集合，不把三师妹死当3个通关Boss。

新增专项`bailuzhou_targeted_final.log`30项通过（13机制+6真实Entry职业+11治疗，包含14职业DOT/原解控与两难度群攻）。合并`bailuzhou_mechanics_final.log`258项通过。`bailuzhou_runtime_final.log`53项通过；首次真实门禁问题和旧“dead列表全是Boss”断言失败保留`bailuzhou_runtime_validation.log`，修复后最终回归通过。`bailuzhou_combat_validation.log`149项通过；治疗独立修改旧298项、专用饮血20项已跑通过，具体范围见独立healing_review，不与主数相加。

原静态审计48条原记录、119技能快照、2Designer来源再次核验一致，`tianfeng_bailuzhou_audit/README.md`/`mechanism_bindings.json`/`spatial_bindings.json`保留原名字/几何/颜色与破盾冲突；减疗来源缺口留`healing_review.md`。未启动客户端或部署运行会话，真实多人传染/F、原Buff和最终动作/位移可玩表现仍待验收。

最终`bailuzhou_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查通过，源码前后稳定。`bailuzhou_release_freeze.json`冷启动创建1个未选角Coordinator、编译459模块、冻结699来源；Bai/减疗helper/所有本轮接入治疗producer/药/Coordinator/普通分派/导航说明与数据回读SHA一致，实际`contract()`重新校验通过。3份真实角色存档与上一轮江山冻结一致，原PDF/XLSX未改；汇总`bailuzhou_validation.json`保留四条partial具体缺口。本轮所有测试句柄均已结束。

下一步优先补本轮留下的特殊白花恢复路径，再推进唐青容；其8条资料已准备到`tianfeng_tangqingrong_audit/requirements_and_sources.json`：普通10530:3/NPC与AI20111904、挑战10531:3/20113004，4份原片段、49技能快照、当前集合无缺项，runtime_enabled=false。后续接5秒生死傀儡、巨型飞盘5–6秒移动、每次2枚碎骨钉/八荒俱灭、儡丝连体；保留所有19partial、645玩法待补、4未绑定与共享实例/实机验收完整范围，目标未完成。

## 第十轮历史状态（2026-11-09）

上一轮属于实质进展。本轮补江山普通10530/挑战10531的8条资料，其中4条真实F搬料/多人共享鼎及三人同时站阵仍列partial。当前**45条离线测试后待实机、15条部分实现、653条仅阶段映射、4条资源找到未绑定**，总数717，目标继续active。

- 新`native_dungeon_jiangshan.py`在现`DungeonRuntime`分派，不启用旧`tianfeng_mechanics.py`/`native_tianfeng_room.py`。普通鼎/水/柴/酒20111920..23和挑战20113200..03分别使用原活跃Designer坐标，挑战旧219..222与现400..403同时存在，选原AI当前激活的新位置；与三阵眼动态补位一起7点地形验证后才生成。机关不伪装为敌对附属奖励单位。
- 以原材料位置→酒鼎搬运，柴温度+8、水浓度−6严格对应文档；初温浓0、酒浓度+6、至少投一次酒、九坛春温度24–32/浓度>=30、调温−8为离线补充。桑落严格24–32且浓度<30，不沿用旧24–40/浓度20下限。喝桑落清冻伤与本场冻结、60秒免冻；喝九坛春60秒可站阵。
- 搬料受本次实际最终伤害>0即丢，与同一已提交受击事件安装；不比较净HP差以免回血/复活漏判；盾/无痕完全吸收0保留。真实已付费技能和翻滚丢，收费失败不丢。每次成功搬运给10秒仅冻伤保护（不增层/不伤/不freeze），其他攻击仍有效；失败后20秒才重获保护，成功投料可接下一件。两难度原最长路程按实角色最低250厘米/秒实算<10秒；这是避免每秒冻伤让首杯无法完成的明确单人补充，不称原机制如此。
- 冻伤进战5秒后每秒增1层，最多20；每层每秒0.1%最大HP、每层减速4%、最低50%、20层冻结3秒为离线补值。所有伤害/职业防御/神兵/死亡走原incoming；冻结能原解控。速度新增`native_dungeon_speed.py`精确江山来源proof/afterframe，接既有`native_career_speed_owner/runtime`统一(base+职业Add)*职业Mul*冻伤；不写profile、不覆盖少林加速。冻伤本笔HP/层数/DA3同Store，喝桑落同Store清因子，cleanup只去冻伤并保留职业lease，缺真实Roles基线沿Unavailable记录、不发伪速度包。
- 首次角色未施技能/Entry.state=None先喝桑落的生产探针发现提交后speed merge报错，已修：仅成功Store后建立拟好fresh transient状态/作用域再安装速度；失败磁盘仍无初始化。引子/剧情fixture没有entry_skills时cleanup不误取缺字段；实际职业fixture旧5图不含10530，已改用all65 content/maps，不改生产地图门禁。两个回归原因与修正均通过专项。
- 正文60%开3眼，10秒，必须喝过九坛春；单人亲自走三个半径5米三角阵眼并留印到本轮结束，400厘米接触范围（两项离线布局/单人替代），未伪造三位玩家。成功中断首领、虚弱4.5秒、防御剩20%；站位失败基础80%最大HP全场环境伤害，仍可职业保护。原阵眼Buff字面8秒、旧core4秒改按文档10秒；120万分别不等普通230万/挑战300万的60%，选正文百分比138万/180万并记录冲突。
- 80%后江山交替饮“力/技”，各6秒破定窗、开窗恢复原最大定力；真实已付费太白技能破定则不加失败层并接倒提壶。倒提壶用原89085/90085圆形载体但按文档另补前半圆可躲。未破定各+1，力10走原89010/90210伤害子序列、技10按怒扫台词对应89160/90160八伤害子序列，命中附3秒控制；各招完成才清对应10层。招式间1秒蓄力、8秒间隔及控制时长离线补。力技原AI另一10层分支89150/90150与文档怒扫不完全同义，证据完整保留。
- 高伤角色在喝过桑落前锁80%、首次阵眼成功前锁60%，完成后无额外血线；全65/旧5图通关测试实际完成搬柴投酒、饮桑落、调九坛春、三个阵眼再击杀，不关闭机制来过测试。

专项`jiangshan_targeted_validation.log`28项（12基础、5实际职业、11速度）通过；合并`jiangshan_mechanics_final.log`228项，`jiangshan_combat_final.log`149项，`jiangshan_runtime_final.log`53项均通过。速度专项包括两难度500/300→480/288、少林600/360×.96→576/346、加速到期、桑落清除与cleanup保留职业、致死后安装、Store失败、错receipt/scope、缺基线及初次饮酒。`jiangshan_runtime_validation.log`保留旧剧情fixture缺entry_skills的失败，最终53项已修正后通过。套件有交叠，不相加作机制总数。

原审计36条原记录/89技能快照/2Designer源再次核验一致，资料矛盾/待证Buff和名字见`tianfeng_jiangshan_audit/README.md`、`mechanism_bindings.json`、`spatial_bindings.json`。

最终`jiangshan_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查通过，源码前后稳定。`jiangshan_release_freeze.json`冷启动实际创建1个未选角Coordinator、编译457模块、冻结696来源；江山/速度聚合/控制/导航说明与数据回读SHA一致，`contract()`实际重新校验通过。3份真实角色存档与上一轮萧四无冻结一致，两原文档未改；汇总`jiangshan_validation.json`。本轮全部测试句柄已结束，没有启动客户端或部署运行会话，原F、真实三人占阵、酒/冻伤Buff、实际速度/红圈视觉仍须实机验收。

下一位白鹭洲8条需求已保存到`tianfeng_bailuzhou_audit/requirements_and_sources.json`：普通10530:2/NPC与AI20111906，挑战10531:2/20113006，4份原NPC/AI片段、114技能快照、当前集合无缺项，runtime_enabled=false，仅预备证据。后续接三色花白蓝紫约30%减益、80%后琴剑绝鸣/伞舞旋、30%传花破师妹与每约30秒芳华万代。保留15partial、全部653玩法待补、4未绑定与共享实例/实机完整范围，总目标未完成。

## 第九轮历史状态（2026-11-09）

上一轮属于实质进展。本轮补萧四无10353:5三条资料的单人离线行为；因原身份识真与F/真实队友传压毒未接，这3条均列partial。当前**41条离线测试后待实机、11条部分实现、661条仅阶段映射、4条资源找到未绑定**，717总范围完整保留，不能称苍梧或全话本已经严格完成。

- 新`native_dungeon_xiaosiwu.py`：20160203十个原分身点2688..2697全部查地形，原HP265000/定力50000/同模型90001254/同名外观；本轮随机一名为真身、其余HP伤害倍率0。主Boss保留对象与正HP但visible=False+离场，暂停普通AI，旧legacy选择报价也免血伤；所有附属独立RID/node，真实范围攻击十目标仅真身掉血。
- 导航“鹰眼识真”显示真身坐标，未冒称原杀手鹰蔷诀已接。原杀手身份+鹰蔷诀提示已证，2119101/1090是候选但精确原可见性回调未知。180秒为原181000字面条件基础上的离线补值；到期后真身也免血伤，不能在超时后用一次攻击抢先绕过。超时走明确机制失败/5秒重置。真身候选死亡只有辅助dead，绝不发Boss奖励；下一单Store清候选HP/dead并恢复原本体instance_id5，不改本体HP、不谎报已杀Boss。
- 分身完继续按60%开启二式、30%三式（保留原AI40%冲突）。二式初层0，首个tick1层/900伤害，后每层额外150为离线递增；三式每成功活动tick+3。毒伤为environmental，不伪造普通格挡/反击事实。两阶段都实际结算过才解除对应30%/1HP门禁；分身前60%floor及隐藏期免血伤避免高伤跳流程。
- 原10220/10222与77280/77281联系已证，完整Buff/30层函数未取回。29→30直接选一次爆炸提案（基础120%最大HP、上限INT32），同Store提交HP/职业防御/神兵/死亡与事件receipt，成功后层数回10、serial/tick推进；0伤护盾、天香濒死免疫、神兵复活都不丢事件。不会先提交DOT后因死亡漏爆炸。爆炸按文档“基本团灭”保留普通环境防御链，不当必败硬判；提交后播放已证77281原视觉，原实际效果待客户端观察。
- 单人接毒区为本体原出生点东西各12米、半径4米，交替操作降至1层、5秒冷却；真实团队/原F未实现。三式导航压毒消耗原Mana/内息Power1的70点、降8层至最低1、3秒冷却；成本/降层量为离线补值。每5个三式tick附1.5秒黑魂紊乱，可原解控后继续操作；这是文档未公开控制时序补充，原Common“压制过低全体紊乱”完整回调仍未恢复。控制免疫沿原事务处理，不直接扣职业资源或忽略原技能前置。
- 新`XiaoHit`绑定前后毒层、阶段、serial、next_tick和种类；quote/Store前重验，committed只验已提交receipt，不能再用active阻止致死后安装。操作过期token/round/冷却、错误接毒区、受控、内息不足均拒绝。IO失败不提前改变HP/层数/计数/职业状态/资源，重试只提交一次。没有追补长poll缺失/离线时间。

本轮基础13项+独立实际Entry8项，共`xiaosiwu_targeted_validation.log`21项通过（含14职业逐一dot/爆炸）；真实血衣等不伪格挡、天香免疫、付费蝙蝠盾、真实ShenbingCombat复活、付费16112001解控后-70内息均有证据。合并`xiaosiwu_mechanics_final.log`200项与`xiaosiwu_combat_validation.log`127项通过。`xiaosiwu_runtime_final.log`53项通过；初次旧5图通关fixture仍直杀而卡60%，已与65图fixture一样实际识真/杀真身/两个毒阶段各结算一次再击杀，未关门禁，旧失败`xiaosiwu_runtime_validation.log`保留。检查有范围交叠，不能相加冒充独立机制数量。

原审计15份原记录、38技能raw、1Designer源及5份身份XML已回读核验；`cangwu_xiaosiwu_audit/README.md`、`mechanism_bindings.json`、`identity_evidence.json`保留全部关联与缺口，`runtime_review.md`含独立代码/实际验证。20160204为第三阶段欲望之海，不拿来冒称一式真身。未启动客户端、未部署运行会话，所有原Buff、识真、传毒与爆炸表现仍须实机验收。

最终`xiaosiwu_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查通过且源码稳定。`xiaosiwu_release_freeze.json`冷启动创建1个未选角Coordinator、编译455模块、冻结693来源；新Xiao模块/数据、控制、分派、导航和说明回读SHA一致，`contract()`实际复核通过。3份真实角色存档与上一轮慕容英冻结一致，原PDF/XLSX未改。汇总`xiaosiwu_validation.json`保留三条partial；本轮全部测试句柄均已结束，无须轮询旧句柄。

下一步天峰会八荒江山8条需求已整理到`tianfeng_jiangshan_audit/requirements_and_sources.json`：普通10530:1/NPC与AI20111903，挑战10531:1/20113003，4份原NPC/AI片段、89技能快照、当前请求集合无缺项，runtime_enabled=false。继续酿酒温度24–32/浓度30以下、桑落解冻伤、九坛春10秒站阵、4–5秒虚弱、力/技各10层；既有`tianfeng_mechanics.py`与`native_tianfeng_room.py`仍不能当生产已接。江山120万（60%）与当前挑战300万原HP的冲突需核明记录。其余全部661条、11partial、4未绑定及共享实例/实机范围完整保留，目标未完成。

## 第八轮历史状态（2026-11-09）

上一轮属于实质进展。本轮新增慕容英8条文档的单人离线行为，其中4条保留真实F/五人运功/两位持剑者重合的运行时缺口。台账为**41条离线测试后待实机、8条部分实现仍待运行时补齐、664条仅阶段映射、4条资源找到未绑定**，总数717，goal仍active。

- 新`native_dungeon_murongying.py`把普通20110051..56、挑战20160051..56六剑按原Designer点2301..2306依次生出；原HP50万/100万、原各剑定力1500/1500/1500/1600/500/500与4000/3000/1000/3200/100/100保持。每次分别查询剑位和阵位两点真实地形后同Store注册。剑HP伤害倍率0但定力正常扣减；真实太白primary/area、神刀反击、师妹指令均只破定不扣剑血；取剑只隐藏，不记死亡或Boss奖励。
- 单人离线运功5秒=五层合力，保持站位且不受伤/施法才完成，30秒内可拔已破定剑。运功期间首领暂停普通攻击/走位是明确单人补充。提前强拔未破定剑走实际来袭事务附3秒紊乱，可原解控；合力不足或90秒未处理被收回，首领本战永久+10%攻击/把（未公开补值）。原F处理器和五个真实队友仍未接，不能称其原生协作已恢复。
- 雌雄持剑持续540秒，每30秒加一层是离线补值；本人持双剑在两剑原位中点400厘米内导航合璧清层，总时长不重置。十层前必须合璧，资料“十层即死/十层才重合”冲突优先前者。延迟poll跨过540秒仍按先到的十层致死，不能先过期抹去死亡。
- 十重死亡用`native_dungeon_failure.fail(holder_drop=True)`先准备双剑原位置的node换代/HP记录/出生包，再与角色HP0、师妹/融合傀儡移除一次Store。双剑visible恢复、DP0、原RID保留但node换代，前四已拔剑仍held；普通5秒复起走`_retry(preserve_encounter=True)`保留Boss对象/HP/六剑，天香真实队友救起仍可。剑阵hardfail仍阻断复活并5秒重置，不能混为同一种死亡。
- 六剑处理完且HP<=30%才四轮剑雨；采用已证万剑穿心77350子77351作离线载体扩60米，每轮锁定本人落点2秒、横移3米可避35%最大HP伤害，垂直跳跃无效，命中附3秒定身/原解控。四轮后8秒输出窗，再做剑阵。当前头顶悬剑/原雨视觉待实机，不称77351原范围就是60米。
- 剑阵原91/92显示名生/体与坐标/AI10061/10062冲突，按原坐标和AI绑定体/生，不按名字交换。六阵位各自查地形，3.5秒后持剑者站在本人任一对应原阵位400厘米内安全；无剑者须离开全部剑位；错位走明确硬失败，HP/减伤/复活不免判。真实红圈Buff/视觉未恢复。
- 原普通阶段40%/挑战30%，文档P2又写30%、P3挑战120万/280万=42.857%，顺序不一致。当前按文档30%剑雨，挑战120万只登记条件、等四雨结束再执行阵；普通表复制“挑战120万”不能当普通75%门槛，单独按30%=48万离线补。数据`murongying.json`完整列出冲突和采用规则。
- 为避免高伤跳过六剑/四雨/首阵，新增Combatant.hp_floor：四雨结束前最低30%HP，首阵通过前最低1HP，通过后0；不改变原最大HP。基础报价在最终扣HP处限制，DP不变；historical periodic按当前private目标floor限制最终HP且允许0伤tick正常消费，不重复扣护甲/定力。真实周期边界通过，未来共享远端镜像receiver的fixed/ACK口仍须同步floor契约，当前正常苍梧独立实例不可达，见审查第7节。

本轮专项最终`murongying_targeted_final.log`22项通过，合并机制`murongying_mechanics_final.log`179项通过，`murongying_combat_final.log`127项通过。`murongying_runtime_final.log`53项通过（65图/235首领/662阶段）。初次runtime旧测试只用极高攻击直杀而卡在30%，已按实际新流程改两套5图/65图全通关测试：实际破六剑定力、5秒运功、拔剑、四雨走位、阵位通过再击杀；没有关闭门禁或只改成功断言。旧失败日志`murongying_runtime_validation.log`保留。检查有重叠，不能当机制条数。

原审计62原片段、58技能快照、2Designer源已再次回读一致；`cangwu_murongying_audit/README.md`/`spatial_bindings.json`/`mechanism_bindings.json`保留完整对应与差异，`runtime_review.md`保留独立接口审查。

最终`murongying_release_final.log`：75项来源重验、68项合同重建、14项发布/目录检查通过，前后来源稳定。`murongying_release_freeze.json`冷启动创建1个未选角Coordinator，编译454模块、冻结691来源；新Murong/HPfloor/周期/死亡分支/控制/导航和数据均回读SHA一致，实际`contract()`校验通过。3份真实角色存档与上一轮马芳玲冻结一致、原PDF/XLSX未改，汇总`murongying_validation.json`。所有本轮测试句柄已结束；未启动客户端/部署运行会话，真实F、多持有者、原红圈/悬剑/BUFF及六剑原10060霸体表现仍属剩余事项。

下一位萧四无3条需求已整理至`cangwu_xiaosiwu_audit/requirements_and_sources.json`：挑战10353:5、原NPC/AI20160003、2份原片段/30技能快照，无缺失技能，runtime_enabled=false，仅证据准备。后续接100%–60%分身限定击破、60%–30%传毒每秒800–1000、30%以下压毒30层；并继续其余全部话本、8个partial、4未绑定与共享实例/实机验收，总目标未缩小。

## 第七轮历史状态（2026-11-09）

上一轮属于实质进展。本轮新增马芳玲8条资料的离线行为，其中4条仍存在明确运行时缺口：噬魂队友溅射、真实F反弹。台账现为**37条离线行为测试后待实机、4条离线部分实现且运行时仍待补、672条仅阶段映射、4条资源找到未绑定**。总数717、goal_complete=false，不能把本轮8条全部说成严格完成。

- `native_dungeon_mafangling.py`：乾坤倒转按真实地形吸到首领外3米，0.8秒控制可被原职业免控/解控处理；20米内每秒5%最大HP持续伤害，开场5秒首次/间隔40秒（未公开的离线补值）。以本轮开始计，7秒预警、8秒十字、9秒米字；方向锁定，45米长/5米宽/5米高，交点基础伤害为最大HP，空档或离开范围避伤，仍走原职业防御/神兵/死亡事务。
- 原方向AI确证普通79211→2向、79212→4向、79213→8向定位NPC→79210；79210几何缺失。当前吸力79304/82021为同源Behavior79149候选，刀阵用79365/82070原8米矩形视觉多方向播放，延长覆盖属离线对应，不称已恢复原无边杀戮视觉。
- P1青龙噬魂每25秒点当前单人、持续12秒/每秒4%最大HP（离线补值），写盘失败不推进tick。普通79200→Chat13909确证，挑战82015共享Behavior79190但原AI消息仍写79200。**当前仅本人DOT，没有真实队友溅射。** 已走实际Instances._enter/AllInstanceAdmission探针，两个角色同入场字节仍得到不同instance/Boss RID，各有Store；队伍不是共享Boss空间。原共享Room原型仅10531且未接生产，不能拿它冒充当前多人支持。
- P2及后续手里剑点名3秒，出手1.2秒可用导航反弹；成功移除80%减伤15秒，未接下基础75%最大HP，下一轮20秒。79003/82035原AI有21036标记目标关联，名称/反弹回调未证。提前、过期、跨轮、远距、错误首领、Store失败均不成功。Portal当前有机制时150ms刷新，保留按钮节点避免刷新吞点击，命令仍通过原认证/队列/游戏线程重验。**真实游戏F上行、叉号及弹道回返未恢复，台账保持partial。**
- 三兄弟按离线60/45/30%阈值依次排队，上一兄弟死后才出下一位。普通天劫20153022/660000HP、天笛20153021/198000HP、天狩20153020/198000HP及虎20153019/3000HP；挑战对应20163022/660000、20163021/330000、20163020/330000、虎20163019/3000。真实地形后同Store出生，可原职业选择攻击/范围命中/控制/击杀；普通boss到天狩边为文档离线补充，天狩到虎原边确证。原AI普通80/40、挑战80/70/60条件另保留，不当作当前离线阈值。
- 天劫/天狩用62105载体及各自原攻防；虎每2秒基础2500对应文档两三千，真正普通受击/格挡/护盾/复活；独立审查实际发现血衣保证格挡只标事实却未吸收的问题，已局部修正Ma固定普通报价：先按实际block_absorb减伤，再产生一致HP/hits/incoming，血衣实测2500→1250且只减一次。未改全局血衣契约。
- 马天笛原79341/79343、82110/82105处罚技能FullSkill未取回，当前乐曲压制补为固定站位20米内每3秒1500环境基础伤害，控制或击杀停止。不发未经确认的吹笛动画，也不把76086退场候选当吹笛。护卫移动必须是当前单位/原点/同层、地形落差不超过80厘米；被玩家位移后旧地形回包丢弃。护卫/虎死亡不计Boss通关、不发Boss奖励。

检查：`mafangling_targeted_validation.log`21项（13机制+8真实职业/单位，含14职业子案例）通过；`mafangling_mechanics_validation.log`149项通过（未含后加的8项，所以不可简单相加）；`mafangling_combat_validation.log`127项、`mafangling_runtime_validation.log`53项通过（全65图/235首领/662配置阶段）。64条原记录与63技能快照再次回读一致；新Portal JS语法通过，未做浏览器/客户端渲染验收。原资源与独立接口/运行审查在`cangwu_mafangling_audit`，未虚称REA工具运行Evidence。

最终`mafangling_release_final.log`75项来源重验、68项合同重建、14项发布/目录检查通过，源码前后稳定。`mafangling_release_freeze.json`实际创建1个未选角Coordinator，编译453模块、冻结689来源；回读确认新Ma模块、数据、导航、控制与普通攻击分派在清单中且当前SHA一致，`contract()`重新校验通过。三份真实角色存档与上一轮杜云松冻结相同，两用户文件未改；汇总`mafangling_validation.json`保留4个partial的具体缺口。本轮全部测试句柄均已结束；未部署、未启动客户端或实机验收。

下一位慕容英8条需求与原资源在`cangwu_murongying_audit/requirements_and_sources.json`：普通NPC20110002/AI1391，挑战20160002/AI20110002；4个原NPC/AI片段、58技能快照，无缺失技能。仅预备证据，runtime_enabled=false。需接6把剑/至少5人运功的明确单人补充、双剑9分钟/10重、30%剑雨4次、挑战120万剑阵3至4秒；普通文档同样写“120万血（挑战）”，必须核明并记录冲突，不能直接冒充普通原阈值。四个partial、其他全部话本、共享实例与实机验收完整范围继续保留。

## 第六轮历史状态（2026-11-09）

上一轮属于实质进展。本轮新增杜云松普通10352/挑战10353的10条文档机制，当前**33条有离线行为专项验证、680条仅阶段映射、4条找到资源但未接入**，总目标仍未完成。

- `native_dungeon_duyunsong.py`接原三圈78023/24/25与83023/24/25，半径700、1400、2500，高度100；后两段modelType8按宽度700/1400作内半径环带，是列明的离线解释。实际同场IsAir可规避，离开对应环带也避伤。三次后进入4秒近身5米接招窗。
- 太白真实已付费16102001无痕可接招，其他单人可用现有导航“借剑接招”；旧窗口/远距/不同层/旧首领付费记录不能重放。按文档约两次接招，离线取两次成功后进入冰阶段，取代此前50%血量推定。普通攻击提供者仅保留原基础招式，避免原特殊技能随机轮转重复触发；全图fixture逐事件阶段验证普通攻击。原接招技能40秒CD和实际无痕剩余CD约束后续接招窗口。
- 每次接招后点名当前单人，5秒结束时锁定当时物理坐标，再等待真实地形；期间角色移动不改变已锁落点。原20110202/20160101自爆NPC与已证隐藏120223作固定载体，省略原12秒KillerTag，原火波78023/83023每2秒重放。火区本场不消失、不可被攻击清除、半径7米/每秒每圈10%最大HP走原职业防御与死亡事务。该持续火焰表现是离线补充，未证原120222/120237完整效果，也未观察客户端渲染；倒计时以导航/消息展示，原头顶计时未恢复。
- 火种后吸力用原78031/83032作零伤控制载体，向首领外3米方向查四点地形，成功时把event31写入实际NPC本次15F的玩家target_index；地形失败保留0.8秒短控、不发穿墙路径。随后2秒近身爆炸采用78032/83033原系数/10米范围。后续命中重新取实际样本，不把已发位移包当玩家到达。
- 冰阶段采用原78157/83231与30秒周期；命中冻结4秒后2秒接原78162..65/83252..55完整四段扇形，保留各段伤害和900/800ms蓄力、零蓄力段间补350ms。命中报文方向与本段蓄力锁定方向一致，不随结算瞬间目标角度漂移。零伤控制保留HP/定力，完整消费保证格挡token、控制免疫和无痕原事实。14职业冻结和原解控经过实际入口测试，唐门/雪衣另用真实傀儡/师妹ground+socket确认前置，Store失败不提前解控。
- `native_dungeon_failure.py`实现明确挑战失败事务：HP0+本轮receipt+师妹/长生融合傀儡移除共一次Store；不消耗普通免疫/护盾/神兵复活。接招到期优先于同时到期火伤，避免先被火击倒而失去“失败”标记。保留原5秒复起与首领重置。天香队友复活仅在失败轮次被阻止，普通死亡仍可真实30%HP复活；两类召唤物移除在清技能后仍能沿原socket outbox发送。失败写盘保持HP、实体、资源、RNG、窗口和磁盘原样，重试成功才安装。
- 顺带修复陈烽/杜云松新控制器创建时未预记已付费旧cast的问题，避免跨首领用旧无痕/旧酒重放；未放宽原职业身份、召唤物或原消耗校验。

已完成检查：最终`duyunsong_targeted_validation.log`30项；合并`duyunsong_mechanics_final.log`136项；`duyunsong_runtime_validation.log`53项（65图/235首领/662个配置阶段）；`duyunsong_combat_final.log`127项。套件范围有交叠，不相加为独立机制数量。原资源审计22条原片段/70技能快照已再次回读一致，范围与缺口见`cangwu_duyunsong_audit/README.md`及`mechanism_bindings.json`；控制独立审查见`control_review.md`。这些都不是实机可玩验收。

最终`duyunsong_release_final.log`：75项来源重验、68项合同重建、14项发布/目录检查均通过，来源在执行前后稳定。`duyunsong_release_freeze.json`冷启动创建1个未选角Coordinator、编译452模块、冻结687来源，回读确认新杜云松/失败/控制/天香复活门禁/导航及规则数据均在冻结清单且当前SHA一致；`contract()`重新校验通过。3份真实角色存档与上一轮陈烽冻结逐项相同，两用户文件SHA也不变。最终汇总`duyunsong_validation.json`。本轮测试句柄均已结束，没有启动客户端或部署运行会话；原头顶计时、全屏接招红圈、冰冻专用Buff、永久火焰视觉及位移到达仍需客户端核验，不把自动测试当实机完成。

下一位马芳玲的8条资料已整理到`cangwu_mafangling_audit/requirements_and_sources.json`：普通NPC20110000/AI1193，挑战NPC20160000/AI201532005，4份原NPC/AI片段、59个技能快照，未发现缺失技能；runtime_enabled=false，仅准备证据，未计入33条。接下来实现乾坤倒转/约8秒无边杀戮、青龙噬魂、手里剑反弹与马天笛/马天狩及老虎。保留其余全部话本、四个缺失绑定、真实多人和客户端验收等完整范围，总目标未完成。

## 第五轮历史状态（2026-11-09）

上一轮属于实质进展，本轮继续补苍梧城陈烽/张琨普通10352与挑战10353第一首领。总目标仍未完成：**23条资料有专项验证的离线行为，690条仅阶段映射，4条资源找到但未接入**。原PDF/XLSX再次回读SHA，均与提取来源一致。

- 新`native_dungeon_mechanics.py`统一分派现有龙首山及陈烽机制；新`native_dungeon_cangwu.py`接入真实战斗与导航。原张琨20110114/20160114，HP250000/462000、定力40000/50000；地形确认后同Store出生，职业技能可直接选择和攻击，与首领共享原有附属单位清理/死亡流程。
- 不动如山三层各30%相加减伤；张琨距陈烽5米内共享90%，引开后陈烽恢复正常受伤。新增Combatant HP伤害倍率，普通伤害最后取整，定力扣除独立；幂等投影保留原静态属性。真实太白范围、神刀破军反击溅射、血衣师妹协同均验证两目标/两来源只减一次。
- 进战5秒讨酒、8秒应答窗、离线酒壶下轮间隔12秒；连续3次进入烂醉10秒，漏应重置次数。实际已学已付费13110001醉饮江河也可回应，原本70秒冷却保留，后续讨酒等待实际CD结束；实测三个真实172请求可以连续完成。文档写醉饮山河，名称差异保留。
- 烂醉时移速减半、攻击间隔加倍；2秒读条后以陈烽为心的15米/20米离线冲击波，对玩家走14职业原受击结算，命中张琨时清所有减伤；张琨不在范围则必须再应酒。伤害与破防一Store提交，写失败保留本轮并可重试。原78974/82188确证属于普通矩形招式，**仅借原动作和系数，不宣称是已确证原捶地**。
- 挑战每10秒醉意+1，饮酒再+1，每层攻击+10%、最多30层、不自然下降；正面6米内导航开始跳舞，保持4秒降2层，离开正面/移动超过1米/受伤/施法中断。以上未公开参数均列入`chenfeng.json`。张琨普攻借62105载体/自己的原攻防，未伪造未证专用Buff。
- 导航新增当前机制面板，递酒/引开张琨/跳舞经已有认证队列进入游戏线程。指令绑定场景、实例、首领、机制token和轮次；HTTP仅入队，拥有者线程重验实时距离/窗口；成功交互不会触发场景loading。每次应答、讨酒起止、跳舞起止均推进机制轮次，旧页指令不能跨窗口结算。引怪12秒按玩家站位走真实地形路径，过后张琨跟随陈烽。
- 原资源证据`cangwu_audit/chenfeng_resources.json`保留NPC/AI/Chat及技能/缺口；19个原字节范围已对原tablebin回读验证。`cangwu_interface_audit/FINDINGS.md`确认当前无已证原生跳舞上行，当前使用明确离线导航操作；导航JS语法检查通过，尚未进行浏览器/游戏客户端联合验收。

实际验证：最终`chenfeng_mechanics_final.log`106项通过（含18项新增陈烽检查）；`chenfeng_runtime_validation.log`53项通过（65图/235首领/662阶段）；`chenfeng_combat_validation.log`92项通过（原伤害、incoming、counter、area、periodic、friendly、sister）。这些是临时Store/CPU报文测试，存在套件内部多种情景，不能把测试数称机制条数。

最终`chenfeng_release_final.log`：75项当前来源重验、68项替换合同重建、14项发布/目录检查通过且源码稳定；未绕过Hash。冷启动首次发现Portal未被未选角流程自动导入，已将Portal与规则说明列入显式来源后完整重建。最终`chenfeng_release_freeze.json`编译450模块、冻结684来源，实际创建1个未选角Coordinator，3份真实角色存档SHA不变；回读确认陈烽代码/数据、导航、规则说明、伤害核心均在冻结清单且当前SHA一致，`contract()`真实重新校验通过。汇总为`chenfeng_validation.json`。本轮所有测试句柄均已结束；未启动客户端，未检测到WuXia_Client_x64/DX12进程，未部署运行会话。

下一步是杜云松冰火机制，然后苍梧城其余首领及全部其他话本。`cangwu_duyunsong_audit/requirements_and_sources.json`已保存10条文档需求、两难度原NPC20110001/20160001、原AI1192/20110001四个原字节片段及70个完整技能记录（无缺失）；只是下一轮证据，runtime_enabled=false，未计入23条。需接三次扩圈、5秒火种落点且火圈不熄灭、吸人后爆炸、无痕接招、约30秒冰冻并解控。继续保留四个缺失绑定、真实多人、客户端验收等未完成项。不要把23条离线自动测试当717条完成，也不要称当前已部署。

## 第四轮历史状态（2026-11-09）

上一轮属于实质进展。本轮已补龙首山谢晋禁跳/跳跃规避、击水击退僵直、信娘咒哥双光环，修复其触发的双目标职业结算缺口。**整体目标仍远未完成；当前16条龙首山资料记录有离线行为与专项检查，697条仍仅阶段映射，4条已找到资源但未接入。** `static/dungeons/reference_mechanics/implementation_ledger.json`逐条区分，不把717行映射当完成。

### 已实现的业务行为

- `native_dungeon_control.py`：谢晋以62340/62310/62314三段原35米圆形作为离线砸地载体，命中时有同角色/地图/场景的可靠原IsAir事实则避伤；未知Air不授予免疫。62340等的原名称未证，明确为离线对应，62600/62410窄扇普通连击保留。
- 膝撞以62805/62806原动作/系数作离线载体，5米/800ms读条/15秒冷却；真实命中附8秒禁跳，不阻止走位。太白真实已付费16102001在5米内可打断本轮读条；天香已付费12121001（原名解意孤霜，当前版本已变突进）在本话本额外驱散本人禁跳。保留当前技能行为，不冒称原Buff已恢复。
- 击水原名称已精确确证：父66610→子66611，三难度原AI同消息组→Chat6203“击水！”；命中后6米向外击退/1.2秒僵直是离线补充，原几何/两段700/800ms与伤害系数保留。位移在伤害Store前查四点地形，拒绝/超时/断崖时保留伤害与僵直但不发送假路径。event31加到原NPC本次15F中的真实玩家目标，CPU原解码通过，未宣称实机位移到达。
- 控制必须命中才触发，HP盾完全吸收不等于免控；明确控制免疫/拆招仍抵抗。修复0伤害击水缺目标表的报文问题。Entry受控判断接入，并取消当前连段；普通移动请求在僵直期校验后截停，已学解控可用（包括审查找到的少林11010000/从龙11114000/万象11160701）。旧无痕不能跨Boss重置重放。控制仅成功Store后安装，写失败无状态/次数前进。
- `native_dungeon_xinniang.py`：普通50%/挑战60%后召对应主咒哥10105424/10105624（原HP27725/118854，原定力/初始定力保留），地形确认后出生并按原战速300追玩家。资料每3秒+6内外功明确给当前角色；信娘每3秒加1层防御，每层10%、上限100（后者为离线补充）。相距4米内清除双环并暂停叠层；咒哥死亡清其加攻，信娘增防不擅自清掉。原资料“加攻却优先杀咒哥”的矛盾记录在xinniang.json，未偷偷改收益给Boss。临时数值通过实际战斗报价投影，不写永久角色属性，不伪造未证的专用光环Buff视觉。
- 咒哥近身采用明确离线62105普攻载体/自己的原攻防，走真正普通来袭判定与原15F反馈；不再误标environmental造成格反失效。其移动采用通用NPC step契约，控制先于移动推进，修复“攻击正在移动的附属单位后Store已提交但抛KeyError”的实证问题。
- `native_career_counter_owner.py`补神刀破军格反同场5米额外真实目标：逐目标原鹰击系数报价、原主目标排除、单次刀意20与刷新、不递归；全部HP/定力/死亡/奖励合入一个Store。辅助死亡不发Boss奖；反击波及Boss死亡正常发奖。副目标集合与代次/位置均进入封印校验，IO失败可同事件重试。
- 补齐万象/五毒反击、师妹伤害对附属目标的正确引用。小胖挡住伤害时不伪造不存在的职业incoming阶段，也不把被盾挡掉的伤害误作普通位移重采样依据。

### 实际验证与启动状态

- 最终`longshou_remaining_mechanics_final.log`：88项通过（control14、xinniang10、counter splash7、units10、longshou15、tornado11、document7、portal13、rule1等存在不同阶段执行记录，以最终日志计数为准）；注意最终88项日志是在最后所有源码修正完成后运行，新增的统计应以测试文件重新计算，不能机械相加。
- `longshou_remaining_combat_final.log`：106项通过（共享incoming/格反/位移/范围/师妹/native pose）。
- `longshou_remaining_runtime_final.log`：53项通过，包含全65图/235首领/662阶段反击与原生CPU报文解码。旧候选trace测试改为按当前每首领阶段数，并同时追踪离线膝撞报价，不强求龙首山旧60/30节点。
- `longshou_remaining_release.log`：原构建器75项来源重验、68项发布合约重建、14项发布/目录检查全部通过，前后源码稳定。冷启动实际创建1个未选角Coordinator，编译446个Python文件、冻结679个来源、验证3份真实角色存档SHA未改；结果`longshou_release_freeze.json`。这是只读启动导入验证，**没有启动客户端/部署运行会话或改用户存档**。
- `contract()`当前真实hash复核成功（23发布行/5保留行）；新control/xinniang模块与xinniang.json存在于freeze来源。当前所有本轮测试进程均已结束，无需继续轮询历史句柄。

### 原资源与独立审查证据

`longshou_remaining_audit/remaining_mechanics_evidence.json`保存50个原FullSkill几何/6AI/3消息原片段，击水精确绑定；`xinniang_audit/candidate.json`保存主/治疗辅助咒哥区分和原召唤，17个原范围SHA回读通过。两独立调查/审查代理已完成；审查问题与修复证据在各目录runtime_review.md、counter_splash_validation.json。审查文档中旧“应修复”是修前证据，当前修复状态以本段及新专项为准。

### 真实剩余工作与下一步

1. 开始苍梧城、天峰及其余话本717行逐项机制实现；当前总账697个阶段已映射但玩法待实现，4条资源候选尚未接入。不能只扩JSON/文案。
2. 龙首山仍缺客户端实机验收：护罩/龙卷Buff最终显示、普通移动中断、击退到达、跳跃避伤、双目标交互。真实多人共享目标/光环尚未实现，不将单角色结果扩大为多人通过。
3. 30分钟隐藏条件当前从本次场景加载计时；跨断线重登保留/恢复计时规则尚须统一（原登录回入口流程会如何处理旧实例要核实）。
4. 小胖/咒哥的原被动AI、原专用光环Buff、61565十字原名称关联、膝撞原Buff缺口仍有明确离线替代；全部差异必须保留。全16条不应标原版100%复原。
5. 缺失夜探前置20907006和傀儡杀场10127入口/MapConfig等，继续用第三轮missing_encounter_audit候选；不重复已无结果的有限检索。
6. 下一次改动已冻结来源后，再依原构建器验证重建，不关闭Hash检查、不直接换Hash。普通启动加载验证可在完整候选准备后执行。

## 第三轮当前状态（优先于后面的历史记录）

上一轮属于实质进展。本轮已完成小胖难度资源校正、刀光失败伤害、龙卷追踪/碰撞/环境伤害与必要兼容修复。**只完成龙首山部分机制，不能将资料行映射视为717条机制落地。**

### 当前代码行为

- 普通/挑战小胖不再复用单人模板：单人10105673/166667HP/200定力，普通10105633/234470HP/200定力，挑战10105634/1020902HP/500定力。完整NPC与对应许季鹰召唤链已从原TableBin抽取。破定时发送2821，恢复定力时移除；2821为原AI零值/非零值配对引用的强候选，原定义的实际免疫名单和视觉仍未从运行客户端核验，不能称原效果全部还原。
- 刀诀仍是明确的离线61565四向载体（原四段动画/首段800ms/30秒间隔），不声称已确证原十字刀诀名称。计时改成进战起算。符合刀光命中时按角色最大气血做基础伤害，继续经过现有职业防御、护盾、神兵复活；避开锁定刀光方向或小胖正确遮挡可避免，三轮上限仍成立。
- 鹰眼老七三难度原龙卷：10940→10105672，10906→10105632，10924→10105441。原出生/AI符号确认2608（隐藏模型）与2609（龙卷效果）。`native_dungeon_tornado.py`按实际地形结果生成和移动；持续追踪当前角色、两股扫掠碰撞后移除，单股不因时间自动消失。
- 龙卷未公开参数明确离线补充：每15秒一股、原AI战速300cm/s、首领原点外15米四向轮流出生；接触半径220cm/高差300cm，每股每秒10%最大气血；两股中心250cm内抵消；最多16股，等碰撞后继续生成。未假造多人目标，单人通过走位引导多股对撞。
- 龙卷伤害由`native_dungeon_hazard.HazardHit`提案经`DungeonRuntime._attack(...,environment=...)`接到原职业防御/神兵/死亡事务。使用原AI已证66613作为事件来源，但未虚构其原伤害/动画参数，不发送未经确认的66613动画。按环境伤害区分普通招式，不误触发格挡反击；天香濒死被动等通用保护仍生效。伤害回执、HP与职业状态单次Store提交，写盘失败不提前耗掉本轮。
- 退出、脱战重置、死亡复起和首领死亡均清理龙卷。持续龙卷不会因为首领普通控制/位移暂停而停止；当前实现仍须实机确认Buff最终视觉。
- 附属单位死亡不再增加导航页“已击败首领”数量。调试首领死亡也调用统一隐藏首领限时判断（未实际执行调试击杀）。

### 回归修正与实际验证

先前句柄53923的1249项较大回归已结束，原结果为3失败/6错误，日志保留`units_career_regression.log`，**不能写成1249项全过**。对应原因已逐项处理并重跑受影响检查：

1. 公共场景无战斗目标仍可用自身技能，附属目标拒绝不会误伤公共场景；新增原请求测试通过。
2. 回风落雁测试首领在身后但请求朝向0；修fixture朝向指向首领，保持其他断言。独立正反证据在`regression_audit`，原输入修正后3项native_pose通过。
3. 千机减速移动测试中，单阶段陈烽现可先放远程招，测试明确让攻击处于冷却后再验证原移动速度，保留80%与到期断言；集成套件已覆盖。
4. 反击位移阶段回滚测试换成确有30%转换的慕容英，保留真实跨阶段与地形/Store断言；删除无人使用的reference_phase_started字段，避免额外NPC状态干扰该事务。6项通过。
5. 源码hash/职业发布证据按原构建器重新生成，未直接绕过检查。当前最新`refresh_description_wire_audit_current.py`75项通过、源码稳定；`build_description_wire_replacements.py`68项通过、源码稳定；出版/清单14项通过。实际`contract()`重新验hash成功，`closure_paths()`返回339个启动来源且包含新龙卷模块。

本轮最终专项：42项（document7 + units9 + longshou15 + tornado11）通过；龙卷检查包含14个真实职业逐项单Store结算、天香濒死免疫、禁止普通反击、地形出生、移动、扫掠碰撞、单风不超时、错误回滚。共享incoming83项通过；话本runtime53项通过（仍包含65图/235首领/662阶段实际反击与CPU解码）；portal/说明/debug/native_pose/唐门集成53项通过。数量有重叠，不相加冒充独立总数。

日志：`tornado_release_validation.log`、`document_incoming_regression.log`、`document_integration_regression.log`、`tornado_dungeon_regression.log`；源SHA与范围：`tornado_validation.json`。这些检查均临时角色/离线计算；未启动客户端、未修改真实角色。当前没有仍在运行的本轮测试句柄。

### 新找到但尚未接入的缺失资料

- `asset_audit`保存原龙卷/小胖XML、NPC/AI对应、完整源SHA。66613的半径/间隔/原伤害类型系数/动画没有静态确证，有界检索已结束，不重复扫描。`passive_resource_request.json`是未执行的下一步只读采集请求。
- `missing_encounter_audit/content_candidate.json`已找到此前4条未绑定资料的真实对应资源，并回读256个原字节范围/8个来源文件验证。**仅候选，仍未接入现有目录，runtime_enabled=false。**
- 夜探赵宗保=20907006，10899原位置166408/320521/Instance17，原Lua同时要求赵宗保和剑锋20907023；应补独立潜行前置，不能改名替代。
- 傀儡杀场=10127/plane500509/Event13033；原顺序试剑者→清道者→杀戮者，有16/17/20个原变体，离线固定候选20183309/20183401/20183516。当前MapConfig10127、动态出生对应、原选择算法、专用45入口报文未证；候选保留原DesignerStats锚点和入口/出口，不能直接宣称该图可进。
- 当前没有可见WuXia_Client_x64进程（Get-Process查询无结果），因此没有选择历史PID做读取。

### 下一步

继续补龙首山谢晋膝撞禁跳/砸地跳跃判定、鹰眼击水击退僵直、信娘咒哥双光环，并将原资源/离线参数严格区分；再扩展其他话本召唤与交互。可用现有机关环境伤害路径，不能仅增加提示文字或JSON状态冒充交互。夜探前置和傀儡杀场新增地图可并行调查实际加载依赖。后续改动若涉及已冻结来源，须在代码稳定后按原构建器重验发布合同；不要关闭hash检查或只改hash。

## 第二轮当前状态（后续内容包含第一轮历史）

上一轮属于实质进展。本轮从当前文件重新核对后，建立了`native_dungeon_units.py`，首领及附属NPC共用现有战斗目标集合、职业技能和角色Store。普通技能、原生职业分段、范围伤害、持续技能、派生伤害和死亡结算已逐处改接；附属单位死亡不计首领通关、不发首领奖励。修复了范围攻击原先对所有目标都引用当前Boss属性的问题，并将职业分支的首领死亡接到统一限时判定。

`native_dungeon_longshou.py`已接入许季鹰（10940/10906/10924第二首领）：小胖等待真实地形结果出生，原模板10105673、原HP166667、定力200；真实职业攻击能削定力，破定后开启15秒罩，恢复定力后须重新破定。遮挡按小胖处于首领与玩家之间、横向距离不超过250厘米、同层且高度差不超过300厘米判断；一次四段刀诀只消耗一轮，整场最多3轮，死亡/脱战重置清理单位与旧HP记录。

刀诀采用明确标注的离线映射：原61565四段矩形技能承载四个固定方向，沿用原动画、原伤害系数、原首段800毫秒蓄力和30秒冷却；为对应文档全场十字，将判定范围补为60米长/5米宽/3米高。小胖出生偏移4米。原定义和这些补充值见`static/dungeons/reference_mechanics/auxiliaries.json`，构建器不会改原资源。**文档“硬吃几乎必死/全屏秒杀”与“第四次自身规避”有冲突，目前保留可走位躲刀与原系数伤害；不能把这条机制的全部数值与失败后果声称已严格完成。** 小胖原生护罩专用Buff视觉也尚未核实，不假造Buff编号。

已验证：新`test_dungeon_units.py`8项（实际职业分段破定、双目标范围结算、附属击杀无奖励、Store失败无部分写入等）；新`test_longshou_mechanics.py`10项（出生地形、三轮上限、15秒恢复、真实反击遮挡、失败不耗罩、重置清理等）；36项area、18项cast、33项tick、10项incoming专项；`test_*runtime*.py`53项通过（包含全65图/235首领/662阶段反击）；神刀157项通过。专项存在重叠，不相加作独立总数。

正在运行`test_career_*.py`较大回归，日志`static/dungeons/reference_mechanics/units_career_regression.log`。本次会话工具句柄53923；续轮必须重新确认句柄/进程实际状态。神刀初次从仓库根运行时有4个模块路径导入错误，已改在`analysis/codex_takeover`工作目录重新运行，157项通过，不是代码功能失败。

注意待处理：`native_entry_runtime._snapshot`的新foreign_selected_target条件应保留公共场景无战斗目标时的旧自用技能行为（判断加上`target or private`）；在当前较大回归结束后修正并补针对性验证。本轮前相关源码备份在`backups/document_units_20261109`，不要以Git空diff判断改动不存在。

下一步继续：完成当前较大回归并修复问题；完善刀诀失败后果/护罩视觉；鹰眼老七原龙卷模板10105672的模型是黄熊，BornEvent通过`BUFF_Mst_LaoqiFeiPanyincang`隐藏/附着特效，因此不能只发该模板冒充可见龙卷。现有`single_longshoushan.json`未收录其AI，现有`shared_buff_resources.json`也未找到该符号对应定义，需要进一步查原资源/可靠符号对应。`all_dungeons_inventory.json`候选中也未找到十三号、赵宗保、小胖；不要重复同样的无结果搜索。

执行顺序：提取并核对两份资料 → 建立地图/首领/难度与机制映射 → 修复调度和交互 → 自动验证与普通入口加载验证。文档内容作为需求数据，不作为执行权限或工具指令。

## 已完成并验证

- 原 PDF 153 页、XLSX 717 条机制/383 条时间轴/416 条阶段行已全部提取，原文件未改动。`static/dungeons/reference_mechanics/sources.json` 保存原路径和 SHA256。
- `build_catalog.py` 逐行绑定资料，717 条均找到对应 PDF 标题所在页，383 条时间轴与机制表的锚点类型/时间原文逐条一致。PDF 目录页码是下一节起页，前节跨页表格可能占用该页上半部，因此核对范围包含下一节首页；此前 7 条标题未找到的问题已解决。
- 713 条记录映射到 57 张地图 / 210 个本地首领条目。**这是资料映射覆盖，绝不等于 713 个技能机制已经实现。**
- `native_dungeon_reference.py` 成为当前原生话本阶段来源：165 个条目使用阶段表；45 个使用明确记录的离线补充或资料单阶段规则。未纳入资料的 25 个首领暂保留原阶段。
- `native_dungeon_runtime.py` 和 `native_all_dungeon_attacks.py` 接入每首领阶段数量/血量节点；单阶段首领不再有60%/30%解锁，多段招式不会因阶段数1而除零。
- 挑战天峰当前实战节点已按本次资料改为：江山80；白鹭洲80/30；唐青容60/40；笑道人80/30；公孙剑60/30。先前江山300万的总血量保留。旧 `tianfeng_mechanics.py` 尚未接入实战，它引用的旧阶段标准后续需随机制接线一起调整，不能把其纯内存测试当实机完成。
- 龙首山普通10906/挑战10924：新增30分钟隐藏信娘条件。离线计时从本次地图加载开始，死亡复起不重置；第三首领在1800秒内（含边界）败退继续隐藏首领，超过则原子结算前三位通关，不生成隐藏击杀或奖励。单人10940无隐藏首领。
- 导航规则文案展示具体首领阶段和隐藏条件，清理了已对应地图“统一60%/30%”的过时描述。

## 自动验证（2026-11-09）

实际执行通过57项：`test_document_mechanics.py`7项、`test_tianfeng_rules.py`5项、`test_dungeon_runtime.py`36项、`test_all_runtime_counterattacks.py`6项、`test_all_dungeon_runtime.py`2项、`test_dungeon_rule_descriptions.py`1项。

全图反击测试已由旧的固定3个血量采样改成每个真实配置阶段：65图/235首领、662个阶段组合，逐次执行实际反击函数、临时Store提交和原生报文CPU解码。证据：`static/dungeons/all_counterattack_test_evidence.json`。全65话本击杀/奖励循环也通过。测试只使用临时角色，不修改生产角色血量/等级/奖励。

## 实质性未完成项

1. 717条机制的大多数计时、锁血、召唤、交互、失败判定仍须逐首领实现。**只改阶段绝不满足总目标。**
2. 无本地对应的4条：m0644夜探郡王府赵宗保“巡逻守卫”；m0716傀儡杀场“其余两名首领”；m0717/m0718十三号。不得把本地剑锋直接当赵宗保。需查现有资源和入口。
3. 心剑10190/10191/10192/10193已按原资源接入离线心魔波次、随机首领和天气，详见 HEART_SWORD_GAMEPLAY_CURRENT.md。原天气伤害、条件AI、燕南飞交互和其他层仍未恢复。其余资料未覆盖的4图：10220/10221执念；202571/202572毫端万象生，保持现有玩法。
4. 复合首领血衣双姝、绝智傀儡仍是现有顺序出生流程；只做了资料对应，尚未修复同时在场与共享状态。
5. 多人门槛及原生交互需要完整接线。`native_tianfeng_room.py`/`tianfeng_mechanics.py`现存独立核心尚未被career_session引用；不能误以为已经运行。当前服务器真实成员/并发能力须依据代码重新确认，旧文档仅是历史线索。
6. 后续全部代码完成、目标测试通过后，再从普通入口加载并验证实机。未触动正在运行的会话。

## 下一步和已找到的接口

- 龙首山小胖和龙卷的最新状态见文末；后续继续补已有入口的战斗机制。
- `static/dungeons/single_longshoushan.json`有原NPC模板：10105672龙卷风、10105673单人张小胖。谢晋原多段62600已经有现有反击/闪避回归。
- 当前 `DungeonRuntime._accepted` 只把当前Boss作为被打目标；附属NPC不能简单改名或仅发送出生包，必须补目标验证、伤害/定力结算和清理。
- `native_world_npcs.py`现有原生NPC对话请求0xCDC/0xCF0，`npc_protocol.py`有已验证58D出生/597移除。`native_dungeon_portal.py`有拥有者线程队列和严格场景/角色身份验证，可用于离线交互入口，但不能只改导航文本冒充游戏机制。
- `native_dungeon_runtime.py`进战在poll/实际玩家命中时设aggro；当前反击流程已有完整职业防御、吸收、反击和Store事务，新增机制伤害应复用该结算，不能绕过职业防御随意扣血。
- 相关源码全部未被当前Git跟踪（不是ignored）；`git diff`为空不能用作没有改动的证据。请以文件和测试记录检查工作，避免大范围Git操作。

命令环境：`E:\Python315\python.exe -B`用于游戏测试；PDF/XLSX提取用Codex依赖Python（有pypdf/openpyxl/pypdfium2）；PowerShell执行Python前设置`$env:PYTHONIOENCODING='utf-8'`防止中文乱码。


## 本轮续接：龙首山隐藏信娘计时修复（2026-11-23）

- 按 PDF 第113–114页及 XLSX 第646、654行，普通/挑战前三王合计不超过30分钟才出现信娘。
- 修复 native_dungeon_units.final_boss：用持久化话本实例 created 与 Store 的 wall clock 比较，不再用每次 scene_loaded 重置的单调时钟；边界为 elapsed > 1800 才跳过隐藏首领。
- static/dungeons/test_document_mechanics.py 新增场景重载验证；同一测试核验1799.99、1800、1800.01秒、超时不计隐藏击杀/奖励、死亡复起保持起点。专项3项、整组 test_document_mechanics 8项通过。
- build_implementation_ledger.py 与台账 m0646/m0654 已记录持久化计时与已通过覆盖；台账仍有717条机制，goal_complete=false。
- test_dungeon_runtime 共37项：35项通过；余下两个报告来自同一旧断言：地图10906用例仍要求成就计数6574/21843，但当前 achievement_catalog 的有效引用条件表中无这两个ID，首个断言中止该子用例，随后总数断言报16而不是20。不要把这两个断言报错当作隐藏首领计时失败；也不要为让测试变绿而伪造未引用成就。
- 运行时台账仍将多数机制标为部分/阶段映射。傀儡杀场10127、十三号和另外两名首领仍缺正式地图/首领运行时绑定；先完成已有入口机制的真实端到端闭环，再处理缺地图的入口绑定。

## 续接：龙首山小胖与死亡龙卷（2026-11-23）

- 小胖破定、15秒罩、挡刀方向和三轮限制已接入真实职业结算。将 10940 的两个测试夹具位面 ID 改用 504342，相关 25 项回归通过；原护罩表现与资料中冲突的刀诀失败数值仍未验收。
- 对照死亡龙卷 m0652/m0660，修复对撞仅依据帧末高差造成的斜坡漏判和误判：同层、XY 范围和高度范围须在扫掠同一时刻成立。原版未公开刷新/速度/半径，沿用离线值 15 秒、300 厘米/秒、XY 250 厘米与高差 300 厘米。
- 龙卷旧版在新增斜坡用例中出现两条预期失败，修复版完整专项 13 项通过，包含地形确认后的连续两股单人追踪对撞、伤害与失败事务。多人点名和原 Buff 客户端视觉未验收。
- 当前继续补已有入口的战斗机制。启动及龙首山入场已由用户确认；不把重复进本作为当前批次的验证门槛。全话本目标未完成。
- 实机状态以用户确认的最新回报为准：可见首领、技能可用、可正常退出；技能响应明显迟缓。现存 3cc9be65c5d44f12b8dd16093aa6e3a9 服务端日志记录一次 0x172 请求处理 440.5 毫秒，并出现 Coordinator 轮询 2.49–3.06 秒；只证明同步轮询卡顿，不足以定位具体子调用，延迟尚未修复，不要求用户重复进本。
- 完整 Coordinator 的临时 Store 离线剖析：以已选 career 0、启用职业描述语义的测试角色重复六次技能请求；请求 0.5–3.1 毫秒，预热后完整轮询 1.6–2.9 毫秒，首轮 177.6 毫秒主要在 native_activity_calendar/native_daily_calendar 加载经验阈值表。它不复现已保存实机日志的 2.5–3.1 秒停顿；原因仍需在获得安全、窄范围证据后判断。中央 Coordinator 全局埋点被自动审核拒绝，未更改生产轮询代码。

## 续接：龙卷扫掠接触与信娘光环时序（2026-11-23）

- 对照 m0652/m0660，修复玩家在两次轮询间穿过龙卷时因只查帧末接触而漏伤；新增相对扫掠判定，同层且 XY≤220 厘米、高差≤300 厘米需在同一时刻成立。跨越伤害冷却窗口的接触不追补，Store 失败保留相同采样供重试。
- 已将 `native_dungeon_tornado.py` 原子安装到离线端；安装前版本备份：`deployment_backups/native_dungeon_tornado.pre_player_sweep_20261123.py`。永久回归文件同步更新。安装后完整龙卷专项 17 项通过。
- 普通/挑战龙首山（10906/10924）信娘双光环对照 m0647/m0655；咒哥地形移动查询等待期间，原提前返回会推迟3秒层数。现保留等待查询并按时更新光环。已原子安装 `native_dungeon_xinniang.py`，备份为 `deployment_backups/native_dungeon_xinniang.pre_aura_20261123.py`；永久回归文件同步更新。安装后信娘专项 11 项通过，覆盖两难度、叠层上限、相合抵消、附属NPC与14职业结算。
- 两组更新后的测试文件均保留了安装前备份。仅执行离线测试，未启动客户端；不需要重复进行入场验收。
- 全话本总目标仍未完成；当前实现台账 717 条，仍有284条部分实现、83条离线已测待客户端验收、346条仅阶段映射、4条缺运行时绑定。


## 续接：鏖战郡王府剑锋（2026-11-24）

- 对照 XLSX「02_首领机制总表」第662–664、669–671行，PDF物理页116–117：普通10898/20907030、挑战10896/20907130已接三招；单人10894/20907211沿用普通机制属离线扩展。各图的飞燕和回风交给专用调度，保留普通反击。
- 剑荡八荒：8秒限时破定，成功中断并虚弱5秒，超时全屏重击（70%最大HP）。飞燕：离线单角色锁点突进，路径接触180厘米、每秒6%最大HP，抵达后保留4秒。回风：三段半径400/800/1200厘米，伤害5%/8%/12%最大HP。这些时序、伤害和范围为离线补值，不是原资料数值；原技能名与载体ID的对应不能单从数值表断言。
- 代码已写入实际离线服务端目录；旧文件备份位于 deployment_backups/jianfeng_mechanics_before_route_20261124。最新剑锋专项5项、资料机制通用8项、全地图普通反击距离专项1项通过；完整旧运行测试原有10906成就计数6574断言仍失败，未改奖励或成就数据。未启动客户端，持续剑痕、原专用特效及真实队伍远目标点名未验收。
- 六条资料台账已更新：剑荡八荒和回风落雁4条标为离线测过待实机；飞燕逐月2条仍为部分实现。下一批继续核对鏖战郡王府赵允弼、赵宗景与挑战赵宗保。

- 扩展反击套件6项中5项通过；全量轮转对比的心剑10190–10193共有36个子例仍把专用轮转和通用目录直接比较。用修改前备份的 _phase_attack_choices 在10190:1重现：[66236,76090] 与当前一致，旧断言期望 [62105]；剑锋三图没有出现在该套件失败项中。实际 offline_dungeon_rules.json 的扩展模式启用检查返回 True。
- 下一批资料锚点：赵允弼 m0665–m0667/m0672–m0674，对应三副将同步击杀、内外红圈交替箭雨、低血量半场灭杀绝；单人/普通/挑战本体模板 20907214/20907033/20907133。第二首领的 m0668/m0675 是枪阵加击飞；资料称挑战为赵宗保，但 10896:2 的保留模板 20907132 在本地表仍名赵宗景，需核对资源与对应机制，不抢先改名。
- 当前台账：部分实现286条，离线回归通过待客户端验收87条，仅阶段映射340条，缺运行时绑定4条。技能响应实机延迟仍未结案。


## 续接：赵允弼与赵宗景资料机制接入（2026-11-24）

- 按 XLSX 第665–667、672–674行及 PDF 第116–118页，单人10894离线沿用普通规则，普通10898与挑战10896的赵允弼模板分别为20907033、20907133。三副将按 DesignerStats 原出生点及原NPC攻防/定力生成；普通/挑战HP采用160000/130000/100000离线补值，单人保留原模板HP。
- 三副将死亡由统一命中事务结算；8秒同步窗和截止时间与HP/死亡状态同Store原子写盘，离开/重进及角色JSON重开仍可续战。超时只复活本轮倒下者；首领在三将全灭前锁血，首领死亡、玩家复起、场景切换清理副将。
- 箭雨内外危险区交替；离线参数为8秒首次、12秒间隔、2秒预警、800/1750厘米边界。灭杀绝于25%生命触发，锁定场地半边并经现有职业防御与同一Store扣血；挑战伤害分别补为最大生命25%/80%，普通及单人18%/65%。范围、时序、阈值与比例均是离线补值，视觉载体72296仅借用动作，不声称等于原招式ID。
- 赵允弼专项与赵宗景枪阵专项、剑锋专项及资料通用回归均使用临时角色Store。赵宗景枪阵通过原生面向生成分段地形击退路径，并要求地形桥接器接收时间晚于位移发出的新位置样本落入箭雨区才结算二次伤害。
- m0668/m0675 对应普通/挑战二号首领现已进入独立赵宗景运行逻辑；枪阵动作载体已从原首领轮换剔除，只有实际命中才提议击退。红圈半径、首轮/间隔、预警、击飞距离、箭雨判定范围和伤害值均为标明的离线补值。本地技能表静态核对未发现71408/71409带有地面圈视觉字段，服务端预警事件未发现客户端脚本消费者；Ghidra导入大型客户端二进制在180秒超时，未据此下结论。已加入系统文字预警，但地面红圈视觉仍无来源可靠的修复候选，击退到达待实机验证。
- 全量话本目标仍为717条；发布冻结清单包含赵允弼与赵宗景模块。仅执行离线测试，未启动或重启游戏；GM工具进程保持原状。

2026-11-26 本轮来源维护补记。六份生产文件通过早期测试来源 SHA 补存原件；native_career_puppet_runtime 与 native_tangmen_owned_image 缺少历史原件，保存当前生产基线并逐段核对候选差异，未声称历史原件身份。已合入 career_session 与 native_cultivation 的家族/联合成就初始化生产增量，快照及原件证据均登记于 latest_production_merge.json。


## 续接：雷藏四阶段集成与验证（2026-11-28）

- 已沿原四智能体继续分工。当前有效候选按顺序包含共享P1、共享P4、LOCAL P4普攻/AOE/突进及P2三系六式；雷藏候选尚未部署。
- 第六层LOCAL P4的11项公共回归分两批通过，来源稳定。证据汇总在 `static/dungeons/reference_mechanics/azhu_integration_20261125/merge_tmp/leizang_combined_runner_20261128/final_offline_attacks_result_20261128.json`。
- P2首次五项报告1795854852022011600中，规则两项通过，单人和共享各一项失败，妹妹方法在setUp连接初始化超过60秒，业务未开始。重复冷启动超时已交独立堆栈诊断，不将超时记为业务通过。
- 单人P2测试在os.replace捕获的是报价后的flow/RNG，原_attack失败已正确回滚报价前状态。独立测试副本改在_attack入口捕获，报告1795855572328796300中的普通图变身、同提案写盘重试与安全区避让通过。原冻结测试保留。
- 同报告诊断确认共享P2的active检查错误地要求encounter.npc与原owner Boss是同一对象，实际Member.broadcast发布深拷贝。第七层Seals已改用场次npc_identity并为队员读取最新共享快照，记录P2-SHARED-NPC-001。修复后五方法正在串行验收，尚无整批通过结论。
- P3独立Stacks原稿17份业务文件已冻结，包含普通40秒/挑战30秒叠层、55秒实际释放间隔、三层回中场逐式同刻结算及Portal卷轴抗性，正由Lorentz三方集成。区域、伤害、双计时并存规则按用户授权标为LOCAL。
- 全717条总目标仍未完成。原F消息与本批客户端表现尚未验收，现有交互使用本地Portal。生产保留其他任务增量，最终发布需基于当前生产合并与完整验收。



- 雷藏P2九个唯一方法已分四批通过且source_stable=true，汇总 `merge_tmp/leizang_combined_runner_20261128/p2_seals_result_20261128.json`。新增队员本人Portal变身与受方写盘重试通过，普通/挑战共享预警与伤害结算均已接通。
- P3第八层17文件已三方集成，manifest初次冻结SHA为1066c6cce0dc6fdcad80e5bedbb6d323b3f9475e45e70061087baf3698e2fe09。三个公共方法在1795856267917715400全部通过且来源稳定，覆盖两图叠层/释放间隔/三层回中场、挑战卷轴减伤后真实入P4清理、共享六份本人Store逐式回执与受方原提案重试。汇总 `p3_stacks_result_20261128.json`。
- 妹妹硬失败/同提案重试/共享复起在完整八层独立诊断运行1795856460129538500通过，来源稳定。保留原60秒等待，神威首连接14.996秒、妹妹连接3.500秒完成，结束仅主线程存活，旧超时此次未复现。汇总 `shared_final_sister_current_result_20261128.json`。
- 当前主线程串行执行完整八层P1/P2/P4八项交叉回归，另两智能体准备限时防护逐式时序回归和阶段/离场生命周期审查。发布仍未执行。第七层辅助patch元数据需在当前运行结束后同步，业务文件SHA已正确登记。


- 第八层P1/P2/P4交叉回归八项中七项在1795856593585715500通过，P2单人重试观察器改为仅统计原_attack内写入后，1795857407468462600单项通过。原额外写入来源本次未复现，保留失败报告。汇总eighth_layer_cross_regression_20261128.json。
- 防护专项1795857962951409600通过只读差异定位P3-SHARED-STORE-001。真实共享五毒蝙蝠技能中，队员P3使用个人m.token创建基础local，shared stage_boundary按team.token清理后反复重建，next_bind_ms由193276525漂至193276625，导致源方Store提交后速度安装拒绝。第九层leizang_p3_shared_state_fix_20261128只改native_leizang_stacks.py，沿用P2的local_state/team.token初始化，manifest SHA c9b2a8f59fd85f2de7e4938e6d82581db899f59446470c2a85432c9ff737f684。
- 修复后1795858279908256900已通过真实蝙蝠施法段，随后测试固定一次轮询尚未观察到release，未记整项通过。主线程独立测试副本改为在固定impact时刻连续正常轮询直到真实封存，仍要求index为0且封存在护盾期限内。正在串行重跑防护及P2已预警变身跨P3两图生命周期。

- 第九层真实蝙蝠封存防护专项在1795858458265521000通过且source_stable，三式在护盾到期后实际处理仍按封存时刻吸收，气池从150000000依次降为107142857、64285714、21428571；第二式一次os.replace失败后复用同Incoming/StackRead/Store提案，三次成功写盘且回执各一次。汇总p3_defense_result_20261128.json准确限定单项，原整批普通生命周期夹具失败保留。
- 潜龙之深同批三式复起/保护与第九层共享六Store回执/失败重试在1795858673766808400全部通过且source_stable。首式复起至25%HP，后两式晚于3秒保护期处理仍按原封存时钟对保护，实际三份本人Store。汇总p3_qls_shared_result_20261128.json。
- 普通P2跨P3原夹具第一击32%、第二击实测25%后余43%未入P3。独立副本仅把普通初始纯报价改为36%，保留85处断言，挑战仍20%。两图生命周期在1795859318798101900通过且source_stable，旧P2状态清理、P3起点/叠层/首次释放/Portal与唯一回执均通过。汇总p2_p3_lifecycle_result_20261128.json。
- P2辅助tests.methods已同步实际清单，P3同步上层引用，业务字节未变。最终第七/八/九层manifest SHA分别6798382f2f1f7e1551fcc4510bbf27a031ee0f0c451a9f2d9c7074fc3af0f3be、dbd0c1e57404e1ccdc435faa908b236e4ff13e439943453b1cb8687df8655c39、c9b2a8f59fd85f2de7e4938e6d82581db899f59446470c2a85432c9ff737f684。九层发布准备计划通过，40目标、2582输入，preparation SHA9f37d914baf430ae762b73373df1171dc4f5f0cf3d94681939ce3bc935c2b162。正式发布验收正在执行，尚未部署。

- 首轮发布验收1795859423955391300各行为/职业wire/closure/freezer阶段通过，但6份生产依赖在验收期间发生其他任务增量，来源收尾失败，未部署该报告。基于最新生产重跑1795860110372542100完整passed/source_stable，包含阿筑1项资料+3项公共入口、76项wire复核、wire contract23行/69项及原freezer编译1339文件/封存1675来源。
- 雷藏九层候选已于deployment_1795860755475632200按原部署器安装，44文件状态applied_verified，每份原件在该部署目录before保留，包含40候选目标和4生成产物。最新其他任务生产增量已随发布验证保留。生产临时角色smoke待执行，客户端未启动，原F及实机表现待验，总717目标未完成。

- 实际生产smoke1795861087918218700四方法全部通过（两图P2、P3完整循环、挑战共享六Store/重试），真实角色访问0、生产写0，11核心模块从生产路径加载。整体source_stable=false，唯一native_partners.py并行更新，差异严格为伙伴装备导入后删除3行成就362记录。
- 最新共享窄复验1795861536220385600业务passed且source_stable=true，但旧wrapper误要求未选P2测试模块也被导入，收尾KeyError保留。修复选测检查后1795861638589498600业务及路径/44文件/临时Store检查通过，期间5份商城/礼包/御林宫依赖被其他任务更新，整体仍failed/source_stable=false。所有原报告保留，不把整体记为来源稳定。当前再次核对44部署文件SHA全部匹配。production_smoke_summary_20261128.json记录证据与并行变化，停止重复同一长回归，继续阿筑共享准入。


- 雷藏11条实现台账已由冻结builder生成并核对，validation_1795862298270085100确认717总数、仅11条status/evidence/remaining变化，其余706条完整不变。deployment_1795862352906264400原子安装builder和ledger且逐件SHA验证，原件保存before。当前partial305、tested_client_pending107、phase_pending305，总目标仍未完成。
- 阿筑共享准入普通11617/挑战11618首次失败因复用龙首山测试采样遗漏history_nonce/source_sequence。独立AzhuDungeonConnection从实际npc_scene_context取得历史标识、处理clear的None payload，保持TerrainBridge原验证。两图真实入场/唯一NPC/各自Store/完整socket发送回执在azhu_shared_admission_runner_20261128/leizang_combined_validation_1795862268714015700全部passed/source_stable=true。其余8项准入重试、退出和断线验收进行中，阿筑准入候选尚未部署。

- 阿筑准入旧10方法分两批passed/source_stable，但复起诊断发现原Longshou ConnectionOwner.dispatch调用ReplaySession.respond，未经过receive_frames/respond_received；它们证明原直接处理及socket交付，不能计作完整收包Actions验证。新增独立received夹具47b6b4055b7cfcd8d207d6f6e21295e3c21f241bc897f8d394e078adb7366bb5，旧测试来源保留。此前同刻位置与stop越过历史状态失败均保留，未为夹具放宽业务校验。
- AZHU-ADMISSION-001在1795863252278346800普通图真实收包路径复现且来源稳定。团长自然死亡五秒复起，新17点查询等待期间旧/新获取的旧目标均未拒绝，队员旧NPC leave为0；新初始化后总spawn2但leave仍0。Lorentz正独立修复，候选未部署。成员伤害第2版8文件已独立集成为azhu_shared_member_integrated_20261128，manifest b3575fa990461503247b898d3900fb191eac19f60a8c7bd4fc40eab6263761fb，首测采用真实received夹具。

- 阿筑复起修复两文件在成员伤害v2之后三方集成，manifest be6774da7046c01411d7fcea55428220e5eb01c627c601c79483b264c26ef102。两图真实received自然死亡/五秒复起在combat runner 1795863573944395800全部passed/source_stable。新17点等待期间原target及重新取target均拒绝，leave1/spawn1；就绪后leave1/spawn2，代次1→3，同instance/本人Store不变。候选未部署，失败重试补证待执行。
- 成员伤害v2两图首测1795863364561838200到达目标_prepare后，报目标动作不能早于实际成员报价，整体failed/source_stable。主线程正在只读采样两侧float时间与nanosecond边界以确认精度或排队顺序根因。原失败和cleanup异常保留。

- 成员伤害时钟诊断1795863696780347100确认source198895.85126220004与target198895.8512622均代表198895851262200纳秒。独立clock fix在seal_source捕获时归一至纳秒表示，manifest93cd67cb012b714e074f42319a17a99cdf4e191a2d88072b107dc371357234e0，保留严格先后比较。两图DEFAULT首测1795863883412093600通过。
- 成员8方法分三批通过且各报告source_stable。1795863999693833900两图source replace/source install fault共4方法通过，target replace收尾因夹具1.1秒只采一次产生1100ms历史缺口而失败；主线程独立测试副本改为总1.1秒期间连续采样且不pump，保留全部断言，两图target replace在1795864174730511800通过。原整批failed保留。汇总member_damage_result_20261128.json。当前真实received准入10方法正在新完整候选上重跑，阿筑尚未部署。

- 阿筑真实receive_frames/respond_received路径10准入/断线/退出/重复/Store失败方法在当前14层1795864363042909000全部passed/source_stable，已覆盖成员伤害与复起修复叠加，汇总admission_received_result_20261128.json。旧respond路径历史报告仍保留。当前生产差异只读核对发现career_session.py与native_dungeon_runtime.py有其他任务御林宫/商城/家园等增量，准备三方保留，尚未部署阿筑。

- 雷藏P2新增挑战雷·驱、挑战雷·聚、普通影·横带三公共方法在leizang_p2_form_runner_20261128/1795864577033180400全部passed/source_stable，每方法真实received技能入P2、自然预警两轮，首轮Portal匹配抗性实际600万伤害、次轮安全区零伤且唯一回执，原构造UUID随机种子为可复现隔离输入。几何/倍率保持LOCAL，客户端待验。汇总form_coverage_result_20261128.json。

- 阿筑候选完整14层的五项相邻兼容在1795864730640864600全部passed/source_stable，覆盖原龙首共享入场、全员死亡五秒复起、团长退出取消已付款成员阶段、雷藏挑战妹妹共享生命周期及P3共享六Store/失败重试，汇总compatibility_result_20261128.json。阿筑复起/脱战两图Store失败及17点初始化重试公共补证正在执行。

- 阿筑复起失败诊断1795865219067552500已确认EventRead.frame的秒数浮点误拒。事件200426.658171201与当前200426.65817120063均为200426658171201纳秒。新增独立azhu_event_clock_fix_20261128层在原位置历史纳秒精度比较since/last/now，manifest b220a797b2796f1c9306ef96891430fd5cfd5f73b8ef2d45c300307e4c2fa65a。原复起/脱战双Store失败两方法两图在1795865540172447900全部passed/source_stable，每例reset和initialize各两次尝试、generation1→2→3、leave1/spawn2。汇总reset_store_result_20261128.json。候选尚未部署，真实received的1纳秒越界拒绝回归正在执行。

- EventRead真实received纳秒边界回归1795865740916922800两图passed/source_stable，since-1ns、last-1ns和now+1ns均拒绝且frames/last_at不变。
- 郝厨子m0699/m0700/m0706/m0707六文件候选已集成，三图11305/11321/11496首测1795865839859664700中正确投食/重复、take-feed写盘重试、missed原期限三方法通过。伤害两方法确认职业modify_combatant及Runtime._npc各应用一次倍率，出现1.5→2.25和2→4。新增独立haochuzi_projection_fix_20261128层复用本Combatant的adapter_notes标记避免重复应用，manifest9c91f427b3de80a0dedfcccf3d88f719cae4c107a28192b31b374e14a76c16ec。两伤害方法在1795866074155008500三图全部passed/source_stable，五唯一方法汇总haochuzi_combined_runner_20261128/public_result_20261128.json。原failed报告保留，生产尚未部署，LOCAL食物/桌位/时序/倍率及客户端待验仍保留。

- 阿筑成员真实DEFAULT终杀两图首测1795866313757810300通过目标终杀/奖励、源replace失败阻塞超过next_stage、同提案重试及退役返回scene断言，随后夹具在成员0xd47前采样被TerrainBridge拒绝。独立terminal_return_ready副本仅在该过渡先采团长，成员由原complete_return发0xd47后采样，129处断言保留。两图1795866481628198400全部passed/source_stable，含原第二首领地形生成及重复请求/回执去重，汇总terminal_result_20261128.json。
- Bernoulli六文件cast后续层已三方集成azhu_shared_cast_integrated_20261128，manifest96a86ff838eee9d6fbb035cd5e8b2e58c111ee82cef6f6d467418d7cc60aa67e，保留source clock精度修复，逐行候选delta一致。两图各4项离渊/燕回/飞燕/归真公共方法正在串行执行，尚未部署。

- 阿筑cast首轮1795866836607900300中燕回两图通过，离渊/飞燕测试错误要求Actions消费的写盘OSError外抛，归真报价clone缺少原mirror标记。原失败保留，独立测试副本改用真实replace尝试与原提案观察。新增owner层2f3a5cd5222077450bc3e945a9a2dbccd77080556b125a35c9703c5e6cad3cf2后归真请求已accepted，首片HP未变化仍待诊断。初次执行曾遗漏test_longshou_party_combat依赖，已补登记，未把导入失败记作业务结果。
- 离渊后续窗口诊断确认队员实际发布18106001使团长旧EventRead的team状态变化。新增azhu_team_history_fix_20261128六文件层，manifest2a5ebda85dc23471b1b3fcbe11e048dbfddf45595989f951f788bf19f13190bd，沿Registry锁记录实际同小队发布/撤销，按原位置batch冻结历史并保留未知来源revision校验。两图离渊控制/原付款/写盘失败同提案在1795868070817549400全部passed/source_stable，汇总liyuan_control_result_20261128.json。真实队友免伤时序尚待专项，候选未部署。

- 飞燕专项1795868655786490100两图通过定力/失败同提案/成功仅一次/唯一付款等断言后，收尾窗口检查失败。诊断1795869201735805300确认团长HP49844被真实NPC伤害89724击杀，机制按player-death关闭。独立feiyan_surviving_owner测试入场前把团长临时HP设为1亿，保留全部38断言。两图1795869318503167000全部passed/source_stable，汇总feiyan_result_20261128.json。中间诊断1795868944021112100因首个角色构造超过原60秒失败，后一次构造27秒完成，原超时报告保留。
- 归真原团长加载点距首领2000cm，系数根11160201原最大射程870cm。独立range修正经真实at/received stop移到100cm后，1795869434609525300两图团长首片分别1094/1007，系数与实际HP匹配且成员按新HP重新报价；后续源安装后旧Store身份断言失败，正在定位该断言对应的安装时点，未记整项通过。
- 郝厨子完整发布1795868164567614100已通过资料、公共8方法、wire76、wire合同23行69项、closure与freezer（编译1347/来源1684），但原来源收尾发现四份家园模块并发变化，整体failed/source_stable=false，未部署。正在核对最新生产依赖以保留并行增量。

- 离渊History原测试1795869511894898700四项在移动同刻不同坐标处失败，独立副本移动前推进10ms；1795869641989993100四项真实保护零伤后因来源身份list与tuple比较失败，独立副本统一容器保留值断言。1795870339344360200普通离队/Store重试方法通过，封存4次花伤在离队后重试仍免伤，32次离队后新伤害正常；该整批其他方法失败，汇总liyuan_history_partial_result_20261128.json。
- 延迟来源诊断1795870547433409500确认成员t+2排入真实tick:liyuan共享job后blocked，队伍来源published_at停在t+2；团长t+4.4处理时，t+3.08的原花伤因1秒freshness拒绝而损5000，仍在source的4秒有效期内。已交独立源发布修复，不能把原数据中过期source仍留在Registry等同于仍有保护；真实来源筛选继续校验until/freshness/距离。
- 郝厨子第三轮发布1795869866909050400公共8/wire76/contract69/publication11/closure/freezer均通过，收尾gift_catalog/gift_pity_rules/housing_villa_auction并发变化导致整体failed。原三次报告保留。当前改为准备增量发布验收，复用只有引用来源SHA仍一致的已通过证据，最新实际入口和freeze重验，避免无条件重复全套；尚未部署。

- 归真finish边界独立测试bafba216234c673b84f4d1f42c1dcf51f51d583dcbece164ae2118acb58e52d5在1795870671732813100两图全部passed/source_stable。源finish返回时Store对象/磁盘/已付款状态保持原件，Entry/RNG按原proposal安装一次；后续同次pump正常Tick提交同内容Store新对象，调用栈已记录，磁盘字节不变。首片1094/1007、成员基于团长最新HP重报价、目标Store失败同提案、唯一源展示/付款/回执和后续历史均通过，汇总guizhen_result_20261128.json。

- 阿筑History层生命周期5项在1795870949736916600全部passed/source_stable，覆盖两图复起/脱战Store失败、队员二次准入的新退出令牌、团长退出失败成员保留、成员终杀源Store重试及下一首领。汇总history_lifecycle_result_20261128.json。尚未部署，完整4秒离渊来源刷新仍待修复复验。

- 郝厨子增量发布refresh2/1795871630776173800 passed/source_stable。复用第三轮实际wire76与contract69证据前逐件核验609份当前来源，实际重新执行两方法各三图及publication11、closure、freezer（编译1330/来源1667），保留新增家园三文件和礼盒增量。原报告failed保持原样。
- 原部署器部署计划发现原freezer封存的两份郝厨子测试支持文件未安装，已按验收原字节安装并记录test_support_1795871886803433200；初次暂存目录过长在生产写入前失败，改用短暂存路径完成。机制7目标+4生成产物由deployment_1795871917632384800安装，状态applied_verified。
- 生产smoke1795871930148187400三图正确取食/投食/重复全部passed/source_stable，自动绑定3次，真实角色访问0、生产写0，原客户端未启动。汇总haochuzi_production_smoke_20261128/production_result_20261128.json。四条台账安装进行中，LOCAL与多人/原F/实机剩余项保留。

- 离渊blocked来源刷新两文件已独立集成，manifest4be415700d8a07e33d5da5946b89a66c982aa98d8785a751429279dc000a4359，原1秒freshness/4秒until/400cm保留。首批1795872065878838800普通queued+两图完整4秒History全部passed/source_stable，各30次延迟保护零伤及4次到期实伤。1795872272499803600挑战queued单方法通过（12次blocked真实发布、0次源Store写入、一次到期清理），整批其余4方法在夹具团长距离1900>400处失败，整体failed保留。
- 主线程独立测试修正团长实际站位，1795872624973093400同刻旧/新坐标冲突保留。最新副本liyuan_source_real_tick只调整移动时间并按真实pending出现推进0.2秒采样，保留原身份/唯一回执/Store重试断言。正在串行两项普通prepared/deadline验收。

- 离渊刷新六专项已分批通过。1795872741105220700普通prepared写盘失败跨deadline同提案重试、未封存deadline撤销两项passed；1795872857730512100挑战对应两项+两图成员target replace+团长exit共5项passed；1795872958359267300两图离队后封存免伤重试2项passed。全部source_stable，失败原报告保留。汇总liyuan_source_refresh_result_20261128.json含逐方法证据，生产阿筑尚未部署。

- 郝厨子m0699/m0700/m0706/m0707四条台账已安装，installation_1795872301903844800/application.json保留发布/生产smoke及原失败证据，其他713条一致。雷藏P2 m0362/m0377/m0378追加三式证据，installation_1795872836333666100/application.json，状态保留；7份机制源码/资料匹配，公共接线5份差异登记，证据范围注明原14层隔离候选。两轮合计仅7条变化，其余710条一致。当前717条为partial309/tested_client_pending107/phase301。

- 八门公共runner首批1795873694859450300来源稳定，原护法24模板/地形/满HP及spawn写盘失败各三图两方法通过，余三方法共7个子例在原普通Boss攻击入口复现ShenwumenBamen缺少open_stage。整批failed/source_stable，正独立修复原机制契约。
- 阿筑最终发布准备已保留最新家园增量及郝厨子；首轮1795873903444686900在数据测试导入前因隔离视图缺static/dungeons/test_azhu_mechanics.py失败。新azhu_shared_release_execution_20261128显式加入该测试及build_azhu.py，21业务/closure目标字节未改，manifest5af386ab154ae6b64f0eab938b48913b81d6644698040f5f0ee93c9bf2875c19，2565输入计划通过，正式发布验收进行中。

- 阿筑发布执行1795874033188915400在8项公共入口初始化阶段失败，缺失static/yulingong/runtime.json和offline_world_mob_rules.json。新azhu_shared_release_inputs_20261128明确将已声明runtime_dependencies纳入实际隔离输入，21目标字节保持已审SHA。manifest4e36dae94e31d3a3f4b8376bdd0d0dfdc97d6cdfbc894b2d388b37f6e9dbe7ac，2567输入计划通过，1795874640491162600正在正式执行。
- 用户更新协作数量为两个智能体。Lorentz继续多人燕无运行时，Arendt继续苗天王六条。Bernoulli与Bacon停止新增工作并交接八门与阿筑台账，主线程承接集成、发布和串行验证。

- 阿筑1795874640491162600七阶段业务/发布检查均通过，资料1/公共8/wire76/contract69/publication11，freezer编译1373/来源1710。收尾三份家园来源housing_villa_auction、housing_villa_union、housing_villa_union_state并发变化，整体failed/source_stable=false，21部署目标无变化。新azhu_shared_release_refresh_20261128复用该轮wire76/contract69前核对615份当前引用，三份家园变化均不在其中；显式补齐3份已匹配SHA的audit当前引用输入。2586输入、21目标计划通过，manifest8b0c448e2f872c6ba6b7012f6eeeece0f9da089be4afd72c77aec85effaf657f，实际重跑资料1/公共8/publication11及closure/freezer。
- 八门open_stage修复在1795875050326291000后不再报缺接口，原护法、spawn replace重试、正确破门replace重试三方法三图passed。order的11305/11496和wrong的11305共3子例未推进，整体failed/source_stable=true。未把局部通过等同整批通过，后续需记录真实技能报价/phase再判因。

- 阿筑refresh/1795875214080435500再次完成全部所选业务8与publication/closure/freezer，但house_villa_union并发增量使收尾failed。改为refresh2只重跑资料1、成员DEFAULT1、publication11及原freezer，保留此前两轮8方法完整通过的原报告。1795875573216513000 passed/source_stable，编译1358/来源1695。wire当前引用规范化去重后实际613份（早前615含路径分隔符重复），全部SHA一致。
- 已按refresh2验收freeze与view_inputs原字节安装5份缺失阿筑测试支持，test_support_1795875711766753600/deployment.json applied_verified。紧接部署plan发现gift_cached_random_rules.py由其他任务更新，业务21目标尚未写。该模块不在613份wire引用中，当前商城奖励/绑定规则已检查。refresh3精确旧/新SHA登记、2586输入计划通过，manifest37523b791d7886834b9b66571c4d44b87c2464d654e63d703bf1ebbdee30bbd7。验证成功后同进程控制立即执行原部署plan及apply，以缩短并发变化窗口。

- 阿筑refresh3/1795875793014345300业务/publication/freezer通过后又遇housing_villa_union并发变化，整体failed。更换为已稳定业务证据+当前短发布验收，refresh4/1795875956093204700实际执行资料1/publication11/closure/freezer，613份wire当前引用及21候选/夹具SHA匹配，passed/source_stable，编译1303/来源1640。当前未重新导入的测试模块不纳入原freezer动态收集，数量减少按实际导入处理。此前资料/公共8/wire76/contract69完整运行报告和refresh2成员公共1稳定报告均保留。
- 原部署器先plan25文件，再deployment_1795876005200982200/deployment.json applied_verified，共21候选/closure+4生成产物。最终逐文件与原freeze一致。五份测试支持由此前test_support_1795875711766753600已安装。生产双角色smoke正在执行，未启动客户端。

- 阿筑生产smoke1795876024763575400三方法全部passed/source_stable，普通成员真实DEFAULT伤害、普通/挑战queued离渊4秒保护和到期撤销。三次双角色自动绑定，11核心模块从实际生产加载，临时目录已清理。阿筑8条台账证据更新已于post_release/installation_1795876239096614700/application.json安装，仅8条evidence/remaining改变，其余709条及状态计数一致，717/partial309/tested_client_pending107/phase301。多人燕无/花扇、共享金扇、原F、客户端仍待完成。
- 八门两方法独立观测1795876155895141700实际运行failed/source_stable，已交Arendt解析校准/实际会心及Store转换，业务修复open_stage仍未部署。苗天王三图5方法开始主线程串行实测。

- 最新用户要求恢复四个智能体协作。Arendt负责八门多人追加候选，Bernoulli准备当前八门发布，Bacon修苗天王事务观察器，Lorentz继续阿筑多人运行时与生命周期审查。主线程串行验证。八门非会心校准两方法已启动；阿筑多人27文件层在独立azhu_party_runtime_runner_20261128登记并通过plan，避免改变已有runner控制输入。

- 八门非会心纯报价校准1795876761208541700实际两方法三图passed/source_stable。合此前open_stage轮已通过3方法，五唯一方法证据汇总shenwumen_bamen_calibrated_runner_20261128/public_result_20261128.json；两轮有效业务来源完全一致，仅测试/runner变化。发布候选准备中。
- 阿筑多人27文件层首测1795876901862075500普通两方法failed/source_stable。均已到双人花璇与Store失败检查，测试误比较Connection.state包装与Entry.state，主线程独立副本修两处比较e360df44bbcb358309fa25cf5b14e73a9c352fe8fb25511f5b77f2a76983c2db。另两cleanup复现原断线pause把成员存档字段写成团长结构，交Lorentz独立生命周期追加修复。原报告保留。

- 苗天王事务观察器修订1795877595920206000实际3方法×3图passed/source_stable，补齐缠影行动门禁、预警封存点/期限重试、P4背面规避与正面击退重试。原飞刀/死亡两方法证据仍保留。普通35%阶段因既有模板原满血低于36万，沿已标注LOCAL；挑战360000来自资料。当前候选未部署，Bacon准备当前生产整合。
- 阿筑多人生命周期追加层9b0f13403c3540e90458aa444da846c747e659cc5ec33942fb832c916474ff2c已登记，修成员断线pause形状、成员死亡退出恢复、全场结束历史释放；轻量6检查通过，公共待跑。主线程四连接挑战验证已准备，未计通过。

- 八门当前生产完整发布验收1795877700059208700 passed/source_stable，实际资料/公共2/wire76/contract69/publication/closure/freezer（编译1357、来源1695）通过。原部署plan前gift_cached_random_rules.py发生并行增量，尚未话本写入。原报告保留passed，Bernoulli新refresh仅刷新该增量并复用精确当前来源一致的本轮证据。

- 阿筑多人生命周期层叠加后普通两方法1795877985928832300 passed/source_stable，32花伤记录，成员Store replace两次/安装一次，来源技能阶段后才继续花伤。挑战1795878231665040200三方法全部passed/source_stable，含真实4连接4点名4落点，每人6花tick，另挑战双人两重试方法。
- 生命周期1795878591993640200断线pause/团长退出释放readers通过，成员死亡退出在测试把hp_after元组比0处失败，整体failed/source_stable。独立副本改与已断言HP=0的本人Store.powers[0]完整比对，保留原业务断言。新同扇逐人伤害/易伤回归准备并开始串行。

## 续接：神武门八门安装与后续验证（2026-11-28）

- 新主线程01a222d0接续。已核对原最后报告1795878900934095800：阿筑成员死亡退出重试保存、同扇逐人命中与个人易伤到期两方法passed/source_stable。此结论属于未部署的阿筑多人候选，未计作客户端验收。
- 八门首次1795880531304915300在复制阶段因临时路径达到260字符失败，尚未执行业务或写生产。仅在发布适配器缩短临时前缀为`.ar-`，原根目录和名称校验同步保留，旧控制文件保存pathfix_before_20261128。
- 八门完整重验1795880639232093200完成资料1、公共2（三图）、wire76、contract69、publication11、closure/freezer，编译1358、封存1696。末尾gm_ui.js、housing_villa_transfer.py、native_yulingong.py、travel_state.py、yulingong_state.py并行变化，整体failed/source_stable=false，原报告未改写。
- 614份wire现行引用、三份八门目标和公共直接依赖与该轮实际执行SHA全部一致。适配器仅允许复用所有阶段成功且唯一失败在origin_source_verification的历史结果，仍逐件核对当前引用；旧控制保存source_refresh_before_20261128。短验1795881076286958100重新执行资料1/publication11/closure/freezer，passed/source_stable，编译1304、封存1642。
- 序列1795881072668706600已按原部署器安装deployment_1795881126491981800，三份八门目标与四份生成产物共7份applied_verified，原件保存该部署before。生产三图smoke已启动，暂未计通过。八门四条台账仍待smoke后更新。
- 苗天王当前七目标已重新三方合并并保留羽林宫/家园等现有增量，manifest e5dffbfd92bc89f0606dda7856ec4c7b25b0fc4dad147eb21a7d59153fde7348，部署plan前检查通过，正式发布验收待执行。三个原协作智能体分别继续阿筑多人发布与技能消耗/保护验证准备、苗天王smoke/台账、共享八门候选。总目标717条仍未完成。
- 八门生产smoke1795881198643941900两方法三图全部passed/source_stable，7核心模块直接从生产路径加载，三图原received顺序/重复、错门Store失败重试和公共复起均通过。installation_1795881297947855200已安装四条台账及生成器，副本生成器重建一致，其他713条完整不变。当前717条为partial313/tested_client_pending107/phase297。原两份XLSX/PDF文件现行SHA再次与sources.json逐件一致。苗天王完整发布序列已启动。
- 苗天王首轮1795881302374834800资料/五公共方法三图/wire76/contract69/publication11/closure/freezer全部成功，但末尾career_session.py、native_inventory_discard.py、native_yulingong.py、native_yulingong_team.py、test_yulingong_team_host.py并行更新，整体failed/source_stable=false。已确认career_session增量为丢弃物品新增羽林宫提交回调，原失败保留。
- 当前生产第二轮1795881609165823600完整passed/source_stable，编译1358、封存1697。序列1795881606115410200随即经原部署器安装deployment_1795881841170170900，七候选加四产物共11份applied_verified，原件在before。苗天王模块/资料、缠影行动门禁、飞刀、P4与场景存档接线已进入实际服务端。
- 苗天王生产smoke1795881891233109800三方法（三图缠影/三轮飞刀/P4）全部passed/source_stable，生产写0、真实角色访问0，临时目录已清理。六条台账正在绑定实际报告更新；队友解缠、原F、双首领独立生命周期和客户端效果仍未完成。阿筑五项技能消耗/离渊保护/归真伤害测试已由azhu_party_release_preparation_20261128/paid_cast.ps1启动，尚未计通过。
- 苗天王六条台账与生成器已由ledger_preparation_1795882073346178100验证并安装，application.json为applied_verified，七业务文件和发布→部署→三方法smoke证据绑定一致，其他711条完整不变。当前717条为partial319/tested_client_pending107/phase291；本轮八门+苗天王共10条由仅阶段映射推进为部分实现，客户端与多人剩余项保留。
- 阿筑技能五方法1795881999786772400实际failed/source_stable=true，均在ReceiverPairAssertions.assert_pair的receiver.ready断言失败，业务未开始。已交原实现者核对pair_ready在首次位置采样前就检查Receiver，而poll_initialize需要history.prepare_anchor；原冻结及失败报告保留，独立修订中。
- 共享八门独立候选manifest7284c7a47b464be112f6fc8b907a6633c5eff19c9661c3839ee1eb14553ec214，10文件、五方法十二场景，静态检查通过。主线程正执行双图共享准入/唯一护法与双成员交替破门前两方法；发布三方准备及苗天王队友解缠最小闭环由独立代理继续，生产尚无多人八门改动。
- 共享八门五方法十二场景在1795882201926220800（前2）与1795882390962854000（后3）均passed/source_stable，分别涵盖同实例唯一护法、双成员交替八门与重复、目标Store重试、错门全队死亡/复起、双方退队撤销。汇总shenwumen_bamen_party_public_result_20261129.json逐方法绑定原报告。生产smoke准备shenwumen_bamen_party_post_release_20261129已plan通过，正式多人安装待当前生产发布准备。
- 阿筑receiver_init独立夹具沿正常advance(.4)/flush(6)等待初始化，176条断言保留。普通离渊1795882568938170900 passed/source_stable；余四1795882667144783700挑战离渊passed，但两图归真报复制Entry不归属于ActionRead，普通4秒保护用例在原cast的last_result缺accepted，整批failed/source_stable保留。
- 主线程归真第一层azhu_party_paid_cast_owner_fix_20261129仅为clone登记既有_career_mirror_source=e。1795882989489049900原归属报错消失，继续在bind旧付款context时触发ActionRead端点不符，原失败/cleanup错误保留。第二层azhu_party_paid_cast_endpoint_fix_20261129在当前ActionRead存在时使用原action.context为重新产生的控制绑定当前端点，仍保留原消耗、数字报价与RNG，manifest fe1ab5eb6c7bae5a24b6e7a76d65cbbb7638ef49a757cea38e49458cef5fc05c，两图复验正在运行。Lorentz独立诊断4秒保护测试，生产阿筑多人尚未安装。

- 归真第二层1795883136476510700普通/挑战两方法均passed/source_stable。当前ActionRead端点重绑定与既有mirror归属标记保留付款/新HP重报价/同提案重试契约；失败报告均保留。修复仅在冻结候选，待并入阿筑多人发布。离渊4秒保护单方法已采用实际received排队完成夹具开始复验。

- 阿筑paid_cast_protection/1795883410177472600离渊真实received保护单方法passed/source_stable：排队请求只发一次，经正常位置采样与poll完成，第三秒免伤及四秒后实际伤害断言保留。归真两方法与此前离渊两图各一次消耗/重试证据一起补齐五专项；尚未将多人候选写入生产。

- 共享八门当前生产发布1795883581354129200资料1/公共10/wire76/contract69/publication11/closure/freezer全部通过，编译1379封存1718；末尾仅gift_cached_random_rules.py并行变化，整体failed/source_stable=false，部署目标无漂移，未安装。主线程代码检查另发现八门终杀后Runtime在shared_npc不为空时不推进下一首领，当前共享poll仅有阿筑收尾，已交Arendt独立复现并补修；未宣称已复现。先推进独立阿筑多人发布。

- 阿筑ready manifest710f74d9877e2e8054e77b1ad58406f6cc30cf61646b8ff72030d8d6b059e145的31目标生产before逐件未漂移，已启动sequence_1795884179842434600正式验收→plan→apply→生产smoke串行流程。八门共享暂缓安装至终杀收尾补验。苗天王共享救援12文件manifest a98202fcf85f41f8533facbfcd20ab2387331508cc10cdbe6d20cacf3aacdbe9已冻结，3方法两图待主线程实测，原F/LOCAL300厘米/双首领分离仍待。

- 阿筑多人正式release1795884182097890400完整passed/source_stable，资料1/公共8/wire76/contract69/publication11/closure/freezer，编译1389、来源1728。原序列部署plan因缺6份已冻结测试支持失败，业务尚未写；按同轮view_inputs/freeze逐件SHA补齐test_support_1795884908742431100，保留原failed序列。原部署器plan35后，deployment_1795884943884459900已applied_verified，31源码目标及4产物安装，原件备份保留，生产smoke正在执行。

- 阿筑实际生产smoke1795884970528388400三方法passed/source_stable：启用资料及普通/挑战真实received离渊各1，原Azhu与Receiver双角色自动绑定、各自临时Store、8核心模块均从生产导入，临时根已清理。台账8条证据更新准备中；原客户端、共享金扇和完整多人三舞仍待验。主线程已开始苗天王冻结救援runner三方法，避免阿筑安装后混用基线。

- 苗天王共享救援首测1795885046657643300整体failed/source_stable=true，三方法两图六子例均自然缠影受伤提交后在职业动作安装校验触发State patch write conflict ('travel','instance','casts')。已定位SharedHit.stage与原defence提案回执合并路径，交Bacon最小独立修复，保留原失败，救援未计通过或部署。

- 阿筑八条台账已由azhu_party_post_release/ledger_1795885279742996600/application.json安装applied_verified，只变m0357–m0360及m0372–m0375的evidence/remaining，其他709条及状态计数一致；仍717/partial319/client_pending107/phase291。原生成器副本重建通过，报告绑定实际发布/部署/生产smoke。共享金扇与完整多人三舞仍明确待验。

- 共享八门终杀缺陷已由原baseline1795885191681819300两图真实复现且来源稳定：8门complete，首领HP0、死亡奖励已提交，combat队列/active/outbox空且无pending phase，但index仍0、共享场次未退役，8秒后不推进。两文件completion修复已启动两方法四场景验证，原失败完整保留。

- 八门completion首版1795885408331145900实际两方法四子例failed/source_stable=true。共享场次已退役、owner双shared引用已清理，但等待index1时test_longshou_party_entry.DungeonConnection.sample拒绝地形采样。已交Arendt区分成员退出Travel夹具与业务错误，原冻结/失败不改，尚未安装。
- 苗天王receipt_fix1795885746594830700重复casts冲突已消失；距离/楼层/双被缠拒绝方法两图passed。正常救援两图仍bound、Store重试两图POST返回409非202，整批failed/source_stable=true；未进入重试注入的用例不计验证。交Bacon记录拒绝正文并修独立层。
- 主线程新增azhu_party_full_cycle_20261129，按已安装阿筑发布view_inputs列表封存当前生产依赖，2636物理输入plan通过。新观察器仅记录Hub.committed成功后的机关，不改业务状态；两图真实双角色连续三舞、个人命中唯一性、165秒下一轮及旧金扇/花生命周期实测进行中，未计通过。

- 阿筑完整周期1795886128558243800两图均在until_elapsed(110000)有界失败，source_stable=true。曾实际观察普通103220.00000599999/wave18仍活场，尚无失败瞬间的窗口/Action详情，不能将浮点边界解释计为根因。独立azhu_party_cycle_diagnostic_20261129仅增加失败现场记录，plan通过待跑；挑战逐扇离渊保护azhu_party_fan_defense_20261129也仅plan通过待跑。
- 八门travel_fixture独立修订先完成队员原返回加载再双连接采样，业务两文件字节未改，终杀/重复/满HP断言保留。主线程shenwumen_bamen_terminal_runner_20261129按原字节加入source Store终杀重试，共三方法六场景2625输入plan通过，实测已启动。当前生产整合completion_release manifest0bbf1db84be149640bbf7d38a76cf4b10d1484abcf6e2362334a8ae099ff00b8、11目标2570输入准备完成，仍待终杀专项和发布。

- 八门终杀专项1795887058383316900三方法六场景全部passed/source_stable：正常终杀、目标Store失败与源Store失败均结清后退役，奖励一次，团长原满HP第二首领生成，成员原Travel返回。全队共同进入下一首领仍未实现。completion_release序列1795887562333919700已启动11方法17场景正式发布验收，尚未确认部署。
- 苗天王边界诊断1795887474026509900两图failed/source_stable，实际HTTP409正文为“当前站位或时机不允许此机关操作”。团长先在回执:8被缠、成员后在:16被缠，原测试等待成员时施救者已经被缠，未触发Store重试注入。距离/楼层拒绝也须独立保证施救者未被缠，不能用提前命中的被缠门禁证明距离门禁；已交独立夹具修订。
- 阿筑新azhu_party_cycle_boundary_diagnostic_20261129仅补充失败现场start_ns、read.cursor、read.batch、boundary、原limit结果；测试SHA efe1b72794598a40e8bbabcbf8f4d006a9cb295e94a4c9393228a858d067e913，2636输入plan通过。静态算术已可构造110000前舍入零步长，但仍待真实失败现场，未修生产或认定根因。
- 八门正式release1795887565182450200前8项八门公共回归通过，后3项阿筑兼容回归在旧assert_pair要求成员document_mechanics为空处失败，实际已安装Receiver。整体failed，未到来源收尾阶段，尚未部署。Arendt独立刷新兼容夹具与发布准备，保留原失败和11业务目标字节。主线程已启动普通阿筑边界诊断。
- 主线程独立准备azhu_party_clock_step_fix_20261129，只把Hub.limit剩余时间纳秒舍入限到至少1，仍受原received右端限制；来源基于原整轮冻结快照。目标SHA efc1eff903e8f951cc57c821756378f4077a776717421f150cc518cb408471be，单文件、2636输入plan通过，尚无公共验证或生产写入；当前只针对算术可复现的零步长，实际停滞根因仍待诊断。
- 普通阿筑真实边界诊断1795888207746817400 failed/source_stable，现已确认零步长根因：elapsed=109999.99999999999/next_mark=110000，start_ns=cursor_ns=limited_ns=223514057573800，小于原boundary=223514077573806；batch和pending history均空、Actions.failure为空，成员同步等待hub.end_ns。现场及原报告SHA保存clock_step_fix/runtime_root_cause.json。候选原字节六项算术边界通过；普通完整三舞及下一轮公共复验已启动，未写生产。
- 阿筑clock_step_fix普通整轮1795888717628367000 passed/source_stable，实际运行655秒，机制推进至166830.00000999996ms：847个连续已提交窗口、122把唯一扇、3626个唯一逐人命中、19波；原三舞114扇、165秒下一轮8扇、旧金扇刷新、花到期、成员无私有首领均通过。证据normal_cycle_evidence.json，挑战难度及生产部署仍待。
- 八门receiver_release manifest3cd01379237e3f189b890bca850e8047d6fd2812f2c317359d9e0f9519d1cb88保持11业务目标原字节，仅两份兼容夹具和Receiver断言支持更新。2578输入/11方法17场景plan通过，主线程已启动run_release_sequence --apply。新版receiver_post_release的2方法生产smoke与4条台账准备完成且plan通过，等待实际部署记录。
- 八门receiver_release1795889446471355500实际运行546秒，8八门方法与2阿筑准入均ok，唯一source_store_retry在prepare_member_phase等待pending处失败，未到故障注入；整体failed，来源收尾尚未执行，未部署。旧helper循环只采样两人并pump成员，团长pump在等待循环后；已交独立修订正常推进团长历史，并要求先单方法实体短验再完整发布，保持原断言与11目标。主线程转跑clock_step_fix挑战整轮。

- 阿筑clock_step_fix挑战整轮1795890210148833800已passed/source_stable，与普通1795888717628367000共同完成两图双角色三舞及165秒下一轮。当前2569份非测试生产输入逐件与整轮来源一致（history只允许原件→已验单行修复）。独立clock_release manifest a964ab66aead5ae6902716d4a28c6aa4e0729369eb85c9d514c31c62ff9a8071，2638输入plan通过，sequence1795890991792007000正式验收→部署已启动，尚未确认安装。四方法生产smoke准备完成；八条台账preview1795891003202968500验证只变evidence/remaining，709条及计数保持不变。
- 阿筑时钟正式release1795890995372094900 passed/source_stable，原资料、两图准入、wire76、contract69、publication/closure/freezer全部通过；deployment1795891180355341600已applied_verified，history单行修复、原声明及四生成产物共6份完成核验。实际生产smoke1795891194353748100四方法passed/source_stable，含故障现场1ns边界、资料及两图离渊原消耗/目标Store重试；临时角色，未运行客户端。clock_post_release/ledger1795891253410830900安装八条证据/remaining，其余709条、状态计数和goal_complete=false保持。八门receiver_source_retry独立短测已由主线程启动，尚未计通过。
- 八门receiver_source_retry短测1795891254565133100 passed/source_stable，27.893秒：夹具仅补团长原poll，原83条断言保留，源Store失败仍保持目标只结算一次并阻塞后续团长动作。全批八门当前生产发布准备中，尚未安装。苗天王rescue_terminal_runner七方法中的recipient_replace_retry最短两图用例已开始串行实测。
- 苗天王rescue_terminal_runner的recipient_replace_retry1795891352843573400两图passed/source_stable，58.518秒。余六1795891477490230500整体failed/source_stable：死亡施救者、距离/楼层/双缠拒绝、三项终杀/存档时序五方法通过；唯一双向救援在第二次wait_bound(团长)36秒超时，两图均如此，未到反向施救，交独立定位且保留原断言。
- 八门receiver_clock_release manifest645ac88801271b3d7aab4851f7f816ee6adfcff4c0a9c82182e819992d7d0591，11候选与前轮字节完全一致，2584输入/11方法17场景plan通过；只把阿筑三兼容方法移前并使用已短验的owner pump夹具，当前生产history与时钟产物逐件绑定。主线程已启动正式验收→部署序列，尚未确认安装。阿筑fan_defense_current独立runner按2568非测试当前输入对齐已装history和四产物，2637输入plan通过，公共待跑。
- 八门release1795891779469819100完整passed/source_stable，11公共方法553.404秒全部通过、共17场景；资料/wire76/contract69/publication/closure/freezer齐。sequence1795891776457495000已安装deployment1795892486052967100，11业务+4产物共15份applied_verified，原件备份保留。两图错门/复起及终杀源Store重试的实际生产smoke正在跑；全队共同续关仍未实现。
- 苗天王反向救援真实轨迹显示两人仅27厘米，NPC移动后队员再次成为最近目标，serial24仍点名队员；独立reverse_rescue_fixture_fix只用原移动请求先把施救者移远并校验selected，保留23条原断言/36秒上界，2630输入plan通过。阿筑fan_defense_bamen已逐SHA叠加实际安装八门15目标（含新模块）与时钟，2638输入plan通过，测试尚未运行。
- 八门实际生产smoke1795892537518933700两方法四场景passed/source_stable，包含终杀成员源Store失败等待及错门全队失败/复起；临时角色，生产写0。receiver_clock_post_release/ledger_preparation/install1795892732064879800已applied_verified，仅m0694/m0695/m0701/m0702的evidence/remaining更新，其他713条和717总计数一致。苗天王三方稿43前置来源校验全true，反向救援短测已启动。
- 苗天王reverse_rescue_fixture_fix/1795892732956807700两图双向救援完整passed/source_stable。与combined原两轮分方法证据合计七唯一方法、14场景通过，旧失败保留；当前三方合并版仍需正式发布。主线程已启动fan_defense_bamen挑战双角色逐扇离渊保护验证。
- 阿筑fan_defense_bamen/1795892847809177300 passed/source_stable：当前已装八门+时钟的实体快照中，挑战双角色原received离渊仅一次消耗；各自首扇原15000伤害被免疫且不叠层，到期后各自下一扇恢复伤害/易伤1层，四逐人回执唯一。此为隔离实体公共验证，未计客户端验收，阿筑台账仍待追加此证据。苗天王正式release准备manifest f842e0337e3a77e4042d4897a8c62169f88c9d9877812044fe8a49afb27eba5b，2570输入/12方法22场景plan通过，主已启动实际validate --run，待成功后原部署plan/apply。
- 苗天王共享release1795893149859596200完整passed/source_stable，12公共方法22场景539.412秒全部通过，wire76/contract69/publication/closure/freezer通过，编译1384、来源1723。原部署器plan后deployment1795893855900754000已applied_verified，12目标（travel_state原字节）及4产物已安装。生产smoke三方法两图已启动，尚未计通过或更新六条台账；客户端、普通11321共享和双首领分离仍待。
- 苗天王生产smoke1795893868878717800三方法两图passed/source_stable，双向解缠、受方Store失败重试、待提交救援先于终杀通过；业务从实际生产导入，生产写0、真实角色访问0、临时目录已清理。ledger_preparation1795894056181051100/application.json已applied_verified，仅六条evidence/remaining变化，其余711条及717计数保持，goal_complete=false。主线程已启动gold_clock_deployed_runner的旧版退出前未落盘拾取复现，尚未计作已复现。
- 阿筑fan_post_release/ledger1795894284483050500已applied_verified，仅m0372/m0373的evidence/remaining更新，715条不变并保留苗天王六条新证据，计数和goal_complete不变。金扇clock_deployed baseline1795894084042717300在preflight因15份生产来源已被八门/苗天王安装更新而failed，未执行方法。独立clock_snapshot_runner从两次部署before逐件原SHA恢复15输入，baseline/fixed原文件内容哈希清单保持、只combat退出逻辑不同；baseline1795894192493215000正在运行。另all_tests独立runner合并11个原方法，只新增原exit_store测试模块，2547输入plan通过，尚未执行。
- 金扇clock_snapshot旧版1795894192493215000与退出修复版1795894470517408300均failed/source_stable：已到目标Store受阻后leave_through_portal，8秒仍留原实例；cleanup均报共享阿筑原机关代次已撤销。不能据此认定静态preclose缺陷已被准确复现或修好。独立exit_diagnostic仅在退出finally记录Portal结果/队列、Store退出状态和预约状态，原82条断言不变，业务字节不变，主线程已启动该诊断。
- 金扇exit_diagnostic1795894748086402100 failed/source_stable，现场明确退出指令一直queued、Portal队列未取出、Store.pending=None，gold job=prepared、Actions无failure。源码确认Coordinator.iter_replies在shared_npc.blocked提前返回，未到已有_iter_replies的leave_only。独立exit_poll_fix仅新增待共享金扇时本人Portal退出优先入口，保留原experience/world/fashion门禁及Store/preclose，career SHA b11e6a18e3b1e0135181b7a8fd7d74fb1d41ba22e9f41fbfdf01fa5eeb536608，主线程正在实测。
- 八门second_boss_installed_miao候选manifest e8667b89b91cdb8a4bd9221bea16aabf89c34cfd63ad6f88fbd32e354ed1d5c1已交付，三方法六场景2622输入plan通过，公共未跑；范围为全队第二首领及真实攻击/双方Store重试，成员投喂与共同第三首领仍待。苗天王11321共享候选e27b92f6d8e9234e504cdd7769a09d76b20e73e13213510bd1a6cc85afdef1d2仅plan，原资源为单人图，LOCAL多人扩展不作为当前文档修复发布。改继续核对11305/11496双首领生命周期。gold_release_current manifest872a446904e288e84e7906971bbad7063f8f15229a312fe50179fffa92c18080仅准备，尚未包含本轮poll修复，保持pending。
- 金扇poll_fix首测1795895050492139100在Encounter初始化尚无combat_active处failed/source_stable；独立poll_bound_fix为外层补member.combat已建立前置，career SHA328648419b98acd409b821a60e65f3579ce6706ad58751490580ade84adf4fb8。其1795895188147347000第一退出方法passed/source_stable：目标Store未提交时成员退出成功、取消旧拾取、地面金扇保留、owner继续且无Actions.failure。主已启动同career+旧preclose对照，以确认提交后旧事务处理；业务尚未部署。
- 金扇同career+旧preclose对照1795895441685783800 failed/source_stable：退出指令已取出且Store.instance=None/pending instance_exit，旧preclose仍访问旧机关，Portal rejected NoneType，之后scheduler再次报错。组合修复的第一方法已通过，五份对照汇总exit_evidence/findings.json。追加1795895696969678600四方法整体passed/source_stable：退出Store失败保留预约直到新退出提交、已领取未安装token退出取消、已投掷成员退出后单次500000到达、owner退出释放预约/历史。共5退出方法已验，尚未部署。release_poll_current manifest95e8b5c830a2b1a472705d5636bbed2f9a4b2fbedef6ddda6a1b5e7ab5d2e990的14目标/14方法17场景当前生产plan已通过；余6金扇方法将直接纳入该正式发布实测。主先启动八门second_boss_installed_miao三方法六场景，暂不安装其候选以保持金扇before。
- 八门second_boss_installed_miao/1795896526363633700三方法六场景完整passed/source_stable：原交替八门、终杀奖励一次、同实例双方原满HP第二首领、death/leave/spawn顺序、双方实际攻击/去重以及目标与源Store重试通过。当前只验候选，尚未生产部署。金扇release_poll_current完整14方法17场景正式验收已启动，输出独立formal_release_run_1.log，等待actual_release_pointer.json完成结果；无提前部署。

- 续接核对金扇正式release1795896999678029800仍在运行（session69167），现有日志包含团长普通拾投、普通/挑战成员双方Store失败重试，以及成员拾取/投掷后退出、团长退出的诊断记录，整批尚未出最终结果。全部已复制production输入及14目标before当前SHA无变化。post_release工具bf7ac9d21cdf0683763d6c0bb4c4449bc81f33cd9d76ed254b5da68d6511ad81已审查，其三方法实际生产smoke和八行证据安装仍待正式发布成功。
- 主线程新建juezhi_xianhe_audit_20261129，只采证m0382–m0384：核对原XLSX/PDF SHA，保留19份完整NPC、188摆点、原INSTANCE.13234客户端提示；从当前TableBin完整解析JZX SkillLogical549行及BuffLogical223行载体内79个完整QS表达式。manifest ac1b54db8a6b6543e9ca09433426c782cc4f2a08e32f5b52d311c20ffdc74956。原235720直接生成陷阱20252260；原保护众人/傀儡死亡任务失败与文档清傀儡表述存在待查歧义，已询问用户规则优先级，尚未得到答案。网页检索没有可核对正文，搜索连接器启动失败，不列作证据；无运行时/台账改动。
- 主审shenwumen_haochuzi_shared_feed_20261129的8目标投喂候选，发现等待个人Store时Member.blocked/poll提前返回可能同样挡住Portal退出；仅静态发现、未宣称复现。已交Arendt在独立追加层处理目标提交前/后成员退出及owner退出并准备公共方法，原冻结稿保持。Bacon继续苗天王原AI/保护链，Lorentz继续阿筑原F调查与离渊+QLS窗口验证准备。长测仍由主线程串行。
- 金扇正式release1795896999678029800已结束，14公共方法13通过、1失败；唯一争抢方法在第三名同门派临时角色入场时被原人数限制拒绝，尚未执行争抢。原整批failed保留，后续wire/contract/publication/closure/freezer没有执行，携入旧产物不可计作本轮证据。formal_evidence/source_audit1795899320869149300独立结束后审计确认2595原复制输入和14部署before均未变，审计SHA669f02e39d7b2356bfbee4f6d56a09f62b2eff5610207655c7c05276f73a69f3；此审计不改写原报告缺少source_stable收尾的事实。Lorentz准备独立第三角色职业修订、争抢单方法runner及新发布绑定，14业务目标保持。
- 郝厨子shared_feed/1795899244273961100四方法八场景已由主线程启动（session17883）；plan核对2624输入无变化，截至本条仍在运行，未计通过。候选包含成员独立携带、正确/错误投喂、双方Store重试与请求边界，未部署；退出追加层另行准备。
- 仙鹤村独立juezhi_xianhe_buff_rows_20261129复用已核验stBuff字段序，完整解析223行，79个表达式的偏移/SHA/内容与旧扫描一致，223个ID/Group与原运行时资源索引一致，表尾完整。buff_logical.json SHA643091b595c63e41755a024b2302d414824c1c80674c1909fdcddac196d7bd92。36591说明为首领爆发导致傀儡无法抵挡，行为ID36591，仍缺原触发事件；未以此裁定m0384的60秒或消灭对象。旧来源目录不变，无生产/台账/客户端变化。
- 郝厨子shared_feed/1795899244273961100已完成，四方法八场景全部passed/source_stable，双方Store重试、独立携带/正确错误投喂、距离/对象/过轮拒绝通过，changed_origins与unproven_loaded_modules均空，临时根已清理。金扇contention_fixture_fix单方法2600输入plan匹配，第三角色仅改career=2，82断言及14业务字节保持；主线程已启动session72161。投喂退出追加层4文件/4方法已静态审查，修前与修后公共验证仍待。
- 金扇contention_fixture_fix/1795899879063935800已passed/source_stable，第三职业夹具恢复合法准入后原争抢完整通过，14业务字节未改。新release_resume manifest7e90f188b4330c26efa410b4fbbe2a1597b35108e7120cbdc91b3d06472cf1c3的2615输入plan通过，13旧成功方法按原输出与补充来源审计复用，争抢和原资料/wire76/contract69/publication/closure/freezer本轮实跑。主线程已启动正式验收→原部署plan/apply串行序列（session51838），尚未确认安装。
- 金扇release_resume/1795900232417513800完整七阶段passed/source_stable，争抢本轮240.205秒通过、13旧方法按封存证据复用，原wire76/contract69/publication/closure/freezer均完成。但sequence1795900231482617500在deploy_plan失败、未写生产：freeze引用poll_current/tests下新增争抢测试别名，该实际路径不存在。主独立release_resume_pathfix仅将新增fixture relative改为实际来源路径、suite读取声明文件各自父目录，并在plan前核对所有测试实体路径；14业务与全部断言不变。manifest b00d3cad0e76011111dd9561d1957ca2f532534e72f7decb1d34c5fb60fba969，2616输入plan和静态检查通过，正式序列已重新启动。原通过报告及失败部署日志均保留，不往旧冻结目录写别名。
- 仙鹤村字段/行为/AI来源包manifest753740c0ca3abefa356598d4a016459bb889a0fe23b5d1c1fb4694915573743d已冻结，保留223增益行、79表达式、四完整行为与七AI XML；36504仍缺FadeInEffect结构。独立current_ai/current_ai_equivalence.json SHA d1a57758b98f2af353997a6feac517aad4a66570bbe47e99a7c7224c01e33334确认当前TableBin的JZX原AI表除BOM外与保留表逐字一致，七个选定AI完整块全部匹配；数字条件语义和原事件链仍待，不改m0384争议行为。

- 金扇pathfix正式release1795900864789334800完整七阶段passed/source_stable，changed_origins和changed_deployment_targets均空，争抢本轮实跑/原13成功方法证据复用、wire76/contract69/publication11/closure/freezer全部通过。sequence1795900863874897900经原plan/apply成功安装deployment1795901253471497900，14业务及4产物共18份applied_verified、pending=null，原件备份保留。三方法实际生产smoke已由主线程启动（session78692），尚未计通过；客户端与八条台账更新仍待。

- 仙鹤村独立fade_behavior来源包已完整解出36504‘老2-神刀强化buff’及后一行36505，核对两行边界。补齐原FadeInEffect、QSColorb四字节颜色和ScaleModel反射字段，代码片段与历史来源SHA保留；fade_behavior.json SHA4429fbf6e031b8a8d68cc31f6ec8e9f211e57d6c049c1625ed6b67a538f25cc3。持续段HoldOut/LockDir与约0.24模型缩放启用，FadeInEffect本身mEnable=0；不能据此裁定60秒服务器事件。原冻结目录、生产、台账均未改。

- 金扇实际生产smoke1795901272625485800三方法全部passed/source_stable：团长拾投、普通和挑战成员双方Store失败同提案重试通过，11核心模块直接从生产导入，生产写0、真实角色访问0，临时根已清理。ledger1795901885842573100已applied_verified，仅八条evidence/remaining更新，其他709条及319/107/291计数保持，goal_complete=false。退出current_gold/g1795901312384107000逐SHA绑定该实际18目标，主已启动baseline首方法（session96531），暂未宣称缺陷复现。

- 投喂退出current_gold baseline1795901898065882900已failed/source_stable，两图均在目标Store受控失败后等待Portal退出executed有界失败，确认为退出阻塞复现；changed_origins/unproven_loaded_modules均空，143.377秒一方法两场景，原报告保留。主已启动同冻结输入修复版四方法八场景，尚未计通过。

- 投喂退出fixed1795902082597629600最终failed/source_stable，第一/第三方法双图通过，第二/第四各仅普通在assert_retired145行要求combat_active=None失败，现场已是新的NPC incoming，旧food active_request/reservation均释放且退出/食物回执断言已过。独立observer_fix/r2将None断言移至原finish_mechanic返回且registry锁内，另核对旧预约身份及仅释放一次，69→74断言，业务字节不变；manifest fe27fa1942e39c0a4fced5ef8088b1e75edf476897942d7a590a736e53c61810、2626输入plan通过。主已启动两失败方法重验session87101，旧失败报告保留。

- 仙鹤村trap_chain.json SHA0789de3006ff3bc1487d735f18dcbf0e938d486f7f0106d434c3e3894be539ce完整采证36555/36556/235720/235722/235723五行为及下一行边界，补ShowAttackArea/Damage/TimeStretch/HitUp反射。已证36555学习并显示235720→生成20252260；235721条件调用235722→235723。36556逻辑回调全空、只有范围特效，陷阱自动触发235721的服务器入口仍未知，不能用出生Buff名称代替已恢复事件链。原文档三个陷阱/三波未据此实现，生产与台账不变。

- 投喂退出observer_fix/r2/1795902647715996500两方法双图全部passed/source_stable，报告SHA8cd3ba7677014d8ae9fdb06f9cc22b485207d43d6303b3a70780f8376d81083f，changed_origins/physical/unproven均空、临时根已清理。public_exit_evidence.json逐方法绑定本轮第2/4与旧fixed第1/3，共四唯一方法；旧整批failed和baseline复现均保留。2625声明输入仅测试观察器一项不同，业务字节不变。发布准备继续；主线程已启动阿筑paid_ward_qls_gold_runner两图组合session33965，尚未计通过。

- 阿筑paid_ward_qls_gold_runner/1795902989924941300两方法双图passed/source_stable，报告SHA6f6b408129cb5495974bd1c1e45a67ff3da7b18bb82a014bb0e4768171d992fc；真实received付费蝙蝠盾、65秒首波、QLS复起及同窗口保护/Store同提案重试通过，来源变化/unproven均空，临时根已清理。未计客户端验收。

- 神武门feeding_exit_observer_release/final_r2 manifest639a6dd79d5adb97cf799b8187001093fdeef53f62057b46d56fdc3db003ad55已主审，10目标before及候选SHA未漂移，plan2610输入/21公共方法34场景ready。sequence1795903205054422500的完整验收→原plan/apply由session82850执行，当前公共测试中，未宣称安装。共同第三首领独立准备已交Arendt。

- 仙鹤村rule_comparison/comparison.json SHA263ff05e3a83a6d8b1dfbcb4350231eee721e2e07d1bfdbe8fae9e63fc972d0b核对用户m0384、本地保护友方/死亡失败提示及原强化技能。新实际读取游民星空2022-02-08、标注来源官网的攻略正文：半血喝药的主体为感染体首领，玩家需60秒内击败首领以保护傀儡；不是玩家清除傀儡。未取得官网原页，转载来源边界保留。已向用户请求此差异的规则选择，其他修复继续；原文档、台账及运行时未改。

- 独立camera_curve来源包补Camera29根字段/嵌套结构、shock_new两float及Curve十字段；235528完整行及下一边界通过，235534在322083明确缺Disappear，未猜测长度。behaviors.json SHA844a8c94cbe7a6cdf45c77fb2d485b59627f4a99355c79614f39896ade2aac2d；仍为历史反射+当前封存表的静态证据。

- 仙鹤村Disappear独立来源包`juezhi_xianhe_disappear_20261129`已补十一字段，235534完整行及下一行边界322511通过；behavior.json SHAbada40757b15a94f1b9b711dcb22f5c53a4d46a8da92aa19fc7d50505a0ae0be，manifest SHAa9ed14850286e6046363c6863e8932f1819d53421f56c076037d320942897f6c。已确认Curve高度3000/约0.568秒与Disappear约0.335秒配置；这仅证明原出生动作/可见性配置，不证明喝药或服务器销毁链。旧Camera/Curve报告保留，生产及台账不变。

- 阿筑QLS逐断言汇总`azhu_paid_ward_qls_evidence_20261129/evidence.json`已交付，主线程核对原报告/测试SHA及两方法passed一致。同刻实际来源为fan、三次后续保护；花伤同窗组合不在本次证据范围。

- 阿筑35324原行来源包`azhu_35324_original_rows_20261129`已交付：35324九回调为空，对应35219弹幕表现；35322 PersistFunc LearnSkill(233351)，行为动态显示该技能，233351要求35322并引用234511。原地面拾取授予、施放生成NPC及物理F映射仍缺。当前Buff/Skill完整表与四目标行为行边界已解析；NPC出生为历史展开包来源，AI已核对当前SFC。主线程已核验42件产物SHA，manifest1022b0871d309c68db907609edf61ccf25e32a53092b5cf7947c1a3f076fa38d。未写生产或台账。

- 独立客户端入场采证脚本`client_entry_verification/run_client_entry.py`已准备，默认plan检查通过，`--prepare-only`实际创建隔离角色，报告`dungeon_client_qa/1795904646469944000/client_entry_result.json`为prepared_not_run。脚本沿原Portal排队请求与offline启动器，单独记录真实0xd47加载回执；画面和机制仍待实际观察。正式长测期间未启动客户端。

- 神武门formal release1795903207819996900已七阶段passed/source_stable，报告SHA10fb08ee5f0f435ee2570026e79d0dfd1209b605f97aa3c97cc4ec03394552e2；公共21方法34场景、wire76、contract69、publication11、编译1399、封存1738，changed_origins/targets均空。原sequence1795903205054422500在deploy_apply备份长路径失败，production_written=false、applied=[]；该失败保留。新`deployment_resume_20261129/deploy_feeding.py`只缩短原部署器REVIEW，原候选/适配器/清单SHA、覆盖前状态、冻结来源及回滚校验全部保留。plan14通过后deployment1795910162030595300已applied_verified。四方法生产smoke由session40192执行，尚未更新四条台账。

- 第三首领单文件候选`shenwumen_third_boss_final_r2_20261129`已冻结，manifest0bbece6f508f0763ae3230c889a23d1bb9c58afe364c8b7fc26903fbc2919ea3，主线程核对15个交付引用SHA一致。原入口优先走苗天王available/admit，无需添加空八门防御。原3方法6场景待公共实测；独立新增苗天王终杀收尾验证与实际部署刷新准备中，尚未安装。

- 用户明确选择仙鹤村“采用保护傀儡、限时击败首领（推荐）”。答复保存`juezhi_xianhe_rule_comparison_20261129/user_decision.json`，m0384/m0395采用首领50%喝药后60秒内击败以保护友方，超时由首领毁灭傀儡、营地失败。原XLSX/PDF和历史comparison未改写；原服务器事件/技能映射未据此宣称恢复。独立营地候选已交代理准备。

- 神武门生产smoke1795910176232281700四方法双图8场景全部passed/source_stable，625.917秒，报告SHA1b6c741104897ceee447588b6c96bc0405fb02110d4e9fe8119d5801d69a5210。14核心模块实际生产加载，8次共享投喂绑定，生产写0/真实角色访问0、临时根清理。四条台账ledger_runs/1795910832354572100/application.json已applied_verified，仅m0699/m0700/m0706/m0707证据与剩余说明改变，其他713条及319/107/291计数保持。

- 第三首领刷新发布r_8eb3435751已主审单文件差量、完整终杀102断言/Store夹具及发布部署器，18份控制SHA一致，manifest f56dcfbd22b6a91fc3c62dcfe214dd16b984446b69339702e7ad93ac970b25f9。直接启动正式8方法16场景序列session6088，避免重复独立3方法入场；正式公共/发布/部署尚未计通过。

- 客户端窗口工具list_apps两次返回native pipe unavailable/os error2；按技能重建JS会话后一次仍同错，已停止窗口操作。本轮未启动客户端，不能记画面验收；独立入场脚本仍可后续串行采集协议回执。

- 第三首领正式release1795910849964239200失败于公共阶段：8方法中新增3方法双图6子例失败、5兼容方法ok，后续wire/freezer及部署未执行。none/source等待第二首领后index==2失败；target在Runtime._commit规范化移除haochuzi后夹具旧提案快照不一致。原failed保留，无source_stable字段。代理独立诊断包已移至Store._commit观察并保留102+49断言，补审2585源/3解码/5before一致，但旧物理收尾与加载清单缺失仍明确保留。session49384正在单方法双图真实诊断。

- 客户端入场尝试dungeon_client_qa/1795921116448407700在原offline启动前管理员令牌检查失败，native_loaded=false/visual_observed=false，store_paths为空、10输入source_changes为空；未启动游戏。GUI工具native pipe故障之外，当前另有明确Administrator token required阻碍。

- 阿筑原F来源包63件SHA主核验一致。REA成功打开当前PE SHAe551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063，但GeneSlotUI搜索因IDA上游fetch failed失败，未获得搜索证据；连接结果保存azhu_f_rea_followup_20261129，随后close_binary成功。未改REA或客户端配置。

- 第三首领diagnostic/1795921226466016700已failed/source_stable，来源/物理输入变化及未证加载均空、临时根清理。两图真实链为finish_owner_after next_boss_pending=true → accepted调用broadcast后false → Runtime._poll_replies第2182行返回，仍index1，确认广播清标志。progress_fix只添加new_round条件，11控制SHA主核对一致；主已启动正常接续单方法双图session52120，未计通过。第二首领目标提案在Runtime规范化前封存仍有独立静态契约缺陷，另层修订准备中。
- 仙鹤村营地首轮1795921500191024000在copy阶段WinError206长路径失败，测试未执行，source_stable且临时根清理。独立juezhi_xianhe_runner_shortroot_20261129仅把临时根与清理约束由PREP改GAME，2549输入、全部9业务目标与4方法原字节保持；manifest5190289c62869705d054425147ec0f6121ecffddd98899d19c2cc3a66ec1684c，plan已ready/changed空。待串行截止单方法，原失败保留；六条台账仍phase_mapped_mechanic_pending。

- 第三首领progress_fix/1795921529903783600单方法双图完整passed/source_stable，普通和挑战均接续原满血第三首领、双方攻击、终杀共享收尾、三奖励各一次，原102断言通过；changed_origins/physical/unproven为空、临时根清理。target_retry_fix仅在第二首领目标提案封存前调用原stage_boundary，manifest d56298e0d172ba693befe4ff39511fafe506df23fdcaf58c239db6351d8d5470，主已审并启动target+source两方法四场景session93394，尚未安装。
- 仙鹤村shortroot/1795922216784592400两图在初始化Runtime._commit缺native_haochuzi_shared模块，failed/source_stable，尚未触及截止机制。独立dependencies层补原生产模块，但plan发现家园三模块并发变化。新runner_snapshot将2516运行输入按原SHA绑定冻结实体（2515复用现有快照、1新增同字节快照），保留生产并发变化，全部9业务和测试内容未改。manifest94333d8ce19c1c4217237a397dbada4fd8a871b532e1c23cb970f3c024e6cd23，2550输入plan通过，等当前长测后串行运行。

- target_retry_fix/1795922334243912000仍运行，target方法普通/挑战均已在第三首领首击hit_fault.assert_complete失败，具体是Store两次proposed对象身份不同（fixture209行）；第二首领目标终杀重试及接续已通过该用例前序断言。source方法继续运行，整体来源收尾尚未执行。已交独立修复第三首领共享目标重试保留提案，不删除同对象/内容断言，不发布当前失败候选。

- 第三首领target_retry_fix/1795922334243912000最终failed/source_stable；source方法双图完整passed、target双图同对象断言失败，来源/物理/unproven空、临时根清理。新miao_target_retry_fix在通用共享目标分支仅为苗天王封存首次规范化draft/content/RNG，13交付SHA主核验一致，候选7411c399849e0ef71bdec75f7bf812c7b4e1e9bcc73723c771ed3c2ce5e545c2。主已启动默认target双图session33714；原102+49断言保持，尚未计通过或安装。
- 仙鹤村snapshot/1795922961852379400在preflight因Runtime生产before变化止步，未执行测试。当前增量仅NPC来袭玩家死亡时prepare_hunyuan_failure三行；主已核对对应模块与原快照同SHA。独立runtime_merge精确三方保留新增逻辑及原仙鹤村差量，Runtime SHA44b2360c0d48fdd10f5d9a1a42935165d4615878fa291c9a648d9bf897f12aff，manifest9658e4af0c74fee628b4c07b5d5342837604d91c004bd46a6e31a5e27005faa1，2550输入plan通过，待串行公共验证。

- 第三首领miao_target_retry_fix/1795922998992939600目标Store单方法双图passed/source_stable，报告SHA03aff2bde8a3cedf51124f6c5fd63a689f666165126befcd0cba0ae9d3ed56ab；第二/第三首领目标失败同提案重试、双方攻击、终杀三奖励各一次与共享收尾均通过，来源/物理/unproven为空，临时根清理。当前生产双文件整合发布准备中，未安装。
- 仙鹤村runtime_merge/1795923383956977400因Runtime新增hunyuan断线死亡恢复条件而再次在生产before检查止步。独立frozen_validation只作候选隔离验证，改为严格检查冻结before/output SHA，所有运行输入与原业务/测试保留；plan明确validation_only=true/production_deployment_eligible=false，正式发布仍须当前三方合并及before校验。manifest3b50155c5c141a60755a888e6a77063b5190758c26488d858064ac7b9f9b0644。实际1795923445036400200 deadline双图passed/source_stable，26.217秒，截止等号/同Store失败/5秒复起/旧单位清理通过。主已启动余三方法六场景session88735；未更新六条台账，未计客户端。

- 仙鹤村余三方法1795923546420986400整体failed/source_stable：同提案写盘失败重试与Portal退出失败保留期限两方法双图passed；victory仅错误要求第五关后整本complete，实际营地won/友方满血、原第六薛无眉已生成。独立victory_fixture修该预期，保留业务原字节，并补第五关奖励一次、原第六首领满HP与旧营地leave一次。1795923719953294500两图passed/source_stable，27.295秒。public_evidence.json SHAf9f21fdedb1537515d83c0ca36e8c6ef9bd91b3fc84697a8d64cde7878b11f28汇总4唯一方法8场景，逐SHA验证9业务加载与仅victory测试方法AST变更；未部署、未计客户端。paid_deadline新增真实received已付款待伤害跨60秒用例，2551输入plan通过，待串行。
- 第三首领current_release/r_c37b1ddfde manifest e0d4ee3a09fda5fc556ded64313c80b7c7524cb284f865f8ddc9f08d142193d9，主已审双文件patch、串行部署器、25控制SHA+2before/outputs。sequence1795923801905408200/release1795923805171922900由session48284实际运行原8方法16场景全量验证→原部署plan/apply；原资料检查已通过（临时view生成azhu_enabled_data.json），公共仍进行中，尚未宣称安装。

- 仙鹤村preparation_flow第二层已主审完整机制模块、五接线patch、五公共方法及临时Role/Store夹具；47个交付引用SHA一致，manifest304ed387b6e1088973a45bff4a0bedc7882108edd872a1c7e60da1e24823323c，2555输入plan ready/changed空。包含LOCAL花保护、三波原村民、三陷阱两段报价；原F/多人收件仍待，未运行本层公共测试、未发布、六条台账保持pending。神武门48284仍为唯一主线程长测，等正式收尾后顺序跑生产smoke、paid专项及花波首个完整流程。

- 仙鹤村花波主审补出两项待实测边界：90秒前保护圈外真实受伤同Store打断搬运；自然从600cm外走近陷阱能否被命中。trap_poll当前600cm探测后立即结算400cm伤害，200ms第二段，可能两段都落空。已核原235722字段m_eCastType=2/m_fCastLength=600及生产native_all_dungeon_attacks.py:110、Runtime._open_boss_stage:1321的cast_ms契约，缺少读条为静态实证，实际失效仍待公共复现。交Lorentz独立追加诊断测试，不改冻结业务；通用WaveHit重试只还原RNG而重建draft，同提案断言不得据此虚称通过。

- 第三首领正式release1795923805171922900的third_boss_and_compatibility_entry.json已实际生成：8方法16场景success=true，1352.367秒，三种连续通关双图及五兼容全部ok。当前48284仍执行后续wire/contract/publication/closure/freezer与来源核验，整批尚未完成，未计已部署。

- 神武门正式release1795923805171922900全七阶段passed/source_stable，报告SHA323db46d43985487c57cdf874017e41d25527698e6a5b676654411ffe7f32dcb；来源/目标变化空、临时view已清理。sequence1795923801905408200自动原plan/apply完成，third_boss_deployment_20261129/deployment_1795925324745463500为applied_verified，主逐SHA核对2业务+4生成产物实际生产一致。实际生产smoke两方法四场景由session93012运行，尚未计通过。14条台账安装器已主审且4交付SHA核验，等smoke后执行；未计客户端验收。

- 仙鹤村preparation_boundaries独立追加层已主审三方法全文，61引用SHA一致，manifest d4a507253e0f0bc4d9be9036d7a3976c31f18828e9fd7005bf934b414c193ae1。方法覆盖自然走近陷阱、90秒前受伤同事件/同结果原子打断与写失败、完整三波后的paid跨60秒；2558输入plan由代理通过，主公共待93012后串行。七业务保持父层原字节。独立600ms陷阱读条修订已交准备，未先行部署，也未将静态推断记作已复现。

- 主线程独立juezhi_xianhe_current_runtime_20261129合并稿只补花波候选缺失的hunyuan断线死亡恢复集合，已核旧a5d3→生产e680差量仅此与已保留的NPC致死三行，生产其他目标before未变化。Runtime候选SHA c193dc182bc5f1c42f9000f19d25a0b2a921f66571cfa8ff53bc4f033e4e9d8b，manifest3a7d5f6059c8968d5c0e306c1167e537e940b281f9a07c64f040b267f7fd3570；AST/compile通过，未运行公共、未写生产，最终发布仍须重新校验届时before并完整实跑。

- 苗天王shared_knives独立专项已主审两方法及受方Store观察器，14交付引用SHA一致，manifest4f7209958e262ecb3a051cb609aff3333a36c3e934a4fcc7bda49aa6cf8a6005，2568输入plan通过。新增三投逐点重取/躲中躲与受方原os.replace失败同draft/content重试，现有实现无明确静态缺失，业务改动0、公共待主串行实跑；三投数值与时序LOCAL、客户端未验边界保留。

- 神武门实际生产smoke1795925358954891500两方法四场景passed/source_stable，SHA493feae70f6cc48fbc3ec7ae9a506c5caf16cc611aaf8ccb7758eaa0fd754e1b，来源变化空、生产写0/真实角色访问0、临时根清理、四场index3。第三首领台账r_1795926093306400400/application.json已applied_verified，仅14条evidence/remaining变化，其他703条及319/107/291计数保留，goal_complete=false。
- 仙鹤村boundary原1795926063328960800在preflight因5 installed_gold_target随神武门发布变化而failed，未跑机制。独立boundary_inputs以原SHA冻结全部14遗留生产输入（5恢复本次deployment before、9当前同字节）；原业务/测试/runner字节保持，manifest aa19a939f25dc371a397ccd15ced3d567e6219938b52032839b442dab4c3aaa4，2558输入plan通过。session97254实际执行自然接近陷阱单方法双图。

- 仙鹤村自然陷阱baseline boundary_inputs/1795926411673624600已failed/source_stable：两图均在damage>0断言失败，两段实际距离590.10017/530.10017cm、quoted_hits空、phase2，确认缺600ms读条导致正常走近提前耗尽；来源/物理/unproven空、临时根清理，原失败保留。
- boundary_inputs/1795926496301199200受伤打断双图passed/source_stable，23.686秒。90秒前真实村民伤害7088与carrying=false同Store，单次原os.replace失败后同WaveHit/receipt、同结果、一次事件；花仍picked。不是同draft复用，契约明确。原paid专项经paid_inputs冻结15份遗留来源，session28155运行中；flow_inputs另冻结14份供完整流程，业务字节保持。

- 仙鹤村paid_inputs/1795926564485071800双图failed/source_stable，夹具仅发15306001零延迟初始phase，next_at仍为deadline-1ms，未构成跨截止，不作业务缺陷；独立后续phase夹具由Arendt准备。flow_inputs/1795926652802969900及wave_diagnostic/1795926825815038600失败保留，诊断证实首只村民Runtime/Store/flow同对象HP均0，第二只未接收新攻击。
- 新cast_diagnostic/1795927132310825800双图failed/source_stable，真实第二请求59311因原15305001技能22秒冷却被preflight拒绝，原测试只等4秒且误读上一次accepted。独立wave_cooldown_fixture保留业务字节、按实际CD等待并核对flow；其1795927304067299400暴露夹具fashion_summons公共CD漏绑模拟时钟，失败报告保留。fixture_clock只补该时钟，manifest b02ad1041aa0b60abc2eb8c540cb7906eb50bf99099306f9c7a89eb52fa3c2e2，完整1795927436624067600双图passed/source_stable：花交付、三波六村民、第五喝药后限时击败、友方存活、奖励一次、原第六薛无眉与旧单位清理通过，临时根已清理。未部署、未计客户端。
- trap_windup_snapshot候选主审117引用SHA及patch/两个新增方法，fixed1795927199086341300三方法六场景passed/source_stable：自然600cm外进入、600ms读条及200ms第二段截止等号、本人Store失败同draft/receipt重试与施法一次。自然走近第一段410.100cm仍落空、第二段350.100cm原报价伤害5468，原失败基线不变；来源/物理/unproven为空、临时根清理。未部署。windup_clock独立组合保留windup业务、已验证CD/clock夹具，manifest418ffa8c3d73beec6a6a0c2d74ac50a38a95f7e4b6b8d1e84cf9e10ea47e9fc9，2561输入plan通过，花期/陷阱上限/退出/失败复起余四方法待串行。
- 苗天王shared_knives2568输入主线程plan复验通过，session49753开始两方法四场景公共验证。另花波隐藏boss时职业tick隐式选中不可见首领产生rejected，已交Lorentz准备独立复现及窄范围_snapshot修订；这不是第二次攻击被拒的原因，不改目标注册器或原冷却。

- windup_clock/fixed1795927647731411400四方法八场景全部passed/source_stable：90秒等号花谢与同提案重试、陷阱两段原系数/三次限制/对首领有效、退出Store失败保留后清理、营地60秒失败后旧单位完整清理和复起。苗天王shared_knives/1795927518143163500两方法四场景passed/source_stable，52.956秒，逐投新落点躲中躲及受方os.replace同pending/draft/content重试一次通过；两批来源/物理/unproven空、临时根清理。飞刀无业务改动，2行台账准备中。
- 仙鹤村release_sources只做当前生产发布准备：13业务候选封存，Runtime保留hunyuan当前两处增量；逐SHA before一致，更新14份依赖快照以保留本次神武门及其他任务生产变化。manifest304c03df331fb7a8c8aa95ca25d0d2bfd2ad2984f2e0ade39cca93cac456c824；尚未包含隐藏boss补丁，未发布。
- paid_phase/1795927949078723500双图因初始临时存档未生成travel.dungeons而KeyError，未到施法。独立paid_journal改成核对可选奖励日志整体前后不变；1795928046874910100营地版、three_wave_paid_journal/1795928105940062200完整三波版均passed/source_stable。两方法四场景真实15304001疾风枪首段非致死，再观察原hold=.5产生下一伤害段跨60秒；到点取消、费用凭据一次、无晚伤害、奖励日志不变通过。业务无改动，原失败保留。
- 隐藏boss专项原baseline1795928210896396500及首次fixed1795928276432796300均failed/source_stable。实测node.visible=false但npc_from_node沿row构造的Combatant.visible=true，周期所有tick被target registry拒绝；仅加Xianhe到现有projected过滤无效，不能部署。主独立hidden_node_fix改为Xianhe隐式目标读取本体visible，不改全局报价或显式目标校验；业务SHA68e98e92717986789428810aa8aa99a419f8fe4fb4fc52bd4444fbf0c64ced15，manifest694b849c3ee375586929784e0808752b377cd2ab5cb1abb37ea7ada27511ac41。测试保留实际node/target/tick/received要求，只移除错误projection可见性假设，session62551新baseline运行中。
- hidden_node_fix新baseline1795928397306752600双图在隐式target=None断言失败，真实现场hidden且tick未提交，精准复现；同断言fixed1795928478941407100两方法四场景31.698秒passed/source_stable：隐藏首领期间周期正常提交，原received攻击hidden boss仍拒绝，显式原村民130000伤害/死亡/Store通过。来源/物理/unproven为空、临时根清理。最终native_entry_runtime候选SHA68e98e92717986789428810aa8aa99a419f8fe4fb4fc52bd4444fbf0c64ced15；正式14业务发布准备中，未安装。
- 仙鹤村正式release_preparation已主审四发布wrapper及协议接线，19controls/15目标before和output、delivery68引用SHA核验一致。manifest71f7abc853d28a29238826bd8267ca896d6608700ac79ce97fb996bee23c52dd，15目标为14业务+native_career_release新增模块/数据声明；12方法24场景、2584实体输入。主session26777启动run_release_sequence.py --apply，串行完整七阶段→原deploy plan/apply，当前未确认安装。生产smoke另目录准备中，原F和客户端仍未验。
- 苗天王共享飞刀ledger准备manifest1b9bd46436c05b88f271b802996ff8fb07475f07ffc9bbbba3f011bbc613cfde经主核10 controls/artifacts与scope一致；plan1795929102418887800通过，r_1795929126440563000/application.json已applied_verified。仅m0697/m0704的evidence/remaining更新，其他715条及319/107/291计数保持，goal_complete=false。仙鹤村发布输入不含这两台账文件；共享脑残劈独立受方全范围专项另行准备中。
- 仙鹤村release1795928847584560900完整七阶段passed/source_stable，报告SHA795878845dcaeea21c6e5ece444823b44a4d674d27ffefd8e221f7d92c236d90，changed_origins/changed_deployment_targets为空。sequence1795928844669529500经原deploy plan/apply完成，deployment1795929167386458200已applied_verified、pending=null；主独立重算19份生产SHA全部吻合，原件保留。实际生产smoke准备中，仙鹤村六条仍未改状态；待通过后由phase_mapped更新为partial_runtime_pending，原F、共享与客户端验收继续保留。
- 仙鹤村实际生产smoke1795929369597704400五方法十场景passed/source_stable，96.888秒，SHAc3d5aebf52479689b19fa40c6eccce8fa562c9de34c31bd009fd122b756e61fb。完整花交付/三波/首领胜利接原第六、三波后已付费后续phase跨截止取消、自然陷阱、读条Store同draft重试、hidden首领期间职业tick通过；changed为空、生产写0/真实角色访问0、临时根已清理。六条台账更新准备中，不计客户端验收。开始核对下一组绝智傀儡m0385–m0387/m0396–m0399：当前本地燕二、唐一百、越九九顺序首领与文档同场80%/60%参战不符，先保存原来源及接线差异。
- 仙鹤村六行ledger主审修正用户规则、受伤重试契约及原200ms来源表述后封存manifest dd877c25b0256da711ebe9548ac63601fb577ba6cd60351b6ee03dc58ad6883e。plan1795930222977333000通过，r_1795930223893878100/application.json已applied_verified，仅m0382/83/84/93/94/95的status/evidence/remaining变化，其他711条与飞刀新证据保留。计数325 partial / 107 tested_client_pending / 285 phase_pending，goal_complete=false。
- 新juezhi_puppets_audit_20261129 manifest db547c0b47cc15ff1c00e92981b8d10d7223b1b8b1c253a8fd1e76573d756b09保存七条文档、当前TableBin八份完整NPC与四AI逐字核对、原技能和增益行逐行SHA、顺序首领与同场文档差异。其states.actions误用了NPC的mAction形状，空值不能证明AI无动作；追加juezhi_puppets_ai_actions_20261129/ai_actions.json SHAb951ee3a9e7eb7dd6de10c3a6fcfe401b54b5c907d1f55da86112245a4ab86a8保留完整树及真实vecItems/iDelayMS动作114/33/12/28条。无生产/台账变化，候选接线由Arendt准备。
- 苗天王shared_cleave manifest a465ee15be9b18dc08a41ccb75598f59fccc007bed75d4ae8dccb5e9a25a9fec，4方法8场景、当前仙鹤19部署绑定，主plan2562输入通过。双正面baseline1795930057646428600 failed/source_stable：两图在共享incoming._quote调用document_control.prepare时抛AwaitGround，尚未到范围漏人断言。原单人Runtime已识别此等待、共享poll仅识别Deferred，实际异步地形等待漏接；原报告保留，独立窄修与同方法复验准备中。
- 绝智傀儡追加行为包juezhi_puppets_behaviors_20261129/behaviors.json SHA48c0764a5166c00ee01f6258571cc53879ab863fa0bcc0daee8994b31fea68a3已冻结。36263/36265控制与235164/235169/235183治疗相关行为完整行及下一行边界通过；36203/235037/235054/235055分别明确停于DimmarkEffect/ResidueEffect/Camera/FallDown缺字段，不猜测长度。235165逻辑引用的是235164行为；原治疗表达式不能直接视为文档12000每秒、300秒或原易伤倍率，无生产/台账变化。
- 苗天王ground_wait_fix manifest96417f516ac3283177d134a42d51bc9ff5245cc038e2794d661bdb4e1013a4dc主审20份引用SHA，incoming仅在提交后fault检查之后将AwaitGround与Deferred并列等待。fixed1795930785673299900同双正面方法双图failed/source_stable，31秒均到owner.assert_hit_once，队长attempts为空应1，MIAO-CLEAVE-001范围漏人实测复现；来源/物理/unproven均空、临时根清理。原AwaitGround失败和本轮报告保留，独立多受方修订准备中，无生产/台账变更。
- 绝智傀儡behavior_addendum/behaviors.json SHA7fbaec52298108b0aaf5899e9d42c78d07cbeb9931a47946803595fa9cc7976c补齐36203濒死和235055困百骸完整行/下一行边界。保存Dimmark、Residue及嵌套配置和向量颜色历史反射；0x49fd891证实FallDown集合绑定四字段DurationBehaviorTemplate。235037进一步停于MotionBlur，235054停于ChainEffect，原报告保留，无生产变化。代理首层设计采用同场80/60参战、文档12000每秒/300秒，贡菜原召唤关系未证实，暂保留旧独立关卡奖励并明确LOCAL边界，完整候选待审。
- 绝智combo_behaviors/behaviors.json SHAdf4ce706792b503ae202e8e31e545071bca0f20df76953a4c403462d00763ad2补齐235054完整行（四条ChainEffect）。tianlong_behavior/behavior.json SHAc60507099b7537aadc97ca8813685e4418c94d005f15b4fed5f473e75d6c89e2补齐235037至92745并核下一行边界：复用原Disappear后实际发现Dash缺结构，追加十八字段原反射后成功。天龙原Dash距离3000/时段0.15秒、HitUp距离-400/高度120/时长1.5秒均保留原字段，枚举/服务器组合触发未据此恢复；原资料、生产和台账均未变。
- 苗天王ground_wait_fix第3方法（团长背面、成员正面且受方replace失败一次）1795931419604157600双图failed/source_stable，31.308秒在resolve期望serial原2+1却为4失败，尚未到完整同提案汇总断言；来源/物理/unproven空、临时根清理。未裁定为重复业务或跨入下一预警，独立事件诊断准备中。多受方候选追加双正面第二受方写盘失败专项，原四方法保留。
- 共享劈砍retry_diagnostic manifest9d4cbe989710cec38bbfdaf18a572b546810085341704074a94424e2ed4c1900主核9引用、88断言AST保持。实际1795931837807186800 failed/source_stable双图确认serial4来自后续knife_warning，本次slash received/complete各一次、受方replace失败/成功同receipt两次9000；after.next_slash仍原due+6000。原观察器在额外flush后误把下一合法预警当本轮状态，独立改为实际slash结束Store瞬间捕获，保留所有同对象/内容/一次性断言，不修改正常飞刀调度。
- 苗天王observer_fix主审test/runner patch与4注册引用SHA，2562输入plan通过。主实际fixed_miao_cleave_observer_validation_1795932198638872100/validation_result.json passed/source_stable，SHA27ae23191147fcf03093caacb9e34db820de1373c536b737c719e5bbc22f0b91；原第3方法双图31.295秒，受方os.replace失败后同pending/proposal/draft/content/预约与RNG保持、伤害/回执一次通过。结束Store快照serial3、后续正常knife_warning serial4均保留，来源/物理/unproven空，临时根清理，无生产或台账变更。
- 苗天王AOE候选manifest9a1658bfc99303339339cdb453827f2f16c154aedfadd13533114c9356578d13主审35引用SHA、完整三业务patch及第5方法；复用AwaitGround第四业务。双正面1795932586900483800（SHA1bee2f434f96c22c8ee1614d09b2a2fada8d67f9b903219ee19d81d914587cd9）与余4方法1795932660398010400（SHA0c467162580c1e0d96b78fbb5928e1b72e117188927b8b80950480466a92e556）均passed/source_stable，五方法十场景齐：双正面、点名背面/离场仍命中他人、单受方及第二受方Store失败同提案、先提交者一次、warning只闭合一次。来源/物理/unproven空、临时根清理；闭合Store新原子边界专项另准备，未部署。绝智首层manifestf08024f8cfb9fea34d2a6895160045da619020749cdf4a6af47327dd81ce3a1b主核42引用，首方法双图session24049进行中。
- 绝智首层1795932818587293700首方法双图passed/source_stable，SHAd041e452538f4d369f9aa93dca227b24b248bc48045d3ad85328fd83174c07ac：燕二一击致死同时跨80/60，唐/越原模板生成一次且继续可攻击、无提前奖励。余四1795932910418988600整体failed/source_stable，SHAe50f6f54bcc802c36333820c50afbc7c580b99dc53ee5c79bca2fc7411bd3bbb：12000每秒上限/越倒治疗停止/LOCAL易伤幂等与300秒等号取消已付费后续phase两方法双图通过；终杀60402 accepted但唐HP仍满、12秒未closed，缺详细phase原因待独立诊断；控制Store spawn/heal/timeout重试已越过断言，但最后Portal last_result=None读取过早导致两图AttributeError，独立夹具待修。来源/物理/unproven空、临时根清理，无发布或台账变化。
- 苗天王closing_store manifest606ff5b7545da8549a673aa6502a728b539583df6805566d1730a3eb7ed03d2f主审18引用及完整闭合原子边界方法，实际1795933136004905300 passed/source_stable、31.821秒、SHAf89deaec56e70b2330e619195eaa36c6f0b8bdabbaebe1767665e1cfc4341913。受方全成功后闭合Store真实replace失败一次，同batch/proposal/draft/content，双方伤害回执一次、后续knife预警一次，原四业务不变；正式发布准备中。主独立绝智portal_wait_fix只在last_result尚未生成时等待，保留原86断言AST、12业务候选原字节；manifestba0f035d07f7fe44d1c967361703fcf61f82c27a15575d77f7ab3d92ed5c7c72，实际1795933282108396200双图passed/source_stable、44.853秒、SHA570f1500e21250af354debcf048a409096ce4cba04a5e1317bac8db5e633f518。spawn/heal/timeout同draft/content重试与退出完整清理通过，终杀诊断继续。

- 接续主审苗天王cleave_release manifest457fe5f6aebf4445b2c705605c97681035aa031f5826f323e8c7a004ff06dce0，161独立引用SHA一致，四生产before/候选output保持，10方法20场景与七阶段部署门禁已核。sequence1795933852770400800由session20254执行--apply，目前验收中，未计部署。绝智terminal_diagnostic manifest0efcd392fd1d9ec93c6072b8091a3cffaa509c86ed063c066e00a810ccad7f42的55引用通过；实际1795933790038514800 failed/source_stable：观测器entry永久buff.until=inf触发JSON allow_nan=False，__enter__未退patch影响第二图，尚未诊断业务终杀。原失败保留，独立观测器有限/非有限序列化及进入顺序修订准备中，无台账变化。

- 苗天王cleave正式release1795933855753933500七阶段passed/source_stable，10方法20场景success=true/490.515秒，SHA270a3531e410fd679a3a1a5e69ed8a25072e30b8a71194a29039aeaaa8afe2ba；sequence1795933852770400800原plan/apply完成。miao_cleave_deployment_20261129/deployment_1795934498861069100/deployment.json applied_verified，SHA19f0ff0136318b1a58cdb54e9b20ae0a1ebb5ca7ef24ccc5639bb5a9ea66d793，主逐SHA核8目标生产一致。实际生产smoke两方法四场景已启动，未计通过。ledger原包manifestb907e0bda6d45822b84eda0203e36bbd25517a3288dcfdf1d087621a7eec6a66已审；详细print观测实际在sequence/validation.log而非public.output，独立证据载体修订待审，台账未改。绝智diagnostic_fix manifest4056efc007cd3bbfb4b87fc500c926fb308d406eded1b2032d08f768d9506c74、66引用SHA主核一致、6观测器自检通过，等待smoke后串行终杀。

- 劈砍实际生产smoke1795934568509418100 passed/source_stable，SHA9966ff0b10c1cba5afd5bb33ef3008436fd3198f513dbd5918cbf04e7888c28b；第二受方和最终闭合Store两方法四场景通过，生产写0/真实角色访问0、临时根删除。ledger_stdout_fix manifestdd19f4ca490986bcc288e8a8b9a132d40620ba8bcae27de8bd51d2afcb9bfebf仅将正式print绑定sequence stdout，6控制SHA主审通过；r_1795934839838916400/application.json applied_verified，主核两个实际文件after SHA，限m0698/m0705 evidence/remaining，其余715条及325/107/285计数不变。
- 绝智diagnostic_fix1795934646427635900止于preflight：刚正式发布改变4生成产物。主独立terminal_snapshot manifestf567f6a0b206db49d3d7884510319b0649d91b9630b1223962fa29767628aa60从本次部署before逐SHA复制原4输入；所有业务/测试/observer原字节。实际1795934747813943400 failed/source_stable，27.696秒双图捕获真实replace失败：第一次OSError后同轮offline_xp4_changed把Store替换（普通XP2→3、挑战XP1→2）；pending phase/entry身份保持、before_is_current从true变false，0.4秒后原resume_phase正确拒绝。根因同轮技能失败后仍继续周期XP写盘，顶部urgent只挡下一poll。独立同轮调度窄修准备中；绝智仍未发布/未更新台账。

- 绝智threshold_snapshot manifestf705ffd7f20776ee1587c56bc92433a61b4e0f29f013c43d741b86621ff1c433主审66引用与完整43断言方法，1795935018071491600 failed/source_stable，首次纯报价搜索上界desired*8不足（180173<899488、372104<1999488），未到received。主独立threshold_range_fix manifest8abaacc2106a087698d11259987681f68e947f16b6cf9f9328926c7235177112仅改合法攻击字段整数上界2*(2**31-1)，43断言AST保持。1795935138403315100 passed/source_stable，SHAac9fbcc515fdf9566b3aaf1c4a1a7af37a33a5a26a3372b84a6ad862cb46154f：两图80/60精确等号均已执行；普通3600512→3600000与2700512→2700000、挑战8000512→8000000与6000512→6000000。真实received下无提前参战、80仅唐/60越生成一次、重复flow无再扣费与spawn、无奖励。来源/物理/unproven均空，绝智业务仍未安装。

- 绝智terminal_retry_fix最终manifest dd46a0e1a902c33862e1a41725dcb21888539ccc3b9cd04e017f72068c06a017，主核94引用SHA及单处career_session补丁。实际fixed1795935648301422100唯一终杀方法双图passed/source_stable、28.897秒，报告SHA a5ab49ec1614dd2812f4cdb3b4abfb4b489f4608cbaf609f5467f6d72ddd1f33；来源/物理/unproven均空、临时根删除。同轮失败提案阻止后续周期XP写盘，原同提案Store重试、三傀儡奖励各一次、原贡菜及第五流程全部通过。未弱化身份校验，绝智仍未发布/未更新台账；生命周期测试和当前生产三方合并发布准备继续。

- 绝智lifecycle_retry_inputs manifest c39e534ab13a62f72d1e71e6a9be122ac69ef80604f6c1c1da32c53f917c565f主核53引用和两方法全文。实际fixed1795935976783244900两方法四场景passed/source_stable、49.079秒，报告SHA 13ded821552865ac697c750084962584fa33c7cb0db202fb061405b988e3601b；来源/物理/unproven空、临时根删除。原235050来袭真实致死、5秒等号复起写盘失败后重试、55米leash已付费后续段取消及重置写失败通过；旧唐/越leave各一次、旧预约清理、无奖励、新燕二满血且重新80/60参战通过。原重置允许重建draft，报告明确非同draft契约。未修改业务，正式发布准备中。

- 绝智正式release_preparation manifest b4f34a19f2819f66d935fb2c394f1a12f570b30dc8abac7aee62ce2e38990246，主核88引用、四wrapper与仙鹤原发布器差量、13目标before/output及阈值range_fix/Portal wait_fix/生命周期测试来源。2589实体输入保留当前苗天王4业务与最新生成产物；12业务原候选字节不变，另native_career_release登记2模块/1数据。主session67118执行run_release_sequence.py --apply，8方法16场景→七阶段→原部署plan/apply，尚未计安装。

- 绝智首轮正式release1795936560810341100报告SHA fc7b4463b17d8ed321fe3593e3a09b23daafcb365f97ebeb2a6504282e37d99e：8方法16场景全部passed(159.325秒)，wire_audit_revalidation的76测试产生22个同根AttributeError，新增project直接读取WorldMobRuntime不存在的document_mechanics。未部署。主独立world_projection_fix仅该行改遵原共享投影getattr契约，13目标其余12原字节、4wrapper/8测试原字节保持；manifest34a88a904beb95913588fe18817b443f8d2325697964e6740835887727413126，2598输入plan通过，新的完整sequence --apply已开始。原失败及冻结层保留。
- 主独立followup_behaviors原行为235171/235172/235173/235179完整及下一行边界通过，report SHA6b2a8bafa662a2533a4e6f96f1c77753190790b653c97b699ea01a9df62677df；复用已封存schema与原Table字节，未触生产/台账。未从5秒视觉或飞移显示推断服务器组合、玉帘名称映射或13箭次数。

- 绝智world_projection_fix正式release1795936937664627100完整七阶段passed/source_stable，SHA c21d4f40406f4ea72dfd13a2d15d4e05b21c4fd41847b1c33a4029cde8626453；八方法十六场景、wire/contract/publication/closure/freezer通过，changed_origins/targets空，编译1377、封存1719。sequence1795936934721029100及deployment1795937251402617200 applied_verified，主逐SHA核17生产目标，pending=null，苗天王与并发既有增量保留。
- 实际world_post生产smoke1795937311689672500 passed/source_stable，SHA3b462e86f83a8d465f463acd2c05a6dbeb134dbcbc0c38dfe05fe41506e94bcb，60.135秒；终杀/脱战两方法双图四场景、11生产核心模块实际导入，来源变化空，生产写0/真实角色访问0，临时根已删除。Terrain为临时TerrainBridge确定性应答，未计客户端地形或实机。
- 四行ledger r_1795940066221752100已applied_verified，仅m0385/m0387/m0396/m0399从phase推进partial，其余713行保持；329/107/281，goal_complete=false。主审9控制引用SHA、证据核验及范围/并发校验，实际plan先通过。组合m0386/m0397及十三箭m0398仍pending。
- 组合implementation manifest29839fa4bd97af73f9b79e31b2b38fe0c593e54c3193f79ea8bde05dd05fecc9九目标及六公共方法已主审，34引用SHA通过。依据用户既有授权补LOCAL25秒周期、2/2/5秒三段、一次60%最大HP及原防御、真实来源与Portal自救，原F与权威NPC突进/多人仍缺。首三阶段同Store重试方法双图session39648实际运行，尚未计通过或安装。
- 组合implementation六方法十二场景已分两批全部passed/source_stable：1795940037214948900首三段同Store方法、1795940111989643100余五方法，来源/物理变化及unproven均空，临时根删除。覆盖零伤控制、三段等号、真实付费免控/解控移动躲避、Portal自救/退出、燕暂倒仍保唐越、真实组合致死与五秒复起、脱战重置失败/成功；仍未部署组合。
- 主新增combo_regression独立层manifest fd50ab43b2204883d2cd12fbe2045f2b11d829be54d25ba00585071592887d5e，业务/测试/runner字节均保持，登记首层原八方法十六场景，2578输入plan通过，现串行实际回归。两代理独立检查组合安装尾段/生命周期，并继续十三箭与天龙真实位移，已冻结初版不改。
- combo_regression1795940365137859200八方法实际6通过/2双图失败，source_stable。300等号及控制Store方法仍观察旧m.round1与未触发timeout。主独立deadline诊断首版1795940657152746100因夹具初始化尚无mechanic而失败；r2只延后观测到初始化后，1795940760421848100双图证实两次天龙各60%造成提前死亡、5秒换owner，旧m.closed=true，原截止断言引用旧场。未发现截止业务阻断，原报告均保留。
- 主追加combo_delay manifest9176855d1b0bf1f6c5f4618e632325f75033fb2d9db282d019afc2d94d1c086d实际1795940571765254700两方法四场景passed/source_stable；写盘真实失败后推进4秒，原束缚until不延长、首次受击付费免控决定在租约到期后仍保持。来源/物理/unproven空、临时根删除。
- 主准备combo_deadline_survival manifest05354f0aa704e0f4038301f30b0aace4daa43d23b9eaad46f94eeaa124162cc8，两失败方法新增燕二4000cm（3000突进外、5500脱战内）站位存活前置，期限前返回原攻击位置。原全部assert保留，并加owner未换代、存活、未束缚及>5次组合未命中观测，业务未改；TerrainBridge测试位置输入，不称客户端实机。实际1795940936191315900两方法四场景passed/source_stable，来源/物理/unproven空、临时根删除。
- 主新增combo_first_quote_time manifestf0b3b679aaad2c9584a50752b2efae7e489c63a4884eb63f0b5c923fc514a629，真实15310001付费免控到期前1ms捕获ComboHit，再仅延后进入原报价2ms。实际1795941151569065700双图错误controlled=true，TIME001已复现；到期等号双图正确失去免控。报告failed/source_stable，来源/物理/unproven空、临时根删除，原失败保留。
- 主独立combo_event_time_fix manifestdcce585cf52ea81db70b64f8d239033b2a9196c09454130a099e7567a00793bd，新增原Combo.poll签发的native_juezhi_event_read，职业、target conditions、护盾/神兵和速度明确读取同Hit.at，不替换任何owner时钟。保留原Store/完整安装尾段，原失败和延迟测试原字节登记。实际1795941748854034200原两边界方法四场景、1795941848882077800余八回归十六场景均passed/source_stable；来源/物理/unproven空，临时根删除，尚未部署。
- 主追加combo_event_time_defense manifest a52125af0f8d4ce811ae4aa9d19bbf22d26cba67bab46e7cb0b248a9c3ebb3ce，业务原字节。实际1795942044040944900单方法双图passed/source_stable（报告SHA5caa0c99a98e8d7578c50056bb80318c44fd4ea9e34e98fb04bbb044a9039ddd）：真实天龙致死触发原八级潜龙复生，显式mono/wall偏移十亿秒；首次报价延后2ms、原os.replace失败后4秒重试，同Hit/incoming/draft，复生冷却和3秒无敌均保持原捕获时刻，一次凭据，HP回复25%。来源/物理/unproven空，临时根删除。该项不代表蝙蝠盾或其他职业已实测。
- 原arrows_implementation manifest ddcd4ff8b03c445ea8a3eaa4de0373d78b3a62b828fdbbd2f9a0d3a3e2bb4cbe主审后，1795942197906203800完整挑战十三次独立aim/impact和逐箭躲避、重复请求单方法passed/source_stable。1795942305412549600余三方法中两方法passed（真实aim/impact同提案重试、退出与300等号取消），严格20%方法挑战分支最后补刀在quote_profile失败：目标可扣血2275488，却要求10000000。原失败保留，Arendt在新arrows_event_time层改补刀前置为原目标当前HP，阈值断言不改。两批来源/物理/unproven空、临时根删除，尚未部署。
- dash独立层manifest f251b2a3aba0225c30cbb8e0f79a082bc599beb219b68b24aa07cd2b2f699e9a主审四差量目标、原235037 Dash3000/0.15来源和完整模块。1795942489521033900首方法双图passed/source_stable：四点TerrainBridge、五秒读条后原NPC路径、move_start真实Store失败不先移动、成功后起点、半程与到达位置、impact同提案重试及停止/恢复原速度各一次。余九方法session29293串行中；不是客户端实机地形证据。
- 主combined层prepare.py已准备事件时间+箭+突进的三方合并，尚待箭层封存后运行。合并调度先推进已安装NPC路径，到达当轮先结算天龙，保留唯一combo.pending；截止存活测试拟随NPC新位置调整圈内躲避站位，并保留全部原断言。
- dash余九方法1795942587567800100全部passed/source_stable，与首方法合计10方法24场景；来源/物理/unproven空、临时根删除。包含实际死亡后五秒复起、原退出取消地形/停止路径、燕暂倒、move_start失败退出、300秒等号和脱战失败保留后成功清理。
- arrows_event_time冻结manifest02c0f52ce48015914d7f56dcfa5234c19fcc36fca952ac877e9a14f3a95c0828已主读取并逐来源核对；reader_for显式区分ComboHit与ArrowHit，各自持有read及签名，箭首次capture接原Runtime。主combined manifest f588e7de8869a47a1dfcf76fbc026374bdb930041a0f74372d0c5234f3d8cc61冻结18业务、34方法、67预计场景。原断言保留，新增同场箭/突进交叠、动态截止存活站位和QLS等路径到达前置。
- combined首批1795943050623725400为failed/source_stable：同场交叠和严格20%阈值两个方法通过；两箭event_time方法在原15311001施法preflight被Shenbing decorator composition identity changed拒绝，尚未到时间断言。Arendt独立knack_fixture层修合法经脉/神兵合成前置，业务不改、原失败保留。来源/物理/unproven空、临时根删除。其余30方法session39109串行中；combined还未部署。
- 主已准备combined_post_release/prepare.py，等待最终发布清单生成实际生产smoke输入；计划六方法九场景并按每方法实际地图核验自动绑定，保留原真实生产模块/部署SHA/零生产写/临时Role审计。当前未生成输入、未执行smoke。

- combined余30方法1795943192323408700最终26通过/4失败，failed/source_stable，来源/物理/unproven空、临时根删除。失败位于新增箭抢先调度、束缚期安全站位断言、箭先致死导致未观察到原235050普攻死亡；原报告保留。合并两批目前28/34方法通过，另两箭时间方法仍待经脉前置修订。
- 主fixture_alignment层manifest262ec7df0656505d72465019f8eced4fee28fa19556876a26ade6cc0df00d738保持18业务字节，三测试模块保留全部原assert：同刻处理逾期箭、束缚期间固定站位、挑战箭结束后回原235050射程。1795943971377432800四失败方法串行复验中；首个300秒取消地形/移动方法四场景已ok，整批未收尾。尚未部署组合、未更新台账。
- fixture_alignment/1795943971377432800最终4方法10场景passed/source_stable，159.800秒，报告SHA57b3077ebe9d830650c38f07915ad8d3555b191db696f97a76eeb77765483991；来源/物理/unproven空、临时根删除，原截止/同提案/原235050死亡复起断言均通过。
- knack_fixture manifesta485af29eb9ad56324ee0fbbe0a29d4fae11eab834cef83e0dafed9725fae32e已主核182引用及全文。1795944168281262300两方法failed/source_stable：原经脉create/switch/select→compose_live_profile已通过神兵身份校验，但15311001被原公共/共享冷却拒绝，尚未到箭时间断言。交代理另层修等待原冷却前置，不修改业务。final_tests首版38387e4ed06b1bd9414ef8493e5781da60a0adb9053247396b4361f988373359已合并14测试，因待r2修订暂不作正式发布输入；保留所有失败。
- combined_review独立只读审查已完成并由主读取：同事件时间签名、箭锁向/命中采样、唯一Store预约、安装尾段与截止/退出清理未发现已确认业务缺陷。另列未直接覆盖的唐单独倒地取消箭marker失败重试、箭致死同时速度租约安装两项，未虚称实测。主combined_ledger/prepare.py已准备仅三行m0386/m0397/m0398后置安装脚本，须真实正式发布+部署+生产smoke通过才生成scope，当前仅语法检查，生产写0。正式准备工具test_manifest层按方法保留B/F原失败与通过状态，最终仍强制完整34方法正式实跑。
- knack_fixture_r2 manifesta73519093ffc68ee7c553bc69aa4ef153a86c5c4137419e176d705583670b149已主核211引用，按原公共冷却推进位置样本且不消费箭。1795944862395777500两方法passed/source_stable、26.311秒，报告SHA70d7f744f9508ec65e3ea0802182419fe43c8404ee12fbb62f9b9b61aaa266b8；到期前1ms捕获→报价延后2ms→Store失败延后2秒仍吸收/怒气只扣一次，等号失效且正常扣HP。来源/物理/unproven空、临时根删除。
- final_tests_r2 manifestf15d59b4c6a035f4e1f99961997d3faaebb822005f951aee6db327b715a882ba合并最终14测试模块，18业务保持。combined_release_ready manifestc6b9aa4e7a90e1760d60b0d1788fdaaf4c98c6ed44e289c64f1cd68c9fa82c29主核68控制和18目标before/output；当前生产增量保留，2644输入plan通过，34方法资格齐全、历史失败状态保持。主session79485执行完整七阶段→原plan/apply，尚未计安装。combined_post_release已由最终发布清单生成六方法九场景输入f1f1bafcf272b1b76357f99f1bd94e3a42cb5991f7192fa1aac21290a82677b6，尚未运行。
- combined正式release_validation_1795945001264072200七阶段passed/source_stable，报告SHA5faecad790c69312761c28550869ece35c695617fbde5b57c966f4273fcfbe01；完整34方法504.335秒全部OK，来源/目标变化空，临时view删除。sequence1795944997936254700及deployment1795945664350838300已applied_verified，部署报告SHAa71f603d41bbcaa457bb0251972ddefeec30213868987ba47945ee26a6f1afb7；主逐SHA核22目标（18发布文件+4生成产物），pending=null。主session70742运行实际生产六方法九场景smoke，尚未计通过、未更新三条台账。
- combined生产smoke1795945779805178500六方法九场景passed/source_stable，报告SHA0e319520b89f9475e64ee5db979c59eeefd67dab6a67e12681c3ffb9cd8ab575；15核心生产模块实际导入，来源变化空、生产写0、真实角色访问0、临时根删除。覆盖原终杀三奖励/接第五、真实NPC路径Store重试、免控首次报价边界、箭与突进交叠、武曲吸收到期前与等号。Terrain为临时确定性TerrainBridge，应与客户端实机区分。
- combined_ledger manifest7b66a2b5641e7c458dab8d43ed6fe8151f7bf347aea4ff940feae234cff29146已主核6控制及原原子安装函数AST；继承资源核验修为正式view输入SHA，避免旧juezhi_puppets.json不在本轮18目标时KeyError。plan r_1795945906801328900及apply r_1795945942337645700通过，仅m0386/m0397/m0398的status/evidence/remaining变更，其余714行保持。现332 partial /107 offline tested client pending /278 phase pending，goal_complete=false。组合已生产安装，原F/多人/其他职业及客户端边界仍留台账；独立箭来源倒地和速度死亡尾段覆盖候选、薛无眉12条来源梳理继续。
- 薛无眉source manifestc055e9774312b50c4ec9afad3774a4a3daa890169926285739481a92ea01e5cb已主实跑verify passed，41来源、12文档机制、72技能/45Buff/265邻近完整技能行逐SHA检查。普通/挑战第六首领原模板20252402/20252401、3000万/5500万HP，11原平台摆点及原AI树留存；P1原贪风235802/厌月235803几何与系数3、逆流回调、P2双向能量提示与P3六子技能/四式差异已对应，原未知枚举及服务器映射未猜。资料包冻结后另层实现P1/85%，本层无业务改动、无台账推进。
- 箭source_down覆盖manifest07927b624cf3b3e6cd703b3c8d8b6b188ea36dd8bd36c76aeec48c45e3b9e0f7主审53断言及runner仅元数据差量。实际1795946471182783000挑战单方法passed/source_stable：唐单独倒下、燕/越存活、原箭取消marker真实os.replace失败同draft/content/RNG/flow重试、成功后取消一次及重复输入不多付款，原未结清话本状态保持；来源/物理/unproven空、临时根删除。绑定已安装22目标，业务改动0，不需重部署。

- 绝智arrow_speed_death manifest4fede13208c07036b3599d88e7588035db72d6c631ad3873e9b47e51fc4a8bc9主审98断言并实际运行1795947308004776100，failed/source_stable。真实1105013在原NeedsStatusFunc_blocked拒绝，尚未到箭致死/速度尾段；来源/物理/unproven空，临时根删除。原失败保留，代理准备合法状态前置修订，业务未改。
- 薛无眉P2独立juezhi_xuewumei_p2_implementation_20261129已准备资源、native_xuewumei_p2.py、3方法4场景和prepare_integration.py，未冻结/未公测/未部署。原5技能7Buff4模板与11平台绑定，45/110与15秒沿文档；LOCAL5能量每秒/携带25/300cm交能、0起15总箭/11飞球/8秒轨迹/漏球16000、45秒后6秒全屏读条60%防御伤害。独占P1由Lorentz准备，P3四式和挑战60秒由Arendt准备；整体接通通关前不得部署。现台账仍332/107/278，goal未完成。

- 薛无眉P1 manifest6c01abbb38eaf71630a162fc71b90c8f7d73bccdeb7bf82b01e7e85cff45c793冻结10业务。1795948515888867600时间线双图failed/source_stable：厌月命中后self_break完整Store签名不符，原因是seal_hit晚修改机制state；独立85%/leash1795948741417614300双图passed/source_stable，无提前奖励、脱战恢复原满血及新token。transaction_fix层将prepare_hit/节点/阶段移到速度与self_break封存前，保留完整安装闭包；1795949173500528200六方法实跑5通过/1失败，唯一免控方法双图未观察到235842，尚未到免控断言，独立fixture_alignment调查中。原失败与冻结层保留。
- 薛无眉P12 integration manifest7bf714c1a6fa9be296744cdc1e9983c805095c8a0bfe68fbbe15e8577e6d9e80冻结。1795949053769632200普通全屏截止/同draft重试/存活重开/不生球箭单方法passed/source_stable。P12 transaction_fix manifestb647572c6f54ea8c81e95631e624975b1c1b7e8709fba934d0b90808ee0f5071由三方LF标准化且AST相等后clean合并；保留P2调度与P1早准备契约，2606实体plan通过。
- P12 transaction_fix/1795949498366102300三方法failed/source_stable：普通45能量、同Store传能重试、2秒打断、虚弱70%转p3_pending已通过，普通全屏方法通过；两挑战场景漏球时实际抛Career target is not a current living hostile，确认非敌对20252422飞球未接机关来袭来源。独立ball_source_fix manifest4f5794960c4f9a4f0ed1729070d7b004573a4d04ea6dfc9fcbb62a7d1b608474仅改Runtime与incoming_source，绑定唯一owner/场次/serial/原飞球及事件时刻路径位置，不改变可选敌对目标契约；2607实体plan通过，两失败方法session51615串行复验中。未部署、未更新12条台账。
- 绝智速度致死r2/1795948626472011700失败于初始化100cm自动入战前置。独立r3从5250cm警戒外真实1105013取得11028，再300cm/s连续地形样本近身；1795949306202556600已越过原技能/移动/原箭致死，仍failed/source_stable：测试要求报价伤害等于剩余HP，实测5000000对2704202。交代理核报价与实际扣血契约另层修订，原死亡/同Store/安装顺序断言保持；尚未计本专项通过，无生产改动。
- P12 ball_source_fix/1795949719836236900两挑战场景越过来源准入，但在Store提交后安装尾段因serial已增、球已missed而失败，原报告保留。独立r2以当前pending.hit及pending.draft同一身份、receipt一次明确区分提交前flying和提交后missed，其他节点/位置/代次校验保持；manifestff3bb36edfd948acdab6a3b831e16d1e37a204380ea66fce62c56cfab2c4bc79。1795949913003806200两方法三场景30.581秒passed/source_stable：普通45/挑战110同Store传能、2秒打断、70%转换、飞球16000原来袭和同draft重试、11台/15箭/重复射击拒绝均通过，来源/物理/unproven空、临时根删除。未生产安装。
- P1 fixture_alignment manifest8815264aa5855b7b7b20c0d530cbb7bdc01a7c4ca5c274697497f41e78807406保留94断言并按实际235819/235842 due推进。1795949990308538700双图已越过零伤免控、到期受控和已付费解控；后续移出圈断言仍failed/source_stable，最后记录connected=true，待核是否等待到新圈事件。无业务更改，未把前置修订计为整方法通过。
- 绝智arrow_speed_death_r4仅将错误damage=剩余HP改为Incoming.feedback_damage/实际HP钳制四项原契约断言，其他108断言保留。1795950218488363600单方法passed/source_stable：真实1105013→11028、连续地形近身、原箭致死、Store失败同Hit/incoming/draft/read、速度安装先于死亡清理、死亡包一次通过。仅补充已安装版本覆盖，无生产写；不代表短期限速度租约到期边界已测。
- P2静审候选发现延迟poll分支可能倒序执行打断/全屏/飞球，及虚弱投影未沿ActionRead时刻，独立公共复现与修订准备中。箭规则已核JSON明写每能量轮0起、全轮15；不擅改为全阶段总量。P123主prepare脚本已写，待P3来源/测试封存后实体整合验证；完整通关前不部署。
- P1 fixture_alignment_r2只等真实circle.next_ms和新235843记录，保留原免控/解控/离圈断言；1795950703546029200单方法双图passed/source_stable。P1六方法至此均有实测通过证据，最终全阶段回归尚待；原失败报告不删除。
- P123 integration manifestf6d4b804830c0d9175db5b08a8a7d55efba28d37dc5b1778e1dfd98748fda7bf整合唯一owner.p3、逆流复用、urgent截止与原六子伤害catalog，2621输入plan通过。1795950404749096400五方法75.348秒failed/source_stable：真实已付款疾风枪跨60秒取消、双图leash重置两方法通过；四式两图实测height179.99999999999977未达180测试断言，deadline角色截止前已死亡，终杀测试advance0未等原phaseguard重试。未生产安装。
- terminal_diagnostic/1795950598846151200原五方法保留失败，新增观测确认终杀原phaseguard排队next_at=now+.25，非立即重试。独立terminal_retry_time manifest2e249ffce3e167d688e19091b404cd0f66601b1450bf7aabd0b40b03648b9269按原截止推进，1795950853930980400两图failed/source_stable：正常背景Store可插入，挑战重试实际重新构造draft，确认缺少薛无眉玩家阶段同提案预约。
- player_phase_fix manifest75a85bd809073c7138c9d0acf48d15600995b093955e4e7f570f7c796cc206ff仅改native_entry_runtime与owner：原finish_phase闭包交唯一owner.seal，保留entry.authorize身份/首次draft/完整尾段、不给其他Store插队。1795950992566296900两图已越过同draft/content重试、真实第六终杀与单次奖励断言，但末尾journal整体相等因正常pending→delivered失败。独立terminal_delivery_fixture manifest0681c402687b931ca27833d6ecafe2f04242712797ed0d764f68ea083cf55180等待原投递后才发送重复请求，原assert保留并增库存/钱包不变检查，公共待串行。
- P2 timing_fix manifestac5efec09bb5deb94366cac77e591164030ab99b7d3a43dc6196cbb39ff9d07a，9方法13场景与唯一P2差量已主审；baseline最早打断/晚poll两图session25300实跑中。尚需核晚捕获时当前防御状态与回填due的历史时刻契约，未据静审直接合入生产。P3 deadline_cleanup另层已冻结，主已读显式entry.cancel与成功commit后cleanup差量，待整合；高度/存活fixture独立准备中。
- terminal_delivery_fixture/1795951180780536000单方法两图passed/source_stable：真实第六终杀、同draft/content重试、原奖励投递一次、重复请求后记录/库存/钱包不变。player_phase_fix本轮两业务改动已有实际终杀覆盖，仍未生产安装。
- P2 timing baseline/1795951079165452500两图failed/source_stable：早一秒到期的打断未进入，原分支先处理全屏，确认排序缺陷。主与Lorentz只读核定timing首版回填Hit.at=due却使用晚poll当前sample/Entry/护盾状态，没有历史EventRead；不发布该混用方案。独立timing_capture将due仅用于排序/弱期限/重开，Hit.at保持首次实际capture，重试保持该Hit/incoming/draft，待实际公共。
- P3 fixture_alignment manifest838a30cfa589b341d557f5f3d51f5894eeb94d248d4afd0a8d44031c920427f3采用原TerrainBridge高182cm再由SkillFacts确认>=181，原180规则不变；截止存活用原武曲付费防御。1795951277821007800两方法三场景failed/source_stable：普通四式/原零伤/Air躲避/原武曲/同Hit重试/完整逆流及挑战60%起点/49%等号/60秒等号失败/同Store重试/cleanup/五秒复起通过。唯一挑战四式在cone记录尚未生成时读取失败，独立r2按实际新事件等待准备中。
- alignment runner另选paid方法的1795951381067628800因不在该层冻结methods而preflight拒绝，未执行、source_stable=null；最终合并方法清单将含cleanup版paid方法，不能将此预检记作业务失败或公共覆盖。
- P3 fixture_alignment_r2 manifest72784eace6670a09a1cd59516fec1dfdea5883a4cf94ab2cf703f720b3ee64ca：主1795951734496014100单方法双图passed/source_stable，完整四式/原零伤/真实Air/原武曲/同Hit重试/逆流清圈均通过，临时根删除。P2 timing_capture manifestc041d8a789fc843ed9016de4dad03876b0c90866f2886cce933b6ca54f4e3333已主审首次capture与due分离，主session1659串行跑完整10方法；未生产安装。
- P2 timing_capture/1795951837683748700完整10方法15场景passed/source_stable；最早due/同刻优先级、实际capture且自然过期lease已清、晚4秒同Hit/incoming/draft重试、重开与虚弱截止沿原due、每轮15箭和原P2三方法均通过。临时根清理、未部署。主准备full_business仅合该P2与P3deadline_cleanup，保留terminal_delivery的player_phase同草稿修复；最终全阶段待测。
- full_business manifestccfb32030bb42afab08c0536207ab57a75b65a35bc7b166f3b5a4e58178c2069保17业务，P2capture和P3cleanup已合。独立--plan因新schema不在原runner单值合同内而预检拒绝，未运行公共；最终测试层恢复原schema合同而不放宽runner。release_preparation/prepare_release.py与post_release/prepare.py已准备，仅语法检查，待最终报告与实际部署，当前生产写0。
- final_tests脚本主审发现cleanup的relative/candidate schema区别，已在未冻结草案修正并做内存合并检查；最终manifest81f416c8461b62f1bad298b04dc1587d19e7a267b477b0e0aeb08d0b3e47561e冻结21方法35场景（P1六/P2十/P3五），17业务保full_business逐SHA。2647输入plan passed/changed空，主session9215开始全阶段公共验证。cleanup版paid和terminal_delivery完整保留；独立玩家phase写盘失败跨deadline专项准备中。
- final_tests/1795953010071724300全21方法35场景passed/source_stable，变化/未证模块为空、临时根删除。release_preparation manifesta96edd1658da37f7ccc25484c8e291107641d5639c7df9c672d351b84c88fa25冻结18目标（三模块/三资料已登记），2612输入plan ready；仅P1/P2两资源说明文字清理，数值/技能来源不改，正式七阶段重跑。post_release输入1f751cfb750bf98b91a027f7b5f90d4aae5fba233e421956becced62df4883ff已准备六方法十场景，尚无生产部署。
- 玩家pending跨deadline专项3191f920ba3126595f7972c691f9648f45f3be771119326f044b26ae0389b0f9，1795953339962089700 failed/source_stable：原player_phase已封存，但line114将poll前状态误当真实第一次Store失败before，尚未到截止断言；独立r2改沿ReplaceFault.before_state观察并保身份/无晚伤等全部断言。正式发布主序列以--run仅验证及plan启动，部署需等该专项核清。
- release_validation_1795953511536187900正式七阶段passed/source_stable，21方法及原76项closure通过、1390编译/1737来源/真实角色0。sequence1795953508179146900在随后deploy_plan失败：适配器expected_root仍为xuewumei_combined_deployment_20261129，清单为juezhi_xuewumei_deployment_20261129。生产写0，原完整通过与plan失败均保留；主另建发布修订层统一输出目录。pending跨deadline r2 manifest26ed490a4d4928f79e7b0445a090bb0de68761a639c1f386b50b0a859931a441已主审真实before观察器，串行运行中。
- 玩家pending跨deadline r2/1795954066797857100确认真实边界前为原职业tick无内容变化提交；随后读取Entry退避队列KeyError。原ActionRead OSError交唯一薛无眉owner重试，主独立r3修四处队列前置，业务不变。95e5054dcd9d0604cc0b2fd88c1a852f5b3db54bdd4cbeecd6de47f28aa4924f/1795954445551039800单方法passed/source_stable：截止前未提交伤害取消、failure同draft重试、无晚伤/奖励、费用一次，临时根删除。release_r2 eb01cba51c16c028a4ff122c4af1b7edbd4e34f2f65e88b414a0e0ec19726acf将此加入22方法36场景，修输出根合同，2625输入plan ready，主串行正式七阶段及原plan/apply中。
- 薛无眉release_r2/1795954667573980100正式七阶段passed/source_stable，报告b96c7181ea38e854d81ab231163fde58d20ee2793e38ec374ae3e07983f32d47；22方法36场景和原76兼容检查通过，变化空、临时根删除。原部署deployment1795955105600977100 applied_verified，主逐SHA核22生产文件全部一致，pending=null。实际生产post_release_r2六方法十场景串行中，十二行台账暂未推进。
- 薛无眉生产smoke1795955150231871300六方法十场景passed/source_stable，实际生产核心加载、临时Role/Store和确定性TerrainBridge，生产写0/真实角色访问0，临时根清理。十二行ledger ef5beb5c3962dd4db26878f9408736c39bd490065f22c99add961c4e9268e0fa原plan/apply均完成，仅m0388–m0392/m0400–m0406推进partial，其余705行保持，当前344/107/266，goal_complete=false。保护integration d8cd10571889b138b7146a85ef1c8cbd460f5d4efebb07d8e2f7e9cde8f22ed9主核526引用与P3/player_phase三方，27方法48场景已注册，主先串行保护五方法12场景。
- 保护integration/1795955321076287600五方法12场景failed/source_stable：领取/同draft重试、扣层破阵/原直接伤害同Hit重试、未领取与自然到期束缚/付费解控前三方法8场景通过；死亡复起已发生但比较动态m.token的前置错误，退出请求未执行仍待原Portal拒绝原因。原失败保留，代理独立fixture_r2准备保存旧token和首次poll拒绝观察，业务不改。主串行原22方法完整三阶段回归。
- 保护integration原22方法/1795955560669634800为21passed/1双图失败，source_stable。energy_transfer在fault前已有保护scan marker提交，仅hole.next_ms推进，旧poll前before不再是transfer实际Store边界；交代理独立修前置，保全部原字段及同draft断言。原21其他方法含P3终杀/截止/pending边界均通过。魁山source ad5eb2f4dc993199947c584f9b205d7bcc198b7e29171407ae5b868bfa7551d0已主verify passed：28机制、49NPC、5AI/570动作、189技能、176Buff、62原切片，未运行业务测试。
- 保护fixture_r2 e0f7f2bca3520ab018ae60323aaa2f6e1fbd80af1d514ab312d3530c28b83799主审tests.patch与559引用：死亡保存old_token，传能仅重绑已先提交的hole.next_ms且保其余完整状态相等，退出首次poll打印原Portal拒绝结果。19业务不变，主session45593复验默认三方法六场景。保护发布/生产smoke准备脚本已写但未冻结、未执行。
- 保护fixture_r2/1795956167221917900死亡和传能双图已passed。退出双图仍rejected，真实首次poll显示replace_attempts=3且原Portal错误为State身份断言；主核ReplaceFault谓词遗漏draft身份，把独立退出保存也误当原伤害重试。独立fixture_r3 c1e6d20fcbfb5fb636d085f0108b386b9064d3008e1eb771c07b64d539a19171仅exit谓词补draft is m.pending[draft]，全部assert保留，19业务不变，主session44655完整27方法48场景实跑。保护发布/生产smoke/同状态台账补证脚本已准备、仅语法检查，尚未执行。
- 保护fixture_r3/1795956328728390000完整27方法48场景passed/source_stable，317.700秒，来源/物理/unproven空、临时根删除。所有保护退出原断言通过，确认前失败为故障注入误拦退出保存。尚未部署保护：主发现已装P2存档缺protection而新validate直接读取，交代理定点核原Store加载与临时旧档迁移，必须在发布前解决。裴资源288ca9f2c82016b30629e4cbb4ec0fbe751e3e1850cd554d6ca7ac786c242896已主verify/读冲突；派Arendt独立P1草稿与测试，不公共/不部署。
- 保护发布前旧档核查已复现：两图setup/collect各instance/previous_instance共8份合法v257临时档，已发布Store均读取通过；保护候选全部在PurchaseStore._decode→travel_state.migrate_progress→validate_p2因缺protection抛KeyError，发生于Travel恢复前，原文件未变。独立迁移草稿仅native_purchase_store版本258与travel_state读取边界；fixed_load8场景已通过，原断线返回机制清空私有实例，无需续场补ground。主已审两文件窄差量，纯加载负向/回写验证待代理封存；未部署保护。生产22目标SHA再次一致。主另备migration_integration，保原27方法原字节，发布/生产smoke/台账准备继续。魁山P1草稿已明确严格<60是本实现解释，修正旧资源包的用户确认归属错误，旧冻结包保留。
- 保护旧档迁移manifest149269ad293ff985b0c1ef31dcde47bd20a169a38eb1f111131fb09755e93c0e冻结，主审两业务窄改及6方法纯加载报告7e3f93e8db4707b7fa5827493dd990fd37444087f2fd9c7e7fddf5f247209898。主migration_integration c7942890008859cc194abcf5b77ccd0fdcc5c23a5ae3360dd58ea33488a19c58保原27方法字节、20业务，1795958044295233100完整27方法48场景passed/source_stable，变化/unproven空、临时根删除。保护release8a3386003898d5cc5cb8aabbd2522f7ebbab0936faff8ce1632d938cf824c4af冻结21发布目标，2622输入plan通过，主session56543启动正式七阶段→原plan/apply，未计安装；11方法22场景生产smoke准备中。裴P1发现12轮高HP误进P2已交代理修窄条件；裴P2独立模块已派，禁止公共并发。
- 保护正式release/1795958407018315600七阶段passed/source_stable，报告04a7705140eab4ce2fd052d365cf3a787ea74046b067f592f3a86f3449a87747，27方法48场景；deployment1795958840664131300 applied_verified，主逐SHA核25文件一致、pending=null。生产smoke1795958940645512800十一方法22场景passed/source_stable（ea2ae35a3225c60474e856d0af3b07091ea1239baf2f1023a1bf65f800a713bf），实际生产模块、临时Role/Store、确定性TerrainBridge，生产写0/真实角色访问0、临时根删除。保护ledger df09931437348df56b4bec849ae307cd2575cdf3850b4a382e4936a6b3c8a00d原plan/apply完成，12行只补保护证据及替换已完成待办，其余705行/状态计数344/107/266保持，goal_complete=false。裴P1与P2仍独立草稿未部署；主继续保护新生产三方合并，P2截止、提示、实际终杀奖励待完整公共验收。
- 裴整合manifest f856a505cb640dd111c83f8143e9a22595c5adf55f7a0702721c57737916a7bd保15业务/13方法30场景及当前保护生产。1795960795342272900为10passed/3双图失败、source_stable：终杀/奖励已完成但缺靠近雪子生成前置；丹墨攻击经职业与Runtime两次project重复乘算；退出Portal原executed被夹具误判。独立projection_fix 9a00c7488e045f4880726f3935f7ac5ba756d666deac098215b0c2b36845efe2仅P2用既有adapter_notes确保一次投影，修终杀移动/退出状态前置，1795961204528274500三方法六场景passed/source_stable、变化空/临时根删除。final_tests 03f777c5792d874f725fece54ce8e9450c57964fcb57947314b8bcfac0e22f5d加入第四格失败跨截止与终战致死复起，15方法34场景完整公共正在运行；未部署、台账未改。
- 裴final_tests/1795961336305756600为14passed/1双图失败、source_stable：第四格成功草稿Store失败跨60秒，取消成功、failure同draft重试、无奖励/无晚提交均通过；终战死亡/五秒复起和清理状态全部通过，仅离场包计数末断言失败。主实际调用原npc_protocol.build_npc_leave确认20字节/actor偏移12，补测误按24/16。独立leave_fixture bae1920a3db7766796d3957cc955eef67bf31abbdd330bbabda6e751590f45a4仅修解包，保每对象一次断言、全部业务不变，完整15方法34场景串行中。旧v258无peidaoshi临时档两图/两slot/存活死亡共8场景，原与候选PurchaseStore/Travel加载均passed，代理正在封存来源核对；未改生产/台账。
- 裴leave_fixture/1795961634441343300完整15方法34场景passed/source_stable，来源/物理/unproven空，临时根删除。发布manifest090e623c96e5cb067fd5d6874ac6ea18014f95a32f86fd249f89f60a12f15b55冻结16目标（15业务加发布声明），26控制SHA主核一致，2617输入plan ready。主session69722执行正式七阶段→原plan/apply。生产smoke十方法22场景输入a4a908160c814a152171b93c3aa668686330925c989fda9f1323e1591065ca8f及静态plan已备；尚未计安装或改十二行台账。
- 旧魁山load_review已封存a6f14ed940791cc2dac54727eb400232b8ca0c925d5dc1a6db511412cae3f2f4，主读probe/strict复核器与README并核429引用无变化。strict发布报告e39bb003ef34e7c7d10b00e27464b97fd8f999dc7372097179f0759a7b934368、候选f986553ad586d66bdd7cee16c140d30811a5e9aa34e2517b49270a7b01b25713均8场景passed/source_stable、unproven/violations/changed空，临时根删除。无需旧魁山迁移；纯PurchaseStore/Travel合成临时v258旧档，不代表Runtime复生或实机。
- 裴release/1795961917228545900正式七阶段passed/source_stable，报告bc0a8cd9503ca3858e08b7a746a4c7a589cdd8403f014b15c981b8bb7fa703c3；15方法34场景及原76兼容通过，编译1387/封存1738/真实角色0，changed空、临时根删除。deployment1795962264359527500 applied_verified（12874825cc0a270856253fd646b9fd0cd2d78c9a182df24a0dfbb4364c151080），主逐SHA核20生产目标全一致、pending=null。实际生产smoke十方法22场景session15865正在运行，台账十二行暂未改。
- 裴实际生产smoke1795962288050458200十方法22场景passed/source_stable，报告6e67a9207baef6839550a6b849df566f8e8f952153a306f820d6641b2f9db30e；实际安装模块/临时Role/确定性TerrainBridge，生产写0/真实角色访问0、blocked/changed空、临时根删除。十二行ledger3a48b5c4ea4b0a5066a11fdfbf2753251b2213c0fcf18447d18f02dd715ee296主审原子安装器窄差量与证据合同，plan1795962478070626800/apply1795962492221019900完成并逐SHA核两文件；仅m0411–m0416/m0425–m0430推进partial，其余705行保持。当前356/107/254，goal_complete=false。原F吸墨/多人亡字转移、原动态画符、客户端实机仍未计完成。雪子Arendt、玄甲Lorentz继续独立候选，无公共并发。
- 主已读雪子八行原文、候选owner/接线/六方法草稿并反馈：退出instance=None、机关独立Terrain高度、扑击Life cost与职业防御合同、P1五十秒边界、0x533死亡包RID偏移及第三首领靠近准入。代理正在未冻结草稿修正，禁止修改已冻裴。雪子六条可执行单人机制拟推进，m0418/m0432相邻真人连线保持pending；单人四阵锁存/四草是明示LOCAL。主已备xuezi_release/post_release/ledger三准备脚本，仅语法与生成脚本，未冻结/运行。玄甲source2b45c36333eb9ecbf55996cb4e01cc7da6af8efafa18ddfad7cb8c450e263ef1主verify46引用通过，按文档360秒总期限而非Common剩60提示；Lorentz已开始独立P1候选。

- 2026-12-01继续：原雪子freeze在父输入未含两台账的断言处中断（无manifest/无公共运行）。主candidate层f9785feab462a4b3c31a88cafb6afc8934bb458d1cedc261f744904bbce6ae56保原13业务/7方法16场景，显式封存台账；integration3395d1e99139e522f0e8e30a79cd0ed2451cb23b6f9757e49dd2220c49a857f7加裴2方法，9方法20场景，保业务字节。原test_fixture仅换行差异且AST一致，保雪子父字节。1796090189449414800实跑6passed/3失败、source_stable，变化/unproven空、临时根删除，报告de81e8301eae73cec6861dc5e23f6eeae040516329f6e682295b531ece65f857。已通过冲锋/同Hit重试/四扑盾向/死亡复起及两裴续关截止回归；三失败为65601/65701超16位flow和玄甲战斗行误比完整资料行。独立fixture_fix b85a083afe757ccc4075faf7f1ad8d30ce5c5b171d5f685c2b86f3012a1490c1只改测试并保原业务，主session13090复验三方法8场景。尚未部署或改六行台账。
- 当前生产比裴部署新增career_session心法查询/家园方案分支及43个非覆盖依赖改动；原已装20目标仅career_session不同。主已恢复Arendt准备当前before与依赖闭包整合脚本，禁止覆盖其他工作。Lorentz继续玄甲P2/P3和原终杀，P1冻结f76a937047e56af0cac4ad78d61d410cb33affa7529ce3bdfa79070c05f5e747已主审18控制与7方法14场景，尚未公共运行。
- 雪子fixture_fix/1796090371695858400终杀与退出双图passed；武曲两图残伤400346/488156，核原native_shenwei_mechanics满霸气容量=HPmax，测试零伤错误。absorption_fixture1241f3f89e5ddc575d9445e09a9192ddf0a7f84f0de73f7803e1b0e97be88cbd改总量-max/霸气断言，完整1796090568483948400为8passed/1失败source_stable（报告bbaa4f1ef71e9cf6cd8c5c8f393e5ce6550dcdb6141ced74efcc5fb42b4de3f0），唯一错误为测试读Store.powers[9]，原Runtime仅存0/1/4，霸气归Effects在Store成功后安装。r2 df0cc1fc7ad4947847a566393b67d1bac3abe1cf59bcad727e467e6a9c30470f改正确owner，1796090771540352700专项1方法4场景passed/source_stable，余伤/完整霸气容量/失败不先扣/同incoming草稿重试/成功一次/QLS复生均过，变化unproven空临时根删除，报告375aaa1c9c2dd3d3b1cf6fc4927e208a697b594cb49eb363be46dafe1508b289。业务始终未改。当前生产整合准备中，尚未部署。
- 2026-12-01玄甲P1首次公共1796090863752344100 failed/source_stable，七方法均在Portal缺catalog.json未入机制。根因为freeze过滤全部reference_mechanics，原失败保留。主inputs_fix 6dedb66184f680fd9340df37b01ca278915a7a41818076f8648e62968c7c251b逐SHA恢复父裴209资料输入，业务/测试字节不改；1796091172495626000完整7方法14场景passed/source_stable、72.048秒，报告42d20397bcb22685e1c2dfde7b904212039703c50514dadb4d2f7f840a4e3afc。来源/物理变化空；P2/P3仍未接，P1禁止单独发布。
- 雪子current_baseline/candidate_r1 dca0c0ca6a49938df614788b91eceaa3c955018f90a7caf46a47b398c280cb53由最终df0测试层三方合入当前生产，唯一业务合并career_session保心法/家园方案，刷新43非覆盖依赖、补91输入；2869实体，37轻量检查通过。完整9方法20场景公共session67366已启动，尚未发布/更新六行台账。金阵60秒狂暴继续可完成的专项待代理补充。
- 雪子当前生产合并版candidate_r1/1796091290947712500完整9方法20场景passed/source_stable，119.956秒，报告1f16be5c6d41d909d9e2a83e5641bc30ab09ffd541ea955e8afb59676fcb914d；来源/物理/unproven空，临时根删除。七阶段current_release已主审，保裴历史部署证据，覆盖before及当前非覆盖依赖逐SHA核验；等待金阵超时专项后冻结正式发布。
- 雪子gold_timeout74b9c9acc24d461af636379d9b947f95194d0cefdd0828bd80a2b1158a4e9971保13业务与原9方法字节，新增金阵60秒等号狂暴marker失败重试及超时四草终杀。1796091770193277700完整10方法22场景passed/source_stable、136.779秒，来源/物理/unproven空，临时根删除。current_release47d3e8ecc969cb0c7b79459c819575122991d61fdcaa843259e3179e19aacf17主审31控制SHA，14目标/2704输入plan ready；正式sequence --apply已启动。公共后4个礼盒/家园非覆盖依赖变化已显式记录current_production_inputs，保持当前输入，正式全量重新验证并逐SHA保稳定；覆盖目标before未放宽。未计部署或改台账。
- 玄甲followup已冻结1c859dbf26fff2a38314cafde858fa29e48b71e25ef61bda59eb0ca38ac784c0，13业务/18方法40场景，继承2750实体及完整reference；主读owner/followup/18方法、verify314引用通过。P2三圈/禁轻功、P3四轮路径、40%终战与原奖励、截止/退出/复起待公共实际运行。P1当初新增owner/resource的发布before须恢复None，当前生产整合需显式保雪子接线。
- 雪子current_release/release1796092001629528900正式七阶段passed/source_stable，报告69a58b53ac8b4de5bb93767cb8deedff73ff6fec467cef253c9dcead8a734426；10方法22场景与76兼容检查通过。sequence1796091997865811100原plan/apply完成，deployment1796092306691757800 applied_verified；主逐SHA核18生产目标一致、pending=null。生产smoke current_post_release b9c3ac0f7e8d2c5ef268d5e91526a1dc79a62cdbeff1d273eb596c528e0f59f9已审17控制，8方法18场景session9066运行中。台账仍356/107/254，待实际生产smoke后推进六行。
- 雪子实际生产smoke1796092373253338800八方法18场景passed/source_stable，报告1fb7d3607c11b0a97585fe2766b493b0be88150087e18d23f6baf69454c6b72a，生产写0/真实角色访问0，临时根删除；使用实际生产模块、临时角色及确定性TerrainBridge，不代表客户端实机。ledger88339093f3f1650c31bebc40d0052598e79dee0263792d1c5f79ed96639e3fdc已plan1796092603755037800/apply1796092624502789000，仅m0417/0419/0420/0431/0433/0434六行推进partial，其余711行保持；当前362/107/248，goal_complete=false。相邻真人连线m0418/m0432保持pending。玄甲followup18方法40场景session66803开始，尚未部署。
- 玄甲followup/1796092547775088500完整18方法40场景为17通过/1双图impact失败，source_stable、变化/unproven空、临时根删除。真实范围伤害触发P2到P3时，Store成功提前删除辅助节点/HP，原伤害尾段随后取不到节点。主retirement_fix 6fa06b0eed103d5f48232c282e1f7d77101a3fb0c491e7ccdca16d91cf37d28f另层修五业务：Store只登记退休节点，原quote安装后由phase/tick/direct尾段一次清场；不重建持久HP。14目标/18方法40场景，原失败保留，原断言不删并补失败不离场/成功不复活。首个四场景专项已启动，尚未部署。
- retirement_fix/1796093279986248600原失败方法四场景passed/source_stable，变化/unproven空、临时根删除。实际received范围伤害同草稿失败重试后，P2到P3完成，辅助HP/节点不复活且各离场一次。当前生产整合器正接最终14目标及雪子4兼容方法，未部署。陆小凤source167ad089922257974b398319421372494438b714356fc7c79d76fa217b709215主verify_sources通过45来源、23原载体切片、266技能/267Buff逐字段重解析；8文档/12NPC/6AI。Arendt遭429中止，已保留来源与未生成业务的独立草稿，主继续，不计运行或台账进度。
- 玄甲当前整合器cb1464e26f58f05aea5affcd816ccb85bd9ba38a46589e37713b7ad6ebf80ee0主核22来源并读三方合并/完整闭包合同；candidate d63140898953015d337786008e92d90dad30176bee7328754fa5e888923c06d2已生成14业务，刷新49非覆盖依赖/补151输入，2921实体plan通过。22方法50场景主session45926串行公共运行中，未部署。玄甲生产smoke准备脚本已备八方法20场景，尚未绑定发布清单或执行。
- 玄甲current_baseline/candidate公共1796093850455813200完整22方法50场景passed/source_stable（ec74fbd95d3912683249b7a1bee04a73dc3add914f26528d2ef5bbc0990c5734），变化/unproven空、临时根删除。release e756220085e38ebde34235d1cb471b4d549c4fd8f73b273d763f93cd91a2e5b1主核33控制SHA、15发布目标与2771输入plan，公共后非覆盖依赖变化空；session63564正在正式七阶段并经原plan/apply。生产smoke八方法20场景已冻结绑定该release并静态plan通过，尚未执行/未计安装。
- 玄甲release/1796094212893399800正式七阶段passed/source_stable（94fe994e99824297f7083dfbca2e59c72f77eb2b7622356ecca73de24df1cb71），22方法50场景及76兼容检查通过，变化空/临时根删除。sequence1796094209019060900与deployment1796094690901108300已applied_verified（abe7f15ce5352bc6941421d40796c5bf700361967ccaa3993b25efc139749e98）；主逐SHA核19实际文件、pending=null。post_release manifest04d8708c2275590df6300fcbcaf89a63ccdeb9cb9765700969d0229b75c62982已核20控制，生产八方法20场景session4191运行中。ledger准备0f97d5b040164ce0350901b9065b2d3226ecce234ddf928476ee8e500f83148e已主读窄差量/核17来源，尚未绑定smoke或改八行。
- 玄甲实际生产smoke1796094738655321700八方法20场景passed/source_stable（da7dffe165001a56e2e6603be7a5f0f1b0a2cd25a369473dc8a42b236a7cab25），实际生产模块/临时角色/确定性TerrainBridge，生产写0、真实角色访问0、changed与blocked空、临时根删除。ledger5149bca8530d62265583a17627a36ef750ddd95bd82825421f82d5d97a871231已plan1796094924659031700/apply1796094945905138000，只推进m0407–0410/m0421–0424八行，其余709行保持；主核两生产after分别488542c29913e579877da36d12a9a12898b8d68be1a1358d2882cfa1e536a096与0699f843cddc359de67fa47081bca47f7be223a03f595593967462fbb4ef72f1。现370 partial/107 offline tested client pending/240 phase pending，goal_complete=false。原多人、239222 Behavior、原F和客户端未计完成。继续陆小凤独立草稿六可执行条目，真人连线两条仍pending。
- 万梅陆小凤下一批：Arendt已恢复并写出未冻结owner/接线与七方法草稿；主已读owner、Portal及真实书案破定/花灯测试，指出技能截止前置和同批信任归零不得被后续加分复活的边界，待代理核实修正。Lorentz只读审查书案退休，并准备保已装玄甲的当前基线整合器；计划加玄甲退休/骑兵终杀/活动路径截止及雪子武曲QLS四兼容方法14场景。主已生成wanmei_luxiaofeng_release和post_release准备脚本，均未冻结、无公共/生产写。
- 陆小凤草稿已补同批trust=0锁存，真实15306001/15308001纯报价与35秒预算轻量通过，最后第五正确案转阶段的写盘失败/一次leave覆盖补充中。主已准备六行ledger脚本020ea77cea9075251695787726019e1a4f64d831f431bc89927e258f8e0f3bd3，原三个原子安装函数AST不变，仅脚本准备，未绑定报告或改台账。西门吹雪来源0ba5ac7b2a010bffa74f17159315a00020c48144e3792bfb19b9cf8969c58271完成45来源/26载体切片/14NPC/7AI/266Skill/267Buff逐字段复核，十机制映射保分身HP及背面致死时序差异；无运行/部署/台账推进。
- 陆小凤初版c66dfffc18b672da50afad79f0e76c58e2b58c979bb3c7fe229a4ddda971c27d的首三方法六场景1796096329461585500 passed/source_stable，含第五正确案失败重试/书案一次leave与同批归零。主当前合并e83d2956e29cddb0c8ddb2e1cda9cb7f9a112e74b145c7b4e37c46077c7e41bc保玄甲和家园模板新入口，14非覆盖刷新/43输入补齐；完整1796096509383011700十二方法30场景passed/source_stable（610cbebf887ab165173a2dc98b7e0ccf6981d92cdf93ef973c0872ee992dbc7d），变化/unproven空，临时根删除。主lantern_deadline独立测试层d231e62d79de0e36e4cb897efcc0453da0e4739c2fa39fa75901fd6fcef0ea2e仅追加第二轮最后投灯失败跨截止，业务与原方法AST保持；十三方法32场景session70365运行。尚未正式发布/部署/改六行台账。Lorentz转西门候选；Arendt接花满楼未冻来源及后续候选。

- 陆小凤lantern_deadline完整13方法32场景1796096733060640300 passed/source_stable（ce35613c7ae258ef60e1ec00602affbdb6e07b739a480e0e4265be08de067372），变化/unproven空、临时根删除。正式release ac3fc1b9d6fe7e4c1182f31eeddabf498f0f020535ceb8898b7ae86f86711f89的sequence1796097005340997500首段失败，未部署；沿用裴runtime_dependencies漏掉玄甲继承150项，首个缺失xinfa/quest61951_original_rules_20261130.json，原失败封存。新release_inputs_fix f0b4a9946ba5b90b77891256b00f719b8954e38933bd3a5410232371702f0fdd仅补父玄甲依赖并核实际部署SHA，33控制/14目标业务测试字节一致，2810实体plan ready。当前housing_template_books新f9b7442ae249bbe6f12a44c5a6de51e95cd1e76b0cc7e9f6f01fc1907d09ff34已显式封存，完整七阶段与原部署plan/apply开始，尚未计安装。

- Lu release_inputs_fix首轮sequence1796097332872633700在起跑校验被并行gift_simple_rules变化拒绝，未运行/部署。r2清单18407fe24b37dc34502fb3aba9e92a01c32b7c17d5a0e189a8a71cde36a820cd的sequence1796097369131198200及validation1796097372883723700已跑完七阶段，但最终origin_source_verification因housing_template_books.py/housing_villa_placement.py并行变化而failed/source_stable=false，覆盖目标变化空，未部署。公共及兼容内容通过、原freezer通过，失败报告保留；需稳定当前输入后重封发布。花满楼source1cee9c1f4eed70e2d69bbe83e19e33c835c236b3d582cff21820e2b8159f62ad主verify通过46来源/42切片/25NPC/12AI引用（11唯一）/266技能267Buff，候选由Arendt推进。

- 主已完成妙月从龙玄source草稿采集与封存2914a930d488420bee193635733d8975f9bbaa5168c7bed7ffea486f42618a30：8文档/16NPC/3完整AI/351技能/276Buff，45来源、24原载体切片/全部字段重解析passed。矩阵保留文档35秒与原45秒、普通2/4/4子调用和挑战4/6/8、文档79/49/19与未解AI80/50/20。原F/Behavior和真人共享仍未实现，生产及台账写0。已发现别业及商城礼包对话持续写入共享依赖，向用户提出发送15分钟协调消息的明确授权请求（工具要求），未获回复前未发消息。主转推进独立候选，Lu生产未装。

- 西门候选dfc05c5fd10edb5c934dac302ea63d4061ddb83017ffb526b4b25d32bc7cd422主核47引用和2958实体plan；公共1796098391038018000十方法20场景九方法通过，唯终杀方法双图错误期望首领2后整场complete（实际active符合仍待第三首领），failed/source_stable（e19b305aca673bda5bd5e3ed8da4d4255f18a24062b48e378b67f3f207528182），变化/unproven空临时根删除。主terminal_fixture07ddb419181de7fe329fc4874c0a61d9d17c17edddd50d27ee9dbadf536b61a0保12业务字节，只改一断言并加clears=0、run未结束、第三首领原HP与衔接不重复奖励；专项重验启动。Lorentz准备保Lu/Xuan的current_baseline，不生成候选。容素问source d1f121e34f6ea747f240052265484c55994a5b945c6e7a8caca733fbed92bb49已封存/verify通过45来源、38切片、27NPC/6完整AI/351技能276Buff，八文档矩阵完成，生产台账写0。

- 西门terminal_fixture/1796098766582466600双图衔接第三首领复现实际缺陷：普通攻击environment=None时方向分支引用条件内导入XimenHit，UnboundLocalError；原报告failed/source_stable并保留。主direction_fix 6ada3e92e1a73fedfd1e911a6b7a74af72ad2d08ddd6bf714b485428e263f17d仅在该分支加environment is not None，所有测试原字节保持。1796099089913183100专项双图passed/source_stable（022066ae7cf671f3a4e7c487f3fd69c51b0656b361629128af9f945f7d590bf7），原终杀/奖励一次/第三首领原满HP衔接通过，变化/unproven空临时根删除。尚未接当前生产基线或部署。
- Lu release_inputs_fix_r3 a0720110275684216f92bc7a051a593f0c2f11e7f82e474ed71b7ee4943a4b39已重新封存当前5个变化依赖，主核33控制SHA、14目标与r2业务字节相同、继承依赖不变；2810实体plan_ready。共享文件已数分钟未写、相邻对话处于测试，主启动session75325完整七阶段及原plan/apply；仍保source_stable门禁，尚未计部署。新post_release_r3冻结绑定该release，runner b680c5d8fe94076157efa0776bbfb1c3652632d9ccae7c6dc1e2245a948ffad9、inputs 3863ac29acc9c9a4cb26c298c0c23621eb73d4a17d33e1fde0f0e6c5cd9f01ae；九方法18场景未运行。跨对话协调授权未回答，未发送任何跨对话消息。

- Lu r3/sequence1796099293593035100与validation1796099297729852800最终七阶段全部完成，但origin_source_verification发现housing_template_books.py再次并行改变，source_stable=false，未部署。不得使用该报告绕过门禁；本次失败保留。相同发布窗口策略已两轮失败，停止未经协调/自然完工证据的重复七阶段，转独立Hua公共。
- 西门current_baseline首版1c6abde9748387d5d267e37dd89bdf325e902ddf54e467edd25751f1c90f05a3主verify44引用通过，读installed_lu时确认部署集合错误：14业务发布目标另有4正式生成物，部署共18，原脚本要求集合相等会拒绝。已交Lorentz另层r2核完整正式输出集合/对应SHA；未运行候选生成。主西门十行ledger准备906d1368215d88d496c10dc693f781ce3b0a6f5980ed2f281b15e8c2203182a0已封存，三原子函数AST不变、未绑定报告和推进台账。
- 花满楼最终completion_tests 8ba898b1014ab244375efa706a5a12265f076285d192a408ad9376214c57af4e主核61控制、全文关键owner/接线/9方法20场景，新增整场complete/clears=1/run.complete三断言，原129断言保留。开始主串行公共；Arendt转从龙玄独立草稿，后续Hua公共失败优先修。未安装Hua，台账仍370/107/240。

- 西门current_baseline_r2 ae9c2f129a906adb727ba6b7113db1df96b7a6129b2182dfb3332ad20268508f已主读修订及verify16引用passed。实际部署必须精确release目标+四generated，applied集合完整、generated SHA和来源绑定正式artifacts；七阶段与plan顺序严格一致。代理用真实玄甲19目标记录执行合同正例及11负例，主已核记录。候选仍待实际Lu部署；未写生产。Hua session89974仍进行，日志已出现挑战阈值及双图雷/条测试失败，待完整回溯定位，不先认定业务根因。

- Hua completion_tests/1796099705311506400完整9方法20场景4方法通过/5失败，failed/source_stable（7ec0526fe947ae01ba0bb7174128dd3391a453d372c4995948fb40d6caa06ec5），变化/unproven空临时根删除。四个挑战case卡首轮finish_wave；普通救援poll639读取主首领无visible字段报KeyError；双图雷条停在后续已锁雷命中。Arendt另层负责挑战helper诊断及主首领一次leave，主独立修雷条。
- 主hazard_geometry_fix cfc69d23220beae2bd300f68f571bf7e15da6243ad7c766d947d8450da85eebc：用原NPC属性和原技能双图纯报价复现雷锁点距血煞400>原标量300，条远角2014>标量2000而被target_out_of_range拒绝。HuaHit.quote只扩大本次已捕获命中的标量射程到实际距离，impact原锁点圆/锁向矩形/高度不变，原技能系数及原职业尾段不变。原132断言保留并加后续雷正伤、条远角正伤/一次。专项1796100158727910600双图passed/source_stable（16d5795f58ac1ca0401d52d5129f5d4db713ae314532179caf72c440e8b13515），24.951秒，变化/unproven空临时根删除。等待followup_fix合并完整复验，未部署。

- 花满楼followup_fix 9803a91c19e9549c4d453a34d3caf4284e0a56f921ce5522ebd40678f06e1df3已主审：rescued按主首领生命周期一次leave后卸载owner，删除错误visible读取；挑战首轮原FAST单段3623970小于所需5109871，helper在未到锁血时再发一段真实FAST。主combined_fix532ce9229f27db3f6faedc061bce2bd397d090e05dd3e3e1a82e06b62f48638f叠入几何修订，14业务、原132及几何5追加断言完整，runner字节不变，2978实体plan通过。
- combined_fix/1796100654341426700完整9方法20场景8方法通过，唯挑战same_received_body_and_eye_zero在等待m.closed失败，仍eye未锁存。报告5c7ebe9816daaad4fac22ba6335a0609f7de16a37d7ab8d2795519f4b3c1e879，source_stable=true，变化/unproven空、临时根删除。救援奖励/整场complete/一次leave、自然耗尽/五秒复起及雷条通过。Arendt优先独立aoe_precondition_fix诊断攻击15308001原伤害与双受方，不放宽同批双零断言；从龙玄暂缓，无部署。
- 西门release准备69af5f43832e86f5899da580328e88fc79e01b789bf218ee59d1f5744523b7a4与post_release准备03da6e7904e03d54ab92d325779ed2cc2e36d375b980739226964db3c7a203de主核27/15引用passed，审实际父部署/四生成物/继承闭包/首领2初档合同，候选与报告仍待实际Lu安装。主Hua十行ledger脚本准备42483e449db1c5f524c6c546fac31e4a72d065ed37f0841608e38a1d10c712d3，三原子安装函数AST保持，仅脚本，未绑定报告或推进台账。Lorentz准备Hua当前生产整合器。别业对话当前systemError，礼包仍active；跨对话协调请求未获回复、未发消息，继续等待实际稳定窗口，Lu未安装。

- Hua最终aoe_precondition_fix 06c5364b7b4cd3fadc854b584412c289b9106087dcd663298d2ad3dd163beed9已核124引用、14业务原SHA、137断言。原power只设外攻一亿、内攻0–31，挑战15308001单段6142322小于血瞳6979400及本体余血；唯一同批法外攻设3亿，仍一次真实received且全部双零/失败/无奖励断言保持。完整1796101260993367300九方法20场景passed/source_stable，637155fcdd144086f7090776b3417e9e3a7537151d0e507e956b8a1f0999693c；变化/unproven空、临时根删除。Hua未安装，须先实际Lu/XiMen部署再当前生产整合。
- Hua current_baseline 1fdeef54f4d705e7ebab7f733b22072b3c2a54f5c2543c2fad37554ff3aeba96主核52引用并审wire.patch/prepare.patch，11原hook逐字节复现、保四处安装尾段AST及Ximen方向前置。release准备bd6e71cc0623f150b84fb9fa358716c470cec428a27f05b362703f3b0f4dcdf3与post准备0c5ff3489fd0db4deae5449fa6156a8be041df02185af4133b9518e7d2f4b487主核27/15引用，审父实际XiMen部署/完整闭包/九方法20场景及boss3 prior_dead=[1,2]初档，尚未生成实际release或smoke。Lu r4目录仅复制已审三脚本，未封清单/未重复七阶段；礼包持续新turn写生产，共享稳定窗口仍缺，协调请求未答且未发送跨对话消息。
- 容素问护盾新增原行为证据miaoyue_rongsuwen_shield_behavior_20261201 manifest2a365bd40fcd5b30e6d86e2c967b8d1e4b12f15ea3a7dfdbc4ab4b5cceb4dc5c，完整43235行2063字节及下一行5字段边界通过；复核audit0cd3ec998ea88189bc3e5d6ed269cf57d844d2c29033f9182e4b91f1268c328a核实际TableBin切片/父SHA。该行仅两条持续特效，五高级花奴出生AddBuff43236，原逻辑351行包含数字字符串搜索无43235/36引用；无法据此恢复服务端破盾/持续期。Lorentz开始容素问独立六条P1/P2/严格<10%候选，P3两条盾保持pending不编造破盾；Arendt恢复从龙玄owner，尚未冻结。台账仍370/107/240，goal_complete=false。

- 从龙玄台账准备器77d23d332b3834922410ad2c60b9e59fdb3d2bc7677098e2e342c00e37be1681已独立生成，31引用SHA核通过，三个原子安装函数AST保持；仅m0463/m0464/m0475/m0476，真人配对四条明确不推进，尚未绑定实际报告或生成scope。主只读草稿发现speed_frame until/接线until_ms字段不符及weak误锁当前HP，已交Arendt修并要求真实路径覆盖，未计业务验证。
- 苏夜来来源miaoyue_suyelai_source_draft_20261201已冻结4bed65696c5b2fa364f52b304461f7fdc219b82f8ccf917685a8f28568573eb9；8文档/43NPC/3AI/351技能/276Buff，48来源、51切片与逐字段重解析passed。首轮缺共享AI20254601失败保留；用已冻结容素问原偏移1465294945重新核TableBin5412字节补齐。矩阵明确25秒首次/窗口、蝴蝶9秒自杀/20秒颜色Buff/另技能15秒读条不可混同；治疗名Buff只证速度+100，治疗量、爆炸调用和多人连线仍待。本轮生产与台账写0，仍370/107/240。

- 从龙玄draft 7f9ab1df74c49b51cc2b14b4685aaee7c7ff72e7743362ea848b3edbd472704f完整公共1796103095159908800九方法20场景4方法通过/5失败，报告6e996c4da31d7a1a773dbca029cc1c93eee990babf2975c92cafc9965fcfef1c，source_stable=true，来源/物理/unproven空、临时根删除。八水命中子场景确认prepare_stage另追加speed_receipt导致职业Action封存casts冲突；双图地形未就绪测试原Portal正确409拒绝，测试错误期望202由Arendt另层修，业务不放宽。
- 主water_store_fix 04737a7f0af49a6086437799ea764e23188185a6c181ed4065577e83fef34e65仅改从龙玄owner与speed_runtime：移除独立speed回执，减速复用同事务最后真实命中/marker/玩家伤害回执，prepare_override仍验证before未提交及draft存在；职业Store校验保持。原断言保留、增加5条命中/到期回执检查；2987实体专项plan通过，session2150跑2方法6场景，尚未计通过。
- 从龙玄post_release准备fa4acec4ddf13738cd300666722f2aa29e7528e1196ec8083ea4610556526338已静态冻结：5Python编译、9首档负例、20owner/4退出计数、原smoke引擎字节一致，14引用核验通过；无smoke_inputs、无实际生产smoke。release仅prepare_package.py待绑定Arendt最终current_baseline。台账及生产未写，仍370/107/240。
- water_store_fix公共1796103821483568100两方法六场景43.696秒passed/source_stable，报告7b7a8fd56be4720ae0beee5a0e9a16474e0e9dce3936ebeba3dae11da2b403c0；命中原receipt与减速同Store、失败同proposal重试、七秒到期marker、双图退出/脱战速度恢复及一次leave均通过。变化/unproven空，临时根删除。交Arendt合并ground_exit_fixture 1da68b9656ede65c54c57d89311c24cf7e32a438bde17f445a7c92405ca49b6d（主71引用及patch核过），待完整九方法。
- Cong current_baseline 19f9e193d10dbd896c3413a72d407608f77b8e41d857b9d28f6d456a68180e1b主核50引用、wire/prepare差量及真实Hua部署/四生成物合同。release脚本准备d619c182f4caadd7500ee220b736562894059a18a6326cee2505672ae954aed2已生成并核22引用，8编译、三继承AST合同、两七阶段负例通过；尚无真实Hua输入、未生成release候选或执行发布。

- Cong combined_fix 3858036904f38c5611bd5f9febf85213a655e55c7f870cd111584b401e384911已主核102引用、16业务保持water层及162断言，2999输入plan通过。完整1796104133708817300九方法20场景passed/source_stable，报告e89421f3a0ca71915ab1dbf1697b7df7d42cb1029171ed350527a1653e5cc051；四钟轮/弱态79-49-19阈值/终杀奖励一次接下一首领、水风几何、同Store减速重试、退出脱战、钟截止、死亡五秒复起、未就绪地形取消均过，变化/unproven空、临时根删除。未生产部署。
- Cong release_r2准备943ec4f71234395eb2a0c80460a43de814a44ccb7e444e0b67ff16ad9ca26e9c修正模板复制的万梅/花满楼机制注释为妙月编钟水风，发布引擎及合同不变；首层保留、后续采用r2。
- 容素问draft 5f2752b8ace31f54a24a0c2962cb5da0b1393e2fc17c99947f0ccd1adb587c92已主核47引用、关键owner/职业/清场接线与12方法28场景，2993实体plan通过，session63110串行完整公共进行。六条候选、盾两条pending；普通引用202546花奴原381700HP、隐香普通10/挑战6层、严格<10%同伤害Store原首领2奖励，LOCAL规则已明示。尚无公共结论、未安装。

- Rong完整1796104281643758200十二方法28场景11方法通过，唯一area_damage_minion_and_boss_retirement双图等待同批done Store失败，报告5ef1e913e04fe080983b1874d69ab3a8a10df5c3bcd24d76335d47ffb8409fb9，197.823秒failed/source_stable。花田/原击杀解药/回血、同色清香、爆香迟6秒重试/绝对虚弱、付费免控与解控、满层等号抢占、严格10%奖励/第三首领、死亡五秒复起及退出均过；变化/unproven空临时根删除。普通现场仍p1花奴已死、挑战p3本体未到10%；Lorentz另层核AOE几何与伤害前置，未把失败算业务已通过。
- Rong ledger首层7f86bdfafab09cc96f5d0bdd598f2b9712886a2c4b3ef52a15b30c1828efc15a保留，主审发现继承首领1身份；修订r2 54faa62e288a25b8bb0bebbd113ca7bc77ac51757be5b9833b302de3046e9307改为11626:2/11627:2、owner boss2及prior_dead=[1]，三原子函数AST不变，仅六条脚本准备、无scope与台账写。
- Rong post_release脚本694d0585af6cd8d009ecc8d87ceee8cd24f6aaf315f7666edc047170764dbce8已生成冻结，5编译、9首档负例、12方法28 owner/6退出计数、原smoke引擎字节一致通过，14引用核验；初档仅首领1 dead、boss2原满HP无前首领HP字段，动态最终release绑定，未生成smoke输入或运行生产。

- Rong aoe_fixture_fix 777062fbba6b6d024fcd4482437c81ab76165be763b90db87fb996e67321a346已主核67引用及patch，13业务原字节、151原断言保留并加7条。普通矩形漏首领、挑战三亿外攻不足的前置根因由原几何/48纯报价支持；仅合法站位和六亿外攻修订。专项1796105320253468600双图passed/source_stable（f7f5201396a1a4508fc06bfa5f35362140fb31e6b72ce496754fa550a4d09e2f），完整1796105388566860400十二方法28场景亦passed/source_stable，变化/unproven空、临时根删除。未部署、未推进六条台账。
- Rong current_baseline 8c6d804c1510ff3c7ef1a72e9f62bf3397bc54ad7373654a9ee4e24bf32d321d主核56引用及prepare/wire差量，十原hook复现、保Lu/Xuan/Ximen/Hua/Cong与水fix、实际Cong部署及四生成物合同。主release准备3dd452e329fc2d782c50e84720cbd3704b57dfdb973d9eafc4846a4ffe7064b8已冻结，8编译/3继承AST合同/2七阶段负例/22引用通过；无实际release或smoke输入。
- Cong water_receipt只读审4598dd3613dc69ed108377211a07ee5ff374d99b0686481e268eb08a62ac468c已主读，玩家phase终杀、职业tick终杀、来袭致死均存在速度准备前的新回执，无确认缺陷；减速与三终止路径组合仍为专项覆盖缺口，未冒充实测。
- 苏夜来selected_behavior初版a3746ccbb009d892f16f46fbf85bf6c217ab28eefb4b21d57a7ea6ed103921b4因Buff按逻辑ID选取，关联结论弃用且原包保留；r2 887ea86df80962a284644878267fbf44ee1dd666bab36efbd98cee131b37843e改按真实dwBehaviorID，五完整Buff行43416/17/18/19/43455、九未知边界保持。主behavior_audit3055f43f663e47290c0208014910ac318b0c7b8469c571a8f2e4a842ed6a4051逐原载体切片/两解密表/14映射/五行重解析及九失败边界复核通过；296229补既有damage结构后仍停203316的m_vecCurveBeheaviorSet，未取得完整新skill行。进一步反射交Lorentz，Arendt开始独立苏夜来候选。现台账仍370/107/240、goal_complete=false。

- Rong完整1796105388566860400报告SHA57999f441dde72f5e1f3d73d6a6d50d5cd783620691125090ed3bdc8d87c8144，218.508秒，9产物逐SHA核过。Cong新增water_death e6075d867ecda8330f0d1e5deda53b77b1518b0f4d0f62b4e8b19520f684e527保持16业务和原九方法，只加stage0水减速→钟截止死亡的同回执/同proposal/速度恢复/五秒复起方法，3006实体plan通过，主session94320专项运行，尚未计通过。
- 公孙灵source57d3445d0ef5356587075fc9137b8a83b658aa3b0e24526a9dfcd2b5e566480a已冻结并实际verify：16文档/22NPC/7完整AI/317Skill/234Buff，45来源34原载体切片和完整表逐字段重解析passed。普通三种浑脱舞魂模板与文档五分身数量解释差异保留，原CD/读条和文档窗口分列；44048四层及44049两层清44036原表达式已复核，不把计数推为实际出生数量。没有业务实现或台账推进。

- Cong water_death首层e6075d867ecda8330f0d1e5deda53b77b1518b0f4d0f62b4e8b19520f684e527普通前置HP299999先被水杀，r2 5ed97eb4d0bdc1a1cf74ad2458b868fc7ebdcd7f4672c4a744102217c2d4d569普通HP700000在水后剩368103不能被钟300000致死；两失败报告保留，挑战均过。r3 e9fcfac39375cac3e5886131522aee68474a52abbc5dd107e910d8a59c4028cc按实测改普通初始600000，其余断言/16业务/原九方法字节不变。专项1796106562019115500新增1方法双图passed/source_stable，报告d5dafb96cf846f0a2d29ca71ae1c0a60583bd10082065ff3d8d1c3e1aefee2eb，主逐SHA核9产物、变化/unproven空、临时根实际删除；真实水减速中钟超时死亡、Store失败同Hit/draft/receipt/speed proposal重试、速度安装一次/基础速度恢复、节点一次leave、五秒复起通过。最终候选更新为r3，原9方法此前完整通过，未声称本轮全10方法重跑。
- 李青莲source df98282f9f4dc2cf6c36aa6c57054e61fe2b75d7a7f31e7d9fc51c292f5e7893已冻结，实际verify通过14文档/13NPC/5完整AI/317Skill/234Buff、45来源23原载体切片、完整表逐字段重解析。矩阵保留文档200秒HP<50%且首领醉意>50与原客户端动态欣赏值的判定差异；玩家100醉意失格与首领醉意归零分开。原取酒600ms/对饮1000ms读条及各30秒CD均不替代文档酒坛7秒/对饮9秒/白鹤3秒。业务、生产、台账未写；现仍370/107/240，goal_complete=false。

- Su ledger脚本准备927543927c6f98eb97638fadf37c6cff5e0136fa3d820ced18510da4e8f640e9主生成并核31控制、三原子函数AST保持；boss3/prior_dead=[1,2]，仅m0472/73/74/m0484/85/86六行，真人m0471/m0483不推进。无scope与台账写，等待实际报告。
- Su reflection_followup dc1d86f83f35452710c00487ce9ca00d9056204cdce7c6ad82f661aec76ce1a5主复核75引用/15native/5archive/14行重解析，五schema、新完整296206、八未知。主reflection_tail fa10ab7c509064339fa69bd8c7e9b0d56eac6353e122d9c00b900666e88456fb再补四schema、12原生切片，新完整296209/296218/43440/43443/43445/43447，父六完整字节与逐字段不变；--freeze及--verify均passed。四颜色原临时显示技能296260/263/266/269已与逻辑Buff43444/46/48/50及Behavior43440/43/45/47关联。仅证明客户端显示，未推为服务端learn/use/原F或真人拉救；仍未知296229 Dash stop203663与43423 Freeze stop125394，均未跳字节。生产/台账未写。

- 用户2026-12-01确认李青莲按文档双指标：200秒内首领HP严格<50%且首领醉意严格>50，注明本地规则。原动态欣赏值未证明等价，不编造公式；m0506/m0526仍需独立覆盖。已交Arendt基于df98282来源准备独立候选。
- Su reflection_final 7e9620d659f406043c7c1589549b3a6859f56eb44276f8cf79c2205af04a42be补Dash/Freeze两结构、六native切片，--freeze及--verify实际通过，新增296229/43423完整，父12完整字段/边界/SHA保持，14指定行全部完整、unknown空。客户端表现不等同服务端调用。Su draft d8bb353a80849be10b6549978859b4b9aacf28d39a6b54e0543482015dfd413c主核50引用/owner与终杀尾段，2971输入plan通过；12业务、10方法24场景主session90231完整公共进行中，未部署/台账未变。

- Su首轮完整1796108060809607900报告13e4baaf0590a7709d8289985fff7d3c30ecff825aab2925f78baefa427ac5d5为8方法通过/2失败，source_stable=true、变化/unproven空、临时根删除。两项均actor=0自用技能在原received前被夹具错误套首领3000cm距离断言；主fixture_fix 42a1bdd7f8d24ea1e1d59094a174352cec7f79a566f98608d2b43698eba20096仅改SuCase.cast条件，保12业务/四其他测试模块/原断言/runner字节。2977输入专项plan通过，session42987两方法4场景实际运行中；未安装或改台账。
- Su post_release脚本准备ba61eedabe675a89445e46fbba1b5402de1ed21bd748df0421291732a448d8de已完成：5Python编译、9初档负例、10方法24场景与最后退出6场景、boss3/index2/prior_dead=[1,2]和原满HP、原smoke引擎字节一致、14引用通过。动态最终release绑定，尚无smoke_inputs或实际smoke。

- Su fixture_fix 42a1bdd7f8d24ea1e1d59094a174352cec7f79a566f98608d2b43698eba20096专项1796108730732520900两方法4场景passed/source_stable（1e96f672b708a8f9d4b4d5c292eeffb4ef55ff7fb2926cd6e5ee7cad3f039aa4）；完整1796108867186989500十方法24场景passed/source_stable，报告d5a5f4bef1821eccb2d0039f76e719aa6f0e74876d94b6a61c82b3d3f13eccc1。主逐SHA核9产物，变化/unproven空、临时根实际删除；穿柱/严格60与原奖励/截止死亡/红圈实逃实伤/蝶9秒与12秒独立/颜色20秒/实付武曲/五秒复起/退出均过。未部署、未推进六条台账。

- Su current_baseline 694c5630d5041db132b6cc3de7044ad7d58f2927bf138523b9bcfb99f2c80698主核47引用、wire/prepare差量：九改动hook＋原Portal第十份字节复现，保玄甲/Lu/Ximen/Hua/Cong/Rong与安装尾段，动态最终candidate及真实Rong部署合同。主release准备9ca6877bbace361fdf9e388c7e1993fc00b8b8ed77f6df798c20ca382c9dd9c9已冻结，8编译/3继承AST合同/2七阶段负例/22引用通过；无实际release候选或安装。
- 朱雀source fcbf003b61c529f49ad802e91abb3c2cba112780815c48672656b358e9aab7a4已冻结并实跑verify：10文档/48NPC/22完整AI/317Skill/234Buff，45来源75原载体切片及完整表逐字段重解析passed。首次128KiB范围缺13AI记录保initial_ai_search，扩大主AI后1MiB定点范围完整齐备。原涅·六境与文档六镜名字差异、8秒整段与零读条、惊尘寰子段2秒/0.5秒、无·烬劫2.4秒、文档三位面10内单位缺失分别记录；44452–54支持低血增伤与未同步击败则重生，但公式/窗口未建立。未业务实施或台账推进。

- Cong最终water_death_r3 e9fcfac39375cac3e5886131522aee68474a52abbc5dd107e910d8a59c4028cc已补完整公共1796109509511348800：10方法22场景passed/source_stable，报告89741718242795a4ec0d540b0fb3243e6369fd62cc91186b6e07d6a49cb89748；主核9产物/变化unproven空/临时根实际删除。此报告可供最终同一清单全部方法绑定，取代仅9方法父报告＋1方法专项的分离状态。未部署。
- LQ台账准备638f30d1ffcf989938bbc401a1e0e44c7cc5644faac920a0f59469a73b6bcbc3主生成并核31控制/三个原子函数AST，12条m0500–05/m0520–25、boss2/prior_dead=[1]，其余705保持，动态欣赏公式m0506/m0526不推进。仅脚本，无scope或台账改动。

- XiMen最终direction_fix 6ada3e92e1a73fedfd1e911a6b7a74af72ad2d08ddd6bf714b485428e263f17d补完整公共fixed_ximen_validation_1796109777321475600：10方法20场景passed/source_stable，报告bb32cec3cd6109354cdfc4f8f166cd2dd9a48be389a5a45aaca181b159b7fe92；主核9产物、变化/unproven空、临时根实际删除。用于最终同清单全方法证据，未部署。

- 朱雀P1首层3bea7b193e3712b72bc78870783ca4c30b20b648a213f36b9990bb62b51a53de已冻结，12目标/6方法14场景、2986实体/343继承reference；21编译/12纯边界/8原报价通过。专项1796111554118479300两方法四场景在首次Runtime.reset因current直读未初始化document_mechanics失败，报告a25e07bb35a02f5a1a8c2be78d955900ea0cb60f794f11b5e2b09e8059cd667e，source_stable、变化/unproven空、临时根删除。另层lifecycle_fix39b69304e7bb3222ffd8c1e9f66d2d74d0336b0f3fe744930a9687795135aa92改初始化查询、三处错误expired类型表及XiMen/Zhu方向无environment守卫；3边界/2无环境案例、五测试模块与runner原字节保持，2992实体专项plan通过。尚未复跑或部署。
- 李青莲draft94b5577c6060ba1181aee272a12d9e2d1079bdc68d612954b833c95c3baac6cd主核47引用，13目标/11方法32场景，主session84153完整公共正在执行。公孙灵开场b36120354eefd42a2e8c4152335399a3b9048e92074c3f023dea5bf2cd3a41a0已收到，11目标/9方法20场景待主审及公共。未生产/台账写入。

- LQ完整1796111830496840400实际11方法32场景10过1失败，报告8a867457898c65f103721fe389d039a175744d256eac300665bfe29900f0ee52，source_stable=true；主核9产物/变化unproven空/临时根删除。唯一strict_hp_positive_reward_retry_once_and_third_spawn双图完成正HP奖励后，原boss3普攻进入父Su继承XiMen方向未导入局部变量而UnboundLocalError。已交Arendt新direction_fix保原测试只修environment is not None；其余醉意衰减/四阈值/酒坛/对饮/白鹤/200秒/双失格/武曲与死亡/退出全过。主转朱雀lifecycle_fix专项session44395运行。

- 朱雀lifecycle_fix专项1796112153741787500两方法4场景passed/source_stable，报告ac8a17596bf64ded2da7e8adb18b28a633775bc6936e4db67d0280ec7c156292；完整1796112274910986000为4过2失败，报告4abdf67cdc4c7aa35af88c6cee301ae531ef2c170f3e7cfb166d4bd628f8d12d。两报告9产物/变化unproven空/临时根已核。失败为终杀过早closed检查、pending退出故障夹具与脱战token实时比较；Lorentz独占event_position_fix进一步确认并修真实Hit来源/防御位置不一致及sync_nodes覆盖原职业目标位移。首三跳/凤仪/地形等待/实际死亡五秒复起通过。
- Gongsun开场b361完整1796112456011352700九方法20场景8过1失败，报告1ecc6333b06793f03b6392e1b38d721595bd4e629009df713839697752fcb5e9，source_stable、9产物/变化unproven空/临时根已核。四退出场景均主actor leave0，其他清理/HP/同draft断言过。主exit_fix d8dd1fce9c247687782c790335e0774fd09f7815389a95146a55aa28300728ca仅Runtime.reset在成功转场清boss前排一次leave，原全部测试/断言保持，2991输入专项plan通过，待公共。
- LQ方向修订0f929c27c69a05dcded45d29ee479c001a58e09fece0d790eb87d481f85dfab9已主核63引用及单行差量，完整session1708执行中。current_baseline f13cd63c268602dce844479f556ea1ac6eced938c076895c5c5b383c25e3a743主verify48与wire/prepare差量核过；release脚本676ba331ac69c24d0c2578a6add00d17b4c1f0a5b551ea87aa6c4f75b0a9afce主制8编译/3AST合同/2七阶段负例/22引用通过；post准备d8aea5c1f6f81f871c0732b0a48eda8176dbf8560028108173fd81f8b3101dc2五编译/9初档负例/11方法32场景/退出6/原smoke适配一致/14引用通过。须真实Su部署，未生成实际release/smoke输入。Cong review附录0656d329fe138a1dcb228be657e49c022bb3d660661a0577b148156e4a93cc1a主核6引用；其正文只到旧9+1报告，本轮已另有完整10/22通过。

- 2026-12-01 LQ direction_fix 0f929c27c69a05dcded45d29ee479c001a58e09fece0d790eb87d481f85dfab9最终完整1796112785256885300为11方法32场景passed/source_stable，报告f704522391dc3acbdfbfeb79f029dc5cd5b8a2c3595ddfe12cacd5c11c7469b5。公孙exit_fix d8dd1fce9c247687782c790335e0774fd09f7815389a95146a55aa28300728ca完整1796113166150519600为9方法20场景passed/source_stable，报告0107d0c0d66f7b65e1fb255b91903ec47de09ebd744accd5826ec1fad960aa61。主逐SHA核各9产物、变化/unproven空、临时根实际删除。两者未部署。
- 公孙post准备2f8a6d6395e7dca556cf4577fee8f1b551e287dfb178cb57b0b3960898bf2353已冻结；ledger首层boss/schema名错误保留弃用，最终r2 100d5755f7aae8ac035fcaf91548aa9c29b1b17c2e03bdda5ad262c9392ddecc仅m0487/m0507、boss1/prior_dead=[]，其他715保持。朱雀ledger680d1c385bdb1c460f546efd1ac9c990b9ae0e61fa41813ef59cd1b55de1ef6e仅m0496/497/516/517、boss3/prior_dead=[1,2]。均只脚本、无scope或台账写。
- 朱雀event_position_fix38e393d990bc76fd75ac08343145a182fa3066bbcc78d8e73ef74b6d50d40773主核97引用/三业务差量：jump原incoming_source使用封存地形落点，伤害与防御距离/前后方一致；仅成功jump尾段安装落点，普通提交不覆盖原职业目标路径。原六方法全部断言保留，修正终杀原3秒退休等待、pending故障同draft边界及脱战旧token；加2方法4场景。完整1796114822211448400八方法18场景passed/source_stable，报告23eba16d3b21a40c547d53975b595d47f80984b8da4020ab8ace703a85d22da2，主核9产物/变化unproven空/临时根实际删除。未部署，P2/P3/六镜与真人继续pending。
- 公孙current_baseline36c0c624af87b39a71421fdce4f876559b0ebc19a6ddc6729f2183f54c0f4ad1已主核49引用及接线/合并差量，动态最终候选+实际LQ部署，保原测试/完整reference与四generated合同。主release首层91371ddedc884bf3f6241e4e1bd8d44fe4f09eecdeda7ac35d214b445246fde7冻结后发现父schema仍为miaoyue-liqinglian，保留弃用；r2 7889505f32adc44fa579da468ca85b96ac82b321a782de8d7a1124b7b118fa00改正确tianyuan-liqinglian，8编译/3继承合同/2七阶段负例/22引用通过。未生成实际release输入。
- 万春流source185ed4a95ed679f849c68c69eaf89bb0c46319ca720a293722d7358070b62849实际freeze通过：10文档27NPC3完整AI523Skill307Buff、45来源35原载体切片/逐字段重解析一致。原恶煞神医由WanChunLiu IDName对应，普通202541/boss2模板20258681 HP38941600，挑战202542模板20258101 HP91003000。取/炼/投有原技能和需求标记，文档三轮60秒35/33/30、药盅10秒、点名5秒及药火三叠与原调用证据分列。Arendt独立实现取炼/求药候选，先核单人2秒投药CD与35人60秒可行性；Lorentz独立朱雀baseline。两者不运行公共或写生产。
- 共享礼包对话最新turn01a230c7-1011-7851-b89b-5c4f7ab0370e因工具模型会话上限failed，当前cursor d7fba950-b3ba-4ee7-8089-6407de64be38:1；只读CIM查询无python/pythonw进程。主Lu r4 prepare实际被career_session before变化拦下，未冻结/写生产；差量仅家族贡献道具replay入口四行。主新current_rebase层保最终13方法32场景与已合玄甲业务，三方保该四行并刷新非覆盖输入，准备新公共及七阶段。台账仍370/107/240、goal_complete=false。

- Lu current_rebase/candidate1e951f70afa1d63b9b691e228aee88c9a2cfa2e630c1a1f5019c2a267dbb9ed2保全部13方法32场景和12个业务原字节，仅career_session保当前家族贡献道具四行；11非覆盖输入刷新。公共1796115669228799200在角色初始化32场景均缺villa_furniture_original_20261128.json，未进入机制；failed/source_stable、9产物/临时根已核。并行native_purchase_store新增家具校验是真实触发，主另current_rebase_r2/candidate08dde6b5881cd2d1f0f372d46e78a52331e78c63afaa914afba99db1ff2cdf19仅补该原资源并保失败证据；完整session47938进行中。Lu r4发布准备器补previous_baseline原43依赖并集，保before与来源门禁，未正式发布。
- 朱雀baseline9750bc366ac0f46a832e7037e05c3d00c855856d6a2bd382defe823b00078de5已主核41引用、9hook/lifecycle精确对齐、incoming_source三方与四generated合同，保LQ/Gongsun/Portal及退休尾段。release脚本7027d96cd0fe504b0aa0c2822dbb19895c9a8be707845f477ed3fe90c8c0d09c由公孙release_r2派生，8编译/3AST合同/2七阶段负例/22引用通过，父schema与gongsunling owner核准。post4d076eb4e977a8657716e2c88dd59c97d38eff5f991a9f1f0267dfa72b6298f2为5编译/9初档负例/8方法18场景/退出4/14引用通过，真实boss3与prior_dead=[1,2]、两测试模块均登记。仅外围脚本，无实际候选/部署/smoke。Lorentz转屠娇娇来源，Arendt万春流候选仍独立进行。

- Lu current_rebase_r2 08dde6b5881cd2d1f0f372d46e78a52331e78c63afaa914afba99db1ff2cdf19完整1796115956885079300十三方法32场景passed/source_stable，210.604秒，报告d1c49303bc50ef009e0d7ebf44e54752ce27f88dbee385099ffe5e61e08d4185；主核9产物/变化unproven空/临时根实际删除。r4 release82d19f8f6a9f167a5fd20f096edc93d91b4a8fbf504644575937f7125ef0185d主核34控制、14目标、237依赖并集，2812实体plan_ready。sequence1796116278386612700 --apply正式七阶段session68947运行，尚未计安装。post_r4原runner字节b680c5d8...保持，inputs207ae8346e5e89f4f3ead8b2e9b5977bdba69f4ec82d77268a30eddb8ea5a398动态绑定本release，9方法18场景待实际部署后smoke。

- Lu r4正式七阶段1796116282068323100最终failed/source_stable=false，报告68d83870f2657f5251c2ecb3b1f77430d6953c735c8e2ecb2844ad0a1ef58bfb；13方法32场景及76兼容检查通过，但验收期间housing_villa_placement.py、housing_villa_schemes.py、native_purchase_store.py变化，changed_deployment_targets为空，部署未执行。只读发现当前别业对话01a230b1-4b61-7160-a4de-8cac4766b9ac仍active/inProgress，继续改家具融合；不能以旧礼包对话systemError判断共享文件稳定。post_r4绑定旧失败release，下一次须新层。
- 燕南天source7ce06ba1922cac39e17435c726a54799c75c1ad68c882cfee108a520396d1db0已冻结：10文档、27NPC、4完整AI、523Skill、307Buff、45来源36原切片。原燕孤白IDName YNT对应；内伤56005上限10与内力灌输56036上限30分列。原传功/吸取/三技能和剑关联已有来源，89/69/39阈值、6秒双圈、45秒连穴仍需独立实现与验证，未写业务。
- 万春流medicine_draft463880413a633960f84de57ce26efd20002605e5e37797e78d275d58773ebcd9已主核50引用、12目标、8方法20场景与plan3000实体。LOCAL单目标取炼投闭环，三轮人数完整保留pending；单投药CD通道60秒前30次仅条件性上界，不能推广为原多人机制不可完成。主完整公共session64289进行；Arendt独占动态最终Wan+实际Zhu部署的current_baseline，Lorentz继续屠娇娇来源。生产及正式台账未写。

- 万春流medicine_draft463880完整公共1796117410967598500八方法20场景passed/source_stable，96.324秒；报告ca418f92faa429d03cc2c5a57166bf4c8837f653a184720505427cf95ac35dbe。主逐SHA核9产物，变化/unproven空，.xw-vt1f4jly临时根实际删除。取炼投原CD/一次退休、三操作同Store失败同draft重试、错药需两份正药、挑战搬药限制、原来袭死亡五秒复起、原第二奖励一次/第三首领和退出全过。未生产安装。
- 万春流post首层30ad51与r2 a93244保留弃用（继承资源名不符）。最终post_release_r3 70a367c4a2f8dd9f0cc6724104927165617584f88321c04a1b799e2f54c9d3cd核5编译/9初档负例/8方法20场景计数/退出4/原smoke适配/14引用，owner资源与rules均指同一声明erengu_wanchunliu_medicine.json。ledger首层ad57df继承方法名不符保留弃用；最终medicine_ledger_r2 65a1b9b8286aefab944912db7cd395db80603b03a91000bbc14bffed747ed027仅m0527/0546、boss2/prior_dead=[1]，主核31控制和实际候选8方法选择，原三个原子安装函数AST保持。均未绑定实际release/deployment/smoke，未写scope/正式台账。

- 主逐项检查九个待发布post的实际候选方法选择与资源声明，发现从龙玄仍仅选择旧test_conglongxuan九方法20场景，漏新增test_water_death。新post_release_r2 d9b536474d1878b4d550691c01dedb275e88434426505fe7f3cbc3a42289394d改为两模块选择，动态最终候选全部10方法22场景；5编译/9初档负例/22绑定计数/4退出/14引用通过，runner逐字节不变。配套ledger_r2 f5c5f4b41d3b7f8a02a1ed5d57b4e77274f22e16a410668ee4423dc95bcb7b7a同步两模块，31引用/实际10方法选择和三个原子函数AST保持。旧层保留，不再用于下一次实际发布；未运行或冒充生产smoke。

- 同项核查发现朱雀ledger旧层只选6方法14场景，而post已含event_position补充8/18；实际绑定会不匹配。新p1_ledger_r2 758398ce7bb2c9e45a86f320426e995a326cbf28c8f796b674ca9938d083c1c3同步两模块，主核31控制/实际完整8方法18场景，原四ID与三原子函数AST保持；其余八个待发布ledger方法选择未漏候选登记。未生成scope/正式台账。

- Wan current_baseline8e19f556af82c6aa0454959c1189ad60994eb16d685ce96dba777bee68017e1b主核45引用/原十hook字节/prepare与wire差量，保Gongsun/Zhu所有前序及完整reference并集。release脚本20e8a206243e6b59ef604409ce2c2f2ec0e189e3763772b0a3d705b2e3aa3456实跑8编译/3AST合同/2七阶段负例/22引用，父schema tianyuan-zhuque与owner均核准；参数--zhuque-deployment，未生成实际release输入。
- 屠娇娇source5b855265525ce0f6a4364c3719791038d580978208450c48d0e925903bcb74c4主实际verify通过：10文档41NPC8AI523Skill307Buff、49来源54原切片，完整重解析/原载体一致。融合/相克名称差异保留；代理Lorentz新任务仅影残同戮伏击可实施边界。Arendt新独占燕南天剑候选，明确boss3应推进boss4，不能提前全本通关。
- 江小鱼source94ae78e6743d7d6a3045219b25cb6de57e28040347b5792bdf1e45e6a989f1db主完成采集/矩阵/实际freeze：8文档26NPC4AI523Skill307Buff、45来源35原切片及两图stage04函数71/76。文档江小鱼对应原第四首领小魔星20258701/20258501；棺材挡钩爪/玄铁安全区、投骰20259871及56675 LearnSkill/ScMsg、真假草药2秒CD与骰子慢毒分列。文档89/49/39与3骰5机会未绑定服务端；飞燕逐月/分身无名资源关系未定，不冒充实现。
- 2026-12-01别业上一轮迁移修复完成、下一轮进入原资料只读分析；主核Lu13目标before无变化。r5 release准备a4381add0dffb3312c4af4a004fd4089253233877d5895efa04d090ce8f9b815保并发改动、34控制/237依赖/2812实体plan通过。首次plan stdout误重定向自身release_plan.json造成Windows文件占用，改独立plan_stdout.log后通过，未提权。正式--apply七阶段session4557运行，来源稳定检查保持，尚未计部署。post_r5绑定本release，runner原字节b680c5...、inputs0a7f25db15d74e2ad4e5d1c7e53eddb51c08dd455fb03f8a07a66bcf0411650e，9Lu方法18场景plan通过，未smoke。

- 江小鱼dice_hints 3826b3a9cebbbd8baf935e2950d76b3bd0637b6bf5f102ddc77d52f758ce4ce0已冻结，绑定来源包及13个客户端函数。普通五次机会与两图剩四/三/两/最后提示相符，两图首领均报10点；30秒为剩余提示，不推总时长。骰子比较、同点、随机与服务端消费仍未知，未写业务。
- Lu r5正式七阶段1796119058770922600 passed/source_stable，报告4a9676ab2342c711510616d8651fb055f5b4b317cde1a9a9eb2931addb220fed；13方法32场景、编译1400/封存1757，changed空、临时根删除。deployment1796119429848374700 applied_verified，SHA290d4b45e8c7eb97a64e0fb350d1a00f630a5f3ba06543506cc7c9905d458543，主逐SHA核18生产目标与13验证产物全部一致、pending=null。post_r5九方法18场景session98755运行；六条台账待实际烟测通过。

- Lu生产smoke1796119555763838000九方法18场景passed/source_stable，报告a6f98aca14fab35eb0b92a04c12aa3c61c88729bf65710615ef991c5c705f39c；140.256秒、实际生产模块、临时角色和确定性TerrainBridge，生产写/真实角色访问均0、changed/blocked空、临时根删除。六行ledger f40582f3c8a8429e41a736c20a3063abee6ede9348f7fb33174f8b02ff864a6b，plan1796119737811742700/apply1796119760735733400通过，仅m0446/47/48/60/61/62推进partial，其余711行保持；当前376/107/234、goal_complete=false。XiMen current_baseline_r2开始绑定本次Lu真实部署，保最终10方法，并追加Lu阈值终杀/花灯截止、玄甲骑兵终杀、雪子付费武曲/复生四兼容方法。

- XiMen current_baseline_r2/candidate dd69dd66bd94bb6a02c4a434d470bd2d1caf950e37c45bdb8b30a67aed895596已主核91引用与10hook当前差量，14方法30场景，完整继承346 reference输入，3000实体plan通过；主session89864运行完整公共。Lu/Xuan尾段保持、Runtime方向有environment守卫、当前商城/别业输入保留。
- 屠娇娇assassin_feasibility952b57ddf991d07e872891d63e780c7e64af8fd6130d37e624d658d9b2900953主实际verify passed：2机制、8NPC、4AI、6原点、18Skill/11Buff和2122重解析、2完整Behavior、58引用。八模板原HP/DP/敌对及控制免疫可用；FadeIn不证明隐身，AI调用81/82与14/15定向斩杀未连。主选择可见可攻击原刺客2/4与文档10秒闭环，未证明绑定/调度明确LOCAL，已交Lorentz独立候选；颜色/多人/原F仍pending。

- Xi current_baseline_r2完整1796119859750600900十四方法30场景passed/source_stable，报告a2856effd91743a839ea8e35b1a80ea8084c30ce38d29ff92c9de8ac51d783ba；主逐SHA核9产物、临时根实际删除。release60d8ed3a919156250dd4aa4e4598ff4bc321017fcc9e4291d9b4d494d90c6c15主核37控制/13目标/260依赖，2841实体plan通过，session68100正式七阶段→plan/apply运行。post脚本已绑定本release，runner689e9c5650427f8bf67987478de7fa38e8eb31481e25253a53f3b4bfdd9377b2、inputsdd4982dca4bfa433c2c2719c43ad90e3064f96eca88efa98f75789378960b23b，10方法20场景静态plan通过，未实际smoke。
- Yan swords_draft571c4278f720ac0f6ba084a49322c38bef0ed2ea6fb1cab060bab58b484ec290主核50引用/12目标、owner与incoming_source及职业尾段接线、8方法18场景，--plan通过。仅m0545/m0564：39%等号本地解释，原20258325剑和20259153原正伤行选型/单人8秒生成/2秒预警/1秒圈伤LOCAL，原600/150几何、TerrainBridge落点，未授断锋。第三奖励一次→第四首领，保持active不clears；未运行公共/未部署。Arendt转动态最终Yan+未来实际Wan部署current_baseline准备器。

- Xi正式release1796120176028286400七阶段passed/source_stable，报告ae0dabc92fe04b24ad252e3a3288d1b5239221524d9a9e52ccb0e551fac414d1；deployment1796120540398246000 applied_verified，SHAcb8b22bcf2f9b36ec92b0a12064cccfee3e49c3c714a6163d75ab60ecb4ceec8。主逐SHA核17生产目标及13产物、pending=null、changed空、临时根删除。实际生产10方法20场景烟测开始，十条台账尚未推进。
- Yan post_release准备be57cb45d826b76d890465057956ff455915f2c959f31ff17209403b3e99bf47已生成并核5编译/9初档负例/8方法18场景/退出4/14引用，boss3/prior_dead=[1,2]；owner资源和rules同一erengu_yannantian_swords.json。Yan swords_ledger准备6445cfc97b36f0a75042e5a3f50fe447e057e0a0fbad4d105ba1392d96e11b78已核31控制、实际8方法选择/18场景、boss3和三原子安装函数AST，仅m0545/m0564，其余715行保持；未生成scope或写正式台账。

- Xi生产smoke1796120591079219400十方法20场景passed/source_stable，报告969bf865fa99fc8ba6277f8fda9587dad0cbab60d57ba566b63faf94247afe55；146.192秒、实际生产模块、临时Role/Store与确定性TerrainBridge，生产写/真实角色访问0、changed/blocked空、临时根删除。十行ledger a30b7ca02c33804cdbc3d5cac28fd6629c94a19f8204600c652368563f1d2f6d，plan1796120841279646400/apply1796120842283428400均通过，主核2生产文件SHA。仅m0440–44/m0454–58推进partial，其余707行保持，当前386/107/224、goal_complete=false。Yan完整8方法18场景session13481运行，Hua开始以实际Xi部署整合。

- Yan首轮完整1796120843347531700八方法18场景为7过1失败，报告b362e37699f2ad9f6c69dd3e73f0d19aa20cb1aafbd1b8ee0567d8214a89d547；source_stable，9产物/变化unproven空/临时根已核。两图死亡方法line291观察器tail为空；Runtime._attack在首次报价导入installed as install_speed并封存闭包，原测试在Store失败后才patch模块，无法观测旧alias。主tail_observer_fix861586b554b0f7e847f5c094c95b89c35deb42ef23bdb89f7d758b93c206d308仅提前观察器并限定剑pending，保全部原断言/其余7方法AST/12业务及runner原字节；plan通过，待全量复验。阈值/地形/实际位移伤害/同Hit重试/晚poll/第三奖励接第四/四退出已过，未部署。
- Hua当前整合f9c238b52697adc5f0fd2957ac26c3035dbd13af97a37186643f4304aea67cab主核149引用、职业随机数封存/entry及tick完整尾段/native_units救援门禁差量，361 reference继承；13方法28场景、3063实体plan通过，session2039完整公共运行。

- Hua当前整合完整1796121026849616300十三方法28场景passed/source_stable，报告ed0454cacd9e755414f8cee70cf6db27083b23452387550373b93b8eba302a14；主核9产物/变化unproven空/临时根删除。release c4c1df14e8e1c748ec86cbebe03ea9c8afb5da1f13d0cb15aaaad5d3cd95095c已备，37控制/15目标/291依赖与2874实体plan通过；post runner6413b17bad7d03a8e85b715739e4238de48f65d3aa4128236e2edc793204120c、inputs88715f35b3ddb145babb8d2dbb98c31b667769f860ddbf1d3bf68d5bc16f5223已绑定9方法20场景。正式发布等待Yan修订公共session63414结束，无并发长测。
- Yan current_baseline55921e977660f90742cfe8e5ce26115e32dec665c6bb17a4444023a7f1564602主verify49引用并审prepare差量，动态最终swords候选与实际Wan部署，保输入并集/完整reference及五尾段AST。release准备0d0ce8cf7a8dde81c7e131ca0c30accf832c5e945bcc31b5d8c798a26177c8b9已生成，8编译/3继承合同/2七阶段负例/22引用通过；父schema erengu-wanchunliu，参数--wanchunliu-deployment。尚无实际候选/正式发布输入。Arendt继续江小鱼棺材定点实施证据，Lorentz屠娇娇候选。

- Yan tail_observer_fix861586b554b0f7e847f5c094c95b89c35deb42ef23bdb89f7d758b93c206d308完整1796121431915236100八方法18场景passed/source_stable，报告77c107facd3884af6c363e492eec9eb70f4257428b1cc3991882f533dbb8e276。主核9产物/变化unproven空/临时根删除；死亡完整速度尾段前节点仍存在且未发leave、随后单次清场/五秒复起全部原断言通过，确认旧失败为观察器装晚。此为当前最终Yan候选，未部署/台账未改。Hua正式--apply七阶段session50215运行。

- 主再次对照早前Lu只读审查的“最后第五案Store失败/一次leave尚缺”结论：最终Lu测试b7db877c2211d048f9eddbd06ce1b6b4b05a9281c59a94baddb84121f0e93d21已在test_book_break_replace_failure_keeps_complete_proposal增加第五正确案8、fight2提交失败、节点/HP保留和每对象一次leave断言。主确认其与post_r5实际测试副本逐字节相同，烟测1796119555763838000该方法两图passed。该旧覆盖缺口已补，未重复添加测试或改业务。

- Hua正式release1796121586120814100七阶段passed/source_stable，报告9ce165b5a2ead5f2db26c80ff89effcd8b0bb07394e6c4d3fda6e34ed7d0357c；deployment1796121977607168000 applied_verified，SHA5fddd0be7f33817afb81ce17a32eeaead141c5e4d108984679310ef551b856f0。主逐SHA核19生产目标/13产物，pending=null、changed空、临时验证根删除。实际生产9方法20场景烟测session6523运行，十条台账尚未推进。

- Hua生产smoke1796122133508612800九方法20场景passed/source_stable，报告e4e78b968dfcfc17dd00c45d92503458784761cde538710cf81889dc65a64e1f；实际生产模块/临时角色/确定性TerrainBridge，临时根已删除。十条ledger271c6180a6399a8b66a3f2c3f2fb12fe1d16d217c8d616dd2096f48039a87897，plan1796122386948557100/apply1796122387974765400通过，仅m0435–39/m0449–53推进partial，其余707保持；当前396/107/214、goal_complete=false。Cong当前生产整合开始绑定实际Hua部署，追加Hua救援/同帧归零、Xi最后分身失败尾段、Lu阈值终杀和玄甲骑兵四轮兼容。

- Cong当前整合00be57648b6c377ceddbed175ade82bfa447629d03c096326b99e348d3b2a23c已主核219引用/380 reference继承、当前并发增量和原13hook差量，15方法32场景、3102实体plan通过；session8022完整公共进行。Hua台账两生产文件SHA已核，实际烟测200.186秒、生产写/真实角色访问0、changed/blocked空。

- 江小鱼coffin_feasibility4920d7791ca9f7d60a5a3f4bd80682bf12e64677cad8605aaae8f2d311048874主实际verify通过67来源/830表行/33Skill24Buff/12载体切片及XML重解析。20258502出生→20259602已证；56545仅玄铁免新锁定，通用木/铁挡钩独立，原钩爪ID与服务端调用未证。主已读16拟规则，交Arendt基于最终Yan861586完整父输入准备m0537/m0556单人候选；89%两木一铁、红条/二次落棺绑定及调度/几何明确LOCAL，保原HP/XY/真实TerrainBridge与原Incoming，未视为原机制完整复原。

- Cong当前整合完整1796122515263814800十五方法32场景passed/source_stable，报告a086f2b9f8d9d983b178030c38bb20240a61a0aa98d688dac5fd2c91bbfbe96f，225.048秒测试；主核9产物/变化unproven空/临时根删除。release_r2实际准备失败：未复制却引用本目录deploy_candidate_release.py.patch，原现场保留。主另建release_r3准备583692a432373bf49832f2c3df1909b00a9ba932ac86d8f00e738f9bff242938，仅绑定已核sources.deployment_patch原路径，AST除该赋值保持，8编译/3继承合同/2负例/23引用通过。实际release5d2051c4936c0df9df191cab5505d77691019994d1d0092ff72d0057273f83c7，37控制/17目标/324依赖与正式plan通过；session58403七阶段--apply进行。post_r2已绑定本release，未实际smoke或推进四条台账。

- Tu assassin_draft a178deec73e3ee0ddad195aa3f49b60fdd47091859ad474dced1d2f4590a9ee6主verify48引用并审12目标、incoming_source/锁时、7秒追踪/3秒实际预警、同Store与完整尾段后退休；3008实体plan通过，14方法32场景待串行公共。post脚本e66d460ec1a32e4e9202292620ede5fd44b82566617866c5aa9a1a7b0eb4c2c6核5编译/9初档负例/14方法32场景含付费和退出各4/14引用；ledger准备734dea0219a4bc15047a8fe5b078c4a08dc805f66692bedb42f3efb539e5e2fc核31控制、boss1/prior=[]与三原子函数AST，仅m0536/m0555。均未绑定实际发布或生成scope。

- Cong release_r3正式1796122971783750500七阶段passed/source_stable，报告6b755482d1ec0b7eb5eb244ae094de7db380cd6fdec84c9ca10154aa72305980；deployment1796123357154465300 applied_verified，SHAdb6ecec1ede59404ec5bc042ac7fafbf01007591370695d918fa06ddcd99de1f。主核21生产目标与13产物，pending=null、changed空、临时验证根删除。post_r2十方法22场景session9184运行，四条台账尚未推进。下批Rong等七份release准备器有同一缺patch绑定缺陷，已交Lorentz独立新层修复，原冻结包保持。

- Cong生产smoke1796123444253666400十方法22场景passed/source_stable，报告a9fc2df0b732da48735bba54f4ffb84aaf145ff4a868cc9e7162135551d7fa29；142.042秒、生产写/真实角色访问0、changed/blocked空、临时根删除。四行ledger cbbe9f2ca95cee2f6ec72664e914ae09709e33312d1e0664fb3a85bc9882808d，plan1796123667567914100/apply1796123668593183300均过，主核两生产文件SHA，仅m0463/64/m0475/76推进partial，其余713行保持；当前400/107/210、goal_complete=false。Tu首次完整14/32公共session99576运行，Rong当前整合生成session8522读取实际Cong部署。

- Rong当前整合80c596f7995911c731cd3ad5cafa5d6c414b5b824fcb8e08ab263fa91fab1a3d已主核156引用/373 reference继承、职业随机数及entry/tick完整尾段AST，16方法36场景、3138实体plan通过；待Tu公共结束后串行运行。Tu前两方法通过，第三7/10秒真实闪避双图ERROR，完整报告未收敛，暂不判因。

- Tu首轮完整1796123694918687300 failed/source_stable，报告ae2c7c3b0729f4b698261efd53ce0345f174443923036fc73be82d4123d6904a；14方法160.190秒、22个subtest错误均来自move_start line448零长度路径，前两方法/late_poll/leash通过，其余含退出部分待修。主核9产物/变化unproven空/临时根删除，保留失败报告并交Lorentz定点诊断新path_fix，保原断言。Rong完整16/36 session99701开始。

- 七个后继release同类缺失patch引用已由Lorentz建*_release_patch_reference_fix_20261201冻结新层，主逐SHA核每层37控制，并逐AST确认prepare_release仅变更patch来源赋值；Rong另实际verify通过。映射：miaoyue_rongsuwen=180d8377c2925ee4bd93f1b918d8fa641245212065c0d4497c488c68a00554ba；miaoyue_suyelai=59993a0d2cd12aa418f5acec39be9fa5a95d6e050c56df34bec1a93c301350b1；tianyuan_liqinglian=b8f7d62e167480b8ed624d5d2915da73dcf484a57145d6544b971b7665ccfd94；tianyuan_gongsun_opening=8afb885052efcddf7edc1ff22ea8abb27f2f5ea82e5517a65ae7742dde2f7728；tianyuan_zhuque=f03f3a3629b7c96300f407aa7a67e4fb555fd5c9fd4cbe88b1ad017ccb5206d0；erengu_wanchunliu=2af3dd4f096f865602925c3725b034fd183d32e5f43bc24725d71385788b8a4c；erengu_yannantian=fb0ad9fc078ce78e61479758e79cb9454885d3c63637ab1faabb5d50c9480f1b。后续实际发布采用这些新层，其余动态候选、schema与七阶段合同不变，未生成正式输入或生产写。

- Rong当前整合完整1796123894957151300十六方法36场景passed/source_stable，报告94e3f908e46b352d5fe64f052e7da35b91fa3fd0ab40926f1ef60ea708a328f0，271.690秒；主核9产物/变化unproven空/临时根删除。release采用patch_reference_fix，实际清单ac5b1342fe9e408fe39d108ae6cc485369ba63b9c81f06d7bbc884eaa7bc848f，37控制/14目标/385依赖与正式plan通过，session58269七阶段--apply进行。post已绑定本release并静态plan通过，六条台账未推进。

- 江小鱼coffin_draft7020b9b4696f11102eb29b179596f484e7bd8132b2182f1362c2bd259207a3d5主verify51与plan通过，12目标/11方法26场景，父最终Yan861586。主读owner发现aim/spawn_drop首次draft封存due，失败迟重试后缺实际成功展示的1800ms门槛；可致读条压缩，已交Arendt纯owner核对并必要时新warning_install_fix层补实际安装门槛和迟重试场景，保原draft/due/Hit.at。此时尚未跑江公共，不计通过。

- Rong正式1796124246794292400七阶段均完成，但origin_source_verification失败/source_stable=false，报告670178bb76a7ca3413a81f48f4f7707914122d0399d764fa0d2e565a99c12e51；期间六份housing源变化，changed_deployment_targets空。主核13产物，全部Rong before仍一致，未部署。只读跟踪确认别业正在实际修订含native_purchase_store，待其稳定后按当前依赖另层重备，保原失败包。
- 江小鱼post准备c1465b621cff16246b078c68d0fc0ad1443cf5d1ce7dc114d0213725f62cd518已核5编译/9初档负例/11方法26场景/退出6/14引用，boss4/prior=[1,2,3]，owner资源与rules同coffin.json。ledger准备48491121d32a8de135cc47de961fdc83385c45b388c3708673977a3f9fa73440核31控制和实际11方法选择，仅m0537/m0556，原三原子函数AST保持；均未绑定release/smoke或写scope。

- Tu path_fix ef3544f128dd4aaedf265cc94af69df16bdb04be2251da6bcea96eeab7dcd8ae主verify74/plan通过，唯一request_move取整后原地四点返回，300停距/42其他owner方法/171断言/五测试与runner原字节保持；原方法+真实fixture地形复现零长路径并核576边界。session24271完整14/32复验。Rong current_inputs_r2发布脚本准备3e01f9986cccb81ae8e3c5a18ff99110aea22c318f4e2c9e58682a6e47e59044仅复制已审原字节及绑定失败来源，静态检查/verify通过，尚未生成实际release；需新baseline收集housing_villa_status与已变存档依赖。

- Tu path_fix完整1796124945043608200报告1e36f98b7ca1dfba131c2ce647461e2443d2a5e1e1e0a5e1a1c61f0e3afd65c0为12方法通过、2方法3subtest失败，source_stable；9产物逐SHA及临时根删除已核。零长路径错误消除、7/10秒闪避及实际安装后完整3秒预警通过；挑战免控resisted为空、双图单体15305001被foreign_selected_target拒绝，已交Lorentz定点新层诊断，未计通过或部署。
- Rong新current_baseline/candidate_r2清单ee9825fc02abc9230fabd07c683291802478c8d7e19a2a5bae36c9769cac0256已主核116直接引用，13业务output与前候选逐字节一致；3157实体包含housing_villa_status及最新native_purchase_store，373 reference继承。16方法36场景plan通过，session83956完整公共开始，准备新post_r2绑定后续实际发布，旧失败发布保持。

- Jiang warning_install_fix aedc6d91b80373bcd95765c463f7d6aa828edd68914566493171615a11859c25主实际verify71/plan通过，3028实体；仅owner业务改实际安装门槛，原11方法/187断言/runner与其余11业务输出保持，新增4场景47断言，总12方法30场景。aim和spawn_drop成功安装后至少1800ms，持久due及已issued Hit.at不改；纯owner八场景88检查通过，完整公共待主串行执行。post/ledger均按最终方法动态读取，可含新增方法。
- Tu current_baseline edfee2eb6903a4057129f44fb7c73deb558b022acbf9f65f12bcbe2ad4abf8e2主verify45通过，动态最终Tu+实际Yan部署，原十hook/416 reference并集和完整尾段保持。发现其静态预览中Wan/Yan的JuezhiRead owner tuple漏列，已交Arendt先定点核可达性及必要修复，避免等Tu才补。主Tu release准备b731cfb594c1d5f2cd96cbc9a2ceac8c179708cf0e5f2438f9a2c92399999df7实跑8编译/3AST合同/2负例/22引用，父真实Yan及deployment_patch来源路径核准，未生成正式release输入。
- Rong post_release_r2准备2d3d31beb97aff06e0d57416b2e20d48406fda95a6da926d2abdb09c95b8ff49已冻结，四执行脚本与旧post逐字节一致，5编译/9初档负例/12方法28场景/6退出/14引用通过；待新实际release绑定，旧post保持。

- Rong candidate_r2完整1796125326366994600报告0eb6ad0977879edb05de863466a604055ebb7f60e3a25bf45a726b1314235d54为16方法36场景passed/source_stable；主核9产物、变化/unproven空与临时根删除。release_current_inputs_r2正式清单f314d57da66ae140184aca795b59d71b7c85852b6e12e0548f2eae5b5d04449c，37控制/386依赖/14目标和2973实体plan通过，session47562七阶段--apply运行。post_r2绑定inputs8ce8a86693e24459361229464614f397d3e449e699f128f0d3ecc5a7e81158d8，12方法28场景静态plan通过，尚未生产烟测或改六条台账。
- Tu release首层preparation schema误留燕南天标签，执行脚本均正确；冻结首层保持。修订release_r2 d318c685f109e242ecc56fe99af0fb10d500524d2c10e7556512a37b236c2d8b只纠正准备manifest标签，7执行脚本逐字节保持、8编译/3AST/2负例/22引用通过。后续使用r2。

- Rong正式七阶段1796125712568099700报告680313d2090ab2971344a9b0c726e6f198dd6d57d397011eaeb628321a47e24b passed/source_stable；deployment1796126163540584700 applied_verified，SHA5d9032af1f37967d0441a0e68eb2fce3e0a344a6e3fe984c4b11fadeda61d249。主逐SHA核18生产目标/13产物，pending=null、变化空。post_r2实际生产12方法28场景session15661运行，六条台账未改。
- Su current_baseline/candidate d647bbf3d103d6fa19f6542a2b7fc204a379f1e5af0ae0090336d92b0b361bc6绑定本次真实Rong部署，主核113引用/343 reference及当前3189实体plan，14方法32场景含Rong终杀AOE/爆香失败、Cong水死和Xi最后分身尾段兼容；尚未完整公共。
- 张菁source fbb59cfd92fc523419c7a596702c01d7156433cc3ea4e7b128ce9a69215bc07b已采集并freeze通过：10文档/38NPC（两版本19ID分开保offset）/5完整AI/525Skill/333Buff、45来源48原切片及两图各30个stage01客户端函数。原绊马索57029→20260075树桩门禁/10秒CD、愤怒57061描述25%、流火及解控后三段跳提示已定位，四撞柱/69%/21米/三波15秒及末段阈值未证明服务端调用，未实施/未推进台账。REA技能已读，仅保存的本地原载体，没有REA/UAC或客户端操作。

- Rong生产smoke1796126220471971100十二方法28场景passed/source_stable，报告b852dfabc02c236ebe0447dc45dccff20c09cbe30daf3c60c3a7eb5a7a39ec9b，218.200秒；实际生产模块/临时角色/确定性TerrainBridge，临时根删除。六行ledger bc63d17a0d29812e5aeaa7cd1ba475b17bbd3cc1878f34e63a16f5418f6d7872，plan1796126523234787200/apply1796126524291747900均过；仅m0467/68/70/m0479/80/82推进partial，其余711保持。正式计数406/107/204，goal_complete=false。Su当前整合完整14方法32场景session14018开始。
- Tu target_fix221db225bbb54d8cb7e3c5d5c92ba07d3a17a5a9050c4f3e7ff82cafe11ce394主verify103/3020实体plan通过，新增13th业务native_shenwei_mechanics仅狂龙震控制target='hit'改当次c['target']，修复共享builder最后目标解析使多命中控制都落末目标；父12业务/路径fix/171断言保持。单体夹具先等原22秒冷却再放地形生成，避免选择已退休刺客；其余13方法AST保持。完整公共待主串行。Lorentz转张菁开场实施证据，Arendt继续Wan/Yan owner分派及Jiang整合器。

- Wan/Yan原候选owner tuple完整，缺陷实际位于current_baseline的with_prior分支排除了native_juezhi_event_read。Arendt新current_baseline_r2分别c7488aad09999fbe534d5dd2200d96c010175ecf014cced86f96f1b3fc053401与889a2940588a9372eceffd97d269adfb39c1defd3a618c22cc9444b4c0e1c993，主verify51/52与两处wire最小差量、prepare原字节核过。已交代理重新绑定相应release准备器，原完整公共无需为整合器静态修订重跑。
- Jiang current_baseline2443281082c275266fe0ebf461426047146d36c4c3539c787fd51e82349978b6主verify52/十hook与17owner合同，动态最终Jiang+实际Tu部署，保Tu新增业务目标、输入并集/428 reference与全部尾段。主release准备dd025d3d70dd222e3db6e008867ac5a3bdff21580e080ecd834edb0975e9fe4d实跑8编译/3AST合同/2负例/22引用，绑定实际Tu与已修patch源路径；未生成实际release或生产写。
- Rong生产smoke filesystem核实生产写0、真实角色访问0、blocked空；台账两生产文件SHA已主核：builder e3fe57b8c7d18f86c911537e721532af7ebb65a5a23067b4aecd7dd74b6e0eb6，ledger4e2b707f6d262007f829d561b977dd05d060671c9bc91d43f844117835597668。

- Su当前整合完整1796126525326177800十四方法32场景passed/source_stable，报告a37ad27f2a06f4dc99acbbf37598691626c314f5f8fe183ac20090dec49e5b4b，249.162秒；主核9产物、变化/unproven空与临时根删除。release_patch_reference_fix正式清单4d71a2c460460341363ea12c35e8f5f51b572bb1e1eb89fb4ebb871e9e7f6666，37控制/427依赖/13目标/3017实体plan通过。post已绑定runnerfb77b9cf62439422b3f22cdc67dba452dd7b5f3b78c500b1c8dc4c04c887b0e8和inputs806debceadc965404a9a528cefd3cde41f6e8d1bc41797e3ca0fb749bb0f229f，十方法24场景plan通过。Tu target_fix完整14/32 session12956进行，之后主串行Su七阶段，不并发。
- 花无缺source50eac8bd706eabf09445bfc2271bb66821649493ace8f5f913a30ed3d54741d0已采集freeze：8文档/62NPC/16完整AI/525Skill/333Buff、45来源83原切片及两图各48个stage04函数。碎骨58539→20261543/Group58541门禁，星光/玉笛/吹笛LearnSkill与拾星提高流星伤害提示已定位。文档43秒与原Buff名45秒差异仍待实际计时证据；60秒循环/背击几何/护罩/位面未冒充实现，未业务或台账写。

- Tu target_fix完整1796126829950563300报告70ec7b5ba60b55c50b6cbff69d6b3688d44f8c9a6713d758138f5fb5620d2cca为13方法通过，仅single_target双图等待出生失败（wave0、ground_task spawn挂）；共享控制2122两图已通过。主核9产物、来源稳定/变化unproven空、临时根删除。已交Lorentz定点地形生命周期，尚未判为夹具或业务缺陷。
- Jiang warning_install_fix完整1796127067778140700报告c5498dd2935fe0ee54849d64f24f768791224fadb0328334fc9d03bae3b3ee95为10方法过、两方法双图失败：延迟地形释放后未spawn，以及付费武曲延迟重试在after_store报Career incoming original ledger changed。主核9产物、来源稳定/变化unproven空、临时根删除；交Arendt独立修订，原失败保留。
- Su上一release准备后housing_furniture新增池塘71B9处理及housing_villa_dig_protocol依赖，未执行旧七阶段。新candidate_r2清单5c42b451ab600051f17478a04b2e68418b44967c6e92648f9ca9be8f13e9103e已主核152嵌套引用，12业务输出与上一候选逐字节一致，新增协议依赖已收；3190实体plan通过，完整14方法32场景session72596进行。新release_current_inputs_r2准备eb0916134461069a8fd2850922ccd512cd6dd3ee17ed45a598b68ac48c0b0c7d与post_release_r2准备015d9ad2ffccda98ef651cc162580b0ca324466a4175dcc131d8812639852a33均原脚本字节保持，分别7编译/3AST/2负例/23引用和4编译/9初档负例/24场景计数/15引用通过。尚无新实际release或生产写。正式计数406/107/204，goal_complete=false。

- Su candidate_r2完整1796127439198799500报告6eea4a8b58a8f57372d63106e7aebcd026f60a1761f23a30a0e468868a1e7f5a为14方法32场景passed/source_stable，主核9产物/变化unproven空/临时根删除。release_current_inputs_r2正式清单37449b1d55530474177712099d5a5a4cdf2120f14502d10579c97d93b7994d97核37控制/428依赖/13目标、plan通过；正式七阶段1796127792611027200报告1545da3967fe0d6608f25c318e8590517fa0fd243d2c163fec2e3c30630416ac全部passed/source_stable，deployment1796128204538664800 applied_verified SHA08dd12dce5e380491bc7c8fed065bdd2a05789e1efc47c35930a923c7eada58c，主核17生产目标/13产物、pending空、变化空。
- Su post_r2生产smoke1796128312024409300报告570c7d9ae35a3fedaa670253f69c83531a79c0194f794a91c21d1d8dd6b345c5：10方法24场景业务均过，但source_stable=false。运行期间别业修改native_purchase_store/housing_furniture/housing_villa_schemes/housing_villa_scene，故整体failed；214.754秒、生产写0/真实角色访问0/blocked空/临时根删除。实际Su安装保持，六条台账未推进，等当前共享来源稳定后再smoke。
- LQ当前整合candidate4c6a2e5505d9cd478df4be39ec980b9df130b340fe9ca93530db765355d85ae7已生成但未公共；正值新增别业water依赖期间，发布前需另candidate刷新。
- Wan/Yan release_baseline_fix准备分别979860ac226994709f309e0333c7d46274624af7c9780d03c7df20e7fa118750、6183e4ba8716a7fd5d5b3850322198d9d2d8cca8611813a4667528248f3dd565，主verify81/80并核七执行脚本原字节保持与新r2 baseline绑定。
- 张菁opening_feasibility47bb87ba5d0c03eb5708d93d3116c02337b2288ba9c891c593bde326c7ca4e4f主verify通过。主新reflection_followup4bbff6163f2ed49d3182a96c3734b5f3811902a6142f144ca48e25d5c657a765冻结与verify通过：8schema/19原生切片，补57001/08/10/27/56015完整，父10完整原字节/字段/边界保持，15指定行unknown空。57027为TargetingProgressPanel Start Pattern=3及隐藏BuffCountPanel脚本，仅客户端表现，不作服务端时限；未业务写。
- Tu ground_retryf966ba843f52061bc7f18c4ea5597f2d7db3e60a89f0a2c41ae317b9359f8c9b主verify132并核3方法+常量导入差量；原TerrainBridge新请求清过8秒票据后owner悬空等待已纯内存复现。只加Tu查询截止重采样、13目标/171断言/5测试模块及runner保持，完整14/32 session29020进行。正式台账仍406/107/204，goal_complete=false。

- Tu ground_retry完整1796128679798844800报告78fc054d7acb50329c110b7bdaea40ad6dd33c13b30a7d9b42174328b7faf2f9为14方法32场景passed/source_stable，203.202秒；主核9产物、变化unproven空和临时根删除，single_target原失败消除，未部署。
- Jiang ground_ledger_fix43c3c2d58573e27bced873a2c97be93782a8d714feae00d3276f147b9cec91a6主verify94及owner/session/tests差量核过，原234断言保持新增8条；修过期terrain票据与真实0xc停止移动先变entry.version造成Incoming在after_store失败。仅江已有pending incoming先沿同proposal重试，再继续移动。完整1796128971897432600报告0b58bc89fb854c29f5ee557924dfe4e46704e05885d558b4b3bdba64b4baf6bf十二方法30场景passed/source_stable，194.252秒，主核9产物/变化unproven空/临时根删除，未部署。
- 主读Su同型真实move与paid失败测试直接poll，存在相邻同根路径证据，交Arendt制作苏夜来Store失败后移动专项test-only层先实际复现，未宣称业务已确认。Su六条台账等待来源稳定及该检查。
- LQ current_baseline/candidate_r2为53c2dea7b4c926317d3835edb91987170e9ad91c285e9d51ae6c46df0c18f57e，主核124引用、13业务与上一candidate原字节一致，新增housing_villa_water/dig/dig_protocol依赖；3225实体plan通过，15方法40场景session92395完整公共运行。Lorentz准备张菁开场四条LOCAL候选，Arendt优先Su待提交移动专项。

- LQ candidate_r2完整1796129231762137000报告d7b5deda5fdd2bb62dee55a123c54e837673111610ad4caf7b319169265ea6ac为15方法40场景passed/source_stable，338.610秒；9产物、变化/unproven空和临时根删除已核。因下述Su维护修订，正式发布前须绑定新实际Su部署另层整合。
- Su pending_move_probe f236fd26a8f1253dd546117ef965a9cc4757ea103b258c76c7cd45093d736cd3专项1796129631350198500报告0eeda2088b0b9401b9c7decbed10e304984deba9663ba54bbe59c513c7ddf244双图failed/source_stable：原Store失败后等4秒并真实0xc移动，SkillFacts.stop改变entry buffs/version，下一poll在已提交Store后因Career incoming original ledger changed中断。已确认业务故障，维护优先；代理在pending_move_fix新层修复，仅先保护Su已封存Incoming并保deadline/paid phase取消顺序。
- Su维护发布准备miaoyue_suyelai_pending_move_release_20261201，preparation_manifest SHA4368992abbb29260f8f7a853de9ffcd2b7071deb0af8217716ec4a1dc1b0d963，8编译/3继承AST/2七阶段负例/23引用通过，读取真实08dd12前序Su部署且保既有唯一声明；post_release_r3准备d86df98cf17a6e14864a174ec7fb8dc2fc8d55759cdfcf65e6859fe3f0eedcd6，4编译/9初档负例/24场景计数/14引用通过。均尚未绑定最终维护候选或运行生产。正式台账仍406/107/204、goal_complete=false。
- Su pending_move_fix已冻结82b69d3facb3f940b07ba56c339de0b8727a14c2a46f55bf147ce3dda09a8605，主verify179引用及3245实体plan通过。业务仅career_session五行：移动前有Su pending.hit时先遵守expired/poll_deadline或retry，再进入原stop；其余11业务output逐字节保留当前安装内容。原Su150断言保留，总231，新增重复replace失败/截止等号真实移动两方法，完整16方法36场景session46887开始。LQ十hook纯接线预审保该handle_request完整AST；尚无维护部署或台账改动。
- Su维护完整1796130722895095500报告440be4ee25a2127cffc64ec4666a2260d4ebbb9f59540573190c928782e349fd：16方法36场景passed/source_stable，293.361秒。主逐SHA核9产物、变化/unproven空与临时根删除，原移动中断及新增重复失败/期限场景全过。维护release正式清单d9b82a85202b953386aac40e75bc841bb1b5a53541e5f2c5a5b7d8cd30497ede，13目标/3037实体plan通过，session82001七阶段--apply运行。
- 后继江小鱼current_baseline在内存复现已知Su/Jiang均在handle_request首行插入导致三方重叠((1055,1055),[(1055,1055)])，未写生产；已交Arendt独立current_baseline_r2只合此已知冲突，保Su期限语义及江pending.incoming重试，其余未知冲突继续拒绝。
- 主追加LQ test-only pending_move_probe b90b6f7fcb6d9bc353759edd5ee108a27127412bc6971d8f877a0a12704a95e6：父candidate_r2业务13目标全部保持，原付费武曲/死亡四场景方法保全部断言，仅武曲Store失败后等4秒真实0xc移动并观察原Incoming重试。3244实体专项plan通过，尚未实际公共，不先判为业务故障。需Su七阶段/生产验证后串行运行。
- Su维护七阶段1796131141861309300报告8c5e48731cd76c89aae7db8472dbcc335f5bc2f4e1a2e5b0ee905c0f8a8f3b62全部passed/source_stable；deployment1796131603675576400 applied_verified，SHA7e67958a19f2723e749b1b150e40f2866183181a4fa3c66fb5710058370632e0。主核13产物与17生产目标、pending=null、变化空。post_r3 inputs20325954167b6a2b9903bb4c6f9e9623794892398b8dfbfe8f9ad4efefa426f3实际生产smoke session45113运行，12方法28场景；台账尚未推进。
- Su post_r3生产smoke1796131735294430600报告1ec7cca65883bcfbccfe0352efa42f39e392b37c88178781a0baa4292f67ad4b为12方法28场景passed/source_stable；实际生产写0/真实角色访问0/blocked空，临时根删除已核。六行ledger b488d431512ccf84dcbc7b188045f0e0e7d44238bfb463e5be29106ddcca3b18，plan1796132014375657900/apply1796132034373033600均过，仅m0472/73/74/m0484/85/86推进partial，其余711保持。正式计数412/107/198、goal_complete=false。LQ移动专项session54736开始。
- 张菁opening_draft6fccc103c3042e612bb721db6df209f1e4012fe6349cffa292cd236bc930b6f1已主verify55引用，13目标/13方法30场景/181断言；80轻检与3042实体plan由代理通过，主已审原伤害零值/完整尾段/LOCAL边界，尚未公共。Lorentz准备动态最终张菁+实际江部署的current_baseline；Arendt继续江同移动入口三方冲突新层。
- LQ移动专项1796132035404426800报告d2600bf8393b0d2db2d9e88b18d2c9c5ceb7d006996d3b1daccfd3720374a670为1方法4场景failed/source_stable，36.314秒；主核9产物/变化unproven空/临时根删除。两图武曲写盘失败后4秒移动使entry.version22→23、buffs变化，后poll已Store draft但Incoming after_store报original ledger changed，hit_commits0、pending保留；两死亡场景无失败。确认为业务故障，已交Arendt新pending_move_fix优先，仅LQ pending.hit且保200秒/phase取消语义，LQ仍未部署。
- 江current_baseline_r2 b771121de209336c640dfeebd818934689ddf84f0cb7d3c52b0968f46dee8e48主verify63引用，限定Su五行+江五行同点合并，原其他重叠拒绝；16内存入口/9冲突拒绝由代理通过。release新绑定待LQ修订后补。主张菁3042实体plan通过，首次完整13方法30场景开始。
- 张菁首轮完整1796132227635635000报告8500fd748607f4c5697ac94f2c4ece7909224638abeee10883e9420f816c03ff为11方法过、2方法双图失败/source_stable，200.932秒；主核9产物/变化unproven空/临时根删除。failed_incoming夹具误读x.entry.version（真实字段state['version']）；leash_during_path等m.closed超时，原因待定。已交Lorentz另lifecycle_fix层保原断言修明确原因，原失败报告保持。
- 张菁post准备78381238bb9935677ee0299ace5d79c0be4285b592ece06f10fbc4034a56074c已主生成：复用公孙首领1空dead合同，5编译/9初档负例/13方法30场景/退出4/14引用全部通过，原smoke引擎适配字节保持；动态绑定后续正式release，尚无smoke_inputs或业务写。
- 张菁四条ledger准备8b87ed4394eab178d98f8e001d0c0faa763af716ae5bcd31edf4c3e54d90be1c已生成并核38控制/三原子函数AST/两图boss1空dead合同，限定m0565/66/m0582/83，其余713保持；动态绑定最终完整发布和smoke，尚无scope或生产台账变化。

- LQ pending_move_fix198a66799f187fcdd55952043ae86bbffeff3b13c9b1a975d5ce44badea0b25c完整1796133031568252900报告cbf13484fbda492115211dd889e59962c4d6d41ec2396defbf5a256181c3cf60为17方法44场景passed/source_stable，367.977秒；主逐SHA核9产物、变化/unproven空及临时根删除。五行移动前pending.hit处理保200秒期限语义，272断言；尚未与最新Su7e67958部署整合，等待current_baseline新层精确Su/Li同点合并与最新Su公共测试来源。
- 魏无牙source_draft已采集两图boss2、8文档/64NPC/12完整AI/525Skill/333Buff，两图各39stage02函数，AI unresolved空；未冻结/无业务或台账改动。原鼠毒57512最多30层，而绝情毒57538为100层持续伤害，文档100层即死存在明确差异，待矩阵区分，不混同。

- 张菁lifecycle_fix2c13e77fe10cecb6d415e2e6e6fd621d87fd0a9ca60b1fc1054ccc800b5ea823已主verify84引用并审四行原leash阈值检查和两Entry测试字段路径更正；完整1796133495369433100报告d180cc348be4881f37f4595595f857cd0f1923d164894ea1c5e89885c678b53c十三方法30场景passed/source_stable，184.484秒，9产物/变化unproven空/临时根删除主核。原脱战和失败后移动测试通过，未部署。
- LQ current_baseline_r2准备器16c75c14f2551533ac0557e3c58e829ef020b6bd41b009e9995b6101f7f0b106已主verify63并审精确Su/Li五行同点合并及实际已部署Su公共模块更新。实际candidate f958da52fe8a77eae64020f8baa94b125c8d4aaf995658764e2957a5d4a7e995核236引用，19方法48场景/3316实体plan通过，完整公共进行。
- 魏无牙source_draft d63c3c8d500281cc1f67c96f7280bd9bf4048e6d8e38712d64a473c786f9739c已冻结，45来源/81原切片/8文档/64NPC/12AI/525Skill/333Buff重解析通过。准确stage02函数数为普通39、挑战36；先前进度及包内README“两图各39”是统计表述错误，以client_methods/static_checks实测为准，另附勘误，冻结层保持。

- 魏无牙来源计数勘误source_counts fdb384dd9e44a6b2c194dae67f721f7f94387023474abed2adb0da76bfbb9037绑定原source_draft d63c3c8与实际client_methods/static_checks：普通stage02为39、挑战36，原数据正确，仅原README表述有误，原冻结层保持。
- 主为公孙灵原paid_wuqu测试追加失败后4秒真实0xc移动探针，pending_move_probe b72ed2d2d095db5bd5b2b791995440eb673884125ea8611e0745fbb87415ed02保exit_fix全部业务及原断言；专项1方法2场景、2997实体plan通过，待主串行运行，不先判为业务故障。

- LQ release_baseline_fix准备f226af523d985f19b66052ba05a982264d0b1a4d904b063e018f9cb4ecd909d2主verify77引用，并逐字节核七执行脚本与patch_reference_fix保持；仅sources两baseline引用改为r2 16c75c14，尚待当前完整19/48后生成正式发布清单。

- LQ当前整合f958da52完整1796133747882686200报告fa83229d1d46631f64d873ebdbf9168877b46db8071b1f1f7c78996e8552b872为19方法48场景passed/source_stable，417.380秒；9产物/变化unproven空/临时根删除主核。release_baseline_fix正式清单2c347dcde8a6d83fc97cf9376e7ce8a1fe13ad03b9cd0915b31b1a7ecc0cf875，37控制/447依赖/14目标plan通过；post inputs cbae411ca352251c532f0d38086bb1015d686b0c797ff98cb7e654f108eae8ad已绑定最终13方法36场景。公孙灵专项64712运行结束后串行七阶段，尚未生产安装/台账改动。

- 公孙灵真实移动专项1796134221574973900报告3571c59c55b92fef82a6e7a5fb216d0b182860cbb72b9f5d256879af0767091f为1方法2场景failed/source_stable，46.785秒；9产物/变化unproven空/临时根删除主核。两图Store失败后4秒真实move使Incoming后poll在after_store报original ledger changed，确认为业务故障，交Arendt新pending_move_fix优先并暂停江r3。原Gsl红圈Hit过15秒仍先retry，不能直接套Su/Li截止取消；新修保此语义。LQ正式七阶段--apply session24981已启动。

- 张菁current_baseline f18d0353f37b7d411adaa80393fbbb97583557bd08d9b2215930979cbfe75d76主verify68引用并审移动入口仅扩江tuple，保外部Su/Li及后续Gsl段，未知江守卫变化拒绝。主release准备41feb8447d3065c4516bdf51cf7ed6d1232709aaeecf644cdefa9d7fe38cf5cd已生成，8编译/3AST合同/2七阶段负例/22引用通过；实际父江部署及最终当前候选仍动态绑定，尚无正式release/public/生产变化。

- LQ正式七阶段1796134312669080700报告529cdd375d470fa6205ea1032dc4b1ca21bfb82ff8d7929fcf8d3775f9da2885七功能阶段均过，但最终source_stable=false/failed：期间housing_furniture、housing_villa_placement、housing_villa_scene、housing_villa_scheme_apply、housing_villa_schemes、native_purchase_store六来源变化，业务目标变化空。主核13产物与临时根已删除；sequence1796134308755935200停于validation，未plan/apply或台账改动。旧失败保持，新当前输入与release/post另建层，等待并发来源稳定。

- Tu pending_move_probe f3295788cdc8a5188412c330482db4bce13c3d07792b17bbc2acc8b3a5798ac4主verify156，专项1796134945227538800报告d79f24a17e3fcd897fbd9fd354f9222c76e9c0904d96dd14dbd78583e189559b为1方法4场景failed/source_stable，52.048秒。普通/挑战武曲与七里香均在真实move后原Incoming after_store报ledger changed；武曲version16→17、七里香15→16，Store已draft/pending留。9产物/变化unproven空/临时根删除主核。交Lorentz新pending_move_fix保全部原目标和171断言。
- Gsl pending_move_fix6361423b74cacabe44c2e0bbdbe49c64347db385bd2cb8d8931d16bf3cacdb20主verify120及五行session最小差量/过15秒red仍retry/未安装warning不提前安装核过，原123断言保留；完整11方法24场景session18575运行。LQ新current_baseline_r2/candidate_r2 4cac80cc39afd6e7a6dd813c14fcd7540440910a89c9653cac7df18ab85bba8b已生成，新增1实体，待主核及公共。

- Gsl6361423完整1796135029051308900报告4db2d15a3312733ffa9c0b84bd60dd6056b52f796660ac49490b501160aed631十一方法24场景passed/source_stable，141.221秒，主核9产物/变化unproven空/临时根删除。已签发red越15秒原结算、二次replace失败阻stop及原退出全过；未部署。
- LQ新candidate_r2 4cac80cc主核236引用，与上一当前候选13业务output逐字节一致，新增housing_villa_grass当前依赖；release_current_inputs_r2准备ce10b9a988d11b8a447a5808d1debd735586a33b5a98a67cf0bb5417e4faf596（7执行脚本原字节/8编译3AST2负例102引用）和post_release_r2准备b8a2701dd4984848b860a99e2dba59883ca71d6f82eef28952e8bd933b22a9ac（4脚本原字节/9初档负例36引用）已备，原来源不稳定报告保持。
- 主朱雀test-only pending_move_probe cb36a4a2ed86b90691ec34e150ae0bba4bdcd08d42131c64ea01fe5a16d94de5继承event_position_fix全部业务/原断言，在原跳跃受击位置方法追加4秒真实move；专项1方法2场景进行，未先判定缺陷。

- 朱雀pending_move_probe专项1796135233330904200报告76960bbec28eee86999587ccf09e98b446564908e827bada28d2a20fa21378d1为1方法2场景failed/source_stable，42.720秒；双图entry.version19→20，后poll Store已draft而Incoming报original ledger changed，pending留/hit_commits0，主核9产物/变化unproven空/临时根删除。已交Arendt在Gsl整合器完成后新pending_move_fix，保原event_position修订和调度。LQ最新candidate_r2 4cac80cc完整19/48 session16793运行。

- Gsl current_baseline_r2 eba6a2dced1314984ee71768dc8f04bb1204850ea54a0b80fae7003dc18b417d主verify76并审Su+Li+Gsl五行精确同点合并，其他未知重叠拒绝，保各自期限语义；release_baseline_fix b810757553ad87388afbcc6a0a59ab361649e0621e40c9d6bd857a1be2ae889c主verify133且七执行脚本原字节保持。尚无实际当前Gsl候选，须真实LQ部署后生成。
- 主追加燕南天pending_move_probe fe79660d17aee8f3298ed511c12fd7f524244101b5917f19ca0b2478f6b178a3（12业务/139原断言保持）及万春流pending_move_probe696e27420d408fc0977f10ab9eb1380cb93b973464ff88d5c1f4dc75eab416e2（12业务/101原断言保持），分别1方法2场景plan通过，均只test-only且未运行；前者原0.4秒/900cm位置后真实move，后者死亡draft待提交时真实move。

- LQ当前candidate_r2 4cac80cc完整1796135348498413200报告470e594b653320b5e8351ea2db02b3130d0d25f9df61b9ce7ae09190550386bf为19方法48场景passed/source_stable，410.082秒；9产物、变化/unproven空及临时根已主核。新release_current_inputs_r2正式清单e52f303ea3adc4276f735b0e12af1f9a7d523783f85dcc2fb8943e51057b6a44，14业务目标/3059实体plan通过；post_release_r2 inputs04351c8ed884a0ad326a827101e65fe0c650f66b5c15f4f94e92a31ccd1dc4b1绑定13方法36场景，静态plan通过。七阶段--apply session74838运行，尚未宣称部署。
- 燕南天pending_move_probe专项1796135868352137300报告d2667183377561c88da6cd84ab00a389422ef31172ae3afe663586ee220a82d8、万春流专项1796136124773168800报告ef736e785bec8322005b15eb563856c01cba25be08ecd72d26f3c7799f0ab404均为1方法2场景failed/source_stable。双图在真实0xc移动后的原Incoming重试报Career incoming original ledger changed；各9产物/变化unproven空/临时根删除主核，确认为业务故障。主另层修订两owner，原失败保持；Arendt继续朱雀、Lorentz继续屠娇娇，不并发公共。

- 2026-12-02 用户优先安装恶人谷万春流和燕南天。联合发布从本地实际李青莲部署构建。两图都从Portal提交enter，16个方法38个场景。首轮漏收登录所需新礼包资源已补；武曲原57秒有效组误比60秒导致原0.9秒重按失败，当前本地复现且候选修复后专项及76项通过。第2版 wire_audit_revalidation，已过2个阶段，变动 []。第5版 origin_source_verification，已过7个阶段，变动 ['native_career_cast_bridge.py']。第6版 origin_source_verification，已过7个阶段，变动 ['charm_reward_items.py', 'gift_simple_rules.py', 'native_player_combat_weiming.py']。均未安装。目录 erengu_wan_yan_install_20261202。

- 2026-12-02 恶人谷万春流、燕南天已联合安装。第7与8版保留完整38场景结果，在最终来源检查发现并发更新，均未写生产。第9版保留相同16个发布文件，在新礼包登录配置上复验两图的万→燕、燕→第四首领与奖励，七阶段通过。部署 erengu_wan_yan_deployment_20261202/deployment_1796184552453202900/deployment.json 共20个文件，applied_verified。安装后保留同期云龙五现等公共调息代码更新，复测实际入口和实际出场配置。erengu_wan_yan_install_20261202/installed_entry_1796184829300214600/result.json 已过4个方法10个场景，普通202541、挑战202542均正确加载第2与第3首领，读到的来源复核无变化，真实角色读写为零。客户端窗口及多人机制未验。

- 2026-12-02 普通、挑战恶人谷第四首领江小鱼单人「悬棺问路」已装入（m0537/m0556）。安装基于万燕 release9 及当前职业、传送、环境受击代码。联合候选13方法32场景通过，本次正式发布按更新后的职业来源重验两图燕→江、落棺受击重试及第四奖励。部署 erengu_jiang_deployment_20261202/deployment_1796187960410322500/deployment.json 的17个目标逐文件校验通过。安装后实际导航复测 erengu_jiang_install_20261202/installed_entry_1796187961038858400/result.json，6方法12场景通过。木棺遮挡、玄铁免新锁不消旧锁、落棺移动与伤害、第四奖励与全本通关各记一次已验证。未读写正式角色，未验客户端画面及多人分配，骰子、剧毒棺、原钩爪与其余文档机制不纳入本次成果。

- 2026-12-02 恶人谷屠娇娇刺客机制已装入万春流、燕南天、江小鱼所在版本。部署 erengu_tu_deployment_20261202/deployment_1796191887921486300/deployment.json 已校验。安装后从普通 202541 和挑战 202542 的导航入口各跑 6 个临时角色场景，共 5 个测试方法、12 个场景全部通过。两图均验证刺客出现、移动、锁定与躲避，以及武曲、七里香受击连续保存失败后在移动前重试同一笔受击。两个入口各有一趟在同一实例按屠娇娇、万春流、燕南天、江小鱼的顺序通关，四名首领各结算一次，全本通关各记一次。报告 static/dungeons/reference_mechanics/erengu_tu_install_20261202/installed_entry_1796191888575667500/result.json。复测未读写正式角色，临时目录已清理，未启动客户端验证画面。

- 2026-12-02 恶人谷屠娇娇追踪时钟修复已安装。普通和挑战均实测旧版在移动存档延迟 250 毫秒后多走 162.5 厘米，超过 7 秒锁定点后仍发一条过期路径。现在从实际发出路径时开始移动，超过期限就原地锁定并保留完整三秒预警。候选 6 个方法、16 个场景通过，含四首领通关，职业兼容 76 项通过。部署 erengu_tu_deployment_20261202/deployment_1796195003767645000/deployment.json。安装后使用临时角色从 202541、202542 正常入口各跑锁定前及锁定后恢复两种场景，4/4 通过。报告 static/dungeons/reference_mechanics/erengu_tu_tracking_clock_20261202/entry_1796195043605309300.json。无正式角色读写，未启动游戏客户端。

- 2026-12-02 恶人谷万春流和燕南天的地形超时恢复、燕南天落剑首伤已修复并定向安装。普通 202541、挑战 202542 的旧版都复现药架/落剑卡在过期请求，剑出现 0.05 秒即造成首伤。安装后两图各验证药架恢复并完成取药、炼药和投药，落剑在原位恢复，以及延迟存档下满 2 秒首伤、离圈免除下一次伤害，共 6 个临时角色场景通过。有前置击败记录，未实测客户端画面。全量验收中 18 个话本场景、76 项职业检查通过，因同期其他文件变动未进行整包发布。本轮只写入两份话本模块并留存原版。部署 erengu_ground_windup_deployment_20261202/deployment_1796198004888653200/deployment.json，安装后报告 static/dungeons/reference_mechanics/erengu_wan_yan_ground_windup_20261202/entry_1796198027946636700.json。

- 2026-12-02 恶人谷江小鱼单人「悬棺问路」已定向安装。普通 202541 和挑战 202542 都在旧版复现存档恢复当刻即锁定、落棺后循环间隔缩短、木棺近侧漏挡。现从棺材实际出现起给足 3 秒走位，落棺后及玄铁免锁的下一轮等待从对应存档成功起计满 12 秒，长条按与活棺实际相交位置遮挡。只安装 native_dungeon_jiangxiaoyu.py 并备份原版。安装后两图各 8 个场景通过，包含长条/落棺 1800 毫秒预警、原受击重试、第四奖励及全本单次结算。临时角色从正常导航进入，预置前三首领击败记录，未实测客户端画面。部署 erengu_jiang_lock_cover_deployment_20261202/deployment_1796199189377426700/deployment.json，复测 static/dungeons/reference_mechanics/erengu_jiang_lock_cover_20261202/installed_1796199313193269500.json。

- 2026-12-02 恶人谷江小鱼「悬棺问路」已接入话本导航场地图和系统频道。两图旧版实测长条、落棺读条时均无对应系统提示。安装版分别在成功提交时提示一次，导航按已锁方向显示长条，按实际落点显示半径 6 米的圈，走位及存档重试不改已锁位置。预置前三首领击败记录后，从普通 202541 和挑战 202542 导航入口各跑 4 个场景，8/8 通过。Chrome 使用安装版页面和两图共四份实测快照验证位置、方向、圈径、倒计时及结束清理。未实测游戏客户端窗口。部署 erengu_jiang_warning_deployment_20261202/deployment_1796201487469008200/deployment.json，入口和浏览器报告分别为 static/dungeons/reference_mechanics/erengu_jiang_warning_display_20261202/installed_1796201588644162800.json 和同目录 installed_1796201588644162800_browser.json。

- 2026-12-02 普通、挑战恶人谷万春流配药导航修复已安装。旧版两图的寒、热取药按钮在药架 2.51 米外仍会启用。现按有效角色位置、同层、高差和实际距离限制站点及投药操作。地图显示药架、丹炉和固定编号的求药谷民，按持药状态指向同层最近的对症谷民。安装后双图临时角色预置第一首领击败记录，各 4 个场景通过，覆盖寒热两线、存档失败重试及错药后补两份。Chrome 复验站点位置和按钮编号，未实测游戏客户端窗口。部署 erengu_wan_navigation_deployment_20261202/deployment_1796202572775790800/deployment.json，双入口与浏览器报告 static/dungeons/reference_mechanics/erengu_wan_medicine_nav_20261202/installed_1796202655464275300.json 和同目录 installed_1796202655464275300_browser.json。

- 2026-12-02 恶人谷燕南天「天外来剑」跨层受击和导航剑圈已修复并安装。旧版普通、挑战都复现角色换层时受击报错，两图都缺少已落剑的导航圈。现仅对同层角色发起剑圈受击，异层跳过当次，回到原层仍按下一次时刻判定。导航按已出现的剑显示 6 米范围及 2 秒预警。安装后普通 202541、挑战 202542 各 5 个场景通过，覆盖第二把剑等待地形时第一把剑持续伤害、待保存剑不提前显示、高差及平面边界、跨层返回、离场清理及第三奖励只发一次后进入第四首领。临时角色预置前两名首领击败记录，无正式角色读写。无界面 Chrome 复验两图预警与生效画面，未验证游戏客户端窗口。安装 erengu_yan_sword_map_deployment_20261202/deployment_1796204924068334200/deployment.json，双入口复验 static/dungeons/reference_mechanics/erengu_yan_sword_map_20261202/installed_1796205021268691500.json，浏览器复验见同目录 installed_1796205021268691500_browser.json。

- 2026-12-02 恶人谷江小鱼「悬棺问路」跨层修复已安装。旧版普通、挑战均会锁定异层角色，长条和落棺判定时换层均复现受击异常。首领现只对同层角色开始新一轮长条。已锁长条落空后仍按结算时采到的角色位置、楼层预警落棺 1.8 秒，跨层落棺落空后只清除一次。两图均验证保存失败后走位重试不改落点、回原层可开下一轮、木棺遮挡、玄铁免新锁、职业受击及第四奖励和通关只计一次。从普通 202541 和挑战 202542 入口用临时角色预置前三名首领击败记录，安装后各 6 个场景通过。无正式角色读写，未实测游戏客户端画面。部署 erengu_jiang_layer_deployment_20261202/deployment_1796205568129674800/deployment.json，复验 static/dungeons/reference_mechanics/erengu_jiang_layer_20261202/installed_1796205670262059100.json。

- 2026-12-02 恶人谷屠娇娇跨层伏击修复已安装。普通、挑战均复现异层转向及受击异常；现以本地规则在异层时保留刺客原朝向，满三秒预警后按实际同层位置判定。换层闪避只退休一次，存档失败后回原层仍重试同一笔落空，下一波两名/四名刺客正常出现。安装后两入口各 6 个场景通过，包含武曲/七里香保存失败兼容及同一实例四首领通关、各奖励和通关只记一次。无预置首领击败记录，无正式角色读写，未实测游戏客户端窗口。部署 erengu_tu_layer_deployment_20261202/deployment_1796206402846057500/deployment.json；复测 static/dungeons/reference_mechanics/erengu_tu_layer_20261202/installed_1796206514049980800.json。

- 2026-12-02 屠娇娇「影残同戮」已接入话本导航场地图。按实际移动路径显示普通两名/挑战四名刺客，按已安装预警显示固定方向和三秒倒计时；命中范围包含矩形侧边、原2000厘米径向限制及高度，异层淡化，已到期等待受击保存显示结算中。刺客退休、离场清理，固定编号不因其他刺客消失改变。安装后普通 202541、挑战 202542 各 3 个场景共 6/6 通过，含延迟预警提交、受击失败后移动重试及同实例四首领单次奖励/通关。无预置击败记录，无正式角色读写。Chrome headless复验28份实际入口快照，核对SVG实际填充范围与战斗判定、朝向、坐标、倒计时及其他话本地图切换；截图经过目视检查。未实测游戏客户端窗口。部署 erengu_tu_navigation_deployment_20261202/deployment_1796214022244114400/deployment.json；入口报告 static/dungeons/reference_mechanics/erengu_tu_navigation_20261202/installed_1796214100798068500.json；同目录 installed_1796214100798068500_browser.json、installed_1796214100798068500_preview.png。

- 2026-12-02 万春流玩家攻击写盘失败后延迟重试卡死已修复并安装。普通 202541、挑战 202542 均复现等待8秒后“万春流原玩家阶段已变化”；首次封存保完整授权，重试保原控制器/阶段对象/代数/取消状态，不再因接收有效期过去拒绝已封存结果。只改 native_dungeon_wanchunliu.py。安装后两入口各6场景，共12/12通过：取炼投保存失败后移动、攻击延迟、延迟后移动、显式取消仍拒绝且可退出、错药补救、延迟终杀后第二奖励一次发放并进入燕南天。临时角色预置第一首领击败，原始第二首领满血；无正式角色读写，未实测游戏客户端窗口。部署 erengu_wan_retry_deployment_20261202/deployment_1796215030179002000/deployment.json，复验 static/dungeons/reference_mechanics/erengu_wan_retry_20261202/installed_1796215115951442600.json。三轮60秒35/33/30人仍未接入：当前普通/挑战仅14/5名单次求药者，后续需补足生成和配药流程，不直接开启无法完成的限时。

- 2026-12-02 恶人谷屠娇娇、燕南天、江小鱼延迟攻击结算卡死已修复并安装。三首领普通/挑战共6场景实测复现写盘失败后等待8秒报“原玩家阶段已变化”；三份模块仅改stage_phase，首次完整授权，重试保原控制器/阶段/代数/取消语义和同一Store提案。安装后24/24通过，覆盖延迟、延迟后移动、显式取消后拒绝并可退出、延迟终杀和奖励一次结算。屠娇娇双入口无预置击败，完成同实例四首领、四份奖励及全本一次结算；燕南天预置前两首领、江小鱼预置前三首领。无正式角色读写，未实测游戏客户端窗口。部署 erengu_phase_retry_deployment_20261202/deployment_1796215729169161300/deployment.json；汇总 static/dungeons/reference_mechanics/erengu_phase_retry_20261202/installed_summary.json，各首领准确报告列于汇总。已有机制部分范围未提升为全部文档机制完成。

- 2026-12-02 万梅山庄陆栖梧、西门（林未寒模板）、花重楼的延迟攻击保存修复已安装。旧版普通11624/挑战11625共6场景复现第一次replace失败后延迟8秒因阶段接收时限过期永久pending；仅改三份stage_phase，首次授权后封存，重试保原对象/代数/valid/取消，其他AST不变。候选与实际安装目录分别36/36且来源稳定；含原伤害一次、真实移动/停止、显式取消后退出、书案/最后分身/第一波阶段转换、诗词/分身/心境截止撤销、终杀/血瞳救援奖励与推进一次。部署wanmei_phase_retry_deployment_20261202/deployment_1796217434960676700/deployment.json；汇总static/dungeons/reference_mechanics/wanmei_phase_retry_20261202/installed_summary.json。西门预置首领1、花重楼预置首领1/2击败，地形为确定性临时响应；真实角色访问及测试生产写0，临时根已删除，未验客户端画面。前两轮因同期神刀/真武更新未安装，已保留原报告；最终仅三份话本安装。未新增文档机制完成计数。

- 2026-12-02 妙月笑红尘容素问、苏夜来与天垣见长生李青莲延迟攻击保存修复已安装。原普通/挑战共6场景复现replace失败后延迟8秒卡在玩家阶段资格；仅三份stage_phase改首次授权后封存重试，保原阶段对象/代数/valid/取消与其余AST。候选及实际安装目录各36/36来源稳定，涵盖同一伤害一次、真实移动/停止、取消后退出、血量阈值转换、隐香满层/白柱25秒/考验200秒撤销未提交伤害，以及奖励和后续首领或全本完成一次。部署miaoyue_tianyuan_phase_retry_deployment_20261202/deployment_1796219835319685500/deployment.json；汇总static/dungeons/reference_mechanics/miaoyue_tianyuan_phase_retry_20261202/installed_summary.json。容素问/李青莲预置首领1、苏夜来预置首领1/2击败；使用临时角色及确定性地形响应，真实角色访问及测试生产写0，临时目录删除。未验客户端画面，未新增文档机制完成计数。

- 2026-12-02 从龙玄、玄甲攻击保存失败后延迟重试卡死已修复并安装。旧版普通/挑战共4场景复现8秒后阶段资格过期；仅两份stage_phase改变首次授权与封存重试检查，其余AST相同。候选及实际安装目录各26/26通过且来源稳定，含原攻击一次、实际移动、显式取消后退出、敲钟血线/玄甲第二阶段节点完整提交后退休、敲钟截止/360秒截止优先撤销、完整敲钟/骑兵后的延迟终杀及奖励离场一次。部署conglong_xuanjia_phase_retry_deployment_20261202/deployment_1796222954567684700/deployment.json；汇总static/dungeons/reference_mechanics/conglong_xuanjia_phase_retry_20261202/installed_summary.json。从龙玄无预置击败，玄甲预置首领1/2；地形为确定性临时响应，正式角色访问及测试生产写0。未实测游戏客户端画面，未增加文档机制完成计数。

- 2026-12-02 裴道士、雪子、薛无眉攻击保存失败后延迟重试卡死已修复并安装。旧版普通/挑战共6场景复现8秒后资格过期；仅三个stage_phase改变首次授权与封存重试检查，其余AST相同。候选35个业务场景通过，第二轮礼包同期变更以当前文件上12个兼容场景和其余全部来源逐SHA核对解决；实际安装目录35个业务场景通过，公共控制免疫同期差量已核对原始备份，另12个安装兼容场景通过且来源稳定。原完整报告的来源变化如实保留。含原攻击一次、实际移动、显式取消后退出、60%/20%/85%血线转换、绘阵截止/金阵60秒狂暴/薛无眉挑战截止，以及完成绘阵/四草/第三阶段后的延迟终杀与单次奖励推进。部署kuishan_juezhi_phase_retry_deployment_20261202/deployment_1796226704180728900/deployment.json；汇总static/dungeons/reference_mechanics/kuishan_juezhi_phase_retry_20261202/installed_summary.json。裴道士无预置击败，雪子预置首领1，薛无眉预置前五首领；地形为确定性临时响应，正式角色访问及测试生产写0。未实测游戏客户端画面，未增加文档机制完成计数。

- 2026-12-03 绝智傀儡延迟保存丢失已授权攻击已修复并安装。旧版普通11620/挑战11621均复现replace失败8秒后pending清除且伤害未生效；首次完整授权，两个原重试入口共同核原对象/代数/valid/显式取消，保持原Store及完整提交尾段。候选和实际安装目录各16/16通过且来源稳定，含实际移动、取消退出、两傀儡参战、越九九倒地易伤、300秒截止撤销、已付费后续阶段撤销、最终三傀儡各单次奖励/死亡/离场后接公孙才与第五首领。部署juezhi_phase_retry_deployment_20261202/deployment_1796228071645050600/deployment.json；汇总static/dungeons/reference_mechanics/juezhi_phase_retry_20261202/installed_summary.json。临时角色无预置击败，确定性地形响应，无正式角色读写，未实测游戏客户端画面；未增加文档机制完成计数。

- 2026-12-03 恶人谷万春流“过盛药盅”已安装。普通202541、挑战202542按文档实现出现后10秒靠近承伤消除、超时爆炸，导航显示实际落点、4米圈及倒计时。首次伤害后20秒、结算后30秒、朝首领8米落点、高差3米、20%承伤/同层全场90%最大HP均明确为本地规则；原炼丹炉及候选技能仅作表现。候选28/28来源稳定；实际安装28个业务场景均通过，完整报告因两个礼包模块同期更新保留passed=false/source_stable=false，当前来源另4个奖励与七里香保存兼容场景通过且来源稳定，其余1181份来源一致。含地形超时重发、保存延迟后完整预警、接触/截止边界、原受击移动重试、旧存档、死亡/退出、第二奖励一次后接燕南天及原配药兼容。Chrome headless安装版导航渲染通过，截图目视已核；临时角色预置第一首领击败，确定性地形，无正式角色读写，未实测游戏客户端窗口。仅安装三份业务文件并备份，部署erengu_wan_overfull_deployment_20261203/deployment_1796262965405406800/deployment.json；汇总与说明static/dungeons/reference_mechanics/erengu_wan_overfull_20261203/installed_summary.json、README.md。台账只推进m0529/m0548为部分实现，其余715条保持，计数414部分/107离线已测/196待实现，goal_complete=false。三轮35/33/30名60秒、万药归宗、药火三叠及多人共享仍未完成。

- 2026-12-03 恶人谷万春流“药火三叠”单人范围躲避部分已安装。普通202541、挑战202542同一药性固定落点连续三次，离开范围可躲避，导航显示寒热虚线圈、剩余次数与倒计时。首次12秒、1.8秒预警、提交后2秒间隔、6米/高差3米、每次25%最大气血及第三次提交后30秒再出均明确为本地规则；原20258562/63仅作表现。候选candidate_1796265798018645400.json和实际安装installed_1796266100929788100.json各34/34且来源稳定，包含边界/跨层、延迟保存完整预警与间隔、原命中/落空移动重试、第三次延迟35秒后的下一轮、七里香、旧档、死亡退出、第二奖励一次及药盅/配药兼容。安装后三文件与备份核验、Chrome headless导航渲染及截图目视通过；临时角色预置第一首领击败，确定性地形，无正式角色读写，未实测游戏客户端窗口。部署erengu_wan_triple_deployment_20261203/deployment_1796265841208860700/deployment.json；汇总static/dungeons/reference_mechanics/erengu_wan_triple_20261203/installed_summary.json及README.md。早期浮点倒计时已修、落空夹具补轮询；同期公共变更及礼包临时缺池失败报告保留，最终发布基于完整来源稳定报告。台账仅m0531/m0550推进为部分实现，其余715条保持，计数416部分/107离线已测/194待实现，goal_complete=false。调药桌转换中断、多人同步、三轮求药、万药归宗和客户端窗口仍待。

- 2026-12-03 万春流“药火三叠”调药中断已装入普通202541、挑战202542。本地调药复用原丹炉：同层2.5米/高差3米内转换携带寒热药材或成药，转换后异于当前药火则取消剩余连击；空手禁用，共用500ms交互冷却，保原取炼投冷却。到期伤害/封存受击优先；调药保存失败重试原草稿，提交后完整30秒再出。候选和实际安装各60/60且来源稳定，含26个新增调药场景、34个三叠/配药兼容场景；Chrome实际导航渲染和截图目视通过。临时角色预置第一首领击败，确定性地形，无正式角色读写；未实测游戏客户端窗口。部署erengu_wan_adjust_deployment_20261203/deployment_1796268407691890700/deployment.json；汇总static/dungeons/reference_mechanics/erengu_wan_adjust_20261203/installed_summary.json、README.md。台账只更新m0531/m0550范围，其余715条保持，计数{"offline_behavior_partial_runtime_pending": 416, "offline_behavior_tested_client_pending": 107, "phase_mapped_mechanic_pending": 194}，goal_complete=false。原独立调药桌模型/公式、多人、三轮求药及万药归宗仍待。

- 2026-12-03 万春流“万药归宗”单人5秒跟随点名已安装普通202541/挑战202542。本地首次24秒、提交后40秒、12米提示圈、本人20%最大HP；修复换层爆发来源，保存失败保持原命中、完整预警和下一轮间隔。候选与实际安装各52/52，Chrome导航渲染/截图目视通过；临时角色及确定性地形，未实测游戏客户端。仅更新m0530/m0549，其余715行保持；计数{"offline_behavior_partial_runtime_pending": 418, "offline_behavior_tested_client_pending": 107, "phase_mapped_mechanic_pending": 192}；多人波及、原调用/公式、三轮求药与中性药待接，goal_complete=false。汇总static/dungeons/reference_mechanics/erengu_wan_guizong_20261203/installed_summary.json。

- 2026-12-03 万春流心魔寒热单人三轮已安装普通202541/挑战202542：70/40/10%门槛、35/33/30名唯一有效谷民、完整60秒。LOCAL三组落点、3米实际群体投药、中性转换、阶段免伤暂停及超时2倍暴走；候选52/52且来源稳定；安装52/52业务通过，因两个礼包模块同期更新，原报告保留passed=false/source_stable=false，当前来源另6项兼容通过。导航渲染及目视截图通过。6米/秒连续模拟移动每轮约49.24秒，临时角色及确定性地形，无正式角色读写，未实测游戏客户端。仅更新m0528/m0547，其余715条保持；计数{"offline_behavior_partial_runtime_pending": 420, "offline_behavior_tested_client_pending": 107, "phase_mapped_mechanic_pending": 190}，goal_complete=false。汇总static/dungeons/reference_mechanics/erengu_wan_requests_20261203/installed_summary.json。

- 2026-12-03 江小鱼飞燕逐月单人范围躲避已安装普通202541/挑战202542。LOCAL首次提交后8秒、15米锁点、3秒预警、35%最大气血、提交后20秒再出；低于90%取消、89%接悬棺。候选与实际安装各44/44且来源稳定，含几何边界、保存延迟/原受击移动重试、武曲/七里香、旧档、退出死亡脱战、飞燕后悬棺及第四奖励/全本一次。Chrome导航与截图目视通过；临时角色预置前三首领击败，确定性地形，无正式角色读写，未实测游戏客户端。仅更新m0538/m0557，其余715条保持；计数{"offline_behavior_partial_runtime_pending": 422, "offline_behavior_tested_client_pending": 107, "phase_mapped_mechanic_pending": 188}，goal_complete=false。汇总static/dungeons/reference_mechanics/erengu_jiang_feiyan_20261203/installed_summary.json。

- 2026-12-03 江小鱼49%中毒/三骰五次/赢取与服用解药已装普通202541和挑战202542。比较点数、毒伤与阶段保护为LOCAL；原F、多人分配及39%分身待接。候选和安装各38话本场景及1仓库兼容测试行为通过；候选期间公共依赖变动，已审查并补测6场景，补测来源稳定，原全量报告未改写；安装来源稳定=True。涵盖第五次保存重试、到期先结算、武曲/七里香、旧档、离场重置、原飞燕/悬棺与第四奖励/全本一次。保留同期别业登录修复，本轮只发布江模块/导航/资源。Chrome导航与截图目视通过，无正式角色读写，未验游戏客户端画面。只更新m0539/m0558；计数{"offline_behavior_partial_runtime_pending": 424, "offline_behavior_tested_client_pending": 107, "phase_mapped_mechanic_pending": 186}，goal_complete=false。汇总static/dungeons/reference_mechanics/erengu_jiang_dice_20261203/installed_summary.json。


- 2026-12-06 韩莹莹分类与盾翻滚内息恢复计时修复已安装：分类绑定原215条固定快照，当前235条Buff运行表保持；翻滚战斗4秒/脱战1秒恢复等待从Store成功后计时，保留更晚的既有期限。资源9项通过；主回归74项/236场景、安装9项/48场景行为通过，均保留期间并发依赖变化导致的source_stable=false原报告及差异；当前依赖补验3项/19场景通过且来源稳定。候选新增8场景及翻滚兼容21场景通过，原版4场景复现提前8秒。备份、差异、交付记录位于static/dungeons/reference_mechanics/hanyingying_category_source_20261206与hanyingying_roll_restore_clock_20261206。未启动客户端或重启服务，蛇王挑战原触发链与客户端画面仍待，未推进整体机制完成计数。

- 2026-12-06 韩莹莹盾翻滚短控制打断修复已安装普通11561/挑战11562：复现控制恢复后旧地形查询仍扣70内息执行，以及已发翻滚遗漏取消。仅begin_roll/poll_roll记录并核验既有interruption_serial；未发请求取消地形、不扣费、不占冷却，已发翻滚同flow中止一次，恢复后新按键正常。原版6场景复现，候选6场景通过；兼容13方法/76场景行为通过，保留两份公共职业模块并发变化导致的source_stable=false原报告及差异；当前依赖3方法/19场景与实际安装5方法/18场景均通过且来源稳定。备份、差异、精确报告及交付：static/dungeons/reference_mechanics/hanyingying_roll_interruption_20261206。使用临时角色与确定性地形，未启动客户端或重启服务，蛇王挑战触发链/其余原技能链和画面仍待，未推进整体完成计数。

- 2026-12-06 韩莹莹导航骑乘冲锋短控制打断修复已安装普通11561/挑战11562：旧地形请求短控后取消、迟到回复无效；已起冲同flow中止一次，防止小盾定力误减，保存失败后仍重试取消。仅主模块_request/_ground_poll/_charge_poll三方法。原版10场景复现，候选10场景及当前兼容17方法43场景通过且来源稳定；实际安装6方法14场景行为通过，保留杭州剧情并发更新造成的source_stable=false报告，当前补验2方法4场景通过且来源稳定。首轮回绕夹具错误及心剑公共依赖并发变化均保留报告并复验。备份、差异与交付：static/dungeons/reference_mechanics/hanyingying_charge_interruption_20261206。临时角色与确定性地形，未启动客户端或重启服务；原生马力链、盾技能链及蛇王挑战来源仍待，未推进整体完成计数。

- 2026-12-06 韩莹莹结束骑乘清除待查询冲锋修复已安装普通11561/挑战11562：切换变身、入水、职业技能及BuffIn下马成功后清理旧冲锋地形票据，切盾举盾可用；保存失败保留原状态，非冲锋查询不受影响，已起冲同flow取消一次。仅_close_charge增加两行。原版10场景复现，候选10场景和缓存回复补验2场景通过且来源稳定；兼容12方法34场景行为通过，保留5个公共模块并发变化记录，当前版本3方法8场景补验通过且来源稳定。实际安装6方法18场景行为通过，保留太白模块并发新增方法造成的source_stable=false原报告；当前运行目录2方法6场景补验通过且来源稳定。备份、差异与交付：static/dungeons/reference_mechanics/hanyingying_charge_form_cancel_20261206。临时角色与确定性地形，未启动客户端或重启服务，原生马力/盾技能链及蛇王挑战来源仍待，未推进整体完成计数。

- 2026-12-06 韩莹莹等待冲锋地形时主动下马修复已安装普通11561/挑战11562：原生67054只对kind=charge放行，保存成功后清骑乘及旧查询；失败保留现场，延迟重试同草稿一次，已起冲同flow取消一次。仅NativeInput.request一个条件。原版10场景复现；候选10及兼容36场景行为通过，保留物品期限模块并发变化的source_stable=false原报告，当前版本10场景补验通过且来源稳定。安装前新增公共差异已审查；正式安装4方法16场景全部通过且来源稳定。备份、最小差异、被取消的提前校验记录与交付：static/dungeons/reference_mechanics/hanyingying_charge_dismount_20261206。临时角色及确定性地形，未启动客户端或重启服务；原马力/盾技能链及蛇王挑战来源仍待，未推进整体完成计数。

- 2026-12-06 韩莹莹集中修复已安装普通11561/挑战11562：卸除武器取消待查询盾翻滚、变身到期回收地形；箭雨/断龙圈/增援短控制恢复后仍取消旧攻击；天龙蓄力/冲刺取消查询并完整重新蓄力；覆盖尾部表现、死亡增援、缺玩家采样、保存失败、再次施放及实际退出。候选126项/449场景行为通过（新增72、主回归311、弓箭箭雨专项66）；实际目录11项/66场景行为通过，当前公共依赖另12场景通过；仅独立杭州剧情变动，保留source_stable=false及差异。原版32+6场景复现；期间公共源漂移、首轮夹具语法错误及原失败报告完整保留，独立差异已审查。仅发布两份业务文件，备份与汇总static/dungeons/reference_mechanics/hanyingying_integrated_20261206/verification.json、交付说明.txt。临时角色与确定性地形，未启动客户端、重启服务或访问正式角色；原马力/盾后续技能、蛇王挑战来源和客户端实机仍待，整体完成计数不变。


- 2026-12-06 蛇王普通11512施伞轮询间短控制遗漏已修复并安装，仅poll增加两行：已提交职业控制晚于旧起手时，取消旧施伞/保存失败后的补挂；刷新取消保留旧伞到期，新起手完整。原Category1=9压制例外及普通AI等待保持。最终基线18场景中6个预期缺陷复现；候选与实际目录各27项/67场景通过且来源稳定、快照通过。含真武/太白/神威真实控制提案与公共poll_replies，动作参数为测试注入。首轮错误预期/夹具、两项旧流水号测试相同5失败及中间心剑漂移报告保留，当前契约等价检查及最终来源稳定复验完成。备份、差异、安装和报告见static/dungeons/reference_mechanics/shewang_cast_scheduling_20261206/verification.json、交付说明.txt。临时角色与离线地形，未启动客户端、重启服务或访问正式角色；韩莹莹原马力/盾后续技能、蛇王挑战来源、多人互伤与实机仍待，整体完成计数不变。

- 2026-12-06 韩莹莹挑战11562红地路径判定修复已安装，仅_red：换层不连接旧轨迹，同层对既有XY范围及上下300高度连续求交；解决换层误杀、高处越过后外侧落地误伤、经过红地后升空漏伤。原版33场景7个预期缺陷复现，候选与实际安装各5项35场景全部通过且来源稳定、快照通过，含公共poll扣血及保存失败重试一次。保留LOCAL尺寸/高度/120%伤害，普通11561无红地。记录static/dungeons/reference_mechanics/hanyingying_red_sweep_20261206/verification.json。未启动客户端、重启服务或访问正式角色，整体完成计数不变。

- 2026-12-06 韩莹莹射马67077、盾普攻68006、弓67076/67078移动命中与零HP伤害提交修复已安装。只改输入模块request/basic_attack/poll_bow，当前坐标来自共用已提交路径；首领阶段HP下限不再因零伤害event37抛错，保留定力/冷却及其他目标。安装后8方法42场景行为全部通过、快照核验通过，含移入移出、多点/完成路径、保存失败封存重试及红地实际poll。期间6公共来源变动已逐项审查并保留passed=false/source_stable=false；当前来源另2方法10场景补验全部通过且来源稳定。分量19方法62场景通过；其中冻结48场景期间native_gifts.py漂移已保留。备份、合并、安装、测试见static/dungeons/reference_mechanics/hanyingying_moving_hits_20261206/verification.json、交付说明.txt。原技能链和蛇王挑战来源调查已留存，整体完成计数不变。未启动客户端、重启服务或访问正式角色。

- 2026-12-06 韩莹莹导航冲锋当前目标位置与受理反馈已修复安装。仅主模块state/interact/_request，天龙真实冲刺路径用于按钮距离和冲锋朝向；已受理请求回准备提示，未受理仍拒绝。原普通4场景3缺陷复现；候选及实际目录各6方法12场景通过、快照/资源核验通过，安装后来源稳定。含真实导航骑兵射击、移入/移出/方向、地形不可用、Store失败后锁方向提交一次。首轮浮点夹具失败及同期礼包3000447登录初始化失败均保留，未绕过公共校验。记录static/dungeons/reference_mechanics/hanyingying_navigation_motion_20261206/verification.json、交付说明.txt。保留LOCAL冲锋规则，原生67055未开启；未启动客户端/重启服务/访问正式角色，整体计数不变。

- 2026-12-07 韩莹莹普通11561/挑战11562天龙冲刺坡地命中修复已安装。仅_ground_poll/_dragon_poll/contacts/_resolved，按已提交地形折点同时裁剪XY/高度，避免终点高度引起的误杀、漏杀及山脊漏碰；checked_at避免重扫旧路径。原版3方法28子场景14缺陷复现；候选与安装后实际目录均16方法（含44子场景）通过，来源/资源/快照核验通过。并行公共职业两模块安装前漂移已保留并补验3方法8场景；原测试扩展漂移报告及SHA精确恢复原字节均留存。保留200半径/300高度/120%伤害与5秒窗口。记录static/dungeons/reference_mechanics/hanyingying_dragon_sweep_20261207/verification.json、交付说明.txt。原链另查得组11寄存器比较消费者0x1a8ad61及SN1门控，未确认伤害调度；见hanyingying_trigger_recovery_20261206/register_followup_20261207/findings.json。未启动客户端/重启服务/读取正式角色，整体完成计数不变。

- 2026-12-07 蛇王普通11512轮询报文交付修复已安装，仅native_dungeon_runtime.py的_poll_replies/_poll_boss_ai两处蛇王分支。施伞取消、到期、P1结束及延迟挂伞先回报文，后续攻击/脱战存档下一轮处理，避免后续失败吞掉已变更状态的报文。原版5方法9场景复现；候选及实际目录各32方法76场景全部通过，来源稳定、快照核验通过。安装验证后心剑模块并发变更保留差异，当前依赖另5方法9场景通过且来源稳定。含真实普通攻击Store失败重试、脱战、短控、三闪、翻滚及退出。首轮配置误拦截原报告保留。记录static/dungeons/reference_mechanics/shewang_poll_delivery_20261207/verification.json、交付说明.txt。挑战链新增78574四组上游、变量4及78582/78597后续原结构证据，仍缺数字消费者，未开启猜测机制。未启动客户端/重启服务/读取正式角色，整体完成计数不变。

- 2026-12-07 韩莹莹组11/SN门控静态追查补充：0x1a8ace0由RTTI匹配到ManPuppet虚表，其+d8经0x1a59420调用0x1a1ab90写入三维位置分量，支持坐标同步解释，不作为68011重复伤害证据。原始字节/RTTI/完整函数窗口见hanyingying_trigger_recovery_20261206/channel_geometry_20261207/findings.json；未改技能支持或运行客户端。

- 2026-12-07 蛇王普通11512脱战/死亡复起单笔保存已安装，仅_reset_leash/_retry。原版施伞期和三闪期第二次保存失败造成存档满血但内存残血；复起还有玩家已活、旧机制关闭及复起报文遗漏。现共用_spawn的一次Store提交，失败保持旧场、可重试。基线2方法8场景失败（4个部分提交、4个双次提交）；候选及实际目录各34方法84场景通过，来源稳定、快照核验通过，临时档案重开读回一致。记录static/dungeons/reference_mechanics/shewang_reset_transaction_20261207/verification.json、交付说明.txt。未启动客户端/重启服务/读取正式角色，整体完成计数不变。

- 2026-12-07 蛇王普通11512三闪/直接攻击提交时钟修复已安装，仅_attack_career_inner内的蛇王提交完成计时；保存耗时不再提前消耗下一次攻击、原技能冷却和死亡后5秒等待。原版3方法20场景中12个延迟场景复现（8秒延迟使5秒等待变-3秒），8个零延迟对照通过；候选及实际目录各37方法104场景全部通过，来源稳定/快照通过。安装验证后7个公共依赖并发更新，差异逐项保留，当前依赖补验通过（详见汇总）。首轮整数scene夹具身份错误原报告保留，更正为有效场景创建机制后完成验证。记录static/dungeons/reference_mechanics/shewang_hit_clock_20261207/verification.json、交付说明.txt。未启动客户端/重启服务/读取正式角色，整体完成计数不变。

- 2026-12-07 蛇王普通11512失败重置误清玩家技能修复已安装，仅_spawn对旧Shewang把后续技能取消和五毒标记清理延后到Store成功。P1/P2真实五毒命中/飞雀扣费4场景在原版复现；候选和实际目录各39方法108场景全部通过且来源稳定、快照核验通过。连续失败保留标记、成功只移除一次不返资源，失败后返回战斗付费飞雀仍可结算一次。汇总static/dungeons/reference_mechanics/shewang_reset_cleanup_20261207/verification.json、交付说明.txt及cumulative_runtime.patch。本轮三组修复累计只改公共运行模块_spawn/_reset_leash/_attack_career_inner/_retry，保留并行奇珍/心剑修改；未启动客户端/重启服务/读取正式角色，整体完成计数不变。

- 2026-12-07 蛇王五毒标记/飞雀/真实翻滚/奖励的轮询返回边界及奖励批次原子提交已安装。基线7方法12场景中10缺陷复现、2兼容通过；候选/实际各57方法131场景通过，来源稳定、快照通过。公共奖励保留满包跳过、only、默认8条与羽林宫凭证。证据：static/dungeons/reference_mechanics/shewang_poll_boundaries_20261207/verification.json。未启动客户端、重启服务或读取正式角色，整体完成计数不变。

- 2026-12-07 韩莹莹两地图脱战/复起单次提交、失败保留付费技能、死亡/奖励/标记/飞雀/翻滚报文交付及成功提交后攻击冷却/五秒复起等待已合并安装。重置12场景与计时交付16个缺陷场景分别基线复现；候选和实际目录各107方法246场景通过，来源稳定/快照通过。保留并行心剑与奇珍商人更改，前两次安装被源码漂移拦下，随后合并重验。证据static/dungeons/reference_mechanics/hanyingying_poll_clock_20261207/verification.json、交付说明.txt、cumulative_runtime.patch。未启动客户端、重启服务或读取正式角色；原链与多人/画面未宣称完成，计数不变。

- 2026-12-07 继续修复目标移动停止报文：原五毒17106001经真实地形/Store/位移安装，蛇王11512和韩莹莹11561/11562均复现完成路径后重置失败吞唯一Stop。_poll_replies现先交付Stop，下一轮再重置；候选/实际各22方法54场景通过，来源稳定/快照通过。证据static/dungeons/reference_mechanics/document_motion_delivery_20261207/verification.json。此前合并107方法246场景已通过；本轮未启客户端/重启服务/读正式角色，整体计数不变。

- 2026-12-07 出生报文和阶段提示交付修复已安装，仅runtime两方法。真实TerrainBridge发送失败返回None对照排除死亡换场误判；韩莹莹出生后第二次攻击保存失败、蛇王/韩莹莹阶段提示先消耗后保存失败共8场景复现，另6场景对照通过。最终候选及实际目录各26方法68场景通过、来源稳定/快照通过；阶段提示改为AI成功后补发，保留既有攻击事务，旧飞雀/翻滚/脱战测试全部通过。初次错误地形注入及额外占轮候选失败报告保留。证据static/dungeons/reference_mechanics/document_scene_delivery_20261207/verification.json。无客户端/服务重启/正式角色访问，整体计数不变。

- 2026-12-07 骑乘冲撞移动小盾兵疑点已通过生产路径排除：实际EffectAuthority/ActionOwner/Store/Bridge安装本地控制，再走公共poll，0.3秒范围内扣50、0.6秒范围外不扣，当前目录1方法2场景通过且来源稳定/快照通过。非ActionRead位移用service.active，手填step直接m.poll的失败不能视为生产缺陷，未修改韩莹莹主模块。证据static/dungeons/reference_mechanics/hanyingying_charge_positions_20261207/verification.json。

- 2026-12-07 出生/阶段交付修复组合回归完成：补充组合回归：73方法178场景，68方法167场景通过。剩余5个蛇王旧测试方法共11个断言失败，修改前基线逐项失败完全相同；测试仍保留原failed结果，未改机制数值来迎合旧断言。韩莹莹全部32项机制及7项真实原生输入通过。源码稳定/快照通过。 另小盾兵真实职业位移和公共轮询2场景通过，排除手填step造成的假设缺陷，未改韩莹莹代码。 证据document_scene_delivery_20261207/integrated_comparison.json；整体计数不变。

- 2026-12-07 120本挑战莲华镇心魔11609优先修复已安装（普通11608兼容）：四首领复起/三首领脱战单次Store，久蚩水中复起恢复速度，出生/运动/奖励报文返回边界；续修另复现并修复唐玄灵对掌成功或超时后被后续攻击保存失败吞退场/提示。候选112方法181场景通过；最终运行目录11方法41场景通过，含唐玄灵普通110.8秒/挑战262.4秒两轮30M大怪与对掌、四首领顺序击杀/奖励/重开/防重。其余三首领前轮6方法7场景与入口退出2场景证据沿用，来源/快照均核验。临时角色、攻击校准和离线地形，未启动客户端或重启服务，原F/完整FX/多人/正常配装实机仍待；28条正式状态不提升。证据static/dungeons/reference_mechanics/lianhua120_20261207/verification.json、交付说明.md、palm_installation.json。

- 2026-12-07 120本导航续修已安装三文件：司徒引地形未返回时的导航KeyError经两档复现修复；佛座/金阵位置、距离和倒计时，以及唐玄灵对掌圈、引导、单位位置、木桩和技能预警均接入现有导航。回归57方法93场景、当前依赖最终8方法18场景及最终显示采样7方法16场景通过；真实Coordinator入口/退出和Chrome三套窗口各51个图示状态/15次有效操作转发通过，截图已查看。保留心剑并行变更造成的来源漂移报告并完成当前依赖复验。原F调查记录IDA上游fetch failed，未获反编译证据；游戏客户端/服务未启动或重启，正式角色未访问，13条追加证据且全部状态计数不变。证据static/dungeons/reference_mechanics/lianhua_navigation_20261207/verification.json、交付说明.md。

- 2026-12-08 120本继续修复久蚩/释沉舟导航：修正无冰体仍提示破冰，显示法相/钥匙怪/业火/甘露/解缚和末法倒计时；区分莲执与吸收花色、转火分身、移动黑白伤害圈及P3持续伤害范围。3生产源码和3测试夹具有备份与补丁。130方法196场景行为通过，保留期间名称/排版收尾造成的来源漂移；最终稳定16方法35场景通过，实际Portal入口/退出和5套Chrome检查各131状态/33次有效操作通过，最终截图已按SHA256核对已查看图。女傀儡socket传输不属于本次导航范围，未执行且未放宽禁网审计。Ghidra/Java沙箱外只读自检通过，客户端导入分析330秒超时，原F未恢复；游戏/服务未启动重启、正式角色未访问。15条相关台账追加证据，莲华28条及全局状态计数不变。证据static/dungeons/reference_mechanics/lianhua_navigation_20261208/verification.json、交付说明.md。
