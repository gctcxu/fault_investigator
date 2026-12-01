$ErrorActionPreference = "Stop"

$workspaceRoot = Split-Path -Parent $PSScriptRoot
$venvPath = Join-Path $workspaceRoot ".venv"
$pythonPath = Join-Path $venvPath "Scripts\python.exe"
$requirementsPath = Join-Path $workspaceRoot "fault_agent\requirements.txt"

Push-Location $workspaceRoot
try {
    if (-not (Test-Path -LiteralPath $pythonPath)) {
        py -3.10 -m venv $venvPath
    }

    & $pythonPath -m pip install --upgrade pip
    & $pythonPath -m pip install -r $requirementsPath
    & $pythonPath -c "from fastapi import FastAPI; from fastapi.middleware.cors import CORSMiddleware; from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage; import fault_agent.main; print('fault_agent dependencies: OK')"
}
finally {
    Pop-Location
}
