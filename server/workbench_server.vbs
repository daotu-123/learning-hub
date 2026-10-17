' Workbench Sync Server - silent autostart (no console window)
' Uses hermes venv pythonw (only env with working fastapi/uvicorn)
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "<项目根>\server"
WshShell.Run """<项目根>\server\.venv\Scripts\pythonw.exe"" main.py", 0, False
