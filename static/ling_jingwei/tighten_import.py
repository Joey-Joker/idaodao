from pathlib import Path
p=Path('analysis/codex_takeover/jingwei_items.py');s=p.read_text(encoding='utf8').replace("    piece=next((r for r in tables()['ChessPieceCfgTable'] if int(r['iItemID'])==template_id),None)\n    if piece is None or int(piece['iID'])!=rule['piece_id']:raise ValueError('经纬棋子原物品映射不符')","    matches=[r for r in tables()['ChessPieceCfgTable'] if int(r['iItemID'])==template_id]\n    if len(matches)!=1 or int(matches[0]['iID'])!=rule['piece_id']:raise ValueError('经纬棋子原物品映射不符')")
p.write_text(s,encoding='utf8')
