$ErrorActionPreference = "Stop"
$env:PYTHONPATH = "$PSScriptRoot/src"
py -m unittest discover -s "$PSScriptRoot/src/rq1_controller/tests" -p "test_*.py" -v
