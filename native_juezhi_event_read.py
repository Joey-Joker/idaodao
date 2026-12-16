"""绝智来袭捕获时刻；职业、防御与控制使用同一事件，Store仍用原时钟。"""
from dataclasses import dataclass

KEY = '_juezhi_event_read'
_SEAL = object()


@dataclass(frozen=True)
class JuezhiRead:
    seal: object
    owner: object
    entry: object
    hit: object
    scope: tuple
    at: float
    clock_god: object
    clock_pair: object

    def __deepcopy__(self, memo):
        return self

    def validate(self):
        mechanic = self.hit.controller
        from native_dungeon_xuewumei import XueWumei
        from native_dungeon_peidaoshi import PeiDaoShi
        from native_dungeon_xuanjia import XuanJia
        from native_dungeon_xuezi import XueZi
        from native_dungeon_ximen import XiMen
        from native_dungeon_luxiaofeng import LuXiaoFeng
        from native_dungeon_huamanlou import HuaManLou
        from native_dungeon_rongsuwen import RongSuWen
        from native_dungeon_suyelai import SuYeLai
        from native_dungeon_liqinglian import LiQingLian
        from native_dungeon_zhuque import ZhuQue
        from native_dungeon_gongsunling import GongsunLing
        from native_dungeon_wanchunliu import WanChunLiu
        from native_dungeon_tujiaojiao import TuJiaoJiao
        from native_dungeon_yannantian import YanNanTian
        from native_dungeon_jiangxiaoyu import JiangXiaoYu
        from native_dungeon_zhangjing import ZhangJing
        from native_dungeon_conglongxuan import CongLongXuan
        combo = mechanic if type(mechanic) in (XueWumei, PeiDaoShi, XueZi, XuanJia, LuXiaoFeng, XiMen, HuaManLou, CongLongXuan, RongSuWen, SuYeLai, LiQingLian, ZhuQue, GongsunLing, WanChunLiu, YanNanTian, JiangXiaoYu, ZhangJing, TuJiaoJiao) else mechanic.combo
        reader = reader_for(combo, self.hit)
        if (self.seal is not _SEAL or reader.read is not self
                or reader.read_signature != (self.scope, self.at, id(self.hit), id(self.clock_god), self.clock_pair)
                or self.owner is not combo.r or self.owner.c.active[0].entry_skills is not self.entry
                or self.owner.document_mechanics is not mechanic
                or self.scope != (self.entry.actor, self.owner.context['map_id'], self.owner.scene, self.owner.instance)
                or self.at != self.hit.at):
            raise ValueError('绝智事件时刻或受方owner已变化')
        if self.hit.receipt not in self.owner.context['casts']:
            self.hit.validate()
        return self


def reader_for(combo, hit):
    from native_dungeon_xuewumei import XueWumei, XueHit
    from native_dungeon_peidaoshi import PeiDaoShi, PeiHit
    from native_dungeon_xuanjia import XuanJia, XuanjiaHit
    if type(combo) is XuanJia and type(hit) is XuanjiaHit and hit.controller is combo:
        return combo
    from native_dungeon_xuezi import XueZi, XueZiHit
    from native_dungeon_ximen import XiMen, XimenHit
    if type(combo) is XiMen and type(hit) is XimenHit and hit.controller is combo:
        return combo
    from native_dungeon_luxiaofeng import LuXiaoFeng, LuHit
    from native_dungeon_huamanlou import HuaManLou, HuaHit
    from native_dungeon_zhangjing import ZhangJing, ZhangHit
    if type(combo) is ZhangJing and type(hit) is ZhangHit and hit.controller is combo:
        return combo
    from native_dungeon_jiangxiaoyu import JiangXiaoYu, JiangHit
    if type(combo) is JiangXiaoYu and type(hit) is JiangHit and hit.controller is combo:
        return combo
    from native_dungeon_yannantian import YanNanTian, YanHit
    if type(combo) is YanNanTian and type(hit) is YanHit and hit.controller is combo:
        return combo
    from native_dungeon_tujiaojiao import TuJiaoJiao, TuHit
    if type(combo) is TuJiaoJiao and type(hit) is TuHit and hit.controller is combo:
        return combo
    from native_dungeon_wanchunliu import WanChunLiu, WanHit
    if type(combo) is WanChunLiu and type(hit) is WanHit and hit.controller is combo:
        return combo
    from native_dungeon_liqinglian import LiQingLian, LiHit
    if type(combo) is LiQingLian and type(hit) is LiHit and hit.controller is combo:
        return combo
    from native_dungeon_gongsunling import GongsunLing, GslHit
    if type(combo) is GongsunLing and type(hit) is GslHit and hit.controller is combo:
        return combo
    from native_dungeon_zhuque import ZhuQue, ZhuHit
    if type(combo) is ZhuQue and type(hit) is ZhuHit and hit.controller is combo:
        return combo
    from native_dungeon_suyelai import SuYeLai, SuHit
    if type(combo) is SuYeLai and type(hit) is SuHit and hit.controller is combo:
        return combo
    from native_dungeon_rongsuwen import RongSuWen, RongHit
    if type(combo) is RongSuWen and type(hit) is RongHit and hit.controller is combo:
        return combo
    from native_dungeon_conglongxuan import CongLongXuan, ClxHit
    if type(combo) is CongLongXuan and type(hit) is ClxHit and hit.controller is combo:
        return combo
    if type(combo) is HuaManLou and type(hit) is HuaHit and hit.controller is combo:
        return combo
    if type(combo) is LuXiaoFeng and type(hit) is LuHit and hit.controller is combo:
        return combo
    if type(combo) is XueZi and type(hit) is XueZiHit and hit.controller is combo:
        return combo
    if type(combo) is PeiDaoShi and type(hit) is PeiHit and hit.controller is combo:
        return combo
    if type(combo) is XueWumei and type(hit) is XueHit and hit.controller is combo:
        return combo
    from native_dungeon_juezhi_combo import Combo, ComboHit
    from native_dungeon_juezhi_arrows import ArrowHit
    if type(combo) is not Combo or type(hit) not in (ComboHit, ArrowHit) or hit.controller is not combo.m:
        raise ValueError('绝智时间须由原组合或箭命中捕获')
    return combo.arrows if type(hit) is ArrowHit else combo


def capture(combo, hit):
    reader = reader_for(combo, hit)
    hit.validate()
    owner = combo.r
    entry = owner.c.active[0].entry_skills
    god = owner.c.shenbing_combat
    pair = None if god is None else (owner.clock(), god.qls.clock())
    scope = (entry.actor, owner.context['map_id'], owner.scene, owner.instance)
    read = JuezhiRead(_SEAL, owner, entry, hit, scope, hit.at, god, pair)
    reader.read = read
    reader.read_signature = (scope, hit.at, id(hit), id(god), pair)
    return read.validate()


def bind(owner, entry, hit):
    from native_dungeon_juezhi_combo import ComboHit
    from native_dungeon_juezhi_arrows import ArrowHit
    from native_dungeon_xuewumei import XueHit
    from native_dungeon_peidaoshi import PeiHit
    from native_dungeon_xuanjia import XuanjiaHit
    from native_dungeon_xuezi import XueZiHit
    from native_dungeon_ximen import XimenHit
    from native_dungeon_luxiaofeng import LuHit
    from native_dungeon_huamanlou import HuaHit
    from native_dungeon_rongsuwen import RongHit
    from native_dungeon_suyelai import SuHit
    from native_dungeon_liqinglian import LiHit
    from native_dungeon_zhuque import ZhuHit
    from native_dungeon_gongsunling import GslHit
    from native_dungeon_wanchunliu import WanHit
    from native_dungeon_tujiaojiao import TuHit
    from native_dungeon_yannantian import YanHit
    from native_dungeon_jiangxiaoyu import JiangHit
    from native_dungeon_zhangjing import ZhangHit
    from native_dungeon_conglongxuan import ClxHit
    if type(hit) not in (ComboHit, ArrowHit, XueHit, PeiHit, XueZiHit, XuanjiaHit, LuHit, XimenHit, HuaHit, ClxHit, RongHit, SuHit, LiHit, ZhuHit, GslHit, WanHit, YanHit, JiangHit, ZhangHit, TuHit):
        return None
    driver = hit.controller if type(hit) in (XueHit, PeiHit, XueZiHit, XuanjiaHit, LuHit, XimenHit, HuaHit, ClxHit, RongHit, SuHit, LiHit, ZhuHit, GslHit, WanHit, YanHit, JiangHit, ZhangHit, TuHit) else hit.controller.combo
    read = reader_for(driver, hit).read
    if type(read) is not JuezhiRead or read.hit is not hit or read.owner is not owner or read.entry is not entry:
        raise ValueError('绝智首次报价缺少原捕获事件')
    return read.validate()


def get(entry, context):
    read = context.get(KEY)
    if read is None:
        return None
    if type(read) is not JuezhiRead or read.entry is not entry:
        raise ValueError('绝智时间上下文不属于原受方Entry')
    read.validate()
    if context.get('scope', read.scope) != read.scope or context.get('now', read.at) != read.at:
        raise ValueError('绝智上下文与捕获时刻不符')
    return read
