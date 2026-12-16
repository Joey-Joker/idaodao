"""保留原数据，单独注明离线同行调度和未恢复的完成条件。"""
import json
from pathlib import Path

from .extract_sources import parse

HERE = Path(__file__).resolve().parent


def main():
    source = json.loads((HERE/"source.json").read_text("utf8"))
    resources = source["resources"]
    npc = resources["npc"]["attributes"]
    points = [p.attrib for p in parse(resources["MonsterPointConfig"]["xml"]).iter("PointCfg")
              if p.get("InstanceID") == "2515"]
    point, = points
    assert point["TypeId"] == "10116292"
    areas = {n.get("InstanceID"):dict(shape=n.get("AreaType"), x=int(n.get("PosX")),
        y=int(n.get("PosY")), z=int(n.get("PosZ")), radius=int(n.get("LRange")),
        layer=int(n.get("AlignedLayer")))
        for n in parse(resources["AreaCfg"]["xml"]).iter() if n.get("InstanceID")}
    tracks, originals = {}, {}
    for n in parse(resources["SeqPathPoint"]["xml"]).iter("m_vecPoint"):
        if not n.get("FlockID"):
            continue
        path = n.get("FlockID")
        jump = n.get("MoveType") == "PATHPOINT_JUMP"
        speed = int(n.get("JumpSpeed")) if jump else int(n.get("WalkSpeed")) or int(npc["nPatrolSpeed"])
        tracks.setdefault(path, []).append([int(n.get("PosX")), int(n.get("PosY")),
            int(n.get("PosZ")), int(n.get("AlignedLayer")), speed, float(n.get("StayTime")), jump])
        originals.setdefault(path, []).append(n.attrib)
    public = resources["public_area"]["attributes"]
    entry = dict(shape=public["AreaType"], x=int(public["PosX"]), y=int(public["PosY"]),
        z=int(public["PosZ"]), half_x=int(public["LWidth"]), half_y=int(public["LHeight"]),
        radius=int(public["LRange"]), layer=int(public["AlignedLayer"]))
    scene_npcs = dict(npcs=[dict(instance_id=2515, template_id=10116292,
        position={k:int(point["Pos"+k.upper()]) for k in ("x", "y", "z")},
        layer=int(point["AlignedLayer"]), direction=int(point["Direction"]), fixed_height=True)],
        definitions={"10116292":dict(id=10116292, name=npc["szName"], level=int(npc["nLevel"]),
            avatar_id=int(npc["iAvatarID"]), type=1, selectable=1, nature=int(npc["dwAttitude"]))})
    stage = dict(name="双月逢燕", chapter=904, map_id=10005, children=[],
        targets=[dict(index=0, kind="QRT_COMPLETE_EVENT", target=12011,
                      trace="[PathArea,双月桥,10005,300694]")],
        scene_map=12314, scene_plane=515314, scene_done=9, scene_max=8,
        completion_verified=False,
        blocked="原事件12011服务端完成条件未恢复；本组件只播放同行，不提交、不发奖。",
        entry_region=entry, scene_npcs=scene_npcs, areas=areas, tracks=tracks, battle_waves=[])
    scene = dict(stage=stage, original_tracks=originals, guide=None,
        transfer=resources["transfer"]["attributes"],
        scheduling=dict(checkpoints={"0":"入场自述", "1":"层1会面区域", "2":"接近路径90002",
            "3":"相认对白", "4":"同行路径90003与对白并行", "5":"终点告别",
            "6":"离去路径90004", "7":"原4秒倒计时", "8":"等待服务端完成来源",
            "9":"保留，禁止由本组件写入"},
            authority="原Common声明顺序、原自述时长、Chat PopTime、原路径；回调与路径绑定为离线调度。",
            movement="WalkSpeed=0采用原NPC nPatrolSpeed=150；跳跃采用原JumpSpeed。",
            follow="离线规则：下一段从原路径点LRange=1000范围且同层开始，走完该段后等玩家跟上。",
            resume="段落未完成则重放当前检查点；同行4从90003起点重走，不保存猜测的事件完成位。",
            completion="原Common末回调仅DgnEventCountdown(4)，路径终点MessageID=1；没有服务端成功判定图，8保持active。",
            limitations=["原Plane为TEAM；本组件仅重建离线单角色演出。",
                "SceneTracks用层切换与重刷表示跳跃，未还原14010/14011等原跳跃弧线。",
                "Transfer1231401没有Z/方向；入口应实时采样地面，不能将区域中心Z当原落点Z。",
                "未加载219个背景布点为战斗；NPC Situation标记非战斗NPC但bFighting原值TRUE。",
                "没有NPC菜单入口；不添加继续菜单或采集目标。",
                "未查到的CollectCfg/SmartObjPointConfig仅指精确场景路径未命中，不代表整个原包不存在。",
                "服务端完成条件未恢复，保留27203提交与发奖锁。"]))
    (HERE/"scene.json").write_text(json.dumps(scene, ensure_ascii=False, indent=2)+"\n", "utf8")
    print(json.dumps(dict(scene_map=12314, plane=515314, entry=entry, guide=None,
        completion_verified=False, scene_max=8, scene_done=9), ensure_ascii=False))


if __name__ == "__main__":
    main()
