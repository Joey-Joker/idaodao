"""核对原师妹技能组的品质、类型及其等级关联。"""
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent)]
from child_skill_progression import rules
import current_listen_static as native


def extract():
    source = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    offset = 1655192779
    with source.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(32768)
    data = data[:data.index(b'</NewObj>') + len(b'</NewObj>')]
    assert data.startswith(b'<NewObj ObjName="Data.Table.Child.ChildSkillGroupTable"')
    groups = {}
    for row in re.findall(rb'<mSkillGroups [^>]+/>', data):
        fields = {key.decode(): value.decode('utf8')
                  for key, value in re.findall(rb'([A-Za-z0-9_]+)="([^"]*)"', row)}
        group = int(fields['mShiMeiSkillLvGroupID'])
        groups[group] = dict(name=fields['mSkillName'], quality=fields['mQuality'],
                             type=fields['mSkillType'])
    ranks = rules()[0]
    assert {row[1] for row in ranks.values()} <= groups.keys()
    with source.open('rb') as stream:
        stream.seek(17096330)
        skill_data = stream.read(1276766)
    assert hashlib.sha256(skill_data).hexdigest() == '280c327ea7c8da6c473fde4805a71e235a662d0897c2d9bd7eb38710bfc28530'
    checked = set()
    for row in re.findall(rb'<mSkills [^>]+>', skill_data):
        fields = {key.decode(): value for key, value in re.findall(rb'([A-Za-z0-9_]+)="([^"]*)"', row)}
        if 'mShiMeiSkillID' not in fields:
            continue
        skill, group, level = (int(fields[name]) for name in
                              ('mShiMeiSkillID', 'mShiMeiSkillLvGroupID', 'mShiMeiSkillLv'))
        assert ranks[skill][1] == group and skill - group + 1 == level
        checked.add(skill)
    assert checked == ranks.keys()
    document = dict(schema='original-child-skill-conditions-v1',
                    source=dict(path=str(source.relative_to(ROOT)), offset=offset,
                                bytes=len(data), sha256=hashlib.sha256(data).hexdigest()),
                    groups=groups)
    (HERE / 'child_skill_groups.json').write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    targets = {0x521b638, 0x521b658, 0x521b5f8, 0x521b5b8, 0x521b5d8}
    with (HERE / 'child_skill_enum_checks.txt').open('w', encoding='utf8') as output:
        with redirect_stdout(output):
            for region in native.MAP['regions']:
                data = native.DUMP[region['off']:region['off'] + region['size']]
                for match in re.finditer(rb'(?=[HL].{6})', data, re.DOTALL):
                    position = match.start()
                    if data[position + 1] != 0x8d or data[position + 2] not in (5,13,21,29,37,45,53,61):
                        continue
                    address = region['va'] + position
                    target = address + 7 + struct.unpack_from('<i', data, position + 3)[0]
                    if target in targets:
                        native.dis(address, 0x26)
    print(len(groups), Counter(row['type'] for row in groups.values()),
          Counter(row['quality'] for row in groups.values()))


if __name__ == '__main__':
    extract()
