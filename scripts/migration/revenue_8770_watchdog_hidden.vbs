Option Explicit
Dim fso, shell, ps1, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
ps1 = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "revenue_8770_watchdog.ps1")
If Not fso.FileExists(ps1) Then WScript.Quit 3
cmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & ps1 & """"
WScript.Quit shell.Run(cmd, 0, True)
