# Runs every test file at the same time and reports each result. Ends with an error if any failed.
$python = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
$jobs = Get-ChildItem (Join-Path $PSScriptRoot "..\tests\test_*.py") | ForEach-Object {
    $out = New-TemporaryFile
    $p = Start-Process $python -ArgumentList "-m", "pytest", "`"$($_.FullName)`"", "-p", "no:cacheprovider" -PassThru -NoNewWindow -RedirectStandardOutput $out
    $null = $p.Handle  # keeps the exit code available after the process ends
    [pscustomobject]@{ Name = $_.Name; Process = $p; Out = $out }
}
$failed = 0
foreach ($j in $jobs) {
    $j.Process.WaitForExit()
    "== $($j.Name)"
    if ($j.Process.ExitCode -ne 0) { $failed = 1; Get-Content $j.Out } else { Get-Content $j.Out -Tail 1 }
    Remove-Item $j.Out
}
exit $failed
