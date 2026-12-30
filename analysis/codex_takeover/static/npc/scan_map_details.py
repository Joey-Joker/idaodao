"""Read-only check for original GameMapClient/3D NPC placement resources."""
from pathlib import Path
from compression import zstd
import sys,struct,json,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
path=ROOT/'Cache/otherbin.sfc';hits=[];counts={'game_map_client':0,'designer_stats_with_3d_fields':0,'map10001_with_3d_fields':0}
with path.open('rb') as f:
 for pos in scan_zstd_frames(path):
  f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
  if not 0<size<=8*1024*1024:continue
  try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
  except Exception:continue
  low=data.lower();kinds=[]
  if b'gamemapclient' in low:counts['game_map_client']+=1;kinds.append('game_map_client')
  three=bool(re.search(rb'\b(?:PosZ|RotZ|Yaw|Direction|Angle)=',data))
  if b'<DesignerStats' in data and three:counts['designer_stats_with_3d_fields']+=1;kinds.append('designer_stats_with_3d_fields')
  if b'MapID="10001"' in data and three:counts['map10001_with_3d_fields']+=1;kinds.append('map10001_with_3d_fields')
  if kinds:
   out=HERE/('otherbin_mapdetail_'+str(pos)+'.bin');out.write_bytes(data)
   hits.append({'frame':pos,'file':out.name,'bytes':len(data),'kinds':kinds,'head':data[:150].decode('utf8','replace')})
(HERE/'map_detail_hits.json').write_text(json.dumps({'counts':counts,'hits':hits},ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'counts':counts,'hits':len(hits)}))
