' Workbench Sync Server - silent autostart (no console window)
' 完全本地模式（owner 2026-11-14 决定）：只绑 127.0.0.1、关 UDP 广播、本机免登录。
' 路径全部相对脚本自身，仓库搬到哪都能用（以前写死开发机绝对路径）。
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = base
Set envProc = WshShell.Environment("PROCESS")
envProc("HUB_LOCAL_ONLY") = "1"
WshShell.Run """" & base & "\.venv\Scripts\pythonw.exe"" main.py", 0, False
