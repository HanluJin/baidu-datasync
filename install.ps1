$ErrorActionPreference = 'Stop'
$taskName = 'Datasync-Baidu-Inbox'
$target = Join-Path $env:LOCALAPPDATA Datasync
if ((Test-Path -LiteralPath $target) -or (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue)) { throw '已安装 Datasync，请勿重复部署。' }
$python = python -c "import sys, pathlib, tkinter; assert sys.version_info[:2]==(3,12); print(pathlib.Path(sys.executable).with_name('pythonw.exe'))"
if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $python)) { throw '需要 Python 3.12 和 Tk' }
$cfg = Get-Content -LiteralPath "$PSScriptRoot\folders.example.json" -Encoding UTF8 -Raw | ConvertFrom-Json
if ($cfg.folders -isnot [array] -or !$cfg.folders.Count) { throw '请填写目录列表' }
foreach ($folder in $cfg.folders) {
 if ($folder -isnot [string] -or $folder -match '[\\/:*?"<>|]|[. ]$' -or !$folder -or $folder -in @('BaiduSyncdisk','System Volume Information','$RECYCLE.BIN')) { throw '只能填写 E 盘一级资料目录名' }
 $entry = Get-Item -LiteralPath (Join-Path 'E:\' $folder)
 if (!$entry.PSIsContainer -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw '请使用普通文件夹' }
}
$volume = (mountvol.exe E:\ /L | Out-String).Trim()
if (!$volume.StartsWith('\\?\Volume{')) { throw '无法识别 E 盘' }
New-Item -ItemType Directory -Path $target | Out-Null
foreach ($name in 'baidu.py','connect.py','engine.py','main.py') { Copy-Item -LiteralPath "$PSScriptRoot\$name" -Destination $target }
@{folders=$cfg.folders;volume=$volume} | ConvertTo-Json | Set-Content "$target\folders.json" -Encoding UTF8
$action = New-ScheduledTaskAction -Execute $python -Argument ('"'+$target+'\main.py" auto') -WorkingDirectory $target
$trigger = New-ScheduledTaskTrigger -Daily -At '01:00'
$options = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 55)
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $options -Principal $principal
$link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Datasync.lnk'))
$link.TargetPath = $python
$link.Arguments = '"'+$target+'\main.py"'
$link.WorkingDirectory = $target
$link.Save()
