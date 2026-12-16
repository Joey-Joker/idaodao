独立离线漫游入口（已完成正常启动和停止实测）

本入口只包装现有的本地回放实验，不表示已实现 NPC、任务、战斗或保存进度。
客户端 EXE 不做磁盘修改；游戏参数固定为 -noLauncher -UseListenServer 0。
候选回放必须显式指定，入口不会选择某个旧候选。

启动（在管理员 PowerShell 中，候选应由当前协议实验确认）：
  .\start_offline_prototype.ps1 -CandidatePath 'D:\天涯明月刀\analysis\codex_takeover\当前已确认候选.dat'

持续运行到游戏自行退出，或用户双击 stop_offline_prototype.cmd。
停止入口仅写本会话的停止请求；持有原始进程句柄的 Python worker 结束自己创建的游戏，随后恢复回放和移除规则。
原退出函数2667a10发出2dd后立即进行本地清理，不等待服务端；此前实测的 Alt+F4/标题栏操作未到达该函数。
独立停止入口用于可靠结束本次实验会话，不依赖上述界面操作能否触发原退出函数。
启动 PowerShell 关闭时，worker 检测到其进程句柄结束后也会停止自己的游戏。

依赖沿用现有环境：E:\Python315\python.exe、已安装的 frida、Windows 防火墙管理员权限。
可通过 -PythonPath 显式指定另一已具备依赖的 Python。脚本不会安装依赖或自行提升权限。
启动失败的普通文本原因保存在同目录 last_error.log；本次启动完整输出为 last_session.log，
停止/恢复输出分别为 last_stop.log、last_recovery.log。每条错误带时间，避免与旧失败混淆。

隔离和恢复：
- 单实例文件锁；启动前拒绝已有游戏进程和未完成的旧会话。
- 按游戏目录中的 EXE 分别建立非回环入站/出站阻断规则，排除 analysis 等实验目录。
  不改系统防火墙配置，不阻断其他程序，保留 127.0.0.0/8 和 ::1。
- 原始 SavedPacket.dat 和本次候选分别快照，校验 SHA-256，事务日志先于变更写入。
- Frida 在启动约1秒后连接，每100毫秒检查16字节函数签名，解包完成且匹配后仅挂一个 GFS 查找函数；
  60秒未匹配则失败清理。校验 EXE 哈希；日志仅记录含 SavedPacket 的候选路径，
  仅将精确 log/savedpacket.dat 的查找结果替换为2，以使用已有松散文件后端。
  不加载 trace_native.js、observe_movement.js，也不写旧 launcher/cook flags。
- 独立 watchdog 在 worker 退出后恢复现场。Windows Job Object 把 worker 后续子进程绑定到生命周期，
  worker 被强杀时仅结束其自身创建的子进程；watchdog 位于该 Job 之外。
- 正常退出先结束游戏，再恢复回放、移除本次唯一组名的规则。原文件被外部改动时保留外部内容，
  不覆盖；原始快照和会话记录留在 offline_sessions，记录 cleanup_attention。

断电/系统崩溃无法运行即时清理。下次启动会拒绝未完成会话；用管理员 PowerShell 执行：
  .\start_offline_prototype.ps1 -Recover
恢复只处理本入口记录的会话；仍有活跃 owner 时拒绝恢复，应使用 -Stop。
恢复失败或外部文件冲突会保留记录供检查，不清除错误标记。

静态验证：static/test_offline_cleanup.py 使用临时目录和模拟防火墙验证恢复、幂等、外部改动保留、
坏备份拒绝、原文件不存在、规则清理失败等路径。未运行客户端、未注入、未创建实际防火墙规则。
运行验收补记：早期挂接、签名就绪检测后的精简入口已实测进入九华并有位置变化。
停止请求已实测结束本次游戏，恢复原回放并清理临时规则。
强制 owner 退出后的 watchdog 及断电恢复只经过模拟测试，尚未做强杀/断电运行验收。
