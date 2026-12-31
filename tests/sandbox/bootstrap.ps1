# Runs inside Windows Sandbox (started by tests/sandbox/run_sandbox.py): a fresh Windows with nothing installed.
# C:\sjj-in (read-only): the release zip and this script; C:\sjj-out (writable, the host's run folder): the logs and
# result.json. Steps, each logged to C:\sjj-out\<step>.log:
#   prepare  - no administrator prompt (UAC) in the Sandbox: nobody is there to click it, and the .NET and Python
#              installers ask for one; Smart App Control off (a real user must turn it off too, the README
#              says why; here its evaluation mode made every MSI wait 2 minutes)
#   unzip    - unpack the release zip to C:\sjj
#   startcmd - start.cmd --cli --help with "Y" piped in: no Python and no winget (the Sandbox has none), so it offers
#              to install both, then makes .venv, installs requirements.txt and shows make_all.py's help
#   install  - tools\install_requirements.py with the items of C:\sjj-in\items.txt
#   check    - the window's requirement finders (sjjgui.requirements): which rows are green now
param()
$ErrorActionPreference = 'Continue'
$in = 'C:\sjj-in'
$out = 'C:\sjj-out'
$result = [ordered]@{ started = (Get-Date).ToString('s'); steps = [ordered]@{} }

function Save-Result {
    $result | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 "$out\result.json"
}

function Step($name, [scriptblock]$body) {
    $t0 = Get-Date
    try {
        $code = & $body *>&1 | Tee-Object -FilePath "$out\$name.log" | Select-Object -Last 1
        $rc = $global:LASTEXITCODE
        $ok = ($rc -eq 0 -or $rc -eq $null)
    } catch {
        $_ | Out-File -Append "$out\$name.log"
        $ok = $false; $rc = -1
    }
    $result.steps[$name] = [ordered]@{ ok = $ok; exit = $rc; seconds = [int]((Get-Date) - $t0).TotalSeconds }
    Save-Result
    return $ok
}

Save-Result

# the installers' own logs (%TEMP%), copied to the host every 20 s: what a stalled install waits for is visible live
New-Item -ItemType Directory "$out\installer-logs" -Force | Out-Null
$copier = Start-Job -ArgumentList $env:TEMP, "$out\installer-logs" {
    param($tmp, $dest)
    while ($true) {
        Get-ChildItem $tmp -Filter *.log -Recurse -ErrorAction SilentlyContinue |
            Copy-Item -Destination $dest -Force -ErrorAction SilentlyContinue
        foreach ($log in 'Microsoft-Windows-CAPI2/Operational', 'Microsoft-Windows-CodeIntegrity/Operational') {
            $name = ($log -split '[-/]')[2]
            # the XML: the details (URLs, durations, file names) are not in the message text
            Get-WinEvent -LogName $log -MaxEvents 400 -ErrorAction SilentlyContinue |
                ForEach-Object { $_.ToXml() } | Out-File -Encoding utf8 -Width 2000 "$dest\events-$name.xml" -Force
        }
        Start-Sleep 20
    }
}

Step 'prepare' {
    Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -Name ConsentPromptBehaviorAdmin -Value 0 -ErrorAction Stop
    'administrator prompts: off'
    # Smart App Control: a real user must turn it off too (README). The Sandbox runs it in evaluation mode, and with it
    # every MSI's signature check waited exactly 2 minutes (Python's ten MSIs took 20 minutes; off: 15 seconds).
    # Off, and the policies refreshed at once (no restart).
    Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name VerifiedAndReputablePolicyState -Value 0 -Type DWord -ErrorAction Stop
    CiTool.exe --refresh --json
    'Smart App Control: off'
    (CiTool.exe --list-policies --json | Out-String | ConvertFrom-Json).Policies |
        Where-Object { $_.IsEnforced } | ForEach-Object { "  enforced policy: $($_.FriendlyName)" }
    # diagnostics of that wait: CryptoAPI logs every network retrieval with its URL and time (exported with the logs)
    wevtutil sl Microsoft-Windows-CAPI2/Operational /e:true
    'CAPI2 log: on'
    $global:LASTEXITCODE = 0
} | Out-Null

Step 'unzip' {
    $zip = Get-ChildItem "$in\*.zip" | Select-Object -First 1
    Expand-Archive $zip.FullName -DestinationPath C:\sjj -Force
    $global:LASTEXITCODE = 0
} | Out-Null
$app = (Get-ChildItem C:\sjj -Directory | Select-Object -First 1).FullName
$result.app = $app

Step 'startcmd' {
    'Y' | cmd /c "`"$app\start.cmd`" --cli --help"
    $global:LASTEXITCODE = $LASTEXITCODE
} | Out-Null

$py = "$app\.venv\Scripts\python.exe"
$items = (Get-Content "$in\items.txt" -ErrorAction SilentlyContinue) -split '\s+' | Where-Object { $_ }
$result.items = $items
if (Test-Path $py) {
    Step 'install' {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') + ";$env:LOCALAPPDATA\Microsoft\WindowsApps"
        & $py -u "$app\tools\install_requirements.py" @items
        $global:LASTEXITCODE = $LASTEXITCODE
    } | Out-Null
    Step 'check' {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        & $py -u "$in\check_requirements.py" "$app\tools" "$out\requirements.json"
        $global:LASTEXITCODE = $LASTEXITCODE
    } | Out-Null
}

Stop-Job $copier -ErrorAction SilentlyContinue
Get-ChildItem $env:TEMP -Filter *.log -Recurse -ErrorAction SilentlyContinue |
    Copy-Item -Destination "$out\installer-logs" -Force -ErrorAction SilentlyContinue

$result.finished = (Get-Date).ToString('s')
Save-Result
New-Item -ItemType File "$out\done" -Force | Out-Null
