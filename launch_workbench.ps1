$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskPython=if($env:ANALOGPILOT_PYTHON){$env:ANALOGPILOT_PYTHON}else{Join-Path $PSScriptRoot '.venv\Scripts\python.exe'}
if(-not(Test-Path -LiteralPath $taskPython)){throw 'Create .venv and install requirements/demo-py312.txt first, or set ANALOGPILOT_PYTHON to your environment Python.'}
$env:ANALOGPILOT_PROJECT_ROOT=$PSScriptRoot
& $taskPython -m analogpilot.workbench --port 8765
