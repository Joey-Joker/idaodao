from pathlib import Path
import hashlib
import json
import re
import struct
import sys
from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / "partner_promotion_event_sources_20261126"
sys.path.insert(0, str(ROOT / "analysis/server_build/src"))
from sfc_unpack import scan_zstd_frames


def main():
    OUT.mkdir(exist_ok=True)
    names = ("007zw", "015yh", "024cs")
    paths = [ROOT / f"Cache/data/world/level_{name}/level_{name}.sfc" for name in names]
    paths += [ROOT / f"SFC/World_LEVEL_{name.upper()}_RemainingFiles.sfc" for name in names]
    pattern = re.compile(rb'hbzsj|hb_lz14067|hb_sxb14068|zsj_lyt|planes_51717[3-8]|INSTANCE\.1406[3-8]|[">]1406[3-8]["<]|[">]51717[3-8]["<]', re.I)
    archives = []
    hits = []
    for path in paths:
        frames = scan_zstd_frames(path)
        row = dict(path=str(path), bytes=path.stat().st_size,
                   sha256=hashlib.sha256(path.read_bytes()).hexdigest(), frames=len(frames),
                   decoded=0, decoded_bytes=0, rejected_sizes=[], decode_errors=[])
        with path.open("rb") as handle:
            for frame in frames:
                handle.seek(frame - 4)
                size_raw = handle.read(4)
                if len(size_raw) != 4:
                    row["rejected_sizes"].append(dict(frame=frame, reason="truncated size prefix"))
                    continue
                size = struct.unpack("<I", size_raw)[0]
                if not 0 < size <= 16 * 1024 * 1024:
                    row["rejected_sizes"].append(dict(frame=frame, size=size))
                    continue
                compressed = handle.read(size)
                if len(compressed) != size:
                    row["rejected_sizes"].append(dict(frame=frame, reason="truncated compressed range", size=size))
                    continue
                try:
                    raw = zstd.ZstdDecompressor().decompress(compressed, max_length=128 * 1024 * 1024)
                except zstd.ZstdError as error:
                    row["decode_errors"].append(dict(frame=frame, error=str(error)))
                    continue
                row["decoded"] += 1
                row["decoded_bytes"] += len(raw)
                matches = list(pattern.finditer(raw))
                if not matches:
                    continue
                name = f"{path.stem}_{frame}_logic_candidate.bin"
                (OUT / name).write_bytes(raw)
                hits.append(dict(archive=str(path), frame=frame, compressed_bytes=size,
                                 compressed_sha256=hashlib.sha256(compressed).hexdigest(),
                                 bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), file=name,
                                 matches=[dict(offset=m.start(), literal=m[0].decode("ascii"),
                                               context=raw[max(0, m.start()-100):m.end()+160].decode("utf-8", errors="replace"))
                                          for m in matches]))
        archives.append(row)
        print(json.dumps(dict(archive=path.name, frames=len(frames), decoded=row["decoded"],
                              rejected=len(row["rejected_sizes"]), decode_errors=len(row["decode_errors"])), ensure_ascii=False), flush=True)
    result = dict(scope="Six source-evidenced world archive carriers only, bounded textual keys",
                  archives=archives, matching_frames=hits, limits=[
                      "A miss does not exclude binary numeric references, other packages, or unretained server logic.",
                      "Matched asset strings do not establish event stage scheduling or completion gates.",
                      "No source execution, game/service/GM/Ghidra or production/save edits."])
    (OUT / "scene_logic_scan.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(matching_frames=len(hits), matches=sum(len(r["matches"]) for r in hits)), ensure_ascii=False))


if __name__ == "__main__":
    main()
