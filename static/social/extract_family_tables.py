"""从现有客户端解压流提取 FamilyTable 原始对象和创建配置。"""
import json
import mmap
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
OUT = Path(__file__).resolve().parent
rows = []
with SOURCE.open('rb') as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
    offset = 0
    while True:
        offset = data.find(b'<FamilyTable>', offset)
        if offset < 0:
            break
        start = max(data.rfind(b'<NewObj', 0, offset), data.rfind(b'<[NewObj]', 0, offset))
        table_end = data.find(b'</FamilyTable>', offset) + len(b'</FamilyTable>')
        closing = b'</[NewObj]>' if data[start:start + 9] == b'<[NewObj]' else b'</NewObj>'
        end = data.find(closing, table_end) + len(closing)
        raw = data[start:end]
        name = re.search(rb'ObjName="([^"]+)"', raw[:200]).group(1).decode('utf-8')
        filename = f'family_table_{len(rows):02d}.xml'
        (OUT / filename).write_bytes(raw)
        configs = []
        for match in re.finditer(rb'<m_Familys\s[^>]+>', raw):
            if b'nCreateCostMoney=' in match.group(0):
                fields = re.findall(rb'([A-Za-z_][A-Za-z0-9_]*)="([^"]*)"', match.group(0))
                configs.append({key.decode('utf-8'): value.decode('utf-8') for key, value in fields})
        rows.append(dict(offset=start, name=name, file=filename, configs=configs))
        offset = end
(OUT / 'family_table_index.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(rows, ensure_ascii=False, indent=2))
