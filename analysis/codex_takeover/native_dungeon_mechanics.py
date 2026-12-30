"""话本机制入口：按真实地图/首领创建，投影只作用于该场存活单位。"""
from native_dungeon_longshou import create as longshou
from native_dungeon_xinniang import project as xinniang_project


def create(runtime):
    from native_dungeon_zhangjing import ZhangJing, MAPS as ZHANG_MAPS
    if runtime.context['map_id'] in ZHANG_MAPS and runtime.boss['row']['boss_id'] == 1:
        return ZhangJing(runtime)
    from native_dungeon_weiwuya import WeiWuYa, MAPS as WEI_MAPS
    if runtime.context['map_id'] in WEI_MAPS and runtime.boss['row']['boss_id'] == 2:
        return WeiWuYa(runtime)
    from native_dungeon_yaoyue import Yaoyue, MAPS as YAOYUE_MAPS
    if runtime.context['map_id'] in YAOYUE_MAPS and runtime.boss['row']['boss_id'] == 3:
        return Yaoyue(runtime)
    from native_dungeon_huawuque import HuaWuQue, MAPS as WUQUE_MAPS
    if runtime.context['map_id'] in WUQUE_MAPS and runtime.boss['row']['boss_id'] == 4:
        return HuaWuQue(runtime)
    from native_dungeon_xingliujian import BOSSES as XING_BOSSES, XingLiuJian
    if runtime.boss['row']['template_id'] == XING_BOSSES.get(runtime.context['map_id']):
        return XingLiuJian(runtime)
    from native_dungeon_wanrentu import BOSSES as WANRENTU_BOSSES, WanRenTu
    if runtime.boss['row']['template_id'] == WANRENTU_BOSSES.get(runtime.context['map_id']):
        return WanRenTu(runtime)
    from native_dungeon_gaolaoda import BOSSES as GAOLAODA_BOSSES, GaoLaoda
    if runtime.boss['row']['template_id'] == GAOLAODA_BOSSES.get(runtime.context['map_id']):
        return GaoLaoda(runtime)
    from native_dungeon_lvxiangchuan import BOSSES as LV_BOSSES, LvXiangChuan
    if runtime.boss['row']['template_id'] == LV_BOSSES.get(runtime.context['map_id']):
        return LvXiangChuan(runtime)
    from native_dungeon_gongsunling import GongsunLing, MAPS as GSL_MAPS
    if runtime.context['map_id'] in GSL_MAPS and runtime.boss['row']['boss_id'] == 1:
        return GongsunLing(runtime)
    from native_dungeon_zhuque import ZhuQue, MAPS as ZHU_MAPS
    if runtime.context['map_id'] in ZHU_MAPS and runtime.boss['row']['boss_id'] == 3:
        return ZhuQue(runtime)
    from native_dungeon_tujiaojiao import TuJiaoJiao, MAPS as TU_MAPS
    if runtime.context['map_id'] in TU_MAPS and runtime.boss['row']['boss_id'] == 1:
        return TuJiaoJiao(runtime)
    from native_dungeon_jiangxiaoyu import JiangXiaoYu, MAPS as YAN_MAPS
    if runtime.context['map_id'] in YAN_MAPS and runtime.boss['row']['boss_id'] == 4:
        return JiangXiaoYu(runtime)
    from native_dungeon_yannantian import YanNanTian, MAPS as YAN_MAPS
    if runtime.context['map_id'] in YAN_MAPS and runtime.boss['row']['boss_id'] == 3:
        return YanNanTian(runtime)
    from native_dungeon_wanchunliu import WanChunLiu, MAPS as WAN_MAPS
    if runtime.context['map_id'] in WAN_MAPS and runtime.boss['row']['boss_id'] == 2:
        return WanChunLiu(runtime)
    from native_dungeon_liqinglian import LiQingLian, MAPS as LI_MAPS
    if runtime.context['map_id'] in LI_MAPS and runtime.boss['row']['boss_id'] == 2:
        return LiQingLian(runtime)
    from native_dungeon_suyelai import SuYeLai, MAPS as SU_MAPS
    if runtime.context['map_id'] in SU_MAPS and runtime.boss['row']['boss_id'] == 3:
        return SuYeLai(runtime)
    from native_dungeon_rongsuwen import RongSuWen, MAPS as RONG_MAPS
    if runtime.context['map_id'] in RONG_MAPS and runtime.boss['row']['boss_id'] == 2:
        return RongSuWen(runtime)
    from native_dungeon_conglongxuan import CongLongXuan, MAPS as CLX_MAPS
    if runtime.context['map_id'] in CLX_MAPS and runtime.boss['row']['boss_id'] == 1:
        return CongLongXuan(runtime)
    from native_dungeon_huamanlou import HuaManLou, MAPS as HUA_MAPS
    if runtime.context['map_id'] in HUA_MAPS and runtime.boss['row']['boss_id'] == 3:
        return HuaManLou(runtime)
    from native_dungeon_ximen import XiMen, MAPS as XIMEN_MAPS
    if runtime.context['map_id'] in XIMEN_MAPS and runtime.boss['row']['boss_id'] == 2:
        return XiMen(runtime)
    from native_dungeon_luxiaofeng import LuXiaoFeng, MAPS as LU_MAPS
    if runtime.context['map_id'] in LU_MAPS and runtime.boss['row']['boss_id'] == 1:
        return LuXiaoFeng(runtime)
    from native_dungeon_xuanjia import XuanJia, MAPS as XUANJIA_MAPS
    if runtime.context['map_id'] in XUANJIA_MAPS and runtime.boss['row']['boss_id'] == 3:
        return XuanJia(runtime)
    from native_dungeon_xuezi import XueZi, MAPS as XUEZI_MAPS
    if runtime.context['map_id'] in XUEZI_MAPS and runtime.boss['row']['boss_id'] == 2:
        return XueZi(runtime)
    from native_dungeon_peidaoshi import PeiDaoShi, MAPS as PEI_MAPS
    if runtime.context['map_id'] in PEI_MAPS and runtime.boss['row']['boss_id'] == 1:
        return PeiDaoShi(runtime)
    from native_dungeon_xuewumei import XueWumei, MAPS as XUE_MAPS
    if runtime.context['map_id'] in XUE_MAPS and runtime.boss['row']['boss_id'] == 6:
        return XueWumei(runtime)
    from native_dungeon_juezhi import MAPS as JUEZHI_MAPS, JuezhiPuppets
    if runtime.context['map_id'] in JUEZHI_MAPS and runtime.boss['row']['boss_id']==1:
        return JuezhiPuppets(runtime)
    from native_dungeon_xianhe import Xianhe, MAPS as XIANHE_MAPS
    if runtime.context['map_id'] in XIANHE_MAPS and runtime.boss['row']['boss_id'] == 5:
        return Xianhe(runtime)
    from native_dungeon_miaotianwang import BOSSES as MIAO_BOSSES, MiaoTianwang
    if runtime.context['map_id'] in MIAO_BOSSES and runtime.boss['row']['boss_id'] == 3:
        return MiaoTianwang(runtime)
    from native_dungeon_haochuzi import BOSSES as HAOCHUZI_BOSSES, Haochuzi, resources as haochuzi_resources
    if runtime.context['map_id'] in HAOCHUZI_BOSSES and runtime.boss['row']['boss_id'] == 2:
        if haochuzi_resources()['runtime_enabled']:
            return Haochuzi(runtime)
    from native_dungeon_leizang import BOSSES as LEIZANG_BOSSES, Leizang, resources as leizang_resources
    if runtime.context['map_id'] in LEIZANG_BOSSES and runtime.boss['row']['boss_id'] == 3:
        if leizang_resources()['runtime_enabled']:
            return Leizang(runtime)
    from native_dungeon_shenwumen_bamen import BOSSES as BAMEN_BOSSES, ShenwumenBamen
    map_id=runtime.context['map_id']
    if map_id in BAMEN_BOSSES and runtime.boss['row']['boss_id']==1:
        if runtime.boss['row']['template_id']!=BAMEN_BOSSES[map_id]:
            raise ValueError('神武门孤魂断肠首领模板与原资源不符')
        return ShenwumenBamen(runtime)
    from native_dungeon_tengyuan import BOSSES as TENGYUAN_BOSSES, Tengyuan
    if runtime.context['map_id'] in TENGYUAN_BOSSES and runtime.boss['row']['boss_id']==2:
        return Tengyuan(runtime)
    if runtime.context['map_id'] in (10200,10298,10299):
        from native_dungeon_bloodtower_yuhudie import BOSSES as BUTTERFLY_BOSSES, BloodTowerButterfly
        row=runtime.boss['row']
        if row['boss_id']==2 and row['template_id']==BUTTERFLY_BOSSES[runtime.context['map_id']]:
            return BloodTowerButterfly(runtime)
        from native_dungeon_bloodtower_yeer import BOSSES as ELEMENT_BOSSES, BloodTowerYeer
        if row['boss_id']==3 and row['template_id']==ELEMENT_BOSSES[runtime.context['map_id']]:
            return BloodTowerYeer(runtime)
        from native_dungeon_bloodtower_zhan import resources as zhan_resources, ZhanMengHun
        if row['boss_id']==1 and row['template_id']==zhan_resources()[str(runtime.context['map_id'])]['boss']:
            return ZhanMengHun(runtime)
    if runtime.context['map_id']==10127:
        from native_dungeon_kuilei import KuileiArena
        return KuileiArena(runtime)
    if runtime.context['map_id']==10899:
        from native_dungeon_nightpalace import NightPalace, TARGETS
        row=runtime.boss['row']
        if row['template_id'] != TARGETS[row['boss_id']-1]:
            raise ValueError('夜探郡王府首领顺序与原地图不符')
        return NightPalace(runtime)
    from native_dungeon_zongjing import BOSSES as ZONGJING_BOSSES, Zongjing
    if runtime.context['map_id'] in ZONGJING_BOSSES and runtime.boss['row']['boss_id'] == 2:
        return Zongjing(runtime)
    from native_dungeon_zhaoyunbi import BOSSES, Zhaoyunbi
    if runtime.context['map_id'] in BOSSES and runtime.boss['row']['boss_id'] == 3:
        return Zhaoyunbi(runtime)
    if runtime.context['map_id'] in (10894,10898,10896) and runtime.boss['row']['boss_id']==1:
        from native_dungeon_jianfeng import Jianfeng
        return Jianfeng(runtime)
    if runtime.context['map_id'] in (202571,202572):
        from native_dungeon_wanxiangsheng import Wanxiangsheng
        return Wanxiangsheng(runtime)
    if runtime.context['map_id'] in (11512,11520) and runtime.boss['row']['boss_id']==1:
        from native_dungeon_dingqiu import Dingqiu
        return Dingqiu(runtime)
    if runtime.context['map_id'] in (11512,11520) and runtime.boss['row']['boss_id']==2:
        from native_dungeon_heiwugong import Heiwugong
        return Heiwugong(runtime)
    if runtime.context['map_id'] in (11512,11520) and runtime.boss['row']['boss_id']==3:
        from native_dungeon_shewang import Shewang
        return Shewang(runtime)
    if 'heart_sword'in runtime.context:
        from native_dungeon_heart_sword import HeartSword
        return HeartSword(runtime)
    if runtime.context['map_id']in(11617,11618)and runtime.boss['row']['boss_id']==1:
        from native_dungeon_azhu import Azhu,resources
        if resources()['runtime_enabled']:return Azhu(runtime)
    if runtime.context['map_id']in(11611,11612,11613,11614)and runtime.boss['row']['boss_id']==2:
        from native_dungeon_heloumingyue import Heloumingyue,resources
        if resources()['runtime_enabled']:return Heloumingyue(runtime)
    if runtime.context["map_id"]in(11611,11612,11613,11614)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_sisters import Sisters,resources
        if resources()["runtime_enabled"]:return Sisters(runtime)
    if runtime.context['map_id']in(11611,11612,11613,11614)and runtime.boss['row']['boss_id']==5:
        from native_dungeon_conglongyu import Conglongyu,resources
        if resources()['runtime_enabled']:return Conglongyu(runtime)
    if runtime.context["map_id"]in(11611,11612,11613,11614)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_jiaowang import Jiaowang,resources
        if resources()["runtime_enabled"]:return Jiaowang(runtime)
    if runtime.context['map_id']in(11608,11609)and runtime.boss['row']['boss_id']==4:
        from native_dungeon_shichenzhou import Shichenzhou,resources
        if resources()['runtime_enabled']:return Shichenzhou(runtime)
    if runtime.context["map_id"]in(11608,11609)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_jiuchi import Jiuchi,resources
        if resources()["runtime_enabled"]:return Jiuchi(runtime)
    if runtime.context["map_id"]in(11608,11609)and runtime.boss["row"]["boss_id"]==2:
        from native_dungeon_tangxuanling import Tangxuanling,resources
        if resources()["runtime_enabled"]:return Tangxuanling(runtime)
    if runtime.context["map_id"]in(11608,11609)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_situyin import Situyin,resources
        if resources()["runtime_enabled"]:return Situyin(runtime)
    if runtime.context["map_id"]in(11604,11605,11606,11607)and runtime.boss["row"]["boss_id"]==4:
        from native_dungeon_shenguhong import Shenguhong
        return Shenguhong(runtime)
    if runtime.context["map_id"]in(11604,11605,11606,11607)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_conglonghuang import Conglonghuang
        return Conglonghuang(runtime)
    if runtime.context["map_id"]in(11604,11605,11606,11607)and runtime.boss["row"]["boss_id"]==2:
        from native_dungeon_guibuyin import Guibuyin
        return Guibuyin(runtime)
    if runtime.context["map_id"]in(11604,11605,11606,11607)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_guibuyang import Guibuyang
        return Guibuyang(runtime)
    if runtime.context['map_id']in(11602,11603)and runtime.boss['row']['boss_id']==4:
        from native_dungeon_tangqingfeng import Tangqingfeng
        return Tangqingfeng(runtime)
    if runtime.context['map_id']in(11602,11603)and runtime.boss['row']['boss_id']==3:
        from native_dungeon_quwuyi import Quwuyi
        return Quwuyi(runtime)
    if runtime.context['map_id']in(11602,11603)and runtime.boss['row']['boss_id']==2:
        from native_dungeon_yezhiqiu import Yezhiqiu
        return Yezhiqiu(runtime)
    if runtime.context['map_id']in(11602,11603)and runtime.boss['row']['boss_id']==1:
        from native_dungeon_liyutang import Liyutang
        return Liyutang(runtime)
    if(runtime.context["map_id"],runtime.boss["row"]["boss_id"]) in ((11562,5),(10221,2)):
        from native_dungeon_yekai import Yekai
        return Yekai(runtime)
    if runtime.context["map_id"]in(11600,11601)and runtime.boss["row"]["boss_id"]==4:
        from native_dungeon_mingyuexin import Mingyuexin
        return Mingyuexin(runtime)
    if runtime.context["map_id"]in(11600,11601)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
        return PuppetXiaosiwu(runtime)
    if runtime.context["map_id"]in(11600,11601)and runtime.boss["row"]["boss_id"]==2:
        from native_dungeon_yeer import Yeer
        return Yeer(runtime)
    if runtime.context["map_id"]in(11600,11601)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_chunyumodi import Chunyumodi
        return Chunyumodi(runtime)
    if(runtime.context["map_id"],runtime.boss["row"]["boss_id"]) in ((11562,4),(10221,1)):
        from native_dungeon_luxiaojia import Luxiaojia
        return Luxiaojia(runtime)
    if runtime.context["map_id"]in(11561,11562)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_hanyingying import Hanyingying
        return Hanyingying(runtime)
    if runtime.context["map_id"]in(11561,11562)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_anuan import Anuan
        return Anuan(runtime)
    if runtime.context["map_id"]in(11561,11562)and runtime.boss["row"]["boss_id"]==2:
        from native_dungeon_lanfengyue import Lanfengyue
        return Lanfengyue(runtime)
    if(runtime.context["map_id"],runtime.boss["row"]["boss_id"])==(16004,1):
        from native_dungeon_qinmo import Qinmo
        return Qinmo(runtime)
    if runtime.context["map_id"]==16002 and runtime.boss["row"]["boss_id"]==5:
        from native_dungeon_baixiaosheng import Baixiaosheng
        return Baixiaosheng(runtime)
    if runtime.context["map_id"]in(16001,16002)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_jumorenou import Jumorenou
        return Jumorenou(runtime)
    if runtime.context["map_id"]in(16001,16002)and runtime.boss["row"]["boss_id"]==4:
        from native_dungeon_hewang import Hewang
        return Hewang(runtime)
    if runtime.context["map_id"]in(16001,16002)and runtime.boss["row"]["boss_id"]==2:
        from native_dungeon_shilouyun import Shilouyun
        return Shilouyun(runtime)
    if runtime.context["map_id"]in(16001,16002)and runtime.boss["row"]["boss_id"]==1:
        from native_dungeon_yaoshi import Yaoshi
        return Yaoshi(runtime)
    if runtime.context["map_id"]in(10530,10531)and runtime.boss["row"]["boss_id"]==5:
        from native_dungeon_gongsunjian import Gongsunjian
        return Gongsunjian(runtime)
    if runtime.context["map_id"]in(10530,10531)and runtime.boss["row"]["boss_id"]==4:
        from native_dungeon_xiaodaoren import Xiaodaoren
        return Xiaodaoren(runtime)
    if runtime.context["map_id"]in(10530,10531)and runtime.boss["row"]["boss_id"]==3:
        from native_dungeon_tangqingrong import Tangqingrong
        return Tangqingrong(runtime)
    if runtime.context['map_id']in(10530,10531)and runtime.boss['row']['boss_id']==2:
        from native_dungeon_bailuzhou import Bailuzhou
        return Bailuzhou(runtime)
    if runtime.context['map_id']in(10530,10531)and runtime.boss['row']['boss_id']==1:
        from native_dungeon_jiangshan import Jiangshan
        return Jiangshan(runtime)
    if runtime.context['map_id']==10353 and runtime.boss['row']['boss_id']==5:
        from native_dungeon_xiaosiwu import Xiaosiwu
        return Xiaosiwu(runtime)
    if runtime.context['map_id']in(10352,10353)and runtime.boss['row']['boss_id']==4:
        from native_dungeon_murongying import Murongying
        return Murongying(runtime)
    if runtime.context['map_id']in(10352,10353)and runtime.boss['row']['boss_id']==3:
        from native_dungeon_mafangling import Mafangling
        return Mafangling(runtime)
    if runtime.context['map_id']in(10352,10353)and runtime.boss['row']['boss_id']==2:
        from native_dungeon_duyunsong import Duyunsong
        return Duyunsong(runtime)
    if runtime.context['map_id']in(10352,10353)and runtime.boss['row']['boss_id']==1:
        from native_dungeon_cangwu import Chenfeng
        return Chenfeng(runtime)
    return longshou(runtime)


def project(owner,combatant):
    from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
    from native_dungeon_bloodtower_yeer import BloodTowerYeer
    from native_dungeon_bloodtower_zhan import ZhanMengHun
    if type(getattr(owner, 'document_mechanics', None)) in (BloodTowerButterfly, BloodTowerYeer, ZhanMengHun):
        return owner.document_mechanics.project(combatant)
    from native_dungeon_zhangjing import current as zhang_current
    zhang = zhang_current(owner)
    if zhang is not None:return zhang.project(combatant)
    from native_dungeon_weiwuya import current as wei_current
    wei = wei_current(owner)
    if wei is not None:return wei.project(combatant)
    from native_dungeon_yaoyue import current as yaoyue_current
    yaoyue = yaoyue_current(owner)
    if yaoyue is not None:return yaoyue.project(combatant)
    from native_dungeon_huawuque import current as wuque_current
    wuque = wuque_current(owner)
    if wuque is not None:return wuque.project(combatant)
    from native_dungeon_xingliujian import current as xing_current
    xing = xing_current(owner)
    if xing is not None:return xing.project(combatant)
    from native_dungeon_wanrentu import WanRenTu
    if type(getattr(owner, 'document_mechanics', None)) is WanRenTu:
        return owner.document_mechanics.project(combatant)
    from native_dungeon_gaolaoda import GaoLaoda
    from native_dungeon_lvxiangchuan import LvXiangChuan
    if type(getattr(owner, 'document_mechanics', None)) in (GaoLaoda, LvXiangChuan):
        return owner.document_mechanics.project(combatant)
    from native_dungeon_tujiaojiao import current as tu_current
    tu = tu_current(owner)
    if tu is not None:return tu.project(combatant)
    from native_dungeon_jiangxiaoyu import current as jiang_current
    jiang = jiang_current(owner)
    if jiang is not None:return jiang.project(combatant)
    from native_dungeon_yannantian import current as yan_current
    yan = yan_current(owner)
    if yan is not None:return yan.project(combatant)
    from native_dungeon_wanchunliu import current as wan_current
    wan = wan_current(owner)
    if wan is not None:return wan.project(combatant)
    from native_dungeon_liqinglian import current as li_current
    li = li_current(owner)
    if li is not None:return li.project(combatant)
    from native_dungeon_zhuque import current as zhu_current
    zhu = zhu_current(owner)
    if zhu is not None:return zhu.project(combatant)
    from native_dungeon_gongsunling import current as gsl_current
    gsl = gsl_current(owner)
    if gsl is not None:return gsl.project(combatant)
    from native_dungeon_suyelai import current as su_current
    su = su_current(owner)
    if su is not None:return su.project(combatant)
    from native_dungeon_rongsuwen import current as rong_current
    rong = rong_current(owner)
    if rong is not None:return rong.project(combatant)
    from native_dungeon_conglongxuan import current as clx_current
    clx = clx_current(owner)
    if clx is not None:return clx.project(combatant)
    from native_dungeon_huamanlou import current as hua_current
    hua = hua_current(owner)
    if hua is not None:return hua.project(combatant)
    from native_dungeon_ximen import current as ximen_current
    ximen = ximen_current(owner)
    if ximen is not None:return ximen.project(combatant)
    from native_dungeon_luxiaofeng import current as lu_current
    lu = lu_current(owner)
    if lu is not None:return lu.project(combatant)
    from native_dungeon_xuanjia import current as xuanjia_current
    xuan = xuanjia_current(owner)
    if xuan is not None:return xuan.project(combatant)
    from native_dungeon_xuezi import current as xuezi_current
    xuezi = xuezi_current(owner)
    if xuezi is not None:return xuezi.project(combatant)
    from native_dungeon_peidaoshi import current as pei_current
    pei = pei_current(owner)
    if pei is not None:return pei.project(combatant)
    from native_dungeon_xuewumei import current as xue_current
    xue = xue_current(owner)
    if xue is not None:return xue.project(combatant)
    from native_dungeon_juezhi import JuezhiPuppets
    if type(getattr(owner,'document_mechanics',None))is JuezhiPuppets:return owner.document_mechanics.project(combatant)
    from native_dungeon_haochuzi import Haochuzi
    if type(getattr(owner, 'document_mechanics', None)) is Haochuzi:
        return owner.document_mechanics.project(combatant)
    from native_dungeon_shenwumen_bamen import ShenwumenBamen
    mechanic=getattr(owner,'document_mechanics',None)
    if type(mechanic)is ShenwumenBamen:return mechanic.project(combatant)
    from native_dungeon_zhaoyunbi import Zhaoyunbi
    mechanic = getattr(owner, 'document_mechanics', None)
    if type(mechanic) is Zhaoyunbi:
        return mechanic.project(combatant)
    from native_dungeon_heart_sword import HeartSword
    if type(getattr(owner,'document_mechanics',None))is HeartSword:return owner.document_mechanics.project(combatant)
    from native_dungeon_dingqiu import Dingqiu
    from native_dungeon_shewang import Shewang
    from native_dungeon_heiwugong import Heiwugong
    from native_dungeon_nightpalace import NightPalace
    from native_dungeon_kuilei import KuileiArena
    from native_dungeon_wanxiangsheng import Wanxiangsheng
    if type(mechanic) is Wanxiangsheng:return mechanic.project(combatant)
    if type(mechanic) in (Dingqiu, Heiwugong, Shewang, NightPalace, KuileiArena):return owner.document_mechanics.project(combatant)
    from native_dungeon_azhu import Azhu
    if type(getattr(owner,'document_mechanics',None))is Azhu:
        return owner.document_mechanics.project(combatant)if owner.document_mechanics.ready else combatant
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(getattr(owner,'document_mechanics',None))in(Conglongyu,Sisters,Heloumingyue):return owner.document_mechanics.project(combatant)
    from native_dungeon_jiaowang import Jiaowang
    mechanic=getattr(owner,"document_mechanics",None)
    if type(mechanic)is Jiaowang:return mechanic.project(combatant)
    from native_dungeon_shichenzhou import Shichenzhou
    mechanic=getattr(owner,'document_mechanics',None)
    if type(mechanic)is Shichenzhou:return mechanic.project(combatant)
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_baixiaosheng import Baixiaosheng
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_jumorenou import Jumorenou
    from native_dungeon_hewang import Hewang
    from native_dungeon_shilouyun import Shilouyun
    from native_dungeon_yaoshi import Yaoshi
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_mafangling import Mafangling
    from native_dungeon_murongying import Murongying
    from native_dungeon_xiaosiwu import Xiaosiwu
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_bailuzhou import Bailuzhou
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_xiaodaoren import Xiaodaoren
    from native_dungeon_gongsunjian import Gongsunjian
    mechanic=getattr(owner,'document_mechanics',None)
    return mechanic.project(combatant)if isinstance(mechanic,(Chenfeng,Mafangling,Murongying,Xiaosiwu,Jiangshan,Bailuzhou,Tangqingrong,Xiaodaoren,Gongsunjian,Yaoshi,Shilouyun,Hewang,Jumorenou,Baixiaosheng,Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,PuppetXiaosiwu,Mingyuexin,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi))else xinniang_project(owner,combatant)


def accepted(runtime,key,cast):
    from native_dungeon_nightpalace import NightPalace
    if type(runtime.document_mechanics) is NightPalace:return runtime.document_mechanics.accepted(key,cast)
    from native_dungeon_yaoyue import current as yaoyue_current
    yaoyue=yaoyue_current(runtime)
    if yaoyue is not None:return yaoyue.frost.accepted(key,cast)
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_gongsunjian import Gongsunjian
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_murongying import Murongying
    from native_dungeon_jiangshan import Jiangshan
    mechanic=getattr(runtime,'document_mechanics',None)
    return mechanic.accepted(key,cast)if isinstance(mechanic,(Chenfeng,Duyunsong,Murongying,Jiangshan,Tangqingrong,Gongsunjian,Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,PuppetXiaosiwu,Mingyuexin,Yezhiqiu,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi))else []


def hit_committed(runtime, node):
    from native_dungeon_nightpalace import NightPalace
    if type(runtime.document_mechanics) is NightPalace:return runtime.document_mechanics.hit_committed(node)
    from native_dungeon_yaoyue import current as yaoyue_current
    yaoyue = yaoyue_current(runtime)
    if yaoyue is not None and node is yaoyue.boss:
        return yaoyue.hit_committed()
    from native_dungeon_huawuque import current as wuque_current
    wuque = wuque_current(runtime)
    if wuque is not None and node is wuque.boss:
        return wuque.hit_committed()
    from native_dungeon_xingliujian import current as xing_current
    xing = xing_current(runtime)
    if xing is not None:
        return xing.hit_committed()
    from native_dungeon_tengyuan import Tengyuan
    if type(runtime.document_mechanics) is Tengyuan:
        return runtime.document_mechanics.hit_committed(node)
    from native_dungeon_zhaoyunbi import Zhaoyunbi
    if type(runtime.document_mechanics) is Zhaoyunbi:
        return runtime.document_mechanics.hit_committed(node)
    from native_dungeon_jianfeng import Jianfeng
    if node is runtime.boss and type(runtime.document_mechanics) is Jianfeng:
        if node['hp'][0] > 0:
            return runtime.document_mechanics.broken(runtime.clock())
        return runtime.document_mechanics.cleanup()
    return []


def action_committed(runtime):
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_luxiaojia import Luxiaojia
    mechanic=getattr(runtime,'document_mechanics',None)
    return mechanic.action_committed()if isinstance(mechanic,(Luxiaojia,Yezhiqiu))else []


def state(runtime):
    from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
    from native_dungeon_bloodtower_yeer import BloodTowerYeer
    from native_dungeon_bloodtower_zhan import ZhanMengHun
    from native_dungeon_dingqiu import Dingqiu
    from native_dungeon_shewang import Shewang
    from native_dungeon_heiwugong import Heiwugong
    from native_dungeon_nightpalace import NightPalace
    from native_dungeon_kuilei import KuileiArena
    if type(runtime.document_mechanics) in (BloodTowerButterfly, BloodTowerYeer, ZhanMengHun, Dingqiu, Heiwugong, Shewang, NightPalace, KuileiArena):
        return runtime.document_mechanics.snapshot()
    from native_dungeon_xingliujian import current as xing_current
    xing = xing_current(runtime)
    if xing is not None:return xing.snapshot()
    from native_dungeon_wanrentu import WanRenTu
    if type(runtime.document_mechanics) is WanRenTu:
        return runtime.document_mechanics.snapshot()
    from native_dungeon_gaolaoda import GaoLaoda
    from native_dungeon_lvxiangchuan import LvXiangChuan
    if type(runtime.document_mechanics) in (GaoLaoda, LvXiangChuan):
        return runtime.document_mechanics.snapshot()
    from native_dungeon_zhangjing import current as zhang_current
    zhang = zhang_current(runtime)
    if zhang is not None:return zhang.snapshot()
    from native_dungeon_weiwuya import current as wei_current
    wei = wei_current(runtime)
    if wei is not None:return wei.snapshot()
    from native_dungeon_yaoyue import current as yaoyue_current
    yaoyue = yaoyue_current(runtime)
    if yaoyue is not None:return yaoyue.snapshot()
    from native_dungeon_tujiaojiao import current as tu_current
    tu = tu_current(runtime)
    if tu is not None:return tu.snapshot()
    from native_dungeon_jiangxiaoyu import current as jiang_current
    jiang = jiang_current(runtime)
    if jiang is not None:return jiang.snapshot()
    from native_dungeon_yannantian import current as yan_current
    yan = yan_current(runtime)
    if yan is not None:return yan.snapshot()
    from native_dungeon_wanchunliu import current as wan_current
    wan = wan_current(runtime)
    if wan is not None:return wan.snapshot()
    from native_dungeon_liqinglian import current as li_current
    li = li_current(runtime)
    if li is not None:return li.snapshot()
    from native_dungeon_zhuque import current as zhu_current
    zhu = zhu_current(runtime)
    if zhu is not None:return zhu.snapshot()
    from native_dungeon_gongsunling import current as gsl_current
    gsl = gsl_current(runtime)
    if gsl is not None:return gsl.snapshot()
    from native_dungeon_suyelai import current as su_current
    su = su_current(runtime)
    if su is not None:return su.snapshot()
    from native_dungeon_rongsuwen import current as rong_current
    rong = rong_current(runtime)
    if rong is not None:return rong.snapshot()
    from native_dungeon_conglongxuan import current as clx_current
    clx = clx_current(runtime)
    if clx is not None:return clx.snapshot()
    from native_dungeon_huamanlou import current as hua_current
    hua = hua_current(runtime)
    if hua is not None:return hua.snapshot()
    from native_dungeon_ximen import current as ximen_current
    ximen = ximen_current(runtime)
    if ximen is not None:return ximen.snapshot()
    from native_dungeon_luxiaofeng import current as lu_current
    lu = lu_current(runtime)
    if lu is not None:return lu.snapshot()
    from native_dungeon_xuanjia import current as xuanjia_current
    xuan = xuanjia_current(runtime)
    if xuan is not None:return xuan.snapshot()
    from native_dungeon_xuezi import current as xuezi_current
    xuezi = xuezi_current(runtime)
    if xuezi is not None:return xuezi.snapshot()
    from native_dungeon_peidaoshi import current as pei_current
    pei = pei_current(runtime)
    if pei is not None:return pei.snapshot()
    from native_dungeon_xuewumei import current as xue_current
    xue = xue_current(runtime)
    if xue is not None:return xue.snapshot()
    from native_dungeon_juezhi import JuezhiPuppets
    if type(runtime.document_mechanics)is JuezhiPuppets:return runtime.document_mechanics.snapshot()
    from native_dungeon_xianhe import Xianhe
    if type(runtime.document_mechanics) is Xianhe:
        return runtime.document_mechanics.snapshot()
    from native_haochuzi_shared import current as shared_food
    food = shared_food(runtime)
    if food is not None:return food.snapshot(runtime.shared_npc)
    from native_miaotianwang_shared import current
    shared_miao = current(runtime)
    if shared_miao is not None:return shared_miao.snapshot(runtime.shared_npc)
    from native_dungeon_miaotianwang import MiaoTianwang
    if type(runtime.document_mechanics) is MiaoTianwang:
        return runtime.document_mechanics.snapshot()
    from native_dungeon_haochuzi import Haochuzi
    if type(runtime.document_mechanics) is Haochuzi:
        return runtime.document_mechanics.snapshot()
    from native_azhu_party_receiver import Receiver
    if type(runtime.document_mechanics)is Receiver:
        from native_azhu_party_gold import public
        return public(runtime.document_mechanics)
    from native_dungeon_leizang import Leizang
    if type(runtime.document_mechanics) is Leizang:
        return runtime.document_mechanics.snapshot()
    from native_dungeon_tengyuan import Tengyuan
    if type(runtime.document_mechanics) is Tengyuan:
        return runtime.document_mechanics.state()
    from native_dungeon_azhu import Azhu
    if type(runtime.document_mechanics)is Azhu:
        from native_dungeon_azhu_portal import public
        return public(runtime.document_mechanics)
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(runtime.document_mechanics)in(Conglongyu,Sisters,Heloumingyue):return runtime.document_mechanics.snapshot()
    from native_dungeon_jiaowang import Jiaowang
    if type(runtime.document_mechanics)is Jiaowang:return runtime.document_mechanics.state()
    from native_dungeon_shichenzhou import Shichenzhou
    if type(runtime.document_mechanics)is Shichenzhou:return runtime.document_mechanics.state()
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_baixiaosheng import Baixiaosheng
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_jumorenou import Jumorenou
    from native_dungeon_hewang import Hewang
    from native_dungeon_shilouyun import Shilouyun
    from native_dungeon_yaoshi import Yaoshi
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_mafangling import Mafangling
    from native_dungeon_murongying import Murongying
    from native_dungeon_xiaosiwu import Xiaosiwu
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_bailuzhou import Bailuzhou
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_xiaodaoren import Xiaodaoren
    from native_dungeon_gongsunjian import Gongsunjian
    mechanic=getattr(runtime,'document_mechanics',None)
    return mechanic.state()if isinstance(mechanic,(Chenfeng,Duyunsong,Mafangling,Murongying,Xiaosiwu,Jiangshan,Bailuzhou,Tangqingrong,Xiaodaoren,Gongsunjian,Yaoshi,Shilouyun,Hewang,Jumorenou,Baixiaosheng,Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,PuppetXiaosiwu,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi))else None


def interact(runtime,command):
    from native_dungeon_haochuzi import Haochuzi
    from native_dungeon_heiwugong import Heiwugong
    from native_dungeon_nightpalace import NightPalace
    from native_dungeon_kuilei import KuileiArena
    if type(runtime.document_mechanics) in (Haochuzi, Heiwugong, NightPalace, KuileiArena):
        return runtime.document_mechanics.interact(command)
    from native_dungeon_leizang import Leizang
    if type(runtime.document_mechanics) is Leizang:
        return runtime.document_mechanics.interact(
            command['operation'], command['mechanic_token'],
            command['mechanic_round'], command['command_id'])
    from native_dungeon_tengyuan import Tengyuan
    if type(runtime.document_mechanics) is Tengyuan:
        return runtime.document_mechanics.interact(command['operation'],command['mechanic_token'],
            command['mechanic_round'],command['command_id'])
    from native_dungeon_azhu import Azhu
    from native_azhu_party_receiver import Receiver
    if type(runtime.document_mechanics)in(Azhu,Receiver):return runtime.azhu_interact(command)
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(runtime.document_mechanics)is Sisters:return runtime.document_mechanics.interact(command['operation'],command['mechanic_token'],command['mechanic_round'],command['command_id'])
    if type(runtime.document_mechanics)is Heloumingyue:return runtime.document_mechanics.interact(command['operation'],command['mechanic_token'],command['mechanic_round'],command['command_id'])
    from native_dungeon_jiaowang import Jiaowang
    if type(runtime.document_mechanics)is Jiaowang:return runtime.document_mechanics.interact(command["operation"],command["mechanic_token"],command["mechanic_round"],command["command_id"])
    from native_dungeon_shichenzhou import Shichenzhou
    if type(runtime.document_mechanics)is Shichenzhou:
        return runtime.document_mechanics.interact(command['operation'],command['mechanic_token'],command['mechanic_round'],command['command_id'])
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_baixiaosheng import Baixiaosheng
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_jumorenou import Jumorenou
    from native_dungeon_hewang import Hewang
    from native_dungeon_shilouyun import Shilouyun
    from native_dungeon_yaoshi import Yaoshi
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_mafangling import Mafangling
    from native_dungeon_murongying import Murongying
    from native_dungeon_xiaosiwu import Xiaosiwu
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_bailuzhou import Bailuzhou
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_xiaodaoren import Xiaodaoren
    from native_dungeon_gongsunjian import Gongsunjian
    mechanic=runtime.document_mechanics
    if not isinstance(mechanic,(Chenfeng,Duyunsong,Mafangling,Murongying,Xiaosiwu,Jiangshan,Bailuzhou,Tangqingrong,Xiaodaoren,Gongsunjian,Yaoshi,Shilouyun,Hewang,Jumorenou,Baixiaosheng,Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,PuppetXiaosiwu,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi)):raise ValueError('当前没有可交互的话本机关')
    return mechanic.interact(command['operation'],command['mechanic_token'],command['mechanic_round'],command['command_id'])


def pace(runtime):
    from native_dungeon_cangwu import Chenfeng
    mechanic=runtime.document_mechanics
    if isinstance(mechanic,Chenfeng)and mechanic.active()and runtime.clock()<mechanic.drunk_until:
        return .5
    return 1.


def attack_pace(runtime):
    b=runtime.boss
    if(runtime.context['map_id'] in (11512,11520) and b['row']['boss_id']==3
        and 0<b['hp'][0]*100<=b['hp'][1]*20):
        # m0713：20%进入怒斩；资料未给倍率，离线将出招等待减半。
        return 2.
    return pace(runtime)


def holding(runtime):
    from native_dungeon_xingliujian import current as xing_current
    xing = xing_current(runtime)
    if xing is not None:
        return (xing.shadow.live is not None or xing.assassin.live is not None
                or xing.meteor.warning is not None or xing.meteor.raining or xing.weak()
                or xing.finale.active() and xing.meteor.query is not None)
    from native_dungeon_yaoyue import current as yaoyue_current
    yaoyue = yaoyue_current(runtime)
    if yaoyue is not None:return yaoyue.frost.blast is not None or yaoyue.link.holding()
    from native_dungeon_huawuque import current as wuque_current
    wuque = wuque_current(runtime)
    if wuque is not None:return wuque.holding()
    from native_dungeon_zhangjing import current as zhang_current
    zhang = zhang_current(runtime)
    if zhang is not None:return True
    from native_dungeon_tujiaojiao import current as tu_current
    tu = tu_current(runtime)
    if tu is not None:return True
    from native_dungeon_jiangxiaoyu import current as jiang_current
    jiang = jiang_current(runtime)
    if jiang is not None:return True
    from native_dungeon_yannantian import current as yan_current
    yan = yan_current(runtime)
    if yan is not None:return True
    from native_dungeon_wanchunliu import current as wan_current
    wan = wan_current(runtime)
    if wan is not None:return True
    from native_dungeon_liqinglian import current as li_current
    li = li_current(runtime)
    if li is not None:return True
    from native_dungeon_zhuque import current as zhu_current
    zhu = zhu_current(runtime)
    if zhu is not None:return True
    from native_dungeon_gongsunling import current as gsl_current
    gsl = gsl_current(runtime)
    if gsl is not None:return gsl.holding()
    from native_dungeon_suyelai import current as su_current
    su = su_current(runtime)
    if su is not None:return True
    from native_dungeon_rongsuwen import current as rong_current
    rong = rong_current(runtime)
    if rong is not None:return True
    from native_dungeon_conglongxuan import current as clx_current
    clx = clx_current(runtime)
    if clx is not None:return True
    from native_dungeon_huamanlou import current as hua_current
    hua = hua_current(runtime)
    if hua is not None:return True
    from native_dungeon_ximen import current as ximen_current
    ximen = ximen_current(runtime)
    if ximen is not None:return True
    from native_dungeon_luxiaofeng import current as lu_current
    lu = lu_current(runtime)
    if lu is not None:return True
    from native_dungeon_xuanjia import current as xuanjia_current
    xuan = xuanjia_current(runtime)
    if xuan is not None:return True
    from native_dungeon_xuezi import current as xuezi_current
    xuezi = xuezi_current(runtime)
    if xuezi is not None:return True
    from native_dungeon_peidaoshi import current as pei_current
    pei = pei_current(runtime)
    if pei is not None:return True
    from native_dungeon_xuewumei import current as xue_current
    if xue_current(runtime) is not None:return True
    from native_dungeon_juezhi import JuezhiPuppets
    if type(runtime.document_mechanics)is JuezhiPuppets:return True
    from native_dungeon_xianhe import Xianhe
    if type(runtime.document_mechanics) is Xianhe:
        return runtime.document_mechanics.holding()
    from native_dungeon_shenwumen_bamen import ShenwumenBamen
    if type(runtime.document_mechanics)is ShenwumenBamen:
        return runtime.document_mechanics.holding()
    from native_dungeon_tengyuan import Tengyuan
    if type(runtime.document_mechanics) is Tengyuan:
        return runtime.document_mechanics.holding()
    from native_dungeon_zongjing import Zongjing
    if type(runtime.document_mechanics) is Zongjing:
        return runtime.document_mechanics.holding()
    from native_dungeon_zhaoyunbi import Zhaoyunbi
    if type(runtime.document_mechanics) is Zhaoyunbi:
        return runtime.document_mechanics.holding()
    from native_dungeon_jianfeng import Jianfeng
    if type(runtime.document_mechanics) is Jianfeng:
        return runtime.document_mechanics.mode != 'idle'
    from native_dungeon_shewang import Shewang
    if type(runtime.document_mechanics)is Shewang:
        return runtime.document_mechanics.umbrella_pending is not None or runtime.document_mechanics.rain is not None
    from native_dungeon_heart_sword import HeartSword
    if type(runtime.document_mechanics)is HeartSword:return runtime.document_mechanics.mode!='boss'
    from native_dungeon_azhu import Azhu
    if type(runtime.document_mechanics)is Azhu:return not runtime.document_mechanics.ready
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(runtime.document_mechanics)in(Conglongyu,Sisters,Heloumingyue):return True
    from native_dungeon_jiaowang import Jiaowang
    if type(runtime.document_mechanics)is Jiaowang:return True
    from native_dungeon_shichenzhou import Shichenzhou
    if type(runtime.document_mechanics)is Shichenzhou:return True
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_baixiaosheng import Baixiaosheng
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_jumorenou import Jumorenou
    from native_dungeon_hewang import Hewang
    from native_dungeon_shilouyun import Shilouyun
    from native_dungeon_yaoshi import Yaoshi
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_mafangling import Mafangling
    from native_dungeon_murongying import Murongying
    from native_dungeon_xiaosiwu import Xiaosiwu
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_bailuzhou import Bailuzhou
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_xiaodaoren import Xiaodaoren
    from native_dungeon_gongsunjian import Gongsunjian
    mechanic=runtime.document_mechanics
    if isinstance(mechanic,(PuppetXiaosiwu,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi)):return True
    if isinstance(mechanic,Yeer):return mechanic.mode!='idle'or mechanic.magnetic_due is not None
    if isinstance(mechanic,Chunyumodi):return mechanic.mode!='idle'
    if isinstance(mechanic,Luxiaojia):return mechanic.weak
    if isinstance(mechanic,(Lanfengyue,Anuan)):return mechanic.mode!='idle'
    if isinstance(mechanic,Qinmo):return True
    if isinstance(mechanic,Baixiaosheng):return bool(mechanic.effects)or runtime.clock()<mechanic.weak_until
    if isinstance(mechanic,Jumorenou):return mechanic.mode!='idle'or runtime.clock()<mechanic.weak_until
    if isinstance(mechanic,Hewang):return mechanic.mode!='idle'
    if isinstance(mechanic,Shilouyun):return mechanic.mode!='idle'or mechanic.pause_until is not None and not mechanic.pause_done
    if isinstance(mechanic,Yaoshi):return mechanic.mode!='idle'or runtime.clock()<mechanic.weak_until
    if isinstance(mechanic,Gongsunjian):return mechanic.mode!='idle'
    if isinstance(mechanic,Xiaodaoren):return mechanic.mode!='idle'
    if isinstance(mechanic,Tangqingrong):return bool(mechanic.mark_due)or mechanic.mode!='idle'
    if isinstance(mechanic,Bailuzhou):return mechanic.mode!='idle'
    if isinstance(mechanic,Jiangshan):return mechanic.mode!='idle'or runtime.clock()<mechanic.weak_until
    if isinstance(mechanic,Xiaosiwu):return not mechanic.trial_done
    if isinstance(mechanic,Murongying):return mechanic.mode!='idle'or mechanic.channel is not None
    if isinstance(mechanic,Mafangling):return mechanic.started is not None and mechanic.mode!='idle'
    if isinstance(mechanic,Duyunsong):return mechanic.started is not None and mechanic.mode not in('wait','burn')
    return isinstance(mechanic,Chenfeng)and bool(mechanic.stomp_due)


def failed(owner):
    from native_dungeon_xianhe import Xianhe
    if type(getattr(owner, 'document_mechanics', None)) is Xianhe:
        return owner.document_mechanics.failed
    from native_dungeon_leizang import Leizang
    if type(getattr(owner, 'document_mechanics', None)) is Leizang:
        return owner.document_mechanics.failed
    from native_dungeon_azhu import Azhu
    if type(getattr(owner,'document_mechanics',None))is Azhu:
        return owner.document_mechanics.ready and owner.document_mechanics.state['reason']=='player-death'
    from native_dungeon_jiaowang import Jiaowang
    mechanic=getattr(owner,"document_mechanics",None)
    if type(mechanic)is Jiaowang:return mechanic.failed
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_tangqingrong import Tangqingrong
    from native_dungeon_xiaodaoren import Xiaodaoren
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_murongying import Murongying
    from native_dungeon_xiaosiwu import Xiaosiwu
    mechanic=getattr(owner,'document_mechanics',None)
    return isinstance(mechanic,(Duyunsong,Murongying,Xiaosiwu,Tangqingrong,Xiaodaoren,Qinmo,Lanfengyue,Anuan,Yeer,PuppetXiaosiwu,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin))and mechanic.failed


def preserve_after_death(owner):
    from native_dungeon_murongying import Murongying
    mechanic=owner.document_mechanics
    return isinstance(mechanic,Murongying)and mechanic.preserve_after_holder_death


def event_phase(runtime):
    from native_dungeon_azhu import Azhu
    if type(runtime.document_mechanics)is Azhu:return 0
    from native_dungeon_heloumingyue import Heloumingyue
    if type(runtime.document_mechanics)is Heloumingyue:return runtime.document_mechanics.phase-1
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    if type(runtime.document_mechanics)in(Conglongyu,Sisters):return runtime.document_mechanics.phase
    from native_dungeon_jiaowang import Jiaowang
    if type(runtime.document_mechanics)is Jiaowang:return runtime.document_mechanics.phase
    from native_dungeon_shichenzhou import Shichenzhou
    if type(runtime.document_mechanics)is Shichenzhou:return runtime.document_mechanics.phase
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_baixiaosheng import Baixiaosheng
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_anuan import Anuan
    from native_dungeon_hanyingying import Hanyingying
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_yeer import Yeer
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_jumorenou import Jumorenou
    from native_dungeon_hewang import Hewang
    from native_dungeon_shilouyun import Shilouyun
    from native_dungeon_yaoshi import Yaoshi
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_xiaosiwu import Xiaosiwu
    mechanic=runtime.document_mechanics
    if isinstance(mechanic,(Qinmo,Lanfengyue,Anuan,Hanyingying,Luxiaojia,Chunyumodi,Yeer,PuppetXiaosiwu,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Jiuchi)):return mechanic.phase
    if isinstance(mechanic,Baixiaosheng):return mechanic.phase
    if isinstance(mechanic,Jumorenou):return mechanic.phase
    if isinstance(mechanic,Hewang):return mechanic.phase
    if isinstance(mechanic,Shilouyun):return mechanic.phase
    if isinstance(mechanic,Yaoshi):return mechanic.phase
    if isinstance(mechanic,Xiaosiwu):return mechanic.phase
    return int(mechanic.element=='ice')if isinstance(mechanic,Duyunsong)else None
