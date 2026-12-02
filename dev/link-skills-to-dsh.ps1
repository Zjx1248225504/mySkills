$ErrorActionPreference = 'Stop'

$src = 'D:\wwwroot\my-toolkit\mu-skills\skills'
$dst = Join-Path $env:USERPROFILE '.dsh\skills'

if (-not (Test-Path -LiteralPath $src)) {
    throw "source not found: $src"
}

New-Item -ItemType Directory -Force -Path $dst | Out-Null

Get-ChildItem -LiteralPath $src -Directory | Sort-Object Name | ForEach-Object {
    $source = $_.FullName
    $target = Join-Path $dst $_.Name
    $hasSkillMd = Test-Path -LiteralPath (Join-Path $source 'SKILL.md')

    if (Test-Path -LiteralPath $target) {
        $item = Get-Item -LiteralPath $target -Force
        if ($item.LinkType -and $item.Target -and ($item.Target -contains $source -or $item.Target -eq $source)) {
            [pscustomobject]@{ Skill = $_.Name; Action = 'skip (already linked)'; SkillMd = $hasSkillMd }
            return
        }
        [pscustomobject]@{ Skill = $_.Name; Action = 'CONFLICT (exists, not a link to source)'; SkillMd = $hasSkillMd }
        return
    }

    New-Item -ItemType Junction -Path $target -Target $source | Out-Null
    [pscustomobject]@{ Skill = $_.Name; Action = 'linked'; SkillMd = $hasSkillMd }
} | Format-Table -AutoSize
