"""魂渊真实网页 QA；只在 main 中使用临时角色、队列及实际技能会话。"""
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
import copy
import json
import os
import subprocess
import sys
import threading
import time
import traceback
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / "static")]
from static.yulingong.test_yulingong_hunyuan_session import HunyuanSessionTests, MAP_ID, opcode
from static.yulingong.check_local_gmapp_bridge_20261128 import runtime_guard
from build_scene_probe import decode_scene
from offline_owner_lock import offline_lock
from yulingong_state import progress
import gm_core
import gm_server
import native_gameplay

NODE = "C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe"
SOURCE_NAMES = ("gm_core.py", "gm_ui.js", "gm_panel.html", "gm_server.py",
    "native_yulingong_hunyuan.py", "yulingong_hunyuan.py", "native_purchase_store.py",
    "native_travel.py", "travel_state.py", "yulingong_state.py", "career_session.py",
    "static/yulingong/test_yulingong_hunyuan_session.py",
    "static/yulingong/check_local_gm_hunyuan_browser_20261129.py",
    "static/yulingong/check_local_gm_hunyuan_browser_20261129.cjs")


class ObservedSession(HunyuanSessionTests):
    def spawn(self, wave):
        node = super().spawn(wave)
        self.wave_evidence.append(dict(wave=wave + 1, actor=str(node["actor"]),
            template_id=node["row"]["template_id"], initial_hp=list(node["hp"])))
        return node


def main():
    output = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
        CORE / "static/yulingong" / time.strftime("gm_hunyuan_browser_%Y%m%d_%H%M%S"))
    output.mkdir(parents=True, exist_ok=False)
    sources = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
    monitored = sorted({p.relative_to(CORE).as_posix() for pattern in
        ("native_dungeon*.py", "native_career*.py", "native_entry*.py", "native_*phase*.py")
        for p in CORE.glob(pattern)})
    monitored_before = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in monitored}
    qa = ObservedSession()
    qa.wave_evidence = []
    app = server = serving = worker = browser = guard = root = scratch = None
    counts, checkpoints, fault = Counter(), {}, {}
    report = dict(status="started", stage="setup", slot=2, production_writes=False,
        sources_before=sources, browser_exit_code=None,
        evidence_boundary="临时200级职业5角色、受控时钟及TerrainBridge高度回执；真实GMApp/HTTP/CommandBus/LiveGM/磁盘Store。十波均经原0x172技能17100001自然击杀；未写dead、胜利或奖励夹具。未启动游戏。",
        patches=["既有HunyuanSessionTests隔离角色及backup_store",
            "gm_core.HERE/gm_server.HERE映射临时根",
            "claim提交后真实SQLite ACK错误一次；网页HTTP ACK丢失一次",
            "冷建Coordinator/Store后使用全新临时SQLite队列重放原操作编号"])
    started = time.monotonic()

    def stop():
        if browser is not None and browser.poll() is None:
            browser.kill()
            browser.wait(timeout=5)
        if app is not None:
            app.stopping.set()
        if server is not None:
            if serving is not None and serving.is_alive():
                server.shutdown()
            server.server_close()
        for thread in (serving, worker):
            if thread is not None:
                thread.join(timeout=5)
                assert not thread.is_alive(), thread.name

    def saved_checkpoint(name):
        qa.assert_saved()
        content = qa.store.path.read_bytes()
        (scratch / (name + ".store.json")).write_bytes(content)
        checkpoints[name] = dict(store_sha256=sha256(content).hexdigest(),
            stamina=progress(qa.store.state.travel)["stamina"],
            panel=qa.c.hunyuan.query(), receipts=sorted(qa.store.state.gm_history))

    def publish():
        qa.c.gm.next_poll = qa.c.gm.last_publish = 0
        qa.c.gm.poll()

    print("Artifacts: " + str(output), flush=True)
    try:
        qa.setUp()
        root = qa.game.fixture.f.root.resolve()
        assert native_gameplay.HERE.resolve() == root
        assert qa.store.path.resolve().is_relative_to(root)
        guard = runtime_guard(root)
        scratch = root / "hunyuan_browser"
        scratch.mkdir()
        with ExitStack() as stack:
            stack.enter_context(patch.object(gm_core, "HERE", root))
            stack.enter_context(patch.object(gm_server, "HERE", root))
            for name in ("gm_panel.html", "gm_ui.js"):
                (root / name).write_bytes((CORE / name).read_bytes())
            initial_wallets = copy.deepcopy(qa.store.state.wallets)
            initial_items = Counter()
            for item in qa.store.state.items:
                initial_items[item.template_id, item.flags] += item.count
            initial_stamina = progress(qa.store.state.travel)["stamina"]
            roles = (root / "offline_roles.json").read_bytes()
            saved_checkpoint("initial")
            app = gm_server.GMApp()
            assert type(app) is gm_server.GMApp and type(qa.c.gm) is gm_core.LiveGM
            assert app.bus.path.resolve() == qa.c.gm.bus.path.resolve() == root / "gm_commands.sqlite3"
            assert stack.enter_context(offline_lock(root))
            assert app.state()["game_running"]
            stack.callback(stop)
            worker = threading.Thread(target=app.offline_worker, daemon=True, name="hunyuan-qa-worker")
            worker.start()
            original_finish = qa.c.gm.bus.finish

            def finish(request_id, status, result):
                row = qa.c.gm.bus.get(request_id)
                if status == "applied" and row["command"]["operation"] == "claim":
                    current = sha256(qa.store.path.read_bytes()).hexdigest()
                    if not fault:
                        assert request_id in qa.store.state.gm_history
                        fault.update(request_id=request_id, committed_sha256=current)
                        saved_checkpoint("claim_committed_before_ack")
                        with qa.c.gm.bus.connect() as db:
                            db.execute("SELECT * FROM hunyuan_qa_missing_ack_table")
                    assert current == fault["committed_sha256"], "ACK重试重复写入Store"
                    fault["same_id_retry_preserved_bytes"] = True
                return original_finish(request_id, status, result)

            stack.enter_context(patch.object(qa.c.gm.bus, "finish", side_effect=finish))
            base = gm_server.handler_class(app)

            class ObservedHandler(base):
                def send(self, data, status=200, ctype="application/json; charset=utf-8"):
                    if self.path == "/api/command" and status == 200:
                        counts[data["id"]] += 1
                    return super().send(data, status, ctype)

                def log_message(self, *args):
                    return

            server = ThreadingHTTPServer(("127.0.0.1", 0), ObservedHandler)
            server.daemon_threads = True
            serving = threading.Thread(target=server.serve_forever, daemon=True, name="hunyuan-qa-http")
            serving.start()
            publish()
            environment = dict(os.environ, TEMP=str(scratch), TMP=str(scratch))
            command = [NODE, str(Path(__file__).with_suffix(".cjs")),
                f"http://127.0.0.1:{server.server_port}/", str(scratch)]
            report.update(stage="browser", temporary_root=str(root), temporary_store=str(qa.store.path))
            deadline = time.monotonic() + 180
            loaded = cold = False
            cold_store = None
            with (scratch / "browser.log").open("w", encoding="utf8") as log:
                browser = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                    env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
                while browser.poll() is None:
                    assert time.monotonic() < deadline, "网页验收超过180秒"
                    blocked_ack = fault and not fault.get("same_id_retry_preserved_bytes") and counts[fault["request_id"]] < 2
                    if not blocked_ack:
                        qa.c.gm.next_poll = 0
                        packets = qa.c.gm.poll()
                        for packet in packets:
                            if opcode(packet) == 0x3fd:
                                scene = decode_scene(packet)
                                report.setdefault("actual_scene_packets", []).append(scene)
                    else:
                        qa.c.gm.bus.publish(qa.c.gm.snapshot())
                    for row in app.bus.history():
                        assert row["state"] != "error", row
                    context = qa.store.state.travel["instance"]
                    if not loaded and context is not None and context["phase"] == "loading":
                        assert context["map_id"] == MAP_ID
                        assert progress(qa.store.state.travel)["stamina"] == initial_stamina - 15
                        assert qa.store.state.travel["pending"]["yulingong_stamina"] == 15
                        saved_checkpoint("challenge_loading")
                        qa.game.load(qa.c, MAP_ID)
                        assert qa.c.scene_ready and qa.c._dungeon_runtime() is qa.c.hunyuan.dungeon
                        assert qa.store.state.travel["instance"]["phase"] == "active"
                        assert qa.store.state.travel["pending"] is None
                        loaded = True
                        saved_checkpoint("challenge_active")
                        publish()
                        print("实际载入20501；体力已实扣15", flush=True)
                    if loaded and not cold and (scratch / "battle.request").exists() and len(qa.wave_evidence) < 10:
                        report["stage"] = "real_waves"
                        wave = len(qa.wave_evidence)
                        first_flow = qa.flow
                        actor = qa.kill_wave(wave)
                        runtime = qa.c.hunyuan.dungeon
                        qa.wave_evidence[-1].update(final_hp=runtime.context["hp"][str(actor)],
                            accepted_casts=qa.flow - first_flow, spell_id=17100001,
                            dead_count=len(runtime.context["dead"]))
                        saved_checkpoint("wave_" + str(wave + 1))
                        publish()
                        print(f"真实技能击杀第{wave + 1}/10波", flush=True)
                        if wave == 9:
                            assert runtime.context["phase"] == "complete"
                            assert runtime.context["hunyuan"]["result"] == "win"
                            assert qa.state["highest_layer"] == 1
                            assert list(qa.state["pending_rewards"]) == ["1"]
                            assert qa.store.state.wallets == initial_wallets
                    if loaded and not cold and context is None and qa.store.state.travel["pending"] is not None:
                        assert qa.c.travel.location["map_id"] == qa.origin["map_id"]
                        qa.game.load(qa.c, qa.origin["map_id"])
                        assert qa.store.state.travel["pending"] is None
                        assert not qa.c.hunyuan.dungeon.dungeon_units
                        saved_checkpoint("quit_loaded")
                        publish()
                    if not cold and (scratch / "cold.request").exists():
                        report["stage"] = "cold_reconnect"
                        before = copy.deepcopy(qa.store.state)
                        old_c, old_store = qa.c, qa.store
                        scene = qa.relog()
                        assert qa.c is not old_c and qa.store is not old_store
                        assert scene["map_id"] == qa.origin["map_id"] and scene["instance"] == 0
                        assert qa.store.state.items == before.items
                        assert qa.store.state.wallets == before.wallets
                        assert qa.store.state.gm_history == before.gm_history
                        assert progress(qa.store.state.travel)["stamina"] == initial_stamina - 15
                        assert qa.state["claimed_layers"] == [1] and not qa.state["pending_rewards"]
                        assert qa.store.state.travel["instance"] is None
                        app.bus = gm_core.CommandBus(root / "gm_commands_cold.sqlite3")
                        qa.c.gm.bus = gm_core.CommandBus(app.bus.path)
                        assert not app.bus.history()
                        cold = True
                        saved_checkpoint("cold_reconnected")
                        cold_store = qa.store.path.read_bytes()
                        publish()
                        (scratch / "cold.ready").write_text("ready", encoding="utf8")
                        print("冷建Coordinator/Store完成；新临时队列重放防重", flush=True)
                    time.sleep(.025)
            report["browser_exit_code"] = browser.returncode
            print((scratch / "browser.log").read_text(encoding="utf8"), flush=True)
            assert browser.returncode == 0, f"浏览器退出{browser.returncode}"
            browser_result = json.loads((scratch / "browser_result.json").read_text(encoding="utf8"))
            assert browser_result["status"] == "passed", browser_result
            assert loaded and cold and len(qa.wave_evidence) == 10
            assert fault["same_id_retry_preserved_bytes"]
            assert qa.store.path.read_bytes() == cold_store, "冷重连后同ID重放改变Store"
            assert len(app.bus.history()) == 3 and all(row["state"] == "applied" for row in app.bus.history())
            assert len(qa.store.state.gm_history) == 3
            expected_items = initial_items + Counter({(19699, 1): 13, (18031341, 1): 3})
            actual_items = Counter()
            for item in qa.store.state.items:
                actual_items[item.template_id, item.flags] += item.count
            assert actual_items == expected_items, (actual_items, expected_items)
            expected_wallets = dict(initial_wallets)
            for key, amount in (("silver", 5000000), ("native_money_26", 10500), ("native_money_27", 1)):
                expected_wallets[key] = expected_wallets.get(key, 0) + amount
            assert qa.store.state.wallets == expected_wallets
            assert (root / "offline_roles.json").read_bytes() == roles
            errors = [e for e in qa.game.fixture.events if e[0] and e[0][0] == "gm_bridge_error"]
            assert len(errors) == 1 and "hunyuan_qa_missing_ack_table" in str(errors[0]), errors
            saved_checkpoint("final")
            (scratch / "cold_queue.json").write_text(json.dumps(app.bus.history(), ensure_ascii=False, indent=2), encoding="utf8")
            report.update(status="passed", stage="done", browser=browser_result,
                wave_evidence=qa.wave_evidence, checkpoints=checkpoints, sqlite_fault=fault,
                http_counts=dict(counts), expected_injected_bridge_errors=errors,
                runtime_files=sorted(guard["files"]), databases=sorted(guard["databases"]),
                final_wallets=expected_wallets, final_items=[dict(template_id=k[0], flags=k[1], count=v) for k, v in actual_items.items()],
                cold_replay_preserved_store_bytes=True, roles_unchanged=True,
                final_store_sha256=sha256(cold_store).hexdigest())
    except Exception as error:
        report.update(status="failed", error=f"{type(error).__name__}: {error}", traceback=traceback.format_exc(),
            wave_evidence=qa.wave_evidence, checkpoints=checkpoints, sqlite_fault=fault)
        print(report["traceback"], flush=True)
    finally:
        stop()
        if guard is not None:
            guard["active"] = False
        if scratch is not None:
            for file in scratch.iterdir():
                if file.is_file():
                    (output / file.name).write_bytes(file.read_bytes())
        if root is not None:
            for file in root.glob("gm_commands*.sqlite3"):
                (output / file.name).write_bytes(file.read_bytes())
        qa.doCleanups()
        report["temporary_root_removed"] = root is None or not root.exists()
        report["sources_after"] = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in SOURCE_NAMES}
        report["sources_unchanged"] = report["sources_after"] == sources
        after = {name: sha256((CORE / name).read_bytes()).hexdigest() for name in monitored}
        loaded_paths = {str(Path(vars(module)["__file__"]).resolve()) for module in tuple(sys.modules.values())
            if module is not None and vars(module).get("__file__")}
        changed = [name for name in monitored if monitored_before[name] != after[name]]
        report["monitored_sources"] = dict(before=monitored_before, after=after, changed=changed,
            loaded_changed=[name for name in changed if str((CORE / name).resolve()) in loaded_paths])
        if report["status"] == "passed" and (not report["sources_unchanged"] or report["monitored_sources"]["loaded_changed"]):
            report.update(status="failed", error="验收期间实际加载源码漂移")
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        report["exit_code"] = 0 if report["status"] == "passed" else 1
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        print("Result: " + report["status"] + "; " + str(output / "report.json"), flush=True)
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
