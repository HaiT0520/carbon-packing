param([Parameter(Mandatory=$true)][string]$RobotIP, [int]$Port=8765)
$ErrorActionPreference='Stop'
$url="http://${RobotIP}:${Port}/mcp"
$secure=Read-Host '输入队内MCP token（不会显示）' -AsSecureString
$token=[System.Net.NetworkCredential]::new('', $secure).Password
if ([string]::IsNullOrWhiteSpace($token)) { throw 'token不能为空' }
$headers=@{Authorization="Bearer $token";Accept='application/json, text/event-stream'}
$body=@{jsonrpc='2.0';id=1;method='initialize';params=@{protocolVersion='2025-03-26';capabilities=@{};clientInfo=@{name='codex-prime-lite-preflight';version='1.0'}}}|ConvertTo-Json -Depth 5 -Compress
$response=Invoke-WebRequest -Uri $url -Method Post -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 15
if ($response.StatusCode -ne 200 -or $response.Content -notmatch 'serverInfo') { throw 'MCP初始化未通过，未修改Codex配置' }
$config=Join-Path $env:USERPROFILE '.codex/config.toml'
$backup="$config.prime-lite.$(Get-Date -Format yyyyMMdd-HHmmss).bak"
Copy-Item -LiteralPath $config -Destination $backup
[Environment]::SetEnvironmentVariable('PRIME_LITE_MCP_TOKEN',$token,'User')
$env:PRIME_LITE_MCP_TOKEN=$token
codex mcp add prime-lite --url $url --bearer-token-env-var PRIME_LITE_MCP_TOKEN
if ($LASTEXITCODE -ne 0) { throw "配置失败，备份在 $backup" }
codex mcp get prime-lite
Write-Host "配置已写入，备份：$backup。完全退出并重新打开Codex后，先枚举工具及读取状态；本脚本不发送运动命令。"
