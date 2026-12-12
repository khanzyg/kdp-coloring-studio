' Run a program with no console window at all (2026-12-12)
'
'   wscript.exe //nologo run_hidden.vbs "C:\path\app.bat" --no-open
'
' WshShell.Run with window style 0 creates the child console already hidden.
' wscript.exe itself has no console, so nothing flashes on screen.
' Third argument False = do not wait (the child keeps running after we exit).

Option Explicit

Dim shell, i, cmd

If WScript.Arguments.Length = 0 Then
  WScript.Quit 2
End If

Set shell = CreateObject("WScript.Shell")

cmd = """" & WScript.Arguments(0) & """"
For i = 1 To WScript.Arguments.Length - 1
  cmd = cmd & " " & WScript.Arguments(i)
Next

shell.Run cmd, 0, False
