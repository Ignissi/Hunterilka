$LaunchArgs = @($args)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$packageUrl = 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg'
$packageHash = '0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8'
$cache = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Hunterilka\Python'
$requirements = Join-Path $root 'requirements.txt'
$key = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash.ToLowerInvariant().Substring(0, 16)
$name = "3.12.10-x64-$key"
$reference = Join-Path $cache "$name.current"
$python = Join-Path (Join-Path $cache $name) 'tools\python.exe'

try {
    [void][IO.Directory]::CreateDirectory($cache)
    $mutex = [Threading.Mutex]::new($false, "Local\Hunterilka-Python-$name")
    try {
        try { [void]$mutex.WaitOne() } catch [Threading.AbandonedMutexException] { }
        try {
            if (Test-Path -LiteralPath $reference -PathType Leaf) {
                $instance = [IO.File]::ReadAllText($reference).Trim()
                if ($instance -match '^[0-9a-f]{32}$') {
                    $python = Join-Path (Join-Path $cache $instance) 'tools\python.exe'
                }
            }
            if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
                Write-Host 'Первый запуск. Готовлю Python и библиотеки для Хантерилки. Оставьте это окно открытым.'
                $instance = [Guid]::NewGuid().ToString('N')
                $installed = Join-Path $cache $instance
                $python = Join-Path $installed 'tools\python.exe'
                $package = Join-Path $cache "$instance.nupkg"
                $ready = $false
                try {
                    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
                    $web = [Net.WebClient]::new()
                    try { $web.DownloadFile($packageUrl, $package) } finally { $web.Dispose() }
                    if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $packageHash) {
                        throw 'Загруженный файл Python повреждён. Повторите запуск.'
                    }
                    Add-Type -AssemblyName System.IO.Compression.FileSystem
                    [IO.Compression.ZipFile]::ExtractToDirectory($package, $installed)
                    $env:PYTHONNOUSERSITE = '1'
                    & $python -m pip --disable-pip-version-check install --only-binary=:all: --no-warn-script-location -r $requirements
                    if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить библиотеки. Проверьте интернет и повторите запуск.' }
                    & $python -c 'import catboost, networkx, numpy, pandas, psycopg, pyarrow, pyvis, sklearn, streamlit'
                    if ($LASTEXITCODE -ne 0) { throw 'Проверка библиотек завершилась ошибкой.' }
                    # Публикуем только имя проверенной среды. Загруженные в Windows DLL остаются на месте.
                    [IO.File]::WriteAllText($reference, $instance)
                    $ready = $true
                } finally {
                    Remove-Item -LiteralPath $package -Force -ErrorAction SilentlyContinue
                    if (-not $ready) {
                        Remove-Item -LiteralPath $installed -Recurse -Force -ErrorAction SilentlyContinue
                    }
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
