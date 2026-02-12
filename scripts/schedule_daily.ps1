param(
    [string]$TaskName = "FundAiPickerDaily",
    [string]$PythonExe = "python",
    [string]$RunTime = "01:00",
    [string]$FundType = "全部",
    [double]$MinScale = 1.0,
    [int]$Top = 20
)

$repoRoot = Split-Path -Parent $PSScriptRoot
$command = "$PythonExe $repoRoot\main.py run-daily --fund-type $FundType --min-scale $MinScale --top $Top"

schtasks /Create /F /SC DAILY /TN $TaskName /TR $command /ST $RunTime
Write-Host "Scheduled task created: $TaskName at $RunTime"
Write-Host "Command: $command"
