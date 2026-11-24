# 把提测表格 HTML 直接写入 Windows 剪贴板（CF_HTML），用户 Ctrl+V 粘进邮件即为带框线的两列表格
# 用法：powershell -STA -NoProfile -ExecutionPolicy Bypass -File copy-table.ps1 -Path <html文件>
param(
  [Parameter(Mandatory = $true)][string]$Path
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $Path)) { throw "文件不存在: $Path" }
$html = Get-Content -LiteralPath $Path -Raw -Encoding UTF8

# 只复制表格本体，避免把页面标题/按钮一起带进邮件
$tableMatch = [regex]::Match($html, '(?is)<table.*?</table>')
$fragment = if ($tableMatch.Success) { $tableMatch.Value } else { $html }

# 纯文本兜底（邮件编辑器不支持富文本时仍可粘贴）
$plain = $fragment -replace '(?is)<br\s*/?>', "`r`n"
$plain = $plain -replace '(?is)</tr>', "`r`n"
$plain = $plain -replace '(?is)</td>', "`t"
$plain = $plain -replace '(?s)<[^>]+>', ''
$plain = [System.Net.WebUtility]::HtmlDecode($plain)
$plain = ($plain -split "`r`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' }) -join "`r`n"

# CF_HTML 头（偏移量为 UTF-8 字节数，固定宽度 10 位 -> 头部长度恒定，先探测再回填）
$pre = "<html><body><!--StartFragment-->"
$post = "<!--EndFragment--></body></html>"
$utf8 = [System.Text.Encoding]::UTF8

$headerFormat = "Version:0.9`r`nStartHTML:{0:D10}`r`nEndHTML:{1:D10}`r`nStartFragment:{2:D10}`r`nEndFragment:{3:D10}`r`n"
$headerLen = $utf8.GetByteCount(($headerFormat -f 0, 0, 0, 0))
$startFragment = $headerLen + $utf8.GetByteCount($pre)
$endFragment = $startFragment + $utf8.GetByteCount($fragment)
$endHtml = $endFragment + $utf8.GetByteCount($post)

$header = $headerFormat -f $headerLen, $endHtml, $startFragment, $endFragment

if ($utf8.GetByteCount($header) -ne $headerLen) { throw "CF_HTML 头长度异常: $($utf8.GetByteCount($header))" }

$cfHtml = $header + $pre + $fragment + $post

Add-Type -AssemblyName System.Windows.Forms
$dataObject = New-Object System.Windows.Forms.DataObject
$dataObject.SetData([System.Windows.Forms.DataFormats]::Html, $cfHtml)
$dataObject.SetData([System.Windows.Forms.DataFormats]::UnicodeText, $plain)
[System.Windows.Forms.Clipboard]::SetDataObject($dataObject, $true) | Out-Null

$bytes = $utf8.GetByteCount($cfHtml)
Write-Output "OK 已写入剪贴板 (HTML $bytes bytes, 纯文本兜底 $($plain.Length) 字符) <- $Path"
