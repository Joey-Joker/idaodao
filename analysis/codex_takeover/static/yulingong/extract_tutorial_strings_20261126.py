import hashlib
import json
import re
from pathlib import Path

SOURCE = Path("D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin")
BASE = Path(__file__).resolve().parent
START, END = 1657100000, 1657450000
with SOURCE.open("rb") as stream:
    stream.seek(START)
    data = stream.read(END - START)

rows = []
for match in re.finditer(rb'<mItems\s+key="([^"]+)"\s+Value="(.*?)"\s*/>', data, re.S):
    key = match[1].decode("utf8")
    if "YLG_ILLUSTATE" not in key and "STR_YLG_DETAIL_QUALITY_COlOR_" not in key:
        continue
    rows.append(dict(key=key, value=match[2].decode("utf8"),
                     source_offset=START + match.start(), source_size=len(match[0]),
                     source_sha256=hashlib.sha256(match[0]).hexdigest()))

result = dict(source=str(SOURCE), scope=[START, END],
              scope_sha256=hashlib.sha256(data).hexdigest(), rows=rows)
output = BASE / "tutorial_strings_20261126.json"
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(f"{len(rows)} rows -> {output}")
for row in rows:
    print(row["key"], row["value"], sep="\n")
