"""Live-mode max-rank career skill projection from SFC SkillLogical*.bin.

Offline career profiles store rank-1 skill roots (level=1) so every combat
mechanic, combo, knack, cooldown and visual table remains bound to the audited
rank-1 definitions. In live mode (TD_FAST_MOVEMENT=1), 0x187 projects all 88
multi-rank principal career skills across careers 0-10 at their official max
rank from TableBin.sfc (careers 11-13 are single-rank in SkillLogical*.bin),
and incoming 0x172 casts for those max-rank IDs normalize seamlessly back to
their rank-1 root before gameplay routing.
"""
import os
from skill_protocol import SkillEntry

# Extracted directly from SFC/TableBin.sfc Cache\Data\Table\SkillLogical\MenPai\SkillLogical*.bin
# Verified per row: m_nLevelGroup == rank1_id, m_nCastGroupID == max_skill_id, not a subskill.
CAREER_MAX_RANK = {
    # C0 真武 (SkillLogicalZW)
    18101001: (10, 18101010),  # 三连击·道法天地
    18102001: (10, 18102010),  # 断招·驱影
    18103001: (6, 18103006),   # 五连击·微明生灭
    18105001: (6, 18105006),   # 饮血·道生一剑
    18106001: (2, 18106002),   # 解控·离渊
    18108001: (4, 18108004),   # 剑气·和光同尘
    18112101: (5, 18112105),   # 蓄劲·归玄
    18114001: (5, 18114005),   # 追空·无迹
    # C1 太白 (SkillLogicalHS)
    16101001: (5, 16101005),   # 天峰五云剑
    16102001: (2, 16102002),   # 无痕剑意
    16103001: (3, 16103003),   # 苍龙出水
    16105001: (8, 16105008),   # 云台三落
    16106001: (4, 16106004),   # 飞燕逐月
    16107001: (5, 16107005),   # 风雷一剑
    16108001: (6, 16108006),   # 回风落雁
    16109001: (2, 16109002),   # 破穴指诀
    16113001: (4, 16113004),   # 雨落云飞
    # C2 神威 (SkillLogicalBD)
    15301001: (5, 15301005),   # 云龙五现
    15303001: (6, 15303006),   # 断龙枪
    15304001: (4, 15304004),   # 疾风枪
    15305001: (2, 15305002),   # 猛虎破
    15306001: (8, 15306008),   # 伏龙枪
    15308001: (4, 15308004),   # 贯甲箭
    15309001: (3, 15309003),   # 狂龙震
    15310001: (2, 15310002),   # 无敌无我
    15314001: (5, 15314005),   # 烈风枪
    # C3 丐帮 (SkillLogicalGB)
    13101001: (5, 13101005),   # 龙吟三破
    13102101: (5, 13102105),   # 劈山诀
    13106001: (2, 13106002),   # 倒提壶
    13108001: (4, 13108004),   # 怒扫乾坤
    13112001: (4, 13112004),   # 江湖醉
    13115001: (3, 13115003),   # 百裂脚
    13117001: (2, 13117002),   # 追风踢
    13118001: (8, 13118008),   # 奔雷拳
    13121001: (6, 13121006),   # 满力龙吟 / 醉饮江河系
    # C4 唐门 (SkillLogicalTM)
    14101001: (5, 14101005),   # 星雨飞花
    14103001: (4, 14103004),   # 暴雨梨花
    14110001: (5, 14110005),   # 千魂裂
    14111001: (2, 14111101),   # 自替身
    14113001: (4, 14113004),   # 爆天星
    14114001: (5, 14114401),   # 风花饮月
    14119001: (6, 14119006),   # 乳燕归巢
    14122001: (3, 14122003),   # 千机扫
    # C5 五毒 (SkillLogicalWD)
    17100001: (8, 17100008),   # 十字望月
    17101001: (8, 17101008),   # 爆魂诀
    17102001: (8, 17102008),   # 凤凰决杀
    17103001: (2, 17103002),   # 蝙蝠掠夜
    17104001: (4, 17104004),   # 飞雀夺怀
    17105001: (10, 17105010),  # 黑雾刀法
    17106001: (8, 17106008),   # 灵蛇刺骨
    17121901: (5, 17121905),   # 狂蜂追命
    17131101: (10, 17131110),  # 索命诀
    # C6 少林 (SkillLogicalSL)
    11001001: (8, 11001008),   # 三昧般若
    11003101: (5, 11003105),   # 一念菩提
    11007001: (4, 11007004),   # 金刚破障
    11008005: (4, 11008008),   # 寂灭尘劫
    11009001: (4, 11009004),   # 罗汉伏魔
    11012000: (5, 11012004),   # 如来渡厄
    # C7 天香 (SkillLogicalTX)
    12101001: (5, 12101005),   # 素手回春
    12102001: (5, 12102005),   # 春风伞
    12104001: (5, 12104005),   # 绝命伞
    12107001: (5, 12107005),   # 琴心三叠
    12108001: (4, 12108004),   # 伞舞旋
    12110001: (5, 12110005),   # 芳华一瞬
    12112001: (8, 12112008),   # 寒林疏芳
    12114001: (4, 12114004),   # 香意痕
    12116001: (5, 12116005),   # 清心悬玉
    12117001: (5, 12117005),   # 韶音曼咏
    12120001: (5, 12120005),   # 沐雨含光
    # C8 神刀 (SkillLogicalSD)
    19101001: (5, 19101005),   # 斩血海
    19104001: (5, 19104005),   # 笑红尘
    19107001: (8, 19107008),   # 浪子三唱
    19108001: (4, 19108004),   # 狂风刀
    19120001: (4, 19120004),   # 断中流
    19130001: (2, 19130002),   # 天地风火
    19170201: (4, 19170204),   # 鹰击长空
    19190001: (2, 19190002),   # 回锋斩
    # C9 移花 (SkillLogicalYH)
    20001001: (4, 20001004),   # 五韵昭华
    20002001: (4, 20002004),   # 花杀一念
    20003001: (4, 20003004),   # 大音希声
    20005001: (4, 20005004),   # 裁玉三问
    20007001: (4, 20007004),   # 漱玉诀
    # C10 从龙 (SkillLogicalCL)
    11112000: (5, 11112004),   # 麒麟战破
    11115001: (4, 11115004),   # 朱雀斩
    11119001: (6, 11119006),   # 霸下斩
    11121001: (4, 11121004),   # 裂蒲牢
    11124001: (4, 11124004),   # 镇饕餮
    11126001: (6, 11126006),   # 封狼斩
}

MAX_TO_ROOT = {max_sid: root for root, (_lv, max_sid) in CAREER_MAX_RANK.items()}


def live_enabled():
    return os.environ.get('TD_FAST_MOVEMENT') == '1'


def upgrade_entries(entries):
    entries = list(entries)
    if not live_enabled():
        return entries
    out = []
    for e in entries:
        info = CAREER_MAX_RANK.get(e.skill_id)
        if info is not None and e.group_id == e.skill_id and e.level == 1:
            max_lv, max_sid = info
            out.append(SkillEntry(e.group_id, max_lv, max_sid, e.type))
        else:
            out.append(e)
    return out


def normalize_cast_frame(inner, known_spells=None):
    """Map an incoming 0x172 max-rank spell_id to its rank-1 root in live mode."""
    if not live_enabled() or len(inner) < 39:
        sid = int.from_bytes(inner[32:36], 'big') if len(inner) >= 36 else 0
        return inner, sid, sid
    raw_spell = int.from_bytes(inner[32:36], 'big')
    root = MAX_TO_ROOT.get(raw_spell)
    if root is None or (known_spells is not None and root not in known_spells):
        return inner, raw_spell, raw_spell
    return inner[:32] + root.to_bytes(4, 'big') + inner[36:], raw_spell, root


def remap_failure_packets(packets, root_spell, raw_spell):
    """Rewrite 0x17d failure spell_id back to the client's requested max-rank ID."""
    if raw_spell == root_spell or not packets:
        return packets
    root_bytes = root_spell.to_bytes(4, 'big')
    raw_bytes = raw_spell.to_bytes(4, 'big')
    out = []
    for p in packets:
        if (isinstance(p, (bytes, bytearray)) and len(p) == 22
                and int.from_bytes(p[4:8], 'big') == 0x17d and p[12:16] == root_bytes):
            out.append(bytes(p[:12]) + raw_bytes + bytes(p[16:]))
        else:
            out.append(p)
    return out
