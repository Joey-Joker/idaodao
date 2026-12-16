"""太白13根18诀要当前原文、生产消费者、实际验证与剩余边界。"""
from pathlib import Path
import argparse,datetime,hashlib,json,sys,unittest
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
import native_taibai_mechanics as tb
import native_taibai_current_source as current
from static.skill_semantics.build_taibai_feature_matrix import FORMS

inventory=json.loads((HERE/'career_contract_inventory.json').read_text('utf8'))
career=next(r for r in inventory['careers']if r['career_id']==1)
matrix=json.loads((HERE/'taibai_feature_matrix.json').read_text('utf8'))
from static.skill_semantics.verify_taibai_current import MODULES,FILES,ids,EXTRA_TESTS
DEDICATED_SCHEMA='taibai-current-description-regression-v1'

def current_regression(source,modules,expected_tests,source_paths):
 unified=source['schema']=='all-school-current-description-unique-regression-v1'
 if unified:
  assert set(modules)<=set(source['modules']),('Missing regression modules',sorted(set(modules)-set(source['modules'])))
  assert all(source[key]for key in('successful','source_stable','selection_reports_stable','real_character_unchanged'))
  assert not source['changed_sources']and source['source_before']==source['source_after']
  actual=source['test_ids'];count=source['tests'];before=source['source_before'];after=source['source_after']
 else:
  assert source['schema']==DEDICATED_SCHEMA,('Unsupported regression schema',source['schema'])
  assert source['successful']and not source['changed_during_run']
  actual=source['tests'];count=source['testsRun'];before=source['source_sha256_before'];after=source['source_sha256_after']
  assert count==source['unique_tests']
 assert not source['failures']and not source['errors']and not source['skipped']
 assert count==len(actual)==len(set(actual)), 'Regression test IDs must be complete and unique'
 assert set(expected_tests)<=set(actual),('Missing current verifier tests',sorted(set(expected_tests)-set(actual)))
 assert before==after, 'Regression source hashes changed during the run'
 assert set(source_paths)<=set(after),('Missing verifier source hashes',sorted(set(source_paths)-set(after)))
 for path,digest in after.items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,('Source changed',path)
 if not unified:return source
 selected=sorted(set(expected_tests))
 return dict(command=source.get('command','actual shared regression;literal command not recorded'),modules=modules,
  testsRun=len(selected),unique_tests=len(selected),tests=selected,successful=True,failures=[],errors=[],skipped=[],seconds=source['seconds'],
  changed_during_run=source['changed_sources'],source_sha256_before=before,source_sha256_after=after)

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--regression',type=Path,default=HERE/'taibai_current_regression.json',help='Dedicated career or full shared regression JSON')
parser.add_argument('--output',type=Path,default=HERE/'taibai_description_contract_20261108.json',help='Use a separate current output when the original contract is a frozen regression selector')
args=parser.parse_args()
run_path=args.regression.resolve();run_bytes=run_path.read_bytes();source_run=json.loads(run_bytes)
modules=['static.skill_semantics.'+name for name in MODULES]
names=modules+EXTRA_TESTS
loader=unittest.TestLoader();suite=loader.loadTestsFromNames(names);assert not loader.errors,loader.errors
expected_tests=ids(suite);assert expected_tests and len(expected_tests)==len(set(expected_tests))
run=current_regression(source_run,modules,expected_tests,FILES);unified=source_run['schema']=='all-school-current-description-unique-regression-v1'
timing_run=json.loads((HERE/'taibai_feiyan_timing_regression.json').read_text('utf8'))
fusion_run=json.loads((HERE/'taibai_fusion_current_regression_20261108.json').read_text('utf8'))
assert all(fusion_run[k]for k in('successful','source_stable','real_character_unchanged'))and not fusion_run['skipped']
for evidence in(run,timing_run):
 assert evidence['successful']and not evidence['changed_during_run']
 assert evidence['testsRun']==evidence['unique_tests']and not evidence['skipped']
for path,digest in run['source_sha256_after'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,('Source changed',path)
test_evidence={t:dict(regression='static/skill_semantics/taibai_feiyan_timing_regression.json',status='historical_before_fusion_fix')for t in timing_run['tests']}
test_evidence.update({t:dict(regression='static/skill_semantics/taibai_fusion_current_regression_20261108.json',status='historical_fusion_regression')for t in fusion_run['test_ids']})
test_evidence.update({t:dict(regression=run_path.relative_to(ROOT).as_posix(),status='current_affected_regression')for t in run['tests']})
tests=set(test_evidence)

def match(parts):
 result=[]
 for part in parts:
  found=[t for t in run['tests'] if part in t]
  if not found:found=[t for t in tests if part in t]
  assert found,('No executed test',part)
  result.extend(found)
 return sorted(set(result))

yanhui_evade=json.loads((HERE/'taibai_yanhui_evade_verified_20261208.json').read_bytes())
yanhui_launch=json.loads((HERE/'taibai_yanhui_launch_verified_20261212.json').read_bytes())

spec={
tb.TIANFENG:(
 'NPC、切磋与公共帮战均以五个真实输入结算16101101..16101501，只命中选中目标。前四压制、末式击飞，完整施放+1剑意。无痕和剑荡破军强化保留五式×2，前四释放各减飞燕1秒、第五减2.5秒。实际落空或释放后目标离开范围仍结算释放收益。付款及受方保存失败、提交后断线与请求重放均沿原事务结算。NPC七杀头目倍率保留原×4。已付款释放后目标退出可见范围或断线，仍一次结算释放减调息及完整五式剑意；首式失去目标后可接原第二式。云体已接原生腾空与同场景地形高度证明：NPC离地100/250厘米、双连接切磋250厘米可结算，251厘米在消费前拒绝。高度未知时原请求等待证明，重复输入不重复付款，过期或场景失效不会迟到施放。',
 ['test_actual_tianfeng_five_inputs', 'test_only_actual_taibai_fifth_settlement', 'test_previous_default_store_failure', 'TianfengPlayerTests.', 'TaibaiCloudBodyTests.'],
 ['test_tianfeng_five_phase_cd','test_tianfeng_actual_finished_whiff','test_wuhen_qisha_boss_tianfeng'],
 ['剑荡九霄已由实际文心融合施放产生；七杀保留30秒，破军消费一次后保留本次五式强化，证据见太白融合回归。', '玩家控制时长沿用既有LOCAL 0.8秒。五式客户端动画及其他PvP模式仍待验收。', '低空上限250厘米为LOCAL，沿用原一段跳高度及真武/神刀既有规则，未恢复太白原服数值；客户端低空动作、碰撞及物理到达未验收。']),
tb.WUHEN:(
 '实际3秒窗口拆解可拆招的NPC及已验证的玩家道生、和光来袭，抵消伤害、定力扣除及本次控制，每次回1剑意。四个描述技能在真实接受施放时消费无痕。首次可解除真实玩家压制，武曲20秒内额外一次持续1.5秒，保留已有压制和首次调息。受方写盘失败保持资源，重试后一次结算。 首次无痕接烟霞满天或回风落雁后，单人话本的普通可拆招来袭仍在原3秒窗口内抵消气血和定力扣除，每次拆招回1格剑意。明确不可拆招及窗口到期的来袭正常结算。 首次无痕按原入站Buff规则拦截玉帘拂衣和入梦引的束缚，成功拦截束缚时剑意不变。',
 ['test_actual_wuhen_counter_and_wuqu','test_wuhen_grants_one_original_sword','test_true_wuhen_second_preserves','test_actual_empowered_fenglei_store_failure','WuhenPlayerControlTests.','WuhenNpcDingliTests.','WuhenPlayerBindTests.'],
 ['test_wuhen_counter_requires_distance','test_wuhen_four_consuming_skills','test_wuhen_recast_cannot_break_control'],
 ['拆招半径500厘米沿用现有LOCAL规则。玩家道生、和光已通过实际入口验证，完整PvP招式分类和原半径依据仍待恢复。 同组隐藏选区600厘米和弱化行100厘米已定位，常规玩家拆招使用哪一行仍待核。','真实玩家道生压制下首次解控、武曲二次保留压制及其期间拆招已完成离线验证，客户端表现待实机。']),
tb.CANGLONG:(
 'NPC、切磋和公共帮战按施放起点应用原矩形选区。矩形沿施法方向后移200厘米，长2000、宽400、高300厘米。原主阶段提交后施法者获得800毫秒定身，空放也结算。普通苍龙后500毫秒、武曲400毫秒接风雷，命中后3秒增距500cm，实测普通风雷10米命中及到期拒绝。雨落首式后可插入苍龙再接原二式，1秒内二式×1.5，过期保留普通单目标倍率。珑铸速度原包500→750，5秒到期恢复。受方保存重试后按成功命中时间开始增益，武曲玩家/NPC混合只减自身调息一次。云体按原技能表核对施法者离地高度，NPC与双连接切磋在300厘米可以命中并前冲，301厘米在消费前拒绝。高度未知时原请求等待证明，重复输入不重复付款，过期或场景失效不会迟到施放。苍龙低空施放及破军返身保留四点地形检查与阻挡裁剪，原单移动组只回包起终两点；下发路径不代表客户端物理到达。',
 ['SingleMotionTests.', 'CanglongPlayerTests.', 'test_canglong_shared_group_packet_and_followup_boundaries', 'test_canglong_failed_payment_and_replay', 'test_public_canglong_wuqu_releases_fenglei', 'test_actual_canglong_wuqu_distance', 'test_actual_canglong_one_second_window', 'test_actual_canglong_yuluo_transfer', 'test_actual_public_canglong_origin_rectangle', 'test_canglong_real_hit_sends750', 'TaibaiCloudBodyTests.'],
 ['test_canglong_base_hit_windows_expire','test_canglong_qisha_requires_known_nonplayer'],
 ['原范围按同物理层目标中心点判定。原浮空动画从受击后100毫秒开始，客户端击飞轨迹、碰撞及格挡同时破定的原服判定待实机核对。', '原路径和破军返身已在临时连接中按独立位置样本及地形回执验证；客户端物理到达与其他PvP模式待验。', '苍龙出水的原离地上限为300厘米。前冲碰撞、返身实际到达及客户端首帧待验。']),
tb.YUNTAI:(
 '三个真实普攻输入保留16105101/16105201/16105301和原范围。已接通双连接切磋与公共帮战范围结算，命中依次减回风1/1/2秒，第三式+1剑意。玩家与NPC同时命中时共用原阶段一次奖励账本。落空不发奖励，受方写盘重试、提交后断线及源方延迟回执均只完成一次结算，过期连招重新从首式输入。',
 ['test_actual_yuntai_three_inputs','test_actual_rectangle_excludes_behind','test_actual_rectangle_uses_locked_request','YuntaiPlayerTests.'],
 ['test_yuntai_cd_once_per_actual_segment'],['切磋、公共帮战及怪物混合范围均已验证。枭野和帮派联赛已核对三式远端命中、调息、剑意和计分，联赛同阵营不受伤。其他对战模式与客户端表现待验。','各式使用原矩形或前移圆，单独判定300厘米高差。同层按目标中心点判断，碰撞体与转向待实机。']),
tb.FEIYAN:(
 'NPC、双连接切磋与公共帮战玩家共用原800cm范围和已付款段数。1..5剑意对应2/3/4/6/11段，每点减自身CD1秒，普通LOCAL轮转只分配一个目标，同目标后续25%。无痕每段群伤，无痕破军5剑意22段、重复10%。玩家及NPC混合结算、实际miss、选中玩家离场后继续攻击剩余NPC、付款与受方写盘重试均已验证。重复攻击账本只在受方提交后推进，末段额外12定力同受方伤害一起提交，并在既有拆招/定力保护之前合入；实际无痕拆招、受方保存重试及保护到期后正常扣除已验证。末段等待期间保留原有限序列免控。基础飞燕按原PreCast仅读条一次，1至5格剑意分别为0、320、480、800、1600毫秒。实际取得无痕·破军强化时按原诀要仅读条一次，五档为320、640、960、1600、3200毫秒。满剑意标记从成功起手起持续4秒。枭野与帮派联赛的四剑意读条、六击和计分已离线通过。击间隔暂按本地160毫秒处理。云体已接原生腾空与同场景地形高度证明：NPC离地100/250厘米、双连接切磋250厘米可结算，251厘米在消费前拒绝。高度未知时原请求等待证明，重复输入不重复付款，过期或场景失效不会迟到施放。',
 ['FeiyanPlayerTests.', 'test_actual_feiyan_sword_counts', 'test_real_public_feiyan_distributes', 'test_actual_wuhen_pojun_five_sword', 'test_all_final_area_targets', 'test_feiyan_last_store_failure', 'test_new_real_cast_revokes_only_old_sequence', 'FeiyanTimingTests.', 'TaibaiCloudBodyTests.'],
 ['test_feiyan_original_sword_hit_counts','test_feiyan_same_target25percent'],
 ['切磋、公共帮战与NPC混合范围已验证。枭野和联赛验证了四剑意六击、伤害计分、重复请求，以及联赛同阵营排除。普通目标分配暂用本地轮转。同层按三维距离800厘米和原高差300厘米判定。其他PvP组合及客户端表现待验。', '原回调确定基础读条、破军强化读条及满剑意标记。DX12 客户端引导入口识别首包准备位，已离线验证施法者收招与打断发包。击间隔暂用本地160毫秒。原服逐击间隔、收招与打断的收件范围、原Buff 161020授予路径及实机按键到首帧待验。', '低空上限250厘米为LOCAL，沿用原一段跳高度及真武/神刀既有规则，未恢复太白原服数值；客户端低空动作、碰撞及物理到达未验收。']),
tb.FENGLEI:(
 '原已付款主击接通穿目标位移：NPC和真人均查四点地形，再随主击输出单条起终两点路径。目标移动时保留原施放期限并重查地形，阻挡、超时和连接失效不会出伤或发送位移。保存失败重试、重复输入只结算一次。施放获得1点剑意。无痕、苍龙各增加5米射程，可叠加。切磋中无痕加武曲可在12米命中定力仍在的对手并压制2秒。无痕的接续动作时间按本地0.5倍执行。对气血20%及以下的对手双倍伤害且必定会心。终结精英恢复本地10%气血和50杀意，并刷新自身调息。云体已接原生腾空与同场景地形高度证明：NPC离地100/250厘米、双连接切磋250厘米可结算，251厘米在消费前拒绝。高度未知时原请求等待证明，重复输入不重复付款，过期或场景失效不会迟到施放。',
 ['FengleiMotionTests.', 'FengleiWalkTests.', 'test_actual_fenglei_wuhen_and_canglong', 'test_actual_fenglei_drinking_elite', 'test_taibai_existing_path_hit_trigger', 'test_actual_empowered_fenglei_store_failure', 'FengleiPlayerTests.', 'TaibaiCloudBodyTests.'],
 ['test_fenglei_cast_gain_and_empowered','test_fenglei_drinking_threshold2'],
 ['强化动作和施放后的第0组公共调息沿用本地0.5倍。原DT_DASH0/CMRPT_TARGET_MOVED1/-150cm；LOCAL按长说明沿施法者至当前目标方向穿过150厘米。四点查地形、单Dash编码起终两点，客户端碰撞和物理到达待验。', '低空上限250厘米为LOCAL，沿用原一段跳高度及真武/神刀既有规则，未恢复太白原服数值；客户端低空动作、碰撞及物理到达未验收。']),
tb.HUIFENG:(
 '普通及三种诀要接通玩家入口，按原前方圆形范围结算多个目标，破定且每次施放+1剑意。珑铸6秒内外防各+410进入实际NPC来袭报价。破军命中至少两名玩家才缩短飞燕调息，最多5秒。',
 ['test_actual_cast_damages_both_front','test_actual_untargeted_cast_hits_front','test_actual_huifeng_wuqu_cd','test_huifeng_actual_cast_adds410','test_huifeng_defense_reduces_actual','test_phase_store_failure_keeps_both_hp','TaibaiOrdinaryAreaTests.test_huifeng_'],
 ['test_huifeng_cast_sword','test_huifeng_qisha_double','test_huifeng_pojun_actual_target_count'],
 ['回风采用原前移圆形选区，同层按目标中心点判定。客户端碰撞与按键到首帧仍待实机核对。']),
tb.POXUE:(
 '实际命中后3秒减速30%、禁轻功/禁控制输出；真实NPC速度及双连接切磋玩家速度到期恢复，真人轻功施放在效果内拒绝、到期恢复。谢晋膝撞及真人强化和光仍结算伤害但不施加控制。双连接切磋受方外防降低10%持续15秒；公共帮战第三方后续攻击实际消费受方外防减益并增加伤害。无痕施放补满5剑意，命中封穴4秒，实际NPC攻击被封锁，真人施放和移动被封锁；受方Store失败重试和重放不延长已提交效果。',
 ['test_actual_empowered_poxue_fills_sword','test_taibai_true_hit_slows_real_npc_speed','test_poxue_disables_real_npc_control_output_without_preventing_damage',
  'test_hit_commits_external_defense_and_expiry_restores_base','test_miss_does_not_grant_external_defense',
  'test_failed_receiver_store_retries_once_and_replay_does_not_extend','test_empowered_hit_seals_player_cast_and_movement_for_four_seconds',
  'test_ordinary_store_failure_has_no_slow_packet_retry_and_replay_keep_one_lifetime',
  'test_empowered_target_immunity_keeps_external_defense_but_resists_seal',
  'test_other_player_followup_attack_uses_committed_external_defense',
  'test_ordinary_poxue_debuff_denies_control_output_without_denial_of_damage'],
 ['test_poxue_base_control_and_player_defense','test_poxue_empowered_sword_fill'],
 ['玩家效果已覆盖双连接切磋，外防减益另有公共帮战第三方后续攻击消费；其他PvP模式及客户端实际移速、轻功表现和控制动作尚未现场验收。']),
tb.YULUO:(
 '普通及三种诀要接通玩家入口。两次真实输入使用原16113101/16113201，共用一次调息。首式按原施放回调获得1剑意，范围取原偏移圆形。二式取原偏移矩形。普通二式仅实际单目标×1.5，破军任意目标×1.5；苍龙命中后1秒内二式再×1.5。珑铸命中后的命中率降低15%、持续4秒接通NPC及玩家实际攻击。玩家状态随受方保存成功安装，两式命中刷新期限，保存失败及二式接触阶段保留原状态。',
 ['test_actual_yuluo_two_inputs_all_knacks','test_actual_public_yuluo_both_inputs','test_actual_canglong_one_second_window','test_actual_canglong_yuluo_transfer','test_yuluo_real_hit_lowers_actual','test_actual_public_yuluo_second_store_failure','TaibaiOrdinaryAreaTests.test_rain_','RainLongzhuPlayerTests.'],
 ['test_yuluo_base_second_single','test_yuluo_wuqu_actual_second_single'],
 ['原首式为半径300厘米的圆形，圆心沿施法方向前移200厘米。原二式为长900、宽600厘米的矩形，起点后移100厘米。两式高度均为300厘米。服务端按现有同物理层与目标中心点判定。客户端碰撞和按键到画面首帧待验。','原三秒二式窗口保留，只在真实首式收据和已提交苍龙基础上允许插招；不以时钟代替首式结算。']),
tb.YANXIA:(
 '真实施放将其他太白门派技能CD清零，保留烟霞自身CD；恢复真实独立内息池240并钳制上限，同次Store提交且仅一次同步，不冒用MP/定力。',
 ['test_both_paid_roots_restore_exact_deficit','test_taibai_other_cooldowns_clear','test_real_public_both_roots_same_store','test_store_io_restores_nothing'],
 ['test_yanxia_other_all_cd_neixi240'],[]),
tb.YANHUI:(
 '实际后撤并解除破定。普通施放耗尽剑意，武曲最多保留已有的两点。破军非受控时减20秒调息。七杀使用后立即降低周围目标对自身的仇恨。 原单移动组只回包起终两点，保留四点地形检查、阻挡裁剪和实际击飞后的空中起点；客户端物理到达待验。',
 ['SingleMotionTests.','test_actual_yanhui_wuqu_retains','test_yanhui_real_npc_break_clear','test_yanhui_empty_dp_without','test_yanhui_qisha_has_no_speed_change','test_yanhui_failed_store','YanhuiPlayerTests.','YanhuiPlayerKnackTests.'],
 ['test_yanhui_base_loss_and_wuqu','test_yanhui_pojun_only_known'],
 ['七杀-50%仇恨已在10906谢晋首领共享Encounter内实测：仅NPC同物理层且施放者距NPC不超过1000cm时，减半该角色已累积仇恨；实际选敌及下一次NPC攻击随之切换。其他副本或地图的仇恨消费者待核实。',*yanhui_launch['boundaries']]),
tb.PASSIVE:(
 '按当前剑意临时增加每点2%外功攻击、1%会心率，进入真实攻击报价；不影响内攻、不修改永久profile、不逐tick复合。原捕获名“不霖再山”原样保留。',
 ['test_actual_passive_exact_external_attack'],['test_passive_exact_external_component'],[]),
tb.XP:(
 '剑履山河接通双连接切磋、公共帮战、枭野和帮派联赛。一次支付原500杀意，保留七个原阶段，按已捕获逻辑行对第1/2/3/4/6/7段结算直接伤害；普通入口的首段随首笔付款回执进入原结算，原格式根技能续发只推进上一笔已付款连招。七段提交后依原组0的555、533、666、600、2500、733、500毫秒调息安排续段与收尾。自动续段和原格式续发归到同一笔连招；单人话本续发与整招20秒调息分别结算。第五段的原行为已经读回，直接伤害字段为零。 第五段只向施法者安装原1002定身及1024连击状态，均从成功结算起持续3秒。原轻功成功施放会清除1024。入梦引和玉帘拂衣的束缚成功结算后可按原1024中断剑履余段。未被中断时仍可按原公共调息完成第六、七段。玩家、NPC或无选中目标均按各段扇形、前移圆与原高差选敌，剑意被动进入实际报价。受方失败只重试未提交目标，过期段不补打，仍有效的后续段可继续结算；重复输入不重复扣费、伤害或战场积分。',
 ['test_actual_xp_original_budget','test_actual_sector_excludes_rear','TaibaiXpPlayerTests.','test_private_paid_xp_root_repeat_and_automatic_share_the_original_group0'],['test_xp_cost_motion_and_area'],
 ['快捷键~、客户端动作和按键首帧尚未实机验收。', '按原扇形、前移圆和300厘米高差分别判断。同层使用目标中心点。杀意拆招分类、其他对战模式及客户端碰撞仍待核。', '七段原公共调息及第五段原行为1640041的定身、连击状态已离线核对。原服精确换段时点、消隐及原动作专用队列仍待实机验收。原1024的其他入站Buff和280000组拒绝缺少当前实际触发回执。'])}

forms={
16108100:('切磋和公共帮战接通武曲及普通入口，武曲调息5秒、普通6秒，每次施放获得1剑意，混合玩家与NPC及受方写盘重试已验证。',['test_actual_huifeng_wuqu_cd','TaibaiOrdinaryAreaTests.test_huifeng_'],['test_huifeng_cast_sword'],'offline_player_and_npc_verified'),
16108200:('非玩家伤害翻倍，玩家伤害保留普通倍率。一次施放仅命中非玩家时，飞燕逐月调息缩短一秒。',['test_actual_huifeng_wuqu_cd','test_qisha_two_npc_hits_reduce_feiyan','HuifengPlayerTests.test_qisha_'],['test_huifeng_qisha_double'],'offline_player_and_npc_verified'),
16108300:('至少两名敌对玩家实际受击后，飞燕逐月调息按本地每名玩家1秒缩短，最多5秒。怪物、落空和未提交的玩家均不计入。',['test_two_enemy_players_reduce_feiyan_once','test_six_players_cap_reduction_at_five_seconds','test_one_player_and_two_monsters_keep_feiyan_deadline','test_second_recipient_expiry_keeps_feiyan_deadline','test_pojun_two_npc_hits_keep_feiyan','test_pojun_six_npcs_keep_feiyan'],['test_huifeng_pojun_actual_target_count'],'offline_player_and_npc_verified'),
16113100:('原首式公共调息由860毫秒缩短到600毫秒。首式按原施放回调获得1剑意。武曲二式恰好命中一名敌对玩家且受方提交成功时，额外回复1剑意。同时命中的NPC不计入玩家人数。',['test_actual_yuluo_two_inputs_all_knacks','test_yuluo_selected_wuqu_original_gcd','TaibaiRainWuquTests.'],['test_yuluo_wuqu_actual_second_single'],'offline_player_and_npc_verified'),
16113200:('切磋和公共帮战接通七杀入口，原二式伤害系数提高35%仅应用一次，固定伤害字段沿现有整数截断规则。实际仅命中一个目标再获50%势沉加成，玩家与NPC混合按实际总命中数判定；受方保存失败可重试。',['test_actual_yuluo_two_inputs_all_knacks','TaibaiOrdinaryAreaTests.test_rain_qisha_','TaibaiOrdinaryAreaTests.test_rain_ordinary_and_qisha_'],['test_yuluo_qisha35_not_double'],'offline_player_and_npc_verified'),
16113300:('二式任意实际目标数都×1.5，双连接切磋保留原两次输入；破军原装饰器把首式半径增加400厘米至700厘米、二式长度增加200厘米至1100厘米。二式沿原宽600厘米。话本和公共帮战玩家的边界内外及实际扣血均已验证。一式至少两名敌对玩家实际命中且受方提交后才获得LOCAL2秒霸体；二式按实际确认玩家命中数以LOCAL每额外一人+10%结算，两人时1.65倍，三人1.8倍、四人1.95倍均由实际接触与伤害回执验证。友军和范围外目标排除，受方Store失败只重试未提交目标，重放不重复伤害或延长霸体。',
 ['test_actual_public_yuluo_both_inputs','test_actual_public_pojun_two_targets','test_actual_public_second_rectangle','test_actual_yuluo_pojun_original_range_additions_on_both_inputs',
  'test_duel_first_and_second_use_original_leaves_and_fixed_second_bonus',
  'test_public_first_requires_two_committed_hits_and_expires_without_replay',
  'test_failed_second_recipient_write_does_not_grant_armor_until_retry',
  'test_public_pojun_both_stages_use_original_offset_and_additive_reach',
  'test_public_second_uses_only_confirmed_player_hits_for_165_percent',
  'test_public_second_apply_store_failure_retries_only_uncommitted_target','RainManyPlayersTests.'],
 ['test_yuluo_pojun_any_target50'],'public_player_hits_and_extended_range_verified_client_open'),
16107100:('话本与双连接切磋均已核对普通5米、武曲7米的射程边界。切磋超出1厘米时在扣费前拒绝。武曲命中后按受方最终定力施加压制，普通免控可以抵抗。',['test_actual_fenglei_wuqu_range','test_range_rejection_precedes_payment_for_ordinary_and_wuqu','test_wuqu_breaks_dingli_at_seven_meters_then_suppresses_once','test_wuqu_unbroken_dingli_does_not_suppress','test_conglong_ordinary_control_defense_resists_a_wuqu_break'],['test_fenglei_wuqu_broken_target'],'npc_and_duel_control_verified_client_open'),
16107200:('命中霸体目标可在7秒内重施一次。切磋中两次命中仍保留首次调息，第三次施放被拒绝。话本中30次命中非玩家后，下次对非玩家使用风雷按本地3倍伤害结算并消耗层数。',['test_actual_fenglei_wuqu_range','test_actual_fenglei_qisha_thirty','test_qisha_hit_on_superarmor_allows_one_extra_cast_on_original_cooldown'],['test_fenglei_qisha_seven_second','test_fenglei_qisha_npc_stack30'],'npc_shared_and_duel_recast_and_momentum_verified_client_open'),
16107300:('切磋和公共帮战的饮血奖励及范围追加已覆盖玩家和NPC双向混合目标。NPC主击成功提交后发布玩家追加，玩家主击提交后由原职业Tick事务执行NPC追加。复核原连接、敌我关系、500厘米球形范围、NPC出生代次和原阶段期限。主击或追加写盘失败可重试，双方追加互不阻塞已就绪结算，补满剑意及刷新无痕、燕回调息只结算一次。受方慢存档期间保留本次提交的切磋关系，原回执可在提交后断线时完成一次结算；提交前结束切磋或连接换代会拒绝旧请求。',['test_actual_fenglei_drinking_elite','test_true_public_fenglei_pojun_area','test_public_additional_same_store_failure','test_public_respawn_not_in_accepted_generation','FengleiPojunPlayerTests.','FengleiMixedTests.','FengleiLifecycleTests.'],['test_fenglei_pojun_on_execute_hit'],'offline_player_and_npc_verified'),
16103100:('话本中定力伤害提高50%，命中减自身调息2秒，公共2目标只减一次。普通与武曲均按原行为前冲1700厘米。武曲使用原0组400毫秒和9组300毫秒，接风雷400毫秒、回风320毫秒、燕回300毫秒。无痕可立即接续。',['CanglongPlayerTests.test_wuqu_','CanglongPlayerTests.test_second_public_receiver','test_actual_canglong_wuqu_distance','test_actual_public_canglong_origin_rectangle','test_canglong_shared_group_packet_and_followup_boundaries','test_public_canglong_wuqu_releases_fenglei','test_canglong_failed_payment_and_replay'],['test_canglong_wuqu_uses_original_motion_and_reduces_cd_once'],'npc_duel_public_war_damage_and_cooldown_verified_client_open'),
16103200:('NPC命中刷新风雷调息，实际玩家命中保留调息；玩家与NPC混合群伤沿NPC命中刷新。',['CanglongPlayerTests.test_qisha_','test_actual_canglong_wuqu_distance'],['test_canglong_qisha_requires_known_nonplayer'],'npc_consumer_verified'),
16103300:('实际伤害×3；原地返身依赖新的原生位置样本与地面路径；同Store失败保留凭据并重试一次。',['CanglongPlayerTests.test_pojun_','test_actual_canglong_wuqu_distance','test_actual_forward_then_freshnativepose_return','test_clock_and_forward_visual_alone','test_return_store_io_preserves','test_public_original_forward_and_return'],['test_canglong_pojun_damage_not_double','test_canglong_delayed_return_requires'],'npc_consumer_verified_client_open'),
16112100:(yanhui_launch['option_result'],['test_actual_yanhui_wuqu_retains','YanhuiPlayerKnackTests.test_wuqu_','test_taibai_yanhui_evade.'],['test_yanhui_base_loss_and_wuqu'],yanhui_launch['status']),
16112200:('施放时立即降低仇恨。在10906谢晋共享首领战中将施放者已有仇恨按本地比例减半，首领随即改换攻击目标。正常施放和写盘失败后重试均无额外移速变化。',['test_yanhui_qisha_has_no_speed_change','test_yanhui_failed_store','test_original_yanhui_halves_actual_committed_threat'],['test_yanhui_qisha_reduces_threat_without_speed'],'shared_npc_threat_verified_general_scope_open'),
16112300:('非控制状态施放减20秒调息。真实道生压制、和光击飞和关联倒地期间解控保留完整调息，压制到期后减20秒。保存失败保留控制、资源与调息，控制到期后新输入重试重新按当时状态计算，重放不重复减调息。',['test_actual_yanhui_wuqu_retains','YanhuiPlayerKnackTests.test_pojun_'],['test_yanhui_pojun_only_known'],'npc_and_player_control_condition_verified_client_open'),
16122100:('20秒内可额外施放一次，保留首次调息。二次持续1.5秒，真实玩家道生压制保持不变，期间可拆解和光来袭并回1剑意。四个联动技能强化仅适用首次无痕，第三次施放拒绝。 单人话本复验二次无痕接回风落雁后，拆招持续至原1.5秒截止。 武曲二次的化解同样拦截入梦引束缚，双连接已验证。',['test_actual_wuhen_counter_and_wuqu','test_actual_wuhen_wuqu','test_true_wuhen_second_preserves','WuhenPlayerControlTests.test_wuqu_','WuhenPlayerBindTests.test_rumeng_'],['test_wuhen_wuqu_one_recast','test_wuhen_wuqu_exact_twenty','test_wuhen_recast_cannot_break_control'],'npc_and_player_suppression_counter_verified_client_open'),
16122200:('强化天峰对真实头目总倍率×4，不在无痕×2后又乘4。',['test_actual_tianfeng_five_inputs'],['test_wuhen_qisha_boss_tianfeng'],'npc_consumer_verified'),
16122300:('本次取得首段无痕强化时，按原诀要16122300选取1至5格读条320、640、960、1600、3200毫秒。剑意只扣一次，段数4、6、8、12、22，同目标后续伤害10%。五格离线首击3.20秒、末击6.56秒，50毫秒轮询末击6.60秒。NPC、切磋与公共帮战均验证，免控延续至实际末段结算，受方保存失败重试仍受原授权期限约束。新成功施放会撤销旧序列免控。',['FeiyanPlayerTests.test_special_','test_actual_wuhen_pojun_five_sword','test_new_real_cast_revokes_only_old_sequence','FeiyanTimingTests.'],['test_feiyan_same_target25percent'],'npc_duel_public_war_feiyan_sequence_verified_client_open')}

roots=[];indexed_roots={r['root']:r for r in matrix['roots']}
for row in career['skills']:
 sid=row['root_skill_id'];result,production,rules,boundaries=spec[sid];ref=indexed_roots[sid]
 roots.append(dict(root=sid,name=row['name'],original_description=row['description_original'],
  description_source=row['description_source'],feature_names=[f['feature']for f in ref['features']],result=result,
  executed_production_tests=match(production),executed_rule_tests=match(rules),boundaries=boundaries,client_validated=False))
options=[]
tail_path=HERE/'knack_tail_material.json'
tails=json.loads(tail_path.read_bytes())['rows']
for row in career['all_knack_options']:
 group=row['decorator_group_id'];result,production,rules,status=forms[group]
 features=[name for name,_,_ in FORMS[group]]
 options.append(dict(group=group,knack_id=row['knack_id'],root=next(r for r,groups in tb.POINTS.items()if group in groups),
  name=row['name'],original_description=tails[str(group)]['tail']['tips'],legacy_short_description=row['description_original'],
  description_source=dict(path=tail_path.relative_to(ROOT).as_posix(),field='tail.tips',physical_decorator_id=group,
   sources=tails[str(group)]['sources']),
  feature_names=features,result=result,status=status,executed_production_tests=match(production),executed_rule_tests=match(rules),client_validated=False))
 if group==16112100:
  options[-1].update(boundaries=yanhui_launch['boundaries'])
 if group==16107100:
  options[-1]['boundaries']=['武曲长提示没有注明压制时长，沿用本地2秒。客户端动画待实测。']
 if group==16107300:
  options[-1]['boundaries']=['沿用现有NPC追加的目标中心500厘米本地半径、同一原风雷系数和独立一次追加命中，原范围与客户端表现待核。', '主击实际伤害为零时沿用现有NPC规则发放命中奖励并跳过范围追加，需继续核对原版护盾交互。', '其他PvP模式和客户端表现仍待专项验证；连接换代与慢存档生命周期已有切磋离线证据。']
 if group==16103300:
  options[-1]['boundaries']=['原装饰器16103300标记选区宽度，两份已解析载荷缺少独立宽度数值，暂按基行400厘米。', '原破军消隐约98至360毫秒，第二段动画位于300毫秒。离线返身提交门限为前冲提交后800毫秒，原服位移时点与客户端物理到达待核。']
 if group==16113300:
  options[-1]['boundaries']=['公共帮战真人范围及切磋已覆盖一至四名玩家，三人及四人倍率、逐名提交、部分写盘失败重试和重放均已验证。其他PvP模式及客户端动作待验。', '两份原装饰器没有可单独求值的宽度数值。二式宽度沿技能原行。首式霸体2秒、二式每额外玩家伤害+10%沿本地取值。']
assert len(roots)==13 and len(options)==18 and {r['root']for r in roots}==tb.ROOTS-tb.fusion.ROOTS
assert {r['group']for r in options}==set(forms)
feature_count=sum(len(r['feature_names'])for r in roots+options);assert feature_count==82
out=dict(schema='taibai-current-description-contract-v1',generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),career=1,
 conclusion='13根18诀要及两种剑荡九霄融合已有原文审计与NPC生产路径回归。当前回归在10906谢晋共享首领流程验证了燕回七杀仇恨和破穴禁控制输出，并纳入破穴双连接切磋受方效果及公共帮战第三方后续外防消费。通用副本/地图仇恨、其他PvP/自受控链及客户端case仍开放，不能称全部技能效果已验收。',
 root_count=13,knack_count=18,feature_count=feature_count,roots=roots,knack_options=options,
 description_review_complete=True,npc_mainline_regression_complete=True,full_career_complete=False,
 single_motion_verification=dict(date='2026-12-05',roots=[16103001,16112001],
  report='tmp/school_single_motion_verified_20261205.json',
  original_source='tmp/school_single_motion_source_verified_20261205.json',
  scope='苍龙前冲及破军返身、燕回均保留四点地形采样；单移动组回包改为裁剪后的起终两点。历史全量报告保持原版本。',client_validated=False),
 reference_matrix_feature_count=feature_count,omitted_reference_features=[],
 consumers=[p for p in run['source_sha256_after']if p.startswith('native_')],
 local_policies=tb.LOCAL_RULES|dict(air_height_limits_cm=tb.AIR_HEIGHT_LIMITS_CM,cloud_body_policy='苍龙出水离地上限300厘米，燕回朝阳600厘米，均来自原技能表。天峰、飞燕和风雷沿用本地一段跳250厘米。客户端动作和实际到达未验收。',areas=current.area_source()['areas'],area_policy=current.AREA_POLICY,
  yuluo_pojun_ranges=dict(first=700,second=1100,second_width=600,first_add=400,second_add=200),
  yuluo_canglong_continuation='原3秒二式窗口内，先验证已完成首式收据，再把后续权限封存于成功提交的苍龙generation；不允许其他换招或失败Store取得凭据',
  feiyan_selection='同层三维距离不超过800厘米，高差不超过300厘米。普通逐击单选并按本地规则轮转，无痕强化每击群攻',
  feiyan_timing=current.FEIYAN_TIMING,
  movement='原动作/地面请求与fixture回复；无客户端物理到达ACK',
  determination='实际原定力报价与独立12点扣除；伤害倍率仅作用当前modifier，不把含生命伤害项的最终定力数值误称完全同比例'),
 open_evidence=[
  dict(effect='燕回七杀仇恨',producer='native_taibai_mechanics.py:_cast threat_modify_request(-50%)',
   inspected_consumers=['native_longshou_party_combat.py:Service._threat','native_longshou_party.py:choose',
    'static/skill_semantics/test_longshou_party_combat.py:TaibaiThreatTests.test_original_yanhui_halves_actual_committed_threat'],
   finding='已在10906谢晋首领共享Encounter闭合：本次实际施放时同层且距NPC<=1000cm，半数已有Threat值在共享提交中消费；测试确认NPC实际目标切换并由AI攻击太白。边界外不改Threat。通用DungeonRuntime/公共地图没有多人威胁表，不能扩称全玩法完成。',
   executed_production_tests=['static.skill_semantics.test_longshou_party_combat.TaibaiThreatTests.test_original_yanhui_halves_actual_committed_threat'],
   evidence_scope='one shared NPC (10906 Xiejin), two actual player members; no generic party/PvP claim'),
  dict(effect='天峰剑荡九霄',producer='native_taibai_fusion.py:cast/empower → 真实付款状态 → 天峰五次手动输入',finding='七杀持续30秒不消耗，头目按1+4=5倍再乘1.1；破军消费一次化解后本次五式2倍。已删除无来源的context.jiandang_jiuxiao替代入口；NPC实测见太白融合回归。'),
  dict(effect='玩家条件',finding='破穴禁控制输出已由NPC膝撞及双连接切磋强化和光实际消费且仍结算伤害；真人减速、禁轻功、封穴、免疫与外防减益有受方Store回归，公共帮战第三方后续攻击实际消费外防减益。雨落破军6项真人专项纳入当前回归，覆盖原两式、扩展范围边界、多人霸体、按实际命中人数增伤及受方Store重试/重放。其他PvP模式及客户端动作表现仍待验。'),
  dict(effect='客户端与自受控来源',finding='低空、原动画/飞燕case和客户端物理到达ACK，以及真实玩家压制/击飞来源尚未完整验收；飞燕服务端重复读条调度已修复。')],
 feiyan_timing_evidence=dict(
  before=dict(plan_seconds=52.8,previous_regression_pump_seconds=54,reason='克隆22个正伤阶段时每段复制1600ms整招ReadingTime，再各加默认800ms间隔；52.8秒是原计划总预算'),
  original_source=dict(skill=16106001,behavior=161060,cast_type_word21=5,cast_length_word23=1126170624,cast_length_ms=160,
   staged_source='static/careers/staged_cast_candidates.json:all_rows career1 skill16106001',
   default_usage1_strike_seconds=.10000000149011612,default_usage1_duration_seconds=.16666699945926666,
   local_decision='一次原PreCast ReadingTime；160毫秒暂取原castLength作为本地击间隔；原客户端连续击和收招触发顺序待验'),
  selected_reading=dict(group=16122300,applied_ms=1600,source='原PreCast ModifyEventSkill ReadingTime Replace的现有求值结果',
   boundary='此处保留破军强化读条接通前的1600毫秒历史结果；当前强化分支见 feiyan_pojun_reading_verification'),
  after=dict(last_hit_seconds=4.96,nominal_sequence_seconds=5.12,actual_measurements=timing_run['actual_timing_measurements'],
   rule='阶段deadline沿已付费计划推进，50ms轮询不逐击累加偏差；末击成功清免控，Store失败重试最多借原issued阶段有限授权期限'),
  client_case_restored=False),
 verification={k:run[k]for k in('command','modules','tests','testsRun','unique_tests','successful','seconds','changed_during_run','source_sha256_before','source_sha256_after')},
 verification_scope='当前太白选择集回归含破穴指诀与燕回七杀共享NPC测试、破穴双连接切磋及公共帮战第三方后续外防消费、雨落破军6项真人范围与多人结算、风雷一剑双连接射程及受击控制；飞燕时序与融合专项保留为历史证据。executed_test_evidence逐项标记实际运行来源。',
 fusion_verification={k:fusion_run[k]for k in('modules','test_ids','tests','successful','seconds','source_stable','source_before','source_after','real_character_unchanged','local_rules','remaining')},
 fusion_regression='static/skill_semantics/taibai_fusion_current_regression_20261108.json',
 historical_verification={k:timing_run[k]for k in('command','modules','tests','testsRun','unique_tests','successful','seconds','changed_during_run','source_sha256_before','source_sha256_after')},
 executed_test_evidence=test_evidence,
 regression=run_path.relative_to(ROOT).as_posix(),regression_log=run_path.with_suffix('.log').relative_to(ROOT).as_posix(),
 regression_evidence=dict(sha256=hashlib.sha256(run_bytes).hexdigest(),
  selection='complete current verifier test IDs from shared regression'if unified else'whole dedicated regression',
  total_run_tests=source_run['tests']if unified else source_run['testsRun'],
  seconds_scope='whole shared regression;not measured subset time'if unified else'whole dedicated regression'),
 historical_regression='static/skill_semantics/taibai_feiyan_timing_regression.json',historical_regression_log='static/skill_semantics/taibai_feiyan_timing_regression.log',
 live_game_or_real_save_touched=False,client_validated=False,
 boundaries=['生产Entry/phase/tick/incoming、真实公共/私有NPC及临时Store验证；不是在线游戏客户端实测。',
  '原文与生产测试、纯规则测试及未实现消费者分开记录；不把accepted或delegate请求视为效果完成。',
  '未捕获的纯数值采用明确LOCAL补实际消费者；不编造原服数值或玩家语义。'])

contact_verification={'date': '2026-12-05',
 'roots': [16101001, 16103001, 16105001, 16107001, 16109001, 16113001],
 'tests': 192,
 'successful': True,
 'seconds': 908.02,
 'source_stable': True,
 'regression': 'tmp/taibai_contact_regression_20261205_r1.json',
 'log': 'tmp/taibai_contact_regression_20261205_r1.log',
 'release': 'tmp/taibai_contact_release_20261205.json',
 'new_test_methods': 17,
 'production_files': ['native_career_phase_bridge.py'],
 'scope': '太白原伤害报价确认命中但NPC气血下限导致零扣血时，仍结算云台减调息及剑意、苍龙增益及诀要收益、天峰控制、风雷七杀二次机会及剑势、破穴控制、雨落减命中。包含公共多目标、共享首领、保存失败及重放；真实落空和霸体免控保持原规则。',
 'historical_verification_preserved': True,
 'client_validated': False,
 'drinking_boundary': '饮血门槛与原零伤害规则未改，本次命中修复不作为零伤害饮血或原版护盾交互证据。'}
out['contact_verification']=contact_verification
for row in out['roots']:
 if row['root']in contact_verification['roots']:
  row.setdefault('supplemental_verification',{})['contact_floor']=contact_verification

shared_control_verification={'date': '2026-12-05',
 'careers': [0, 1],
 'reproduction_roots': [18112101, 16101001, 16107001],
 'tests': 96,
 'seconds': 563.283,
 'successful': True,
 'source_stable': False,
 'regression': 'tmp/shared_school_control_regression_20261205_r2.json',
 'log': 'tmp/shared_school_control_regression_20261205_r2.log',
 'changed_sources': ['native_dungeon_hanyingying.py', 'native_dungeon_hanyingying_input.py'],
 'modified_sources_stable': True,
 'followup': {'report': 'tmp/shared_school_control_delivery_20261205_r1.json',
              'tests': 30,
              'seconds': 102.778,
              'source_stable': True,
              'changed_sources': []},
 'release': 'tmp/shared_school_control_release_20261205.json',
 'scope': '真武／太白共享NPC压制及击倒沿受方保存后控制补丁复核实际免控；施法方受控查询和后续控制时长以权威NPC已提交状态为准，拒绝的旧提案不能锁AI或延长下一次控制。',
 'behavior_tests': ['static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_committed_long_control_retains_deadline_on_next_short_control',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_guixuan_wuqu_superarmor_gained_at_store_rejects_suppression',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_owner_tianfeng_rejected_control_does_not_leave_own_controller_locked',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_rejected_long_control_does_not_extend_next_short_control',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_shared_guixuan_dead_npc_patch_rejects_terminal_control',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_shared_tianfeng_floor_suppression_without_armor_installs_then_expires',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_shared_tianfeng_source_save_retry_does_not_publish_rejected_control',
                    'static.skill_semantics.test_shared_school_control_commit.SharedSchoolControlCommitTests.test_tianfeng_superarmor_gained_at_store_rejects_first_suppression'],
 'limits': ['死亡边界专项只验证由真实归玄阶段生成的补丁消费，不作为完整致死入口证明。',
            '原参数、181538授予链、上善金刚碎后撤和燕回规避缺口沿既有记录保留。',
            '客户端动作与物理到达尚未实机验收。'],
 'client_validated': False,
 'historical_verification_preserved': True}
out['shared_control_verification']=shared_control_verification

shared_debuff_verification={'date': '2026-12-05',
 'roots': [16109001, 16113001],
 'tests': 68,
 'seconds': 303.434,
 'successful': True,
 'source_stable': True,
 'modified_sources_stable': True,
 'changed_sources': [],
 'source_changes_after_run': [],
 'regression': 'tmp/taibai_shared_debuff_delivery_20261205_r1.json',
 'log': 'tmp/taibai_shared_debuff_delivery_20261205_r1.log',
 'release': 'tmp/taibai_shared_debuff_release_20261205.json',
 'scope': '共享NPC破穴减速与禁控制、雨落珑铸减命中由受方保存后安装，所有队员和NPC实际攻击读取同一已提交状态；保存失败不提前生效，重试及重放不重复延长期限。破穴实际移动段和待返回地形请求遵守减速截止，单人副本与共享NPC分别验证。',
 'behavior_tests': ['static.skill_semantics.test_taibai_poxue_motion_boundary.PoxueMotionBoundaryTests.test_committed_slow_preserves_existing_forced_path',
                    'static.skill_semantics.test_taibai_poxue_motion_boundary.PoxueMotionBoundaryTests.test_private_hit_preserves_existing_forced_path',
                    'static.skill_semantics.test_taibai_poxue_walk.PrivatePoxueWalkTests.test_expiry_replaces_pending_slow_ground_request',
                    'static.skill_semantics.test_taibai_poxue_walk.PrivatePoxueWalkTests.test_hit_cancels_pending_normal_ground_request',
                    'static.skill_semantics.test_taibai_poxue_walk.PrivatePoxueWalkTests.test_hit_interrupts_existing_normal_speed_segment',
                    'static.skill_semantics.test_taibai_poxue_walk.PrivatePoxueWalkTests.test_late_slow_segment_finishes_at_condition_expiry',
                    'static.skill_semantics.test_taibai_poxue_walk.PrivatePoxueWalkTests.test_save_failure_preserves_walk_then_retry_and_replay_stop_once',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_actual_poxue_miss_does_not_install_shared_debuff',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_actual_rain_miss_does_not_install_shared_debuff',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_floor_poxue_and_new_superarmor_keep_shared_slow',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_floor_rain_and_new_superarmor_keep_shared_accuracy_debuff',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_late_poxue_walk_segment_finishes_at_debuff_expiry',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_member_poxue_prevents_npc_control_on_another_member',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_member_poxue_slows_authoritative_npc_and_expires',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_member_rain_reduces_authoritative_npc_accuracy_and_expires',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_poxue_expiry_replaces_pending_slow_ground_request',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_poxue_hit_stops_old_normal_speed_segment_without_suppressing_attack',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_poxue_target_and_source_save_retries_start_one_committed_lifetime',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_rain_accuracy_is_consumed_by_actual_shared_npc_attack',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_rain_target_and_source_save_retries_start_one_committed_lifetime',
                    'static.skill_semantics.test_taibai_shared_debuffs.SharedTaibaiDebuffTests.test_two_casters_rain_refreshes_one_accuracy_reduction'],
 'original_parameters': {'poxue_speed_percent': -30,
                         'poxue_seconds': 3,
                         'yuluo_hit_rate_add': -0.15,
                         'yuluo_seconds': 4},
 'limits': ['本轮共享受方与原AI专项使用龙首山谢晋10906；其他共享首领保留各自入口验证范围。',
            '强制位移保留测试使用既有path/wires结构：共享用例消费真实破穴提案，单人用例实际命中该结构，不代替两技能连续施放或客户端验证。',
            '未启动客户端，未验证客户端动画、碰撞和物理到达；原参数及燕回规避等缺口沿用已有记录。'],
 'client_validated': False,
 'historical_verification_preserved': True}
out['shared_debuff_verification']=shared_debuff_verification
shared_debuff_additions={16109001: ' 共享NPC的30%减速和禁控制输出现由受方提交，队友施放也作用于NPC移动及对其他队员的攻击。真实落空不安装，气血下限零扣血与霸体不抵消该减益；单人及共享移动段和待返回地形请求遵守截止。', 16113001: ' 共享NPC的15%减命中现由唯一受方提交并进入原AI来袭报价，持续4秒；多个太白刷新同一减益，不叠加。受方失败重试按成功提交开始，源方失败与重复请求不延长。'}
for row in out['roots']:
 if row['root'] in shared_debuff_additions:
  row['result']+=shared_debuff_additions[row['root']]
  row.setdefault('supplemental_verification',{})['shared_debuffs']=shared_debuff_verification

slow_ground_verification={'date': '2026-12-05',
 'roots': [18108001, 16109001],
 'tests': 90,
 'seconds': 313.921,
 'successful': True,
 'source_stable': False,
 'changed_sources': ['native_story_quick.py'],
 'source_changes_after_run': [],
 'modified_sources_stable': True,
 'regression': 'tmp/school_slow_ground_delivery_20261205_r2.json',
 'log': 'tmp/school_slow_ground_delivery_20261205_r2.log',
 'release': 'tmp/school_slow_ground_release_20261205.json',
 'scope': '真实冲盈和光、破穴命中后的NPC移动：单人和共享副本分别验证迟到地形回执；接收时重新核对减速期限，超时路径重新申请较近端点。整数坐标向可行距离内取整，禁止零长度地形查询。',
 'behavior_tests': ['static.skill_semantics.test_school_slow_ground_deadline.PrivateHeguangGroundTests.test_delayed_private_heguang_reply_rechecks_expiry',
                    'static.skill_semantics.test_school_slow_ground_deadline.PrivateSlowGroundTests.test_delayed_poxue_reply_rechecks_remaining_slow_lifetime',
                    'static.skill_semantics.test_school_slow_ground_deadline.PrivateSlowGroundTests.test_diagonal_last_segment_keeps_integer_endpoint_inside_deadline',
                    'static.skill_semantics.test_school_slow_ground_deadline.PrivateSlowGroundTests.test_rejected_replacement_ground_does_not_move_npc',
                    'static.skill_semantics.test_school_slow_ground_deadline.PrivateSlowGroundTests.test_short_delay_uses_original_endpoint_when_it_still_fits',
                    'static.skill_semantics.test_school_slow_ground_deadline.PrivateSlowGroundTests.test_sub_centimeter_remainder_waits_without_repeating_zero_length_query',
                    'static.skill_semantics.test_school_slow_ground_deadline.SharedPoxueGroundTests.test_delayed_shared_poxue_reply_rechecks_expiry',
                    'static.skill_semantics.test_school_slow_ground_deadline.SharedSlowGroundTests.test_delayed_heguang_reply_rechecks_remaining_slow_lifetime',
                    'static.skill_semantics.test_school_slow_ground_deadline.SharedSlowGroundTests.test_heguang_retreat_uses_its_own_speed_and_same_expiry',
                    'static.skill_semantics.test_school_slow_ground_deadline.SharedSlowGroundTests.test_two_actual_slows_restore_only_the_expired_factor'],
 'limits': ['回执迟到后可能等待新的较近端点地形；未通过地形验证的端点不发移动。',
            '共享真实入口使用龙首山谢晋；单人使用临时Store技能夹具。',
            '未启动客户端；客户端动作、碰撞和物理到达仍待实机。',
            '181538授予、燕回规避及其他原参数缺口沿既有记录保留。'],
 'client_validated': False,
 'historical_verification_preserved': True}
out['slow_ground_verification']=slow_ground_verification
for row in out['roots']:
 if row['root']==16109001:
  row.setdefault('supplemental_verification',{})['slow_ground']=slow_ground_verification
  row['result']+=' 到期前迟到的地形回执另按实际开始时刻复核，超时路径重查较近端点；斜向整数舍入不延长减速，剩余距离不足1厘米时不重复申请零长度路径。'

slow_profile_verification={'date': '2026-12-06',
 'roots': [16109001, 18108001],
 'tests': 76,
 'seconds': 250.827,
 'successful': True,
 'source_stable': False,
 'changed_sources': ['native_world_mob_runtime.py'],
 'source_changes_after_run': [],
 'modified_sources_stable': True,
 'regression': 'tmp/school_slow_profile_delivery_20261206_r2.json',
 'log': 'tmp/school_slow_profile_delivery_20261206_r2.log',
 'release': 'tmp/school_slow_profile_release_20261206.json',
 'scope': '私有破穴在原生命周期撤销后同步清理NPC减速截止、待地形请求和普通行走段；停止位置取原路径在撤销时刻的插值。已到期条件、换代目标、强制位移、共享受方减益及已提交和光保持各自原契约。',
 'behavior_tests': ['static.skill_semantics.test_school_slow_profile_ground.PrivateHeguangProfileGroundTests.test_knack_refresh_keeps_committed_heguang_slow',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_changed_knack_rechecks_speed_before_accepting_old_ground',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_changed_knack_stops_running_slow_at_current_position',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_changed_speed_waits_for_new_ground_and_honors_rejection',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_identical_profile_keeps_valid_slow_ground',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_lethal_incoming_without_revoke_keeps_original_poxue_expiry',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_prepare_keeps_live_motion_and_install_cleans_only_once',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_profile_after_expiry_keeps_current_normal_walk',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_profile_cleanup_does_not_modify_replacement_target',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_profile_refresh_preserves_existing_forced_target_path',
                    'static.skill_semantics.test_school_slow_profile_ground.PrivateSlowProfileGroundTests.test_replaced_private_target_does_not_reuse_old_slow_ground',
                    'static.skill_semantics.test_school_slow_profile_ground.SharedSlowProfileGroundTests.test_caster_refresh_keeps_committed_receiver_slow_and_deadline',
                    'static.skill_semantics.test_school_slow_profile_ground.SharedSlowProfileGroundTests.test_owner_refresh_keeps_teammate_committed_slow_and_deadline'],
 'limits': ['客户端动作、碰撞和物理到达仍待实机。', '未新增死亡即撤销减益规则：原入口未执行撤销时仍按既有期限失效。', '181538授予、上善原后撤、燕回规避及既有原参数缺口继续开放。'],
 'client_validated': False,
 'historical_verification_preserved': True}
out['slow_profile_verification']=slow_profile_verification
for row in out['roots']:
 if row['root']==16109001:
  row.setdefault('supplemental_verification',{})['slow_profile']=slow_profile_verification
  row['result']+=' 私有破穴在原生命周期撤销时同步撤销NPC减速截止和旧地形请求，普通行走停止在当前插值位置；已到期条件不干扰新行走，强制位移和共享受方减益继续按原契约处理。'

local_debuff_lifetime_verification={'date': '2026-12-06',
 'roots': [16109001, 16113001],
 'scope': '单人及野外NPC、玩家破穴与雨落受方减益从实际成功安装起保留描述时长；破穴速度发布与同次受击提交的新截止一致。',
 'tests': 202,
 'seconds': 465.942,
 'successful': True,
 'source_stable': False,
 'changed_sources': ['heart_sword_content.py',
                     'native_career_effects.py',
                     'native_career_target_motion.py',
                     'native_dungeon_heart_sword_launch.py',
                     'native_entry_skills.py'],
 'source_changes_after_run': ['native_item_lifetime.py',
                              'static/skill_semantics/test_taibai_rain_delayed_contact.py'],
 'modified_sources_stable': False,
 'verification_scope': '202 distinct methods passed at their latest recorded run; main 201/202 plus current '
                       'subset after one test expectation correction',
 'main_run': {'tests': 202,
              'passed': 201,
              'successful': False,
              'failures': [{'test': 'static.skill_semantics.test_taibai_rain_delayed_contact.RainDelayedContactTests.test_expired_original_phase_does_not_install_a_late_debuff',
                            'error': 'Traceback (most recent call last):\n'
                                     '  File '
                                     '"D:\\天涯明月刀\\analysis\\codex_takeover\\static\\skill_semantics\\test_taibai_rain_delayed_contact.py", '
                                     'line 65, in test_expired_original_phase_does_not_install_a_late_debuff\n'
                                     '    self.assertIsNone(h.lease(x.b))\n'
                                     '    ~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^\n'
                                     "AssertionError: {'generation': None, 'kind': 'stats', 'modifiers': "
                                     "{'hit_rate_add': -0.15}, 'policy': 'Description: Rain player hit rate "
                                     "reduction from the original committed hit', 'scope': (281475032261358, "
                                     "10001, 'd66fd16132ed43b291f4c22f489bb4ec', 0), 'source': 16113001, "
                                     "'target': 281475032261358, 'until': 426255.42498260003} is not None\n"}],
              'errors': [],
              'modified_source_changes': ['native_career_effects.py',
                                          'static/skill_semantics/test_taibai_rain_delayed_contact.py']},
 'regression': 'tmp/taibai_local_debuff_delivery_20261206_r2.json',
 'log': 'tmp/taibai_local_debuff_delivery_20261206_r2.log',
 'release': 'tmp/taibai_local_debuff_release_20261206.json',
 'current_verification': {'regression': 'tmp/taibai_local_debuff_current_20261206_r1.json',
                          'log': 'tmp/taibai_local_debuff_current_20261206_r1.log',
                          'tests': 133,
                          'seconds': 424.974,
                          'successful': True,
                          'source_stable': False,
                          'changed_sources': ['native_item_lifetime.py'],
                          'source_changes_after_run': [],
                          'subset_of_main_regression': True,
                          'modified_sources_stable': True},
 'behavior_tests': ['static.skill_semantics.test_taibai_local_debuff_boundaries.LocalDebuffBoundaryTests.test_npc_failed_save_and_replay_do_not_install_or_extend_debuff',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.LocalDebuffBoundaryTests.test_poxue_new_lifetime_controls_real_walk_until_exact_expiry',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.LocalDebuffBoundaryTests.test_rain_late_actual_npc_attack_uses_reduced_accuracy_then_expires',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_empowered_poxue_defense_starts_at_commit_without_ordinary_slow',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_poxue_defense_is_still_active_after_old_expiry_and_replay_then_expires',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_poxue_save_longer_than_defense_keeps_fifteen_seconds',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_poxue_slow_packet_and_lightness_denial_last_full_three_seconds',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_rain_late_player_attack_uses_new_lifetime_then_expires',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PlayerDebuffBoundaryTests.test_rain_second_hit_refreshes_from_second_commit_without_stacking',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PublicDebuffLifetimeTests.test_public_poxue_conditions_keep_full_duration_and_expire',
                    'static.skill_semantics.test_taibai_local_debuff_boundaries.PublicDebuffLifetimeTests.test_public_rain_two_targets_get_full_duration_from_one_save',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.LocalTaibaiDebuffLifetimeTests.test_poxue_save_longer_than_three_seconds_keeps_full_effect',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.LocalTaibaiDebuffLifetimeTests.test_poxue_slow_save_preserves_three_seconds',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.LocalTaibaiDebuffLifetimeTests.test_rain_save_longer_than_four_seconds_keeps_full_effect',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.LocalTaibaiDebuffLifetimeTests.test_rain_slow_save_preserves_four_seconds',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.PlayerTaibaiDebuffLifetimeTests.test_player_poxue_save_longer_than_slow_preserves_both_effects',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.PlayerTaibaiDebuffLifetimeTests.test_player_poxue_slow_save_preserves_both_durations',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.PlayerTaibaiDebuffLifetimeTests.test_player_rain_save_longer_than_four_seconds_keeps_full_effect',
                    'static.skill_semantics.test_taibai_local_debuff_lifetime.PlayerTaibaiDebuffLifetimeTests.test_player_rain_slow_save_preserves_four_seconds',
                    'static.skill_semantics.test_taibai_rain_delayed_contact.RainDelayedContactTests.test_contact_older_than_four_seconds_before_valid_save_starts_full_debuff',
                    'static.skill_semantics.test_taibai_rain_delayed_contact.RainDelayedContactTests.test_expired_original_phase_does_not_install_a_late_debuff'],
 'original_parameters': {'poxue_speed_percent': -30,
                         'poxue_conditions_seconds': 3,
                         'poxue_player_external_defense_multiplier': 0.9,
                         'poxue_player_defense_seconds': 15,
                         'empowered_poxue_seal_seconds': 4,
                         'rain_hit_rate_add': -0.15,
                         'rain_seconds': 4},
 'historical_verification_preserved': True,
 'client_validated': False,
 'limits': ['离线实际技能入口和临时存档验证，未启动客户端。', '真武181538授予、上善原后撤、太白燕回规避、未恢复参数及客户端表现仍开放。']}
out['local_debuff_lifetime_verification']=local_debuff_lifetime_verification
for row in out['roots']:
 if row['root'] in (16109001,16113001):
  row.setdefault('supplemental_verification',{})['local_debuff_lifetime']=local_debuff_lifetime_verification

local_control_commit_verification={'date': '2026-12-06',
 'tests': 442,
 'new_test_count': 15,
 'seconds': 1515.476,
 'successful': True,
 'source_stable': False,
 'changed_sources': ['heart_sword_content.py',
                     'native_dungeon_heart_sword.py',
                     'native_dungeon_shewang.py',
                     'native_equipment_catalog.py',
                     'serialized_appearance_catalog.py'],
 'source_changes_after_run': [],
 'modified_sources_stable': True,
 'regression': 'tmp/school_local_control_delivery_20261206_r1.json',
 'log': 'tmp/school_local_control_delivery_20261206_r1.log',
 'release': 'tmp/school_local_control_release_20261206.json',
 'scope': '离渊和天峰控制按提交时位置停止NPC；道生驱影及上善仅发布最终仍有效状态的剩余时长；副本与活动来袭使用安装后回包。',
 'behavior_tests': ['static.skill_semantics.test_school_local_control_commit.LocalControlCommitTests.test_live_control_stops_private_npc_at_commit_position',
                    'static.skill_semantics.test_school_local_control_commit.LocalControlCommitTests.test_expired_control_keeps_private_npc_walk_and_emits_no_stop',
                    'static.skill_semantics.test_school_local_control_commit.LocalControlCommitTests.test_expired_control_emits_no_world_npc_stop',
                    'static.skill_semantics.test_school_local_control_packets.LocalControlPacketTests.test_expired_driver_control_emits_no_new_airborne_buff',
                    'static.skill_semantics.test_school_local_control_packets.LocalControlPacketTests.test_live_driver_airborne_packet_uses_remaining_duration',
                    'static.skill_semantics.test_school_local_control_packets.LocalCounterPacketTests.test_counter_filters_expired_buffs_and_keeps_each_live_deadline',
                    'static.skill_semantics.test_school_local_control_packets.LocalCounterPacketTests.test_counter_expired_during_store_keeps_damage_without_new_control_packets',
                    'static.skill_semantics.test_school_local_control_packets.LocalControlBatchTests.test_control_cleared_in_same_batch_has_no_addition_or_stop',
                    'static.skill_semantics.test_school_local_control_packets.LocalControlBatchTests.test_replaced_control_emits_only_current_buff_and_one_stop',
                    'static.skill_semantics.test_school_local_control_boundaries.TaibaiLocalControlCommitTests.test_live_tianfeng_stops_at_current_position_and_expires',
                    'static.skill_semantics.test_school_local_control_boundaries.TaibaiLocalControlCommitTests.test_expired_tianfeng_keeps_walk_and_damage_without_stop',
                    'static.skill_semantics.test_school_local_control_boundaries.TaibaiLocalControlCommitTests.test_failed_tianfeng_store_retries_current_stop_once',
                    'static.skill_semantics.test_zhenwu_public_counter_packets.PublicCounterPacketTests.test_live_counter_publishes_each_remaining_duration_once',
                    'static.skill_semantics.test_zhenwu_public_counter_packets.PublicCounterPacketTests.test_expired_counter_keeps_damage_without_control_packets',
                    'static.skill_semantics.test_zhenwu_public_counter_packets.PublicCounterPacketTests.test_failed_counter_store_keeps_guard_then_retries_once'],
 'original_parameters': '不延长原控制期限；离渊四秒、道生驱影两秒、天峰0.8秒及上善各原状态分别到期。',
 'zhenwu_effects': 215,
 'zhenwu_distinct_methods': 204,
 'audit': 'tmp/zhenwu_effect_audit_20261206.json',
 'source_extension': 'tmp/zhenwu_grant_source_extension_20261206.json',
 'learning_reference': 'tmp/zhenwu_learn_reference_20261206.json',
 'verification_mode': 'per-method passing evidence across recorded source versions',
 'first_run_successful_methods': 435,
 'first_run_failed_methods': ['static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_auxiliary_primary_death_and_boss_secondary_death_use_correct_rewards',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_center_is_original_attacker_not_player_and_inclusive_five_meters',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_multiple_registered_secondaries_are_unique_with_no_recursive_resources',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_other_layer_dead_or_unselected_group_never_receives_splash',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_secondary_snapshot_is_sealed_and_lifetime_replacement_rejected',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_store_failure_preserves_both_nodes_rng_guard_and_resource_then_retry',
                              'static.dungeons.test_auxiliary_counter_splash.AuxiliaryCounterSplashTests.test_two_actual_targets_each_quoted_once_and_resource_cooldown_only_once'],
 'first_run_error_entries': 12,
 'followup_reports': ['tmp/school_local_control_splash_fixed_20261206_r1.json',
                      'tmp/school_local_control_followup_20261206_r1.json'],
 'followup_tests': [7, 45],
 'followup_seconds': [6.66, 43.332],
 'followups_source_stable': True,
 'corrected_fixture': 'static/dungeons/test_auxiliary_counter_splash.py',
 'fixture_correction': '地图10906同步设置原平面504306；原伤害、奖励与重试断言保留。',
 'supplemental_methods': ['static.dungeons.test_heart_sword_elder_runtime.ElderSessionTests.test_real_coordinator_failed_store_retry_and_independent_deadlines',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_cooldown_is_700ms_while_self_binding_has_own_deadline',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_external_control_and_death_prevent_actual_attack',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_failed_store_preserves_damage_rng_binding_and_cooldown',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_missing_player_sample_does_not_commit_attack',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_one_committed_logical_hit_uses_original_skill',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_original_self_binding_stops_inflight_chase_after_commit',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_original_skill_replaces_generic_attack',
                          'static.dungeons.test_heart_sword_elder_runtime.ElderTests.test_range_height_and_layer_gates_do_not_consume_skill',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldSessionTests.test_real_coordinator_commits_original_self_binding_and_cooldown',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldTests.test_binding_expiry_does_not_consume_remaining_original_cooldown',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldTests.test_death_prevents_future_attack_after_binding',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldTests.test_failed_store_does_not_install_binding_or_stop_chase',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldTests.test_original_binding_stops_inflight_chase_only_after_commit',
                          'static.dungeons.test_heart_sword_shield_runtime.ShieldTests.test_original_height_layer_and_reach_prevent_false_hit',
                          'test_batch.CareerTests.test_installed_career_control_retires_umbrella_via_runtime',
                          'test_batch.SchedulingTests.test_expired_control_before_opening_does_not_cancel_new_cast',
                          'test_batch.SchedulingTests.test_interrupted_refresh_preserves_existing_buff_and_expiry',
                          'test_batch.SchedulingTests.test_original_category_nine_keeps_native_suppression_exceptions',
                          'test_batch.SchedulingTests.test_runtime_reserves_opening_wait_and_finish',
                          'test_batch.SchedulingTests.test_short_control_cancels_old_cast_without_buff_or_store'],
 'external_source_review': 'tmp/school_local_control_external_baselines_20261206.json',
 'historical_verification_preserved': True,
 'client_validated': False,
 'limits': ['181538原授予链', '上善金刚碎原后撤触发', '未恢复原始参数', '客户端动作、物理到达及按键到首帧']}
out['local_control_commit_verification']=local_control_commit_verification
for row in out['roots']:
 if row['root']==16101001:
  row.setdefault('supplemental_verification',{})['local_control_commit']=local_control_commit_verification
out['yanhui_evade_verification']=yanhui_evade
out['yanhui_launch_verification']=yanhui_launch
selection=json.loads((HERE/'taibai_player_selection_verified_20261212.json').read_bytes())
out['player_selection_verification']=selection
for method,report in selection['new_test_reports'].items():
 out['executed_test_evidence'][method]=dict(regression=report,status='supplemental_player_selection_regression',client_validated=False)
out['local_policies']['yanhui_evade']=dict(policy=yanhui_launch['option_result'],boundaries=yanhui_launch['boundaries'])
for row in out['roots']:
 if row['root'] in (16112001,16106001):
  row.setdefault('supplemental_verification',{})['yanhui_evade']=yanhui_evade
  selected=match(['test_taibai_yanhui_evade.'] if row['root']==16112001 else ['YanhuiFeiyanEvadeTests.'])
  row['executed_production_tests']=sorted(set(row['executed_production_tests']+selected))
  if row['root']==16112001:row['result']+=' '+yanhui_launch['root_result_addition']
for row in out['knack_options']:
 if row['group']==16112100:
  row.setdefault('supplemental_verification',{})['yanhui_evade']=yanhui_evade
for rows,identity,value in ((out['roots'],'root',16112001),(out['knack_options'],'group',16112100)):
 row=next(r for r in rows if r[identity]==value)
 row['supplemental_verification']['yanhui_launch']=yanhui_launch['evasion']
 row['executed_production_tests']=sorted(set(row['executed_production_tests']+yanhui_launch['evasion']['test_ids']))
for method,report in yanhui_launch['new_test_reports'].items():
 out['executed_test_evidence'][method]=dict(regression=report,status='supplemental_actual_entry_and_boundary_regression',client_validated=False)
qisha_scope=json.loads((HERE/'taibai_qisha_scope_verified_20261209.json').read_bytes())
out['qisha_scope_verification']=qisha_scope
out['local_policies']['yanhui_qisha_scope']=dict(policy=qisha_scope['option_result'],boundaries=qisha_scope['boundaries'])
for row in out['roots']:
 if row['root']==16112001:
  row['result']+=' '+qisha_scope['root_result_addition']
  row.setdefault('supplemental_verification',{})['qisha_scope']=qisha_scope
  row['executed_production_tests']=sorted(set(row['executed_production_tests']+qisha_scope['test_ids']))
for row in out['knack_options']:
 if row['group']==16112200:
  row.update(result=qisha_scope['option_result'],status=qisha_scope['status'],boundaries=qisha_scope['boundaries'])
  row.setdefault('supplemental_verification',{})['qisha_scope']=qisha_scope
  row['executed_production_tests']=sorted(set(row['executed_production_tests']+qisha_scope['test_ids']))
self_cast=json.loads((HERE/'taibai_self_cast_verified_20261209.json').read_bytes())
out['self_cast_verification']=self_cast
for row in out['roots']:
 key=str(row['root'])
 if key in self_cast['root_additions']:
  row['result']+=' '+self_cast['root_additions'][key]
  row.setdefault('supplemental_verification',{})['self_cast']=self_cast
  row['executed_production_tests']=sorted(set(row['executed_production_tests']+self_cast['root_test_ids'][key]))
for row in out['knack_options']:
 if row['group']==16122100:
  row.setdefault('supplemental_verification',{})['self_cast']=self_cast
  row['executed_production_tests']=sorted(set(row['executed_production_tests']+[t for t in self_cast['test_ids'] if 'wuqu_' in t]))
for method in self_cast['test_ids']:
 out['executed_test_evidence'][method]=dict(regression=self_cast['report'],status='supplemental_actual_entry_and_boundary_regression',client_validated=False)
# 重新生成当前合同仍保留已留存的分批补验和原静态证据，当前整轮证据优先。
saved_path=HERE/'taibai_description_contract_current_20261127.json'
if saved_path.exists():
 previous=json.loads(saved_path.read_bytes())
 for key,value in previous.items():
  if key.endswith(('_verification','_source_evidence')) and key not in out:out[key]=value
 out['executed_test_evidence']={**previous['executed_test_evidence'],**out['executed_test_evidence']}
 for group,identity in (('roots','root'),('knack_options','group')):
  previous_rows={r[identity]:r for r in previous[group]}
  for row in out[group]:
   old=previous_rows[row[identity]]
   row['supplemental_verification']={**old.get('supplemental_verification',{}),**row.get('supplemental_verification',{})}
   azhu=row['supplemental_verification'].get('yanhui_azhu_owner_threat')
   if azhu is not None:
    row['result']+=' '+azhu['result']
    row['executed_production_tests']=sorted(set(row['executed_production_tests']+azhu['test_ids']))
    if identity=='root':row['boundaries']=[azhu['root_boundary'],*row['boundaries'][1:]]
    else:row.update(status=azhu['status'],boundaries=azhu['option_boundaries'])
   for key in ('behavior_source_evidence','buff_and_decorator_source_evidence'):
    if key in old:row[key]=old[key]
feiyan_visual = out.get('feiyan_visual_phases_verification')
if feiyan_visual is not None:
 out['local_policies']['feiyan_timing'] = "飞燕按原回调读条一次。以原 castLengthMs 160 毫秒作为离线后续击间隔，原服逐击间隔待核实。首包已带原客户端引导准备位。"
 out['feiyan_timing_evidence']['latest_wire_verification'] = 'tmp/taibai_feiyan_visual_verified_20261212.json'
 for row, result_key, test_key in (
     (next(row for row in out['roots'] if row['root']==16106001),'root_result_addition','test_ids'),
     (next(row for row in out['knack_options'] if row['group']==16122300),'option_result_addition','option_test_ids')):
  row['result'] += ' '+feiyan_visual[result_key]
  row.setdefault('supplemental_verification',{})['feiyan_visual_phases'] = feiyan_visual
  row['executed_production_tests'] = sorted(set(row['executed_production_tests']+feiyan_visual[test_key]))
 if 'feiyan_original_precast' in previous['local_policies']:
  out['local_policies']['feiyan_original_precast'] = previous['local_policies']['feiyan_original_precast']
 for item in out['open_evidence']:
  if item['effect']=='客户端与自受控来源':
   item['finding'] = next(item['finding'] for item in previous['open_evidence'] if item['effect']=='客户端与自受控来源')
 for method in feiyan_visual['test_ids']:
  out['executed_test_evidence'][method] = previous['executed_test_evidence'][method]
wuhen_recast = out.get('wuhen_original_recast_verification')
if wuhen_recast is not None:
 root = next(row for row in out['roots'] if row['root']==16102001)
 option = next(row for row in out['knack_options'] if row['group']==16122100)
 root['boundaries'].append(wuhen_recast['boundary'])
 option['boundaries'] = [wuhen_recast['boundary']]
 for row, result_key, test_key in ((root,'root_result_addition','test_ids'),
                                   (option,'option_result_addition','option_test_ids')):
  row['result'] += ' '+wuhen_recast[result_key]
  row.setdefault('supplemental_verification',{})['wuhen_original_recast'] = wuhen_recast
  row['executed_production_tests'] = sorted(set(row['executed_production_tests']+wuhen_recast[test_key]))
yuluo_selection = out.get('yuluo_original_selection_verification')
if yuluo_selection is not None:
 for rows, key in ((out['roots'],'root'), (out['knack_options'],'group')):
  for row in rows:
   methods = yuluo_selection['test_ids_by_skill'].get(str(row[key]))
   if methods:
    row.setdefault('supplemental_verification',{})['yuluo_original_selection'] = dict(
        report=yuluo_selection['report'], test_ids=methods)
    row['executed_production_tests'] = sorted(set(row['executed_production_tests']+methods))
 for sample in yuluo_selection['renamed_tests']:
  for retired in list(out['executed_test_evidence']):
   if retired.endswith('.'+sample):
    del out['executed_test_evidence'][retired]
canglong_area = out.get('canglong_original_area_verification')
if canglong_area is not None:
 retired = '.'+canglong_area['retired_test']
 for rows, key in ((out['roots'],'root'), (out['knack_options'],'group')):
  for row in rows:
   methods = canglong_area['test_ids_by_skill'].get(str(row[key]))
   if methods:
    row.setdefault('supplemental_verification',{})['canglong_original_area'] = dict(
        report=canglong_area['report'], test_ids=methods)
    active = [method for method in row['executed_production_tests'] if not method.endswith(retired)]
    row['executed_production_tests'] = sorted(set(active+methods))
 for method in list(out['executed_test_evidence']):
  if method.endswith(retired):
   del out['executed_test_evidence'][method]
canglong_bind = out.get('canglong_attacker_bind_verification')
if canglong_bind is not None:
 root = next(row for row in out['roots'] if row['root']==tb.CANGLONG)
 root.setdefault('supplemental_verification',{})['canglong_attacker_bind'] = canglong_bind
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+canglong_bind['test_ids']))
canglong_defender = out.get('canglong_defender_verification')
if canglong_defender is not None:
 root = next(row for row in out['roots'] if row['root']==tb.CANGLONG)
 root['result'] += ' '+canglong_defender['root_result_addition']
 root['boundaries'].extend(canglong_defender['additional_boundaries'])
 root.setdefault('supplemental_verification',{})['canglong_defender'] = canglong_defender
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+canglong_defender['test_ids']))
 wuqu = next(row for row in out['knack_options'] if row['group']==16103100)
 wuqu.setdefault('supplemental_verification',{})['canglong_wuqu_original_motion'] = canglong_defender['wuqu']
 wuqu['executed_production_tests'] = sorted(set(wuqu['executed_production_tests']+canglong_defender['wuqu']['test_ids']))
 for method in list(out['executed_test_evidence']):
  if method.endswith('.test_canglong_wuqu_motion300_and_once_cd_minus2000'):
   del out['executed_test_evidence'][method]
canglong_forward = out.get('canglong_shared_forward_verification')
canglong_recovery = out.get('canglong_shared_motion_recovery_verification')
if canglong_forward is not None:
 root = next(row for row in out['roots'] if row['root']==tb.CANGLONG)
 root['result'] += ' '+canglong_forward['result']
 if canglong_recovery is None:root['boundaries'].extend(canglong_forward['boundaries'])
 root.setdefault('supplemental_verification',{})['canglong_shared_forward'] = canglong_forward
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+canglong_forward['test_ids']))
if canglong_recovery is not None:
 root = next(row for row in out['roots'] if row['root']==tb.CANGLONG)
 root['result'] += ' '+canglong_recovery['result']
 root['supplemental_verification']['canglong_shared_motion_recovery']=canglong_recovery
 root['executed_production_tests']=sorted(set(root['executed_production_tests']+canglong_recovery['test_ids']))
canglong_pojun_return = out.get('canglong_pojun_return_preparation_verification')
if canglong_pojun_return is not None:
 option = next(row for row in out['knack_options'] if row['group']==16103300)
 option['result'] += ' '+canglong_pojun_return['result']
 option.setdefault('supplemental_verification',{})['canglong_pojun_return_preparation'] = canglong_pojun_return
 option['executed_production_tests'] = sorted(set(option['executed_production_tests']+canglong_pojun_return['test_ids']))
tianfeng_original = out.get('tianfeng_original_chain_control_verification')
if tianfeng_original is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_original['root_result_addition']
 root['boundaries'] = [b for b in root['boundaries'] if not b.startswith('玩家控制时长沿用既有LOCAL')]
 root['boundaries'].extend(tianfeng_original['boundaries'])
 root.setdefault('supplemental_verification',{})['tianfeng_original_chain_control'] = tianfeng_original
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_original['test_ids']))
tianfeng_groups = out.get('tianfeng_public_groups_verification')
if tianfeng_groups is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_groups['root_result_addition']
 old_boundary = tianfeng_original['boundaries'][1]
 root['boundaries'] = [tianfeng_groups['boundary'] if b==old_boundary else b for b in root['boundaries']]
 root.setdefault('supplemental_verification',{})['tianfeng_public_groups'] = tianfeng_groups
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_groups['test_ids']))
tianfeng_shared_receipt = out.get('tianfeng_shared_defender_receipt_verification')
if tianfeng_shared_receipt is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_shared_receipt['result']
 root.setdefault('supplemental_verification',{})['tianfeng_shared_defender_receipt'] = tianfeng_shared_receipt
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_shared_receipt['test_ids']))
tianfeng_eagle = out.get('tianfeng_fifth_eagle_verification')
if tianfeng_eagle is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_eagle['result']
 root.setdefault('supplemental_verification',{})['tianfeng_fifth_eagle'] = tianfeng_eagle
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_eagle['test_ids']))
tianfeng_actor = out.get('tianfeng_original_actor_states_verification')
if tianfeng_actor is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_actor['result']
 root['supplemental_verification']['tianfeng_original_actor_states'] = tianfeng_actor
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_actor['test_ids']))
 root['boundaries'].append(tianfeng_actor['boundary'])
tianfeng_same_reply = out.get('tianfeng_paid_stage_same_reply_verification')
if tianfeng_same_reply is not None:
 root = next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result'] += ' '+tianfeng_same_reply['result']
 root['supplemental_verification']['tianfeng_paid_stage_same_reply'] = tianfeng_same_reply
 root['executed_production_tests'] = sorted(set(root['executed_production_tests']+tianfeng_same_reply['test_ids']))
 root['boundaries'] = [line for line in root['boundaries'] if line!='实机从按键到起手的时长待测量。']
 root['boundaries'].append(tianfeng_same_reply['boundary'])
tianfeng_target_gate=out.get('tianfeng_target_gate_verification')
if tianfeng_target_gate is not None:
 root=next(row for row in out['roots'] if row['root']==tb.TIANFENG)
 root['result']+=' '+tianfeng_target_gate['result']
 root['supplemental_verification']['tianfeng_target_gate']=tianfeng_target_gate
 root['executed_production_tests']=sorted(set(root['executed_production_tests']+tianfeng_target_gate['test_ids']))
feiyan_first_deadline_shared_dingli=out.get('feiyan_first_deadline_shared_dingli_verification')
if feiyan_first_deadline_shared_dingli is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 root['result']+=' '+feiyan_first_deadline_shared_dingli['result']
 root['supplemental_verification']['feiyan_first_deadline_shared_dingli']=feiyan_first_deadline_shared_dingli
 root['executed_production_tests']=sorted(set(root['executed_production_tests']+feiyan_first_deadline_shared_dingli['test_ids']))
 out['feiyan_timing_evidence']['first_deadline_shared_dingli']=feiyan_first_deadline_shared_dingli['report']
 for method in feiyan_first_deadline_shared_dingli['test_ids']:
  out['executed_test_evidence'][method]=previous['executed_test_evidence'][method]
feiyan_bamen=out.get('feiyan_bamen_gate_verification')
feiyan_buffs=out.get('feiyan_actor_buffs_source_evidence')
feiyan_defender=out.get('feiyan_defender_states_verification')
feiyan_alternate=out.get('feiyan_alternate_trigger_source_evidence')
if feiyan_bamen is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 root['result']+=' '+feiyan_bamen['result']
 root['supplemental_verification']['feiyan_bamen_gate']=feiyan_bamen
if feiyan_buffs is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 if not feiyan_buffs['implementation_complete'] and feiyan_defender is None:
  root['boundaries'].append(feiyan_buffs['finding'])
feiyan_actor=out.get('feiyan_actor_states_verification')
if feiyan_actor is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 root['result']+=' '+feiyan_actor['result']
 root['supplemental_verification']['feiyan_actor_states']=feiyan_actor
 root['executed_production_tests']=sorted(set(root['executed_production_tests']+feiyan_actor['test_ids']))
 for method in feiyan_actor['test_ids']:
  out['executed_test_evidence'][method]=previous['executed_test_evidence'][method]
if feiyan_defender is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 root['result']+=' '+feiyan_defender['result']
 root['boundaries'].extend(feiyan_defender['boundaries'] if feiyan_alternate is None else feiyan_alternate['boundaries'])
 root['supplemental_verification']['feiyan_defender_states']=feiyan_defender
 root['executed_production_tests']=sorted(set(root['executed_production_tests']+feiyan_defender['test_ids']))
 for method in feiyan_defender['test_ids']:
  out['executed_test_evidence'][method]=previous['executed_test_evidence'][method]
if feiyan_alternate is not None:
 root=next(row for row in out['roots'] if row['root']==tb.FEIYAN)
 root['supplemental_verification']['feiyan_alternate_trigger_source']=feiyan_alternate
windows=json.loads((HERE/'taibai_hit_windows_verified_20261212.json').read_bytes())
out['hit_windows_verification']=windows
for method,report in windows['new_test_reports'].items():
 out['executed_test_evidence'][method]=dict(regression=report,status='supplemental_actual_entry_and_boundary_regression',client_validated=False)
huifeng=json.loads((HERE/'taibai_huifeng_area_verified_20261212.json').read_bytes())
out['huifeng_area_verification']=huifeng
for method,report in huifeng['test_reports'].items():
 out['executed_test_evidence'][method]=dict(regression=report,status='supplemental_actual_entry_and_boundary_regression',client_validated=False)
jianshi=json.loads((HERE/'taibai_jianshi_verified_20261212.json').read_bytes())
out['jianshi_verification']=jianshi
qisha=next(row for row in out['knack_options'] if row['group']==16107200)
qisha['buff_and_decorator_source_evidence']=jianshi['description_checks']['original_buff']
rules=jianshi['knack_options']['16107200']['rule_test_ids']
qisha['executed_rule_tests']=sorted(set(qisha['executed_rule_tests']+rules))
for method,report in jianshi['test_reports'].items():
 status='supplemental_rule_regression' if method in rules else 'supplemental_actual_entry_and_boundary_regression'
 out['executed_test_evidence'][method]=dict(regression=report,status=status,client_validated=False)
for key in ('fenglei_drinking','fenglei_chain','fenglei_bind','rain_yuntai_actor','input_defender','huifeng_states','wuhen_escape','poxue_states','yanhui_actor','sword_reset','air_limits','wuhen_driver','yanhui_tag','feiyan_driver','feiyan_fenglei','jianlv_area','qisha_cast'):
 batch=json.loads((HERE/f'taibai_{key}_verified_20261212.json').read_bytes())
 out[key+'_verification']=batch
 for method,report in batch['test_reports'].items():
  status='supplemental_rule_regression' if method in batch['rule_test_ids'] else 'supplemental_actual_entry_and_boundary_regression'
  out['executed_test_evidence'][method]=dict(regression=report,status=status,client_validated=False)
 if batch['rule_test_ids']:
  for root in batch['roots']:
   owner=next(row for row in out['roots'] if row['root']==int(root))
   rules=batch['roots'][root]['rule_test_ids'] if key in ('sword_reset','air_limits','yanhui_tag') else batch['rule_test_ids']
   owner['executed_rule_tests']=sorted(set(owner['executed_rule_tests']+rules))
for key in ('paid_startup','wuhen_history','image_history','hit_windows','huifeng_area','jianshi','fenglei_drinking','fenglei_chain','fenglei_bind','rain_yuntai_actor','input_defender','huifeng_states','wuhen_escape','poxue_states','yanhui_actor','sword_reset','air_limits','wuhen_driver','yanhui_tag','feiyan_driver','feiyan_fenglei','jianlv_area','qisha_cast'):
 batch=out.get(key+'_verification')
 if batch is None:continue
 for group,identity in (('roots','root'),('knack_options','group')):
  for row in out[group]:
   evidence=batch.get(group,{}).get(str(row[identity]))
   if evidence is None:continue
   row['result']+=' '+evidence['result']
   row.setdefault('supplemental_verification',{})[key]=evidence
   if key in ('rain_yuntai_actor','huifeng_states','wuhen_escape','poxue_states','yanhui_actor') and group=='roots':row['boundaries'].append(evidence['boundary'])
   if group=='roots' and (key in ('input_defender','wuhen_driver') or key=='yanhui_tag' and row['root']==16102001):
    prior_key={'input_defender':'rain_yuntai_actor','wuhen_driver':'wuhen_escape','yanhui_tag':'wuhen_driver'}[key]
    row['boundaries'].remove(row['supplemental_verification'][prior_key]['boundary'])
    row['boundaries'].append(evidence['boundary'])
   row['executed_production_tests']=sorted(set(row['executed_production_tests']+evidence['test_ids']))
qisha=out['qisha_cast_verification']['yanhui_qisha_scope']
out['local_policies']['yanhui_qisha_scope']=qisha
yanhui=next(row for row in out['roots'] if row['root']==16112001)
yanhui['result']=yanhui['result'].replace('成功施放入队时固定附近首领及其代次','付款前按施放位置固定附近首领及其代次')
yanhui['boundaries'][0]=''.join(qisha['boundaries'])
option=next(row for row in out['knack_options'] if row['group']==16112200)
option['result']=option['result'].replace('成功施放入队时封存附近首领及其存活代次','付款前按施放位置封存附近首领及其存活代次')
option['boundaries']=qisha['boundaries']
renamed=out['air_limits_verification']['renamed_tests']
for old in renamed:out['executed_test_evidence'].pop(old,None)
for row in out['roots']:
 row['executed_production_tests']=sorted({renamed.get(t,t) for t in row['executed_production_tests']})
path=args.output.resolve();path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(path);print(json.dumps({k:out['verification'][k]for k in('testsRun','unique_tests','successful','changed_during_run')},ensure_ascii=False))
