"""原始 RankCfgTable 属性目录；字段值保持资源中的字符串。"""
from functools import cache
from pathlib import Path
from xml.etree import ElementTree

SOURCE = Path(__file__).with_name('static') / 'ranking/RankCfgTable.xml'


@cache
def catalog():
    raw = SOURCE.read_bytes().replace(b'[XlsProp]', b'XlsProp')
    root = ElementTree.fromstring(raw)
    return {int(row.attrib['iRankType']): row.attrib
            for row in root.findall('RankCfgTable/m_Items/m_Items')}
