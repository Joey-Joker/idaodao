"""有鱼和有兔的技能、姿态与相邻成员状态。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class FollowVariant:
    solo: int
    join: int
    leave: int
    solo_pose: int
    follower_pose: int
    leader_pose: int
    successor: int
    link: int
    occupied_tail: int

    @property
    def buffs(self):
        return (*self.poses, self.successor, self.link, self.occupied_tail)

    @property
    def poses(self):
        return (self.solo_pose, self.follower_pose, self.leader_pose)


FISH = FollowVariant(20201198, 20201199, 20201200, 401273, 401274, 401276, 401277, 401279, 401280)
RABBIT = FollowVariant(20201336, 20201337, 20201338, 401513, 401514, 401515, 401516, 401517, 401518)
BY_JOIN = {variant.join: variant for variant in (FISH, RABBIT)}
BY_LEAVE = {variant.leave: variant for variant in (FISH, RABBIT)}
POSE_ANCHORS = {buff: (variant.solo, variant.join) for variant in BY_JOIN.values() for buff in variant.buffs}
