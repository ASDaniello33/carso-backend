Get-CimInstance Win32_Process -Filter "ProcessId=12432 OR ProcessId=19960 OR ProcessId=18712" |
  Select-Object ProcessId, Name, CommandLine |
  Format-List
