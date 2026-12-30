"""雅姿暂离动作与大收藏家配置给出的原表现映射。"""

LEAVE = 20200814
CATEGORY = 120
POSES = {202114674: 310128, 202114675: 310129}

# BuffLogical_Villa 解码记录，自 38907 和 39036 起。
POSE_HASHES = {
    310128: 'a7b5b323595f434c5f2acfca9636508793ddc8cba59bc5005b0c0874a068f2a6',
    310129: '93a1aa65965acb6d7ed41a024cc62a7ee243de93b9272cfdebc81cc4dcfc5ea0',
}


def definitions():
    return {
        pose: dict(id=pose, group=pose, behavior=pose, param=0, categories=[0, 0, 0, 0],
                   all_categories=[0], extra_categories=[], extra_categories_captured=True,
                   functions={name: dict(frames=[]) for name in ('PersistFunc', 'SkillOutFunc', 'BuffInFunc')},
                   raw_sha256=digest)
        for pose, digest in POSE_HASHES.items()
    }


def activate(controller, spell, state, packets):
    from literal_skill_books import NATIVE_STATUSES

    pose = POSES[spell]
    # 原表现 Buff 只负责演出。本地暂离实例随原退出请求或场景清理结束。
    status = ((NATIVE_STATUSES['StatusTemporaryLeave'], 1),)
    controller.add_buff(state, controller.actor, pose, 0, packets, lifetime='cosmetic-scene',
                        literal_book=True, native_statuses=status)
    instance = state['buffs'][str(controller.actor)][str(pose)]
    instance['effective_categories'].append(CATEGORY)
    instance.update(literal_book_source=spell, literal_book_anchor=spell)
