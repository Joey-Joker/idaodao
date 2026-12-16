"""Extract specifically named clear tables from the existing decompressed stream.
No client execution, archive writes, or full-stream XML parsing.
"""
from pathlib import Path
import hashlib
import json
import mmap
import re
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
TAGS = ['SkillExplainCfgClientTable', 'SkillSkinSkillTable', 'SkillSkinCareerTable',
        'ZhuanzhiEquipTable', 'HelpItemTable', 'SkillItemCDTable', 'ItemTransferTable',
        'ClientSkillCmdTable', 'SkillSlotPositionTable']


def extract_at(mm, hit):
    start = max(mm.rfind(b'<NewObj', max(0, hit-4096), hit+1),
                mm.rfind(b'<[NewObj]', max(0, hit-4096), hit+1))
    if start < 0:
        raise ValueError('No bounded object start')
    depth = 0
    window = mm[start:min(len(mm), start+32_000_000)]
    for match in re.finditer(rb'<(?:\[NewObj\]|NewObj)\b|<\[NewObj\]|</(?:\[NewObj\]|NewObj)>', window):
        if match.group().startswith(b'</'):
            depth -= 1
            if depth == 0:
                return start, window[:match.end()]
        else:
            depth += 1
    raise ValueError('No bounded object end')


def main():
    sources = json.loads((OUT/'sources.json').read_text(encoding='utf-8')) if (OUT/'sources.json').exists() else []
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for tag in TAGS:
            position = 0
            count = 0
            while count < 10:
                hit = mm.find(('<'+tag+'>').encode(), position)
                if hit < 0:
                    break
                position = hit+len(tag)+2
                start, raw = extract_at(mm, hit)
                name = tag+'_'+str(count)
                dest = OUT/(name+'.xml')
                dest.write_bytes(raw)
                evidence = dict(label=name,source=str(SOURCE),offset=start,length=len(raw),
                                sha256=hashlib.sha256(raw).hexdigest(),file=str(dest))
                try:
                    fixed = re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw)
                    root = ET.fromstring(fixed)
                    rows = [dict(tag=node.tag,**node.attrib) for node in root.iter()
                            if len(set(node.attrib)-{'IsStaticArray','ArrayCount','XlsProp'})>1]
                    (OUT/(name+'_rows.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
                    evidence['rows'] = len(rows)
                except Exception as error:
                    evidence['parse_error'] = str(error)
                sources = [item for item in sources if item['label']!=name]
                sources.append(evidence)
                print(name,len(raw),evidence.get('rows'),evidence.get('parse_error',''))
                count += 1
    (OUT/'sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
