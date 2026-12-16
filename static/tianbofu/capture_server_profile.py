"""在项目自己的Python服务端内执行一次资料体积诊断，不调用游戏接口。"""
def _tb_capture_latency_state():
    import gc,json,pickle,sys,time
    from pathlib import Path
    found=[]
    for tid,frame in sys._current_frames().items():
        while frame is not None:
            if frame.f_code.co_name=='_serve_connection' and frame.f_code.co_filename.endswith('native_local_server.py'):
                session=frame.f_locals['session']
                for c in session.handlers:
                    if getattr(c,'role',None) and c.role['actor_id']==281475032260660:
                        profile=c.active[0].entry_skills.profile
                        start=time.perf_counter();blob=pickle.dumps(profile,5)
                        size_ms=(time.perf_counter()-start)*1000
                        sizes=sorted(((k,len(pickle.dumps(v,5)))for k,v in profile.items()),key=lambda row:-row[1])
                        found.append(dict(thread=tid,profile_bytes=len(blob),pickle_ms=size_ms,
                            profile_fields=sizes,rows=len(profile['resources']['rows']),
                            store=str(c.active[2].store.path),scene=c.npcs.map_id,
                            gc_counts=gc.get_count(),youyu=c.fashion_youyu is not None))
                break
            frame=frame.f_back
    Path('D:/天涯明月刀/analysis/codex_takeover/static/tianbofu/live_profile_shape.json').write_text(
        json.dumps(dict(epoch=time.time(),process=sys.argv[0],snapshots=found),ensure_ascii=False,indent=2),encoding='utf8')
_tb_capture_latency_state()
del _tb_capture_latency_state
