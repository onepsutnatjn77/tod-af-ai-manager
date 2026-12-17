Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
args = ""
For Each arg In WScript.Arguments
 args = args & " """ & arg & """"
Next
exe = d & "\dist\AffinityAIManager\AffinityAIManager.exe"
If Not fso.FileExists(exe) Then exe = d & "\dist-clipboard-1215\AffinityAIManager\AffinityAIManager.exe"
If Not fso.FileExists(exe) Then exe = d & "\dist-folder-picker-20261206\AffinityAIManager\AffinityAIManager.exe"
If fso.FileExists(exe) Then
 sh.Run """" & exe & """" & args, 1, False
Else
 py = "D:\affinity-dev\ai-manager-venv\Scripts\pythonw.exe"
 If Not fso.FileExists(py) Then py = "D:\affinity-dev\bgremove\.venv\Scripts\pythonw.exe"
 If Not fso.FileExists(py) Then py = "pythonw.exe"
 sh.Run """" & py & """ """ & d & "\ai_manager.py""" & args, 1, False
End If
