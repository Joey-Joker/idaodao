"""Summarize retained observations without inventing server response semantics."""
import collections
import json
from pathlib import Path
import struct
import argparse

BASE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--source", type=Path, default=BASE / "runs/20261028_233604_dx12_none.jsonl")
parser.add_argument("--output", type=Path, default=BASE / "native_trace_summary.json")
args = parser.parse_args()
source = args.source
rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
events = [dict(elapsed=row["elapsed"], **row["message"]["payload"])
          for row in rows if row["event"] == "trace"
          and row["message"].get("type") == "send"]
sends = [e for e in events if e.get("kind") == "send"]
requests, incomplete = [], []
for event in sends:
    if event.get("peer_port") != 5002:
        continue
    raw = bytes.fromhex(event["hex"])
    if len(raw) != event["length"]:
        incomplete.append(dict(elapsed=event["elapsed"], reason="capture truncated"))
        continue
    pos = 0
    frame_error = False
    while pos + 4 <= len(raw):
        size = struct.unpack_from("<I", raw, pos)[0]
        if size < 8 or pos + 4 + size > len(raw):
            incomplete.append(dict(elapsed=event["elapsed"], reason="partial/invalid frame"))
            frame_error = True
            break
        inner = raw[pos + 4:pos + 4 + size]
        inner_size, msg_id = struct.unpack_from(">II", inner)
        requests.append(dict(elapsed=event["elapsed"], outer_size=size,
                             inner_size=inner_size, message_id=msg_id,
                             message_id_hex=hex(msg_id)))
        pos += 4 + size
    if pos != len(raw) and not frame_error:
        incomplete.append(dict(elapsed=event["elapsed"], reason="trailing bytes"))

report = dict(
    source=str(source),
    client_send_calls=sum(e.get("peer_port") == 5002 for e in sends),
    server_send_calls=sum(e.get("local_port") == 5002 for e in sends),
    server_recv_calls=sum(e.get("kind") == "recv" and e.get("local_port") == 5002 for e in events),
    complete_client_frames=len(requests),
    observed_event_kinds=dict(collections.Counter(e.get("kind") for e in events)),
    replay_manager_samples=[dict(elapsed=r["elapsed"], flags=r.get("replay_config_flags"),
                                 manager=r.get("replay_manager_header")) for r in rows
                            if r.get("replay_manager_header")],
    request_ids=dict(collections.Counter(r["message_id_hex"] for r in requests)),
    requests=requests, incomplete=incomplete,
    interpretation="Observed send/recv only; not proof of playability or a complete implementation. Message semantics require separate evidence.",
    exception_note="The trace reports first-chance exceptions; process survived to observation deadline.",
)
target = args.output
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k:v for k,v in report.items() if k not in ("requests", "replay_manager_samples")}, ensure_ascii=False, indent=2))
