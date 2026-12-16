"""原动作边界中的护盾/潜龙时刻；不替换 owner、clock 或结算流水线。"""


def validate(action_read, scope):
    from native_career_action_read import ActionRead
    from native_leizang_stacks_read import StackRead
    from native_juezhi_event_read import JuezhiRead
    if type(action_read) not in (ActionRead, StackRead, JuezhiRead):
        raise ValueError('防御动作须有原 ActionRead 凭据')
    action_read.validate()
    if action_read.scope != scope:
        raise ValueError('防御动作与原场景不符')
    return action_read


def at(action_read, controller, scope):
    read = validate(action_read, scope)
    from native_wudu_bianfu import BianfuShield, LIFETIME_MS
    from native_shenbing_combat import ShenbingCombat
    if type(controller) is BianfuShield:
        if read.entry.bianfu_controller is not controller:
            raise ValueError('防御动作不属于原护盾 owner')
        state = controller.state
        if state.instance and read.at < state.until - LIFETIME_MS / 1000:
            raise ValueError('原动作早于当前护盾开盾')
        return read.at
    if type(controller) is ShenbingCombat:
        if (read.owner.c.shenbing_combat is not controller
                or read.clock_god is not controller):
            raise ValueError('防御动作时钟映射不属于原神兵 owner')
        mono, wall = read.clock_pair
        result = wall + read.at - mono
        qls = controller.qls
        if (qls.policy is not None and qls.runtime.events
                and result < qls.runtime.ready_at - qls.policy.cooldown_seconds):
            raise ValueError('原动作早于当前神兵复活状态')
        return result
    raise ValueError('动作防御只接受原护盾或神兵 owner')
