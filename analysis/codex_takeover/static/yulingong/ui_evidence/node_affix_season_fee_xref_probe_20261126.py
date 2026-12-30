from pathlib import Path
import hashlib
import json
import re

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

ROOT = Path(__file__).resolve().parents[3]
IMAGE_PATH = ROOT / "tmp/ylg_runtime_image.bin"
META_PATH = ROOT / "tmp/ylg_runtime_image.json"
EXPECTED_SHA256 = "f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd"
FIELDS = {
    0x4EC6010: "iAffixFirstReconItemTid",
    0x4EC5FF8: "iAffixFirstReconItemCnt",
    0x4EC6040: "iAffixReconItemTid",
    0x4EC6028: "iAffixReconItemCnt",
}

image = IMAGE_PATH.read_bytes()
meta = json.loads(META_PATH.read_text(encoding="utf-8"))
assert hashlib.sha256(image).hexdigest() == EXPECTED_SHA256 == meta["image_sha256"]
regions = [(int(r["off"]), int(r["size"]), int(r["va"], 0) if isinstance(r["va"], str) else int(r["va"])) for r in meta["regions"]]

def mapped_va(fileoff):
    matches = [va + fileoff - off for off, size, va in regions if off <= fileoff < off + size]
    assert len(matches) == 1, (hex(fileoff), matches)
    return matches[0]

field_vas = {}
for fileoff, name in FIELDS.items():
    raw = image[fileoff:fileoff + len(name) + 1]
    assert raw == name.encode("ascii") + b"\0", (hex(fileoff), raw)
    field_vas[mapped_va(fileoff)] = {"name": name, "fileoff": fileoff}

# 64-bit RIP-relative LEA: REX.W, opcode 8D, mod=00/rm=101; decode
# every byte-pattern hit before accepting it as an instruction reference.
pattern = re.compile(rb"[\x48-\x4f]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4}", re.S)
md = Cs(CS_ARCH_X86, CS_MODE_64)
md.detail = True
matches = []
for hit in pattern.finditer(image):
    off = hit.start()
    if not any(start <= off and off + 7 <= start + size for start, size, _ in regions):
        continue
    site_va = mapped_va(off)
    ins = next(md.disasm(image[off:off + 15], site_va, count=1), None)
    if ins is None or ins.mnemonic != "lea" or len(ins.operands) != 2:
        continue
    operand = ins.operands[1]
    if operand.type != X86_OP_MEM or operand.mem.base != X86_REG_RIP:
        continue
    target = ins.address + ins.size + operand.mem.disp
    field = field_vas.get(target)
    if field:
        matches.append({
            "field": field["name"],
            "site_fileoff": off,
            "site_va_from_region_map": site_va,
            "target_fileoff": field["fileoff"],
            "target_va_from_region_map": target,
            "bytes": ins.bytes.hex(),
            "instruction": f"{ins.mnemonic} {ins.op_str}",
        })

matches.sort(key=lambda x: (x["field"], x["site_fileoff"]))
print(json.dumps({
    "image_sha256": EXPECTED_SHA256,
    "image_profile": meta["profile"],
    "regions": [{"fileoff": off, "size": size, "va": va} for off, size, va in regions],
    "field_strings": [{"name": name, "fileoff": off, "va_from_region_map": mapped_va(off)} for off, name in FIELDS.items()],
    "xrefs": matches,
}, ensure_ascii=False, indent=2))
