"""雾隐雷藏藏之缚，沿个人与共享成员本人的Store来袭事务。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import copy
import json
import math
import uuid

from native_career_action_read import now as action_now
from native_dungeon_hazard import HazardHit

SAVE_VERSION = 254
BOSSES = {11617: 20251625, 11618: 20251601}
LABEL = "藏之缚麻痹"


@lru_cache(maxsize=1)
def resources():
    path = Path(__file__).resolve().parent / "static/dungeons/reference_mechanics/leizang.json"
    data = json.loads(path.read_bytes())
    if data["schema"] != "offline-document-leizang-v1":
        raise ValueError("雷藏机制资料版本不符")
    return data


def select_targets(eligible, maximum):
    """输入由场次owner核验，保留真实actor且最多点名资料规定人数。"""
    return tuple(sorted(set(eligible)))[:maximum]


def validate_state(context, *, actor):
    state = context["leizang"]
    required = {"token", "boss_actor", "player_actor", "round", "serial",
                "next_bind_ms", "next_hit_ms", "targets", "phase_done"}
    if (context["map_id"] not in BOSSES or context["phase"] != "active"
            or type(state) is not dict or set(state) - {"shared", "seals", "stacks", "stack_choice"} != required):
        raise ValueError("无效藏之缚存档作用域")
    if (type(state["token"]) is not str or len(state["token"]) != 32
            or any(c not in "0123456789abcdef" for c in state["token"])):
        raise ValueError("无效藏之缚轮次身份")
    for key in ("boss_actor", "player_actor", "round", "serial", "next_bind_ms", "next_hit_ms"):
        if type(state[key]) is not int or not 0 <= state[key] < 2**64:
            raise ValueError("无效藏之缚数值 " + key)
    from native_dungeon_runtime import actor_id
    if state["boss_actor"] != actor_id(context["id"], 3) or state["player_actor"] != actor:
        raise ValueError("藏之缚原首领或玩家身份不符")
    if type(state["targets"]) is not list or state["targets"] not in ([], [actor]):
        raise ValueError("当前个人实例只能保存本连接真实目标")
    if "seals" in state:
        from native_leizang_seals import validate_saved as validate_seals
        validate_seals(state["seals"])
    if "stacks" in state:
        from native_leizang_stacks_state import validate_saved
        from native_leizang_seals import FORMS
        validate_saved(state["stacks"], FORMS)
        if state["stacks"]["map_id"] != context["map_id"]:
            raise ValueError("叠印存档地图不符")
    if "stack_choice" in state:
        choice = state["stack_choice"]
        from native_leizang_seals import SCHOOLS
        if (type(choice) is not dict or set(choice) != {"token", "round", "school"}
                or type(choice["token"]) is not str or len(choice["token"]) != 35
                or not choice["token"].endswith(":p3")
                or any(c not in "0123456789abcdef" for c in choice["token"][:32])
                or type(choice["round"]) is not int or choice["round"] <= 0
                or choice["school"] not in SCHOOLS):
            raise ValueError("本轮叠印卷轴存档不符")
    if "shared" in state:
        from native_leizang_shared import validate_saved
        validate_saved(state["shared"], actor)
    if type(state["phase_done"]) is not bool:
        raise ValueError("无效藏之缚阶段状态")
    if bool(state["targets"]) != bool(state["next_hit_ms"]):
        raise ValueError("藏之缚目标与复劈进度不符")
    if state["serial"] < state["round"] or state["targets"] and not state["round"]:
        raise ValueError("藏之缚轮次与来袭序号不符")
    if state["phase_done"] and state["targets"]:
        raise ValueError("已退出P1仍有藏之缚目标")


@dataclass(frozen=True)
class LeizangHit(HazardHit):
    at: float = 0.
    binding: bool = False
    before: str = ""
    shared_source: object = None

    @property
    def source(self):
        if self.shared_source is not None:
            return self.shared_source.attack['npc']
        return super().source

    @property
    def receipt(self):
        if self.shared_source is not None:
            return self.shared_source.attack["event"]
        m = self.controller
        return f"leizang:{m.r.instance}:{m.token}:hit:{self.serial}"

    def validate(self):
        if self.shared_source is not None:
            from native_leizang_shared import validate_hit
            return validate_hit(self)
        m = self.controller
        if m.pending is not self or not m.active() or not m.in_phase():
            raise ValueError("藏之缚来袭不属于当前有效场次")
        if json.dumps(m.saved, sort_keys=True) != self.before or self.serial != m.saved["serial"]:
            raise ValueError("藏之缚原轮次已变化")
        if (self.source_actor != m.boss["actor"] or self.actors != (m.r.mall.actor,)
                or self.skill_id != m.spec["feedback_skill"] or self.ordinary_skill):
            raise ValueError("藏之缚来袭原单位不符")

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan["notes"] = [
            "藏之缚采用标注的LOCAL伤害，沿原职业防御链结算。",
            "反馈载体来自本图原NPC普攻资源，藏之缚原技能及Buff尚未确证。",
        ]
        return plan

    def stage(self, draft, control):
        if self.shared_source is not None:
            from native_leizang_shared import stage_hit
            return stage_hit(self, draft, control)
        self.validate()
        m = self.controller
        state = copy.deepcopy(m.saved)
        state["serial"] += 1
        if self.binding:
            state["round"] += 1
            state["targets"] = list(self.actors) if control is not None and draft.powers[0][0] > 0 else []
            state["next_bind_ms"] = round(self.at * 1000) + m.rules["repeat_bind_ms"]
        if state["targets"] and draft.powers[0][0] > 0:
            state["next_hit_ms"] = round(self.at * 1000) + m.rules["lightning_interval_ms"]
        else:
            state["targets"] = []
            state["next_hit_ms"] = 0
        draft.travel["instance"]["leizang"] = state

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context["casts"] or m.saved["serial"] != self.serial + 1:
            raise ValueError("藏之缚缺少同Store完成凭据")
        m.pending = None
        m.r.emit("dungeon_leizang_hit", instance=m.r.instance, receipt=self.receipt,
                 round=m.saved["round"], targets=list(m.saved["targets"]),
                 binding=self.binding, logical_at=self.at)


class Leizang:
    def __init__(self, runtime):
        self.r = runtime
        member = runtime.shared_npc
        self.boss = runtime.boss if member is None or member.is_owner else member.encounter.npc
        self.mid = runtime.context["map_id"]
        self.spec = resources()["encounters"][str(self.mid)]
        self.rules = resources()["rules"]
        if (self.boss["row"]["boss_id"], self.boss["row"]["template_id"]) != (3, BOSSES[self.mid]):
            raise ValueError("雷藏需要本图原第三首领")
        self.scope = (runtime.mall.actor, self.mid, runtime.scene, runtime.instance)
        saved = runtime.context.get("leizang")
        self.token = saved["token"] if saved else uuid.uuid4().hex
        self.pending = None
        self.closed = False
        self.failed = False
        self.round = 0
        from native_dungeon_leizang_final import LeizangFinal
        self.final = LeizangFinal(self)
        from native_dungeon_leizang_offline_attacks import FinalAttacks
        self.offline_attacks = FinalAttacks(self)
        from native_leizang_seals import Seals
        self.seals = Seals(self)
        from native_leizang_stacks import Stacks
        self.stacks = Stacks(self)

    @property
    def saved(self):
        return self.r.context.get("leizang")

    def active(self):
        r = self.r
        return (not self.closed and not self.failed and r.document_mechanics is self and r.boss is self.boss
                and (r.mall.actor, r.context["map_id"], r.scene, r.instance) == self.scope
                and r.active() and r.store.state.powers[0][0] > 0 and self.boss["hp"][0] > 0)

    def in_phase(self):
        hp, maximum = self.boss["hp"]
        return hp * 100 > maximum * self.spec["p1_end_percent"]

    def paralyzed(self):
        if self.r.shared_npc is not None:
            from native_leizang_shared import paralyzed
            return paralyzed(self.r)
        return bool(self.active() and self.in_phase() and self.saved
                    and self.r.mall.actor in self.saved["targets"])

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def cleanup(self):
        packets = self.offline_attacks.cleanup()
        self.closed = True
        self.pending = None
        self.seals.cancel()
        packets.extend(self.stacks.cleanup())
        return packets

    def clear_saved(self, context):
        context.pop("leizang", None)

    def stage_boundary(self, draft):
        self._stage_p1_boundary(draft)
        self.seals.stage_boundary(draft)
        self.stacks.stage_boundary(draft)

    def _stage_p1_boundary(self, draft):
        if self.r.shared_npc is not None:
            from native_leizang_shared import stage_boundary
            return stage_boundary(self.r, draft)
        context = draft.travel.get("instance")
        if context is None or context["id"] != self.r.instance:
            return
        hp, maximum = context["hp"][str(self.boss["actor"])]
        if "leizang" not in context:
            if context["phase"] != "active" or hp * 100 > maximum * self.spec["p1_end_percent"]:
                return
            context["leizang"] = self._initial_state(action_now(self.r))
        state = context["leizang"]
        if context["phase"] != "active":
            context.pop("leizang")
        elif hp * 100 <= maximum * self.spec["p1_end_percent"]:
            state.update(targets=[], next_hit_ms=0, phase_done=True)
        elif draft.powers[0][0] <= 0:
            state.update(targets=[], next_hit_ms=0)

    def _initial_state(self, now):
        return dict(
            token=self.token, boss_actor=self.boss["actor"], player_actor=self.r.mall.actor,
            round=0, serial=0, next_bind_ms=round(now * 1000) + self.rules["first_bind_ms"],
            next_hit_ms=0, targets=[], phase_done=False)

    def _start(self, now):
        draft = copy.deepcopy(self.r.store.state)
        draft.travel["instance"]["leizang"] = self._initial_state(now)
        self.r._commit(draft)
        return self.r._notice("雾隐雷藏：藏之缚需同场队友近身救援。")

    def poll(self):
        if self.r.shared_npc is not None:
            from native_leizang_shared import poll
            return poll(self.r.shared_npc)
        if self.seals.active():
            return self.seals.poll()
        self.seals.cancel()
        if self.stacks.active() or self.stacks.proposal is not None:
            return self.stacks.poll()
        cleanup = self.stacks.cleanup()
        if cleanup:
            return cleanup
        if not self.active():
            return []
        now = action_now(self.r)
        if not self.boss["aggro"]:
            return []
        if not self.in_phase():
            if self.saved and not self.saved["phase_done"]:
                draft = copy.deepcopy(self.r.store.state)
                self.stage_boundary(draft)
                self.r._commit(draft)
                self.pending = None
            return []
        if self.saved is None:
            return self._start(now)
        if self.saved["phase_done"]:
            return []
        sample = self.r._sample()
        if sample is None or sample[0][3] != self.boss["physical"][3]:
            return []
        if self.pending is None:
            binding = not self.saved["targets"]
            due = self.saved["next_bind_ms"] if binding else self.saved["next_hit_ms"]
            if round(now * 1000) < due:
                return []
            # 浪客营当前个人实例只有该连接持有的合法玩家。
            from native_conglong_targetability import active_entry
            entry = getattr(self.r.c.active[0], "entry_skills", None)
            if binding and entry is not None and active_entry(entry, self.scope, now):
                return []
            targets = select_targets((self.r.mall.actor,), self.spec["target_count"])
            damage = max(1, math.ceil(self.r.store.state.powers[0][1]
                                      * self.rules["damage_percent"] / 100))
            self.pending = LeizangHit(
                self, self.saved["serial"], targets, tuple(sample[0]), damage,
                skill_id=self.spec["feedback_skill"], source_actor=self.boss["actor"],
                interval=self.rules["lightning_interval_ms"] / 1000,
                at=now, binding=binding, before=json.dumps(self.saved, sort_keys=True))
        # 原_attack失败保留Store/flow/RNG；同一轮继续使用原目标及复劈编号。
        return self.r._attack(tuple(sample[0]), environment=self.pending)

    def snapshot(self):
        if self.stacks.active():
            return self.stacks.snapshot()
        if self.seals.active():
            return self.seals.snapshot()
        if self.r.shared_npc is not None:
            from native_leizang_shared import attach
            team = attach(self.r.shared_npc)
            if team is not None:
                return team.snapshot(self.r.shared_npc)
        saved = self.saved
        targets = list(saved["targets"]) if self.paralyzed() else []
        return dict(
            kind="leizang", title="雾隐雷藏·藏之缚", token=self.token,
            round=saved["round"] if saved else 0, targets=targets,
            requested_target_count=self.spec["target_count"], available_players=1,
            text="麻痹中，等待同实例队友近身救援。" if targets else "藏之缚待施放。",
            operations=[], entities=[],
            multiplayer_ready=False, original_f_verified=False)

    def interact(self, operation, token, round_number, command_id):
        if token != self.token or self.saved is None or round_number != self.saved["round"]:
            raise ValueError("藏之缚救援轮次已变化")
        if operation.startswith("rescue:"):
            target = operation.removeprefix("rescue:")
            if target == str(self.r.mall.actor):
                raise ValueError("藏之缚不能自救，需要其他同实例队员")
            raise ValueError("当前浪客营个人实例缺少可认证的同场队友")
        raise ValueError("无效藏之缚交互")

