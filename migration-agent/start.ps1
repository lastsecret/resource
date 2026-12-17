$ErrorActionPreference = 'Stop'
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 -X utf8 "$PSScriptRoot\dispatch.py" @args
} else {
    & python -X utf8 "$PSScriptRoot\dispatch.py" @args
}
exit $LASTEXITCODE
