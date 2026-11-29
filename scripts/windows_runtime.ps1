param([Parameter(ValueFromRemainingArguments = $true)][string[]]$LaunchArgs)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$packageUrl = 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg'
$packageHash = '0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8'
$cache = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Hunterilka\Python'
$requirements = Join-Path $root 'requirements.txt'
$key = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash.ToLowerInvariant().Substring(0, 16)
$name = "3.12.10-x64-$key"
$installed = Join-Path $cache $name
$python = Join-Path $installed 'tools\python.exe'

try {
    [void][IO.Directory]::CreateDirectory($cache)
    $mutex = [Threading.Mutex]::new($false, "Local\Hunterilka-Python-$name")
    try {
        try { [void]$mutex.WaitOne() } catch [Threading.AbandonedMutexException] { }
        try {
            if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
                Write-Host 'Первый запуск. Готовлю Python и библиотеки для Хантерилки. Оставьте это окно открытым.'
                $temp = Join-Path $cache ([Guid]::NewGuid().ToString('N'))
                [void][IO.Directory]::CreateDirectory($temp)
                try {
                    $package = Join-Path $temp 'python.nupkg'
                    $staging = Join-Path $temp 'runtime'
                    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
                    $web = [Net.WebClient]::new()
                    try { $web.DownloadFile($packageUrl, $package) } finally { $web.Dispose() }
                    if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $packageHash) {
                        throw 'Загруженный файл Python повреждён. Повторите запуск.'
                    }
                    Add-Type -AssemblyName System.IO.Compression.FileSystem
                    [IO.Compression.ZipFile]::ExtractToDirectory($package, $staging)
                    $setupPython = Join-Path $staging 'tools\python.exe'
                    $env:PYTHONNOUSERSITE = '1'
                    & $setupPython -m pip --disable-pip-version-check install --only-binary=:all: --no-warn-script-location -r $requirements
                    if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить библиотеки. Проверьте интернет и повторите запуск.' }
                    & $setupPython -c 'import catboost, networkx, numpy, pandas, psycopg, pyarrow, pyvis, sklearn, streamlit'
                    if ($LASTEXITCODE -ne 0) { throw 'Проверка библиотек завершилась ошибкой.' }
                    [IO.Directory]::Move($staging, $installed)
                } finally {
                    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
                }
            }
        } finally { $mutex.ReleaseMutex() }
    } finally { $mutex.Dispose() }
    $env:PYTHONNOUSERSITE = '1'
    & $python -u (Join-Path $root 'scripts\start_docker.py') @LaunchArgs
    exit $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine('Запуск остановлен. ' + $_.Exception.Message)
    exit 1
}
