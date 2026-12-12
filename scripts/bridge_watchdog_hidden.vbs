' Mungchi bridge watchdog - zero-window launcher (2026-12-12)
'
' Why this file exists
'   When a scheduled task runs powershell.exe directly, Windows first creates the
'   console window VISIBLE (the navy PowerShell window) and hides it afterwards,
'   so every run flashes a window for ~0.1s. -WindowStyle Hidden does not fix that.
'
'   wscript.exe has no console of its own, and WshShell.Run with window style 0
'   creates the child console ALREADY HIDDEN (it never becomes visible).
'   So the task action is wscript.exe + this file instead of powershell.exe.
'
' Run
'   wscript.exe //nologo "C:\...\scripts\bridge_watchdog_hidden.vbs"
'   - waits for the watchdog and exits with its exit code, so the task's
'     "multiple instances: ignore new" keeps runs from overlapping.

Option Explicit

Dim fso, shell, here, ps1, cmd, rc

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

here = fso.GetParentFolderName(WScript.ScriptFullName)
ps1 = fso.BuildPath(here, "bridge_watchdog.ps1")

If Not fso.FileExists(ps1) Then
  WScript.Quit 3
End If

cmd = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass" & _
      " -WindowStyle Hidden -File """ & ps1 & """"

' 0 = hidden window, True = wait until it ends
rc = shell.Run(cmd, 0, True)
WScript.Quit rc
