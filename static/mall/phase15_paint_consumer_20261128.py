"""读取既有历史dump中绘彩响应消费者的单个有界窗口；不执行客户端。"""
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

identities = {}
for path, expected in EXPECTED.items():
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Historical snapshot identity changed: {path}")
    identities[str(path)] = digest

start = 0x3203000
length = 0x200
stop = start + length
mapping = json.loads(MAP.read_bytes())
region, = (r for r in mapping["regions"]
           if r["va"] <= start < stop <= r["va"] + r["size"])
offset = region["off"] + start - region["va"]
with DUMP.open("rb") as stream:
    stream.seek(offset)
    data = stream.read(length)
if len(data) != length:
    raise ValueError("Historical snapshot window is incomplete")

decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
instructions = [dict(address=hex(i.address), size=i.size, bytes=i.bytes.hex(),
                     mnemonic=i.mnemonic, operands=i.op_str)
                for i in decoder.disasm(data, start)]
rets = [i for i, instruction in enumerate(instructions)
        if instruction["mnemonic"] == "ret"]
closed = bool(rets) and rets[-1] == len(instructions) - 1
record = dict(
    recorded_at=datetime.now().astimezone().isoformat(),
    authority="historical-snapshot; static instruction decode, not native execution",
    decoder="capstone " + capstone.__version__,
    source_hashes=identities, mapping=region, source_offset=offset,
    window_start=hex(start), window_stop_exclusive=hex(stop), window_bytes=length,
    window_sha256=hashlib.sha256(data).hexdigest(),
    instruction_count=len(instructions), instructions=instructions,
    last_ret_instruction_index=rets[-1] if rets else None,
    bounded_window_ends_at_ret=closed,
    limitation="One 0x200-byte window from the explicit direct-call target; no deeper callee traversal or dynamic execution.")
target = Path(__file__).with_suffix(".json")
assembly = Path(__file__).with_suffix(".asm")
if target.exists() or assembly.exists():
    raise FileExistsError("Do not overwrite the phase15 paint consumer evidence")
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
assembly.write_text(chr(10).join(
    f"{i['address']} {i['bytes']:<30} {i['mnemonic']:<8} {i['operands']}"
    for i in instructions) + chr(10), encoding="utf-8")
print(json.dumps({k: v for k, v in record.items() if k != "instructions"}, ensure_ascii=False))
