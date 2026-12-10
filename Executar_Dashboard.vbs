Option Explicit
Dim shell, fso, folder, pythonw, bootstrap, logRoot, logPath, logFile, command, result
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = folder & "\python\pythonw.exe"
bootstrap = folder & "\bootstrap.py"
logRoot = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Mercado360"
On Error Resume Next
If Not fso.FolderExists(logRoot) Then fso.CreateFolder logRoot
logRoot = logRoot & "\BI_Financeiro_Web"
If Not fso.FolderExists(logRoot) Then fso.CreateFolder logRoot
logRoot = logRoot & "\Logs"
If Not fso.FolderExists(logRoot) Then fso.CreateFolder logRoot
logPath = logRoot & "\launcher.log"
Set logFile = fso.OpenTextFile(logPath, 8, True)
logFile.WriteLine Now & " | Inicializador chamado: " & folder
If Not fso.FileExists(pythonw) Or Not fso.FileExists(bootstrap) Then
  logFile.WriteLine Now & " | ERRO: runtime Python ou bootstrap.py ausente."
  logFile.Close
  MsgBox "Runtime Python ou inicializador nao encontrado. Extraia o ZIP completo.", vbExclamation, "Mercado360 BI Financeiro"
  WScript.Quit 1
End If
shell.CurrentDirectory = shell.ExpandEnvironmentStrings("%TEMP%")
command = Chr(34) & pythonw & Chr(34) & " " & Chr(34) & bootstrap & Chr(34)
result = shell.Run(command, 0, False)
If Err.Number <> 0 Then
  logFile.WriteLine Now & " | ERRO ao iniciar Pythonw: " & Err.Number & " | " & Err.Description
  Err.Clear
Else
  logFile.WriteLine Now & " | Pythonw iniciado; PID: " & result
End If
logFile.Close
