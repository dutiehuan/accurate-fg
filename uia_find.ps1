param([string]$Name,[string]$Scope="taskbar",[switch]$Exact)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$root=[System.Windows.Automation.AutomationElement]::RootElement
function Kids($p){ $p.FindAll([System.Windows.Automation.TreeScope]::Children,[System.Windows.Automation.Condition]::TrueCondition) }
function Desc($p){ $p.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition) }
$parents=@()
if($Scope -eq "taskbar" -or $Scope -eq "tray"){
  foreach($w in Kids $root){ if($w.Current.ClassName -eq "Shell_TrayWnd"){ $parents+=$w } }
}
if($Scope -eq "tray"){
  $bar=$parents[0]
  foreach($e in Desc $bar){ if($e.Current.Name -eq "显示隐藏的图标"){
    try{ $e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }catch{}
    break } }
  Start-Sleep -Milliseconds 900
  $parents=@()
  foreach($w in Kids $root){ if($w.Current.ClassName -match "Overflow"){ $parents+=$w } }
}
if($Scope -eq "windows"){ $parents=@(Kids $root) }
$hits=@()
foreach($p in $parents){
  $els = if($Scope -eq "windows"){ @($p) } else { Desc $p }
  foreach($e in $els){
    $n=[string]$e.Current.Name; if(-not $n){ continue }
    $ok = if($Exact){ $n.Trim() -eq $Name } else { $n -like "*$Name*" }
    if($ok){ $r=$e.Current.BoundingRectangle
      if($r.Width -gt 0 -and $r.Height -gt 0){
        $hits+=@{name=$n.Trim();type=$e.Current.ControlType.ProgrammaticName;rect=@([int]$r.X,[int]$r.Y,[int]$r.Width,[int]$r.Height);center=@([int]($r.X+$r.Width/2),[int]($r.Y+$r.Height/2))}
      } }
  }
}
@{count=$hits.Count;hits=$hits} | ConvertTo-Json -Compress -Depth 5
