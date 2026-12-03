param(
    [string]$DatabaseEnv = '../audit/develop-161ee75/.env',
    [string]$DatabasePort = '55439',
    [string]$DatabaseName,
    [string]$Python = '../../.venv/Scripts/python.exe',
    [int]$Port = 8518,
    [switch]$Verify,
    [switch]$Regression
)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!$env:DATABASE_URL) {
    $settings = Get-Content -LiteralPath $DatabaseEnv -Raw | ConvertFrom-StringData
    $login = [uri]::EscapeDataString($settings.POSTGRES_USER)
    $secret = [uri]::EscapeDataString($settings.POSTGRES_PASSWORD)
    $database = [uri]::EscapeDataString($(if ($DatabaseName) { $DatabaseName } else { $settings.POSTGRES_DB }))
    $env:DATABASE_URL = "postgresql://${login}:${secret}@127.0.0.1:${DatabasePort}/${database}"
}
$env:PYTHONPATH = (Resolve-Path src).Path
$env:TREE_CBIR_STRUCTURE_GALLERY = 'spatial-gradient-corpus-v1'
if (!$env:TREE_CBIR_ORIGINALS -and (Test-Path -LiteralPath '../../data/processed')) {
    $env:TREE_CBIR_ORIGINALS = (Resolve-Path '../../data/processed').Path
}
$env:PYTHONIOENCODING = 'utf-8'
if ($Regression) {
    if (!$DatabaseName) { throw 'Use a disposable -DatabaseName for regression fixtures.' }
    $env:TREE_CBIR_STRUCTURE_GALLERY = $null
    & $Python -m pytest -q --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=../redesign/acceptance/regression.xml
} elseif ($Verify) {
    & $Python scripts/verify_spatial_acceptance.py
} else {
    & $Python -m streamlit run app.py --server.address=127.0.0.1 --server.port=$Port --server.headless=true --browser.gatherUsageStats=false
}
exit $LASTEXITCODE
