"""帮派每日维护和升级使用的原等级表。"""
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from pathlib import Path
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class Level:
    upgrade_exp: int
    upgrade_money: int
    maintenance_money: int
    maintenance_loss: int
    active_exp: int
    jade: int
    building_exp: int
    tech_exp: int
    parallel_tech: int
    parallel_buildings: int
    commission_limit: int
    health_increase: Fraction
    health_decrease: Fraction


@cache
def levels():
    path = Path(__file__).parent / 'static/social/family_level_table.xml'
    root = ET.fromstring(path.read_text(encoding='utf-8').replace('[XlsProp]', 'XlsProp'))
    fields = ('nUpgradeExp', 'nUpgradeMoney', 'nMaintainCostMoney', 'nMaintainCostExp',
              'nMaintainGetExp', 'nMaintainGetJade', 'nMaintainGetBuildingExp', 'nMaintainGetTechExp',
              'nTechStudyingMax', 'nBuildParallelNum', 'nQuestNum')
    return {int(row.attrib['nFamilyLevel']): Level(*(int(row.attrib[name]) for name in fields),
            Fraction(row.attrib['fHealthIncRatio']), Fraction(row.attrib['fHealthDecRatio']))
            for row in root.findall('./FamilyLevelTable/m_FamilyLevelInfos/m_FamilyLevelInfos')}


def initial():
    return dict(day=0, member_spent=0, building_exp=0, tech_exp=0, last_health=0)


def debit(social, amount):
    owned = social['owned_family']
    direct = min(owned['money'], amount)
    owned['money'] -= direct
    social['family_economy']['member_spent'] += amount - direct


def refund(social, amount):
    economy = social['family_economy']
    member_refund = min(economy['member_spent'], amount)
    economy['member_spent'] -= member_refund
    social['owned_family']['money'] += amount - member_refund
