"""Record component-only cold-source delivery;never operate or edit live saves."""
from pathlib import Path
import hashlib,json,time
CORE=Path(__file__).resolve().parents[2]


def sha(path):return hashlib.sha256((CORE/path).read_bytes()).hexdigest()
def read(path):return json.loads((CORE/path).read_bytes())
def write(path,value):
    (CORE/path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def main():
    candidate='static/learning/direction_book_candidate_20261102.json';release=read(candidate)
    if any(sha(path)!=stamp for path,stamp in release['sources'].items()):raise ValueError('Cold source changed; recertify before handoff')
    current=read('IDENTITY_SHARED_WINDOW_CURRENT.json')
    changed=['career_session.py','native_common_skills.py','native_entry_motion.py','native_jump_request.py',
             'native_growth_profile.py','native_purchase_store.py','native_skill_books.py','skill_book_state.py',
             'native_special_jump.py','freeze_skill_release.py']
    evidence=['static/movement/hs_direction_route_audit_20261102.json',
              'static/movement/hs_direction_production_merge_20261102.json',
              'static/movement/special_jump_book_dependencies_20261102.json',
              'static/movement/special_jump_saved_search_20261102.json']
    tests=['static/learning/test_skill_books.py','static/learning/test_special_jump_selector.py',
           'static/movement/test_hs_direction_candidate.py','static/test_native_purchase_store.py',
           'static/identity/test_fusion_v19_identity_compat.py']
    report=dict(schema='direction-and-original-skill-book-cold-delivery-v1',created=time.time(),
        status='component_source_and_offline_checks_complete_not_loaded',
        candidate=dict(path=candidate,sha256=sha(candidate),sources=len(release['sources']),compiled=release['compiled']),
        source_sha256={path:sha(path)for path in changed},test_sha256={path:sha(path)for path in tests},
        evidence_sha256={path:sha(path)for path in evidence},
        changes=[
            'HS1107001/back,1107003/left,1107004/right original NeedNotLearn roots use source-qualified1107002 family anchor;no Newbie/187 expansion.',
            'Fixed HS union3/sequence0/self target separates UI selected actor metadata;ordinary private/public routes and direction geometry tested.',
            'Native directional behaviors11060/11062/11063 retain original compiled Mana gate and70 cost;existing approved offline3m movement unchanged.',
            'Book2490080 and20160002 execute only original LearnSpell1200000 and exact career passive;minlevel50 and original old-book career map retained.',
            'Purchase schema20.skill_books consumes clicked GUID and commits unlock evidence with bag in one writer;read-only migration,duplicate suppression and publication recovery tested.',
            'Growth reconstructs actual learned book pair after relog;original hidden flight leaves never granted187 or synthetic script permission.',
            'Learned1200000 Common entry retains original10s cooldown,owned DEFAULT and original Add19014;second use removes it under explicitly declared offline scene-toggle rule.'
        ],
        tests=[
            dict(modules=['static.learning.test_skill_books','static.learning.test_special_jump_selector',
                'static.test_native_purchase_store','static.test_cultivation_items','static.learning.test_offline_learning',
                'static.learning.test_common_skills','static.movement.test_hs_direction_candidate'],
                count=85,seconds=35.759,status='passed',note='Before final publication-recovery test addition;source functionality then unchanged except recovery path'),
            dict(modules=['static.learning.test_skill_books','static.identity.test_fusion_v19_identity_compat'],
                count=15,seconds=28.313,status='passed',coverage=['8 book cases incl real Coordinator dispatch/relogin and failed publication retry',
                    '7 retained real schema18/19 compatibility and Fusion/identity/payment preservation cases on temporary copies']),
            dict(modules=['static.movement.test_hs_direction_candidate','static.movement.test_jump_self_selection_candidate',
                'static.movement.test_first_jump_entry_candidate','static.movement.test_native_jump_cleanup',
                'static.learning.test_common_motion','static.combat.test_entry_motion',
                'static.combat.test_basic_attack_real_routes','static.learning.test_common_skills'],
                count=71,seconds=54.250,status='passed',note='Final source shared-route regression'),
        ],overlapping_test_counts_not_summed=True,
        boundaries=dict(automatic_input=False,game_readprocessmemory=False,automatic_casts=False,game_start_stop=False,
            real_inventory_writes=False,real_role_level_changes=False,hot_reload=False,
            current_session=current['session'],current_window_owner='user',loaded_source_sha256=None,
            loaded_source_not_inferred_from_disk=True,active_release_manifest_untouched=True,
            historical_active_manifest_sha256=sha('static/learning/skills_release_freeze.json'),
            freeze_role_hashes_are_observation_only_never_rollback_targets=True),
        unresolved=[
            'Manual physical arrival and each of four directions remain unverified after loading;right is source/temp-Store evidence only.',
            'No full0x238+QS definitions for14 career special-flight producer leaves in1138 retained static JSON files;only32word prefixes. Actual 我意凌云 flight is NOT claimed restored.',
            'Career13 passive1109530 full definition missing;new book is rejected without consumption for that career. Old20160002 lacks originalcareer10..13 branch and is also rejected without loss.',
            'Original repeated19014 stacking/toggle implementation not recovered;current second-use removal/scene lifetime/reset is explicit offline policy.',
            'New all-career skill-description/deco and Shenbing combat tasks are separate pending work;this component candidate must NOT be promoted as their completed aggregate release.'
        ],next_load=dict(owner='identity',human_specific_timing_required=True,automatic_role_selection=False,
            preserve_latest_user_progress=True,requires_fresh_combined_manifest_after_other_tasks=True))
    target='static/movement/DIRECTION_BOOK_PATCH_READY_20261102.json';write(target,report)
    prior=CORE/'JOINT_REPAIR_READY_20261102.json'
    backup=CORE/'static/learning/joint_ready_before_direction_book_20261102.json'
    if not backup.exists():backup.write_bytes(prior.read_bytes())
    write('JOINT_REPAIR_READY_20261102.json',dict(schema='joint-cold-game-repair-ready-v2',created=time.time(),
        status='direction_book_component_ready_additional_skill_and_shenbing_work_pending',
        previous_ready=dict(path=str(backup.relative_to(CORE)).replace('\\','/'),sha256=sha(backup.relative_to(CORE))),
        component=dict(path=target,sha256=sha(target)),candidate=dict(path=candidate,sha256=sha(candidate)),
        current_session=current['session'],loaded_source_sha256=None,manual_validation_only=True,
        restart_authorized=False,aggregate_release_ready=False,real_store_writes_in_this_merge=False,
        requires_fresh_combined_manifest_after_other_tasks=True,preserve_latest_live_progress=True))
    (CORE/'JOINT_REPAIR_NEXT_START_20261102.txt').write_text(
        '方向与《我意凌云》书籍修复：冷源码交接\n\n'
        '本轮源码及离线回归完成，未加载到当前游戏。当前实际运行会话以 IDENTITY_SHARED_WINDOW_CURRENT.json 为准；'
        '不能根据磁盘旧清单断言本轮加载了哪个发布指纹。未输入、读取进程内存、启停、热载或改动真实背包/角色。\n\n'
        '后/左/右HS入口及方向补齐，不伪造新手已学技能；保留原内力门槛和70消耗，移动距离沿用明示的离线3米规则。\n'
        '2490080及20160002《我意凌云》按原Lua学习本门派被动和1200000，要求50级；schema20.skill_books与背包单事务保存。'
        '重复点击、写盘失败、提交后客户端同步失败重试、重登恢复均通过临时Store测试。\n'
        '1200000保留10秒CD；原Add19014表示旧轻功分支，重复施放清除19014、切图重置为新轻功是明示离线重建规则。学书不自动添加Buff。\n\n'
        '限制：实际我意凌云生产叶完整动作/函数资源未找回，不能把学书/切换成功当作飞行已恢复。职业13完整学习定义缺失，旧书亦无10至13职业分支，相关用法无损拒绝。\n\n'
        '本轮窄候选：'+candidate+'\nSHA256：'+sha(candidate)+'\n'
        '编译'+str(release['compiled'])+'个Python文件，冻结'+str(len(release['sources']))+'项；详细回归和指纹见 '+target+'。\n'
        '旧227路由总审计仅作为历史证据，不冒称对本轮及新任务全部重新执行。\n\n'
        '其他聊天正在处理全职业描述/诀要和神兵战斗，当前候选不包括尚未完成的新补丁，不可直接作为全部修复最终版提升。'
        '待其他任务停笔合并后重做总清单，由身份任务统一正常保存、备份、加载；加载时机仍需用户明确确认。'
        '保留真人最新神兵/背包进度，冻结时角色SHA仅作观察，不可当作回滚依据；用户继续手动选角与验证。\n',encoding='utf8')
    print(json.dumps(dict(report=target,report_sha256=sha(target),candidate_sha256=sha(candidate),
        sources=len(release['sources']),compiled=release['compiled'],source_files_unchanged=True),ensure_ascii=False))


if __name__=='__main__':main()
