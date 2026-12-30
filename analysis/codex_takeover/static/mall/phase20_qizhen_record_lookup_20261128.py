from datetime import datetime
import hashlib
import json
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / "protect/out/client_text_nr2.bin"
MAP = DUMP.with_suffix(".map.json")
EXPECTED = {
    DUMP: "f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061",
    MAP: "b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638",
}
source_hashes = {}
for path, expected in EXPECTED.items():
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Historical snapshot identity changed: {path}")
    source_hashes[str(path)] = digest

start, stop = 0x2BEE440, 0x2BEE5EF
if stop - start > 0x300:
    raise ValueError("Static window exceeds its bound")
mapping = json.loads(MAP.read_bytes())
region, = (r for r in mapping["regions"]
           if r["va"] <= start < stop <= r["va"] + r["size"])
offset = region["off"] + start - region["va"]
with DUMP.open("rb") as stream:
    stream.seek(offset)
    data = stream.read(stop - start)
if len(data) != stop - start:
    raise ValueError("Historical snapshot slice is incomplete")

decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
instructions = [dict(address=hex(i.address), size=i.size, bytes=i.bytes.hex(),
                     mnemonic=i.mnemonic, operands=i.op_str)
                for i in decoder.disasm(data, start)]
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              authority="historical-snapshot; newly decoded, not native execution",
              decoder="capstone " + capstone.__version__, source_hashes=source_hashes,
              mapping=region, source_offset=offset, window_start=hex(start),
              window_stop_exclusive=hex(stop), window_bytes=len(data),
              window_sha256=hashlib.sha256(data).hexdigest(),
              instruction_count=len(instructions), instructions=instructions,
              limitation="Bounded linear decode to the known direct caller; function body and caller boundary require control-flow confirmation")
target = Path(__file__).with_suffix(".json")
assembly = Path(__file__).with_suffix(".asm")
if target.exists() or assembly.exists():
    raise FileExistsError("Do not overwrite a prior phase20 decode")
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
assembly.write_text("\n".join(
    f"{i['address']} {i['bytes']:<30} {i['mnemonic']:<8} {i['operands']}"
    for i in instructions) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in record.items() if k != "instructions"}, ensure_ascii=False))
