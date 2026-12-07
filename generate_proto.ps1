$ErrorActionPreference = "Stop"

$out = "shared/generated"
if (-not (Test-Path $out)) { New-Item -ItemType Directory -Path $out | Out-Null }

# Створити __init__.py щоб тека стала Python-пакетом
"" | Out-File "$out/__init__.py" -Encoding utf8

python -m grpc_tools.protoc `
    --proto_path=proto `
    --python_out=$out `
    --grpc_python_out=$out `
    --pyi_out=$out `
    proto/benchmark.proto

# Виправити імпорти у згенерованому файлі (поширена проблема protoc для Python)
$pb2_grpc = Get-Content "$out/benchmark_pb2_grpc.py" -Raw
$pb2_grpc = $pb2_grpc -replace "import benchmark_pb2", "from . import benchmark_pb2"
Set-Content "$out/benchmark_pb2_grpc.py" -Value $pb2_grpc

Write-Host "Generated successfully into $out"