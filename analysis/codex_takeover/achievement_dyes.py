"""整套时装的原生保存配色条件（193/194）。"""
from collections import Counter
from functools import cache
import json
from pathlib import Path

from fashion_dye_protocol import decode_dye


@cache
def catalog():
    return json.loads((Path(__file__).resolve().parent / 'static/achievements/dye_catalog.json').read_bytes())


class DyeConditions:
    def __init__(self, state):
        self.records = state.fashion_dyes
        self.saved = {}
        self.matches = {}

    def slots(self, fid):
        if fid not in self.saved:
            self.saved[fid] = [decode_dye(bytes.fromhex(wire)) if wire is not None else None
                               for wire in self.records[fid]['saved']]
        return self.saved[fid]

    def common(self, kind, sid):
        key = kind, sid
        if key not in self.matches:
            row = catalog()['sets'][str(sid)]
            parts = row['check_order']
            if any(fid not in self.records or not self.records[fid]['flag'] for fid in parts):
                self.matches[key] = False
            else:
                def signature(dye):
                    if dye is None or dye['type'] != kind:
                        return None
                    if kind == 2:
                        return dye['config']
                    bits = dye['bits']
                    return (bits, *(v for index, v in enumerate(dye['values']) if bits & (1 << index))) if bits else None

                others = Counter(signature(dye) for fid in parts[1:] for dye in self.slots(fid))
                # 原22b4490/22b4a10累计其它部件的匹配保存槽；槽号无需一致。
                self.matches[key] = any((sig := signature(dye)) is not None and others[sig] >= len(parts) - 1
                                        for dye in self.slots(parts[0]))
        return self.matches[key]

    def value(self, kind, sid, target):
        dye_type = 1 if kind == 193 else 2
        if not self.common(dye_type, sid):
            return 0
        row = catalog()['sets'][str(sid)]
        if kind == 194:
            # 原22b43a1遍历完部件后，使用最后一个部件的保存方案核对目标。
            return int(any(dye is not None and dye['type'] == 2 and dye['config'] == target
                           for dye in self.slots(row['parts'][-1])))
        ranges = catalog()['ranges'][str(target)]
        mask = sum(1 << index for index, pair in enumerate(ranges) if any(pair))
        matched = 0
        for dye in self.slots(row['check_order'][0]):
            if dye is None or dye['type'] != 1 or not dye['bits'] & mask:
                continue
            for index, pair in enumerate(ranges):
                # 原表27组少女范围把上下限反填；使用同一原始区间的两端。
                lower, upper = sorted(pair)
                bit = 1 << index
                if dye['bits'] & bit and (not mask & bit or lower <= dye['values'][index] <= upper):
                    matched = (matched + bit) & 255
            # 原22b40d3..22b4189的累计掩码比较，不读取当前配色。
            if matched and matched == dye['bits'] == mask:
                return 1
        return 0
