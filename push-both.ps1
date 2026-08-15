# =====================================================================
# push-both.ps1
#
# One-click dual-remote sync:
#   Sync the content of the given source branch (skills/ + dev/) to
#   BOTH remotes:
#     - gitee  : master      (origin)
#     - github : main        (via github-main)
#
# Notes:
#   - Works on Windows PowerShell 5.1 / PowerShell 7+.
#   - The source branch working tree must be clean.
#   - Content is source-of-truth: files existing on target but missing
#     on source WILL be removed, so both ends stay identical.
#
# Usage:
#   .\push-both.ps1                     # use current branch as source
#   .\push-both.ps1 -Branch fix/fw
#   .\push-both.ps1 -GiteeOnly          # only push gitee master
#   .\push-both.ps1 -GithubOnly         # only push github main
#   .\push-both.ps1 -Message "fix: my changes"
# =====================================================================

[CmdletBinding()]
param(
    [string]$Branch = "",
    [string]$Message = "",
    [switch]$GiteeOnly,
    [switch]$GithubOnly
)

# "Continue" so that non-fatal native stderr (e.g. git progress, lock
# warnings) never aborts the script; fatal errors are checked explicitly
# via $LASTEXITCODE in GitIn / callers.
$ErrorActionPreference = "Continue"

# Paths whose content is synced to both remotes (extend if needed)
$SyncPaths = @("skills", "dev")

# ---------------------------------------------------------------
# helpers
# ---------------------------------------------------------------
function GitIn([string]$Dir, [string[]]$CmdArgs) {
    if ($Dir) { & git -C $Dir @CmdArgs } else { & git @CmdArgs }
    if ($LASTEXITCODE -ne 0) { throw "git $($CmdArgs -join ' ') failed (exit $LASTEXITCODE)" }
}

function Remove-WorktreeDir([string]$Path) {
    if (-not $Path) { return }
    if (Test-Path $Path) {
        git worktree remove --force $Path *> $null
        git worktree prune *> $null
        # On Windows, git worktree remove can fail with "Permission denied"
        # when the IDE / antivirus briefly locks files. The worktree
        # registration is already gone at that point; remove the leftover
        # physical directory as a fallback (retry loop for transient locks).
        for ($i = 0; $i -lt 3 -and (Test-Path $Path); $i++) {
            Remove-Item -Recurse -Force $Path -ErrorAction SilentlyContinue
            Start-Sleep -Milliseconds 500
        }
    }
    git worktree prune *> $null
}

# Remove files that exist on target HEAD but not on the source branch
function Sync-DeletedFiles([string]$Wt, [string]$SourceBranch) {
    $branchFiles = @(git -C $Wt ls-tree -r --name-only $SourceBranch -- $SyncPaths)
    $headFiles   = @(git -C $Wt ls-tree -r --name-only HEAD -- $SyncPaths)
    foreach ($f in $headFiles) {
        if ($f -and ($branchFiles -notcontains $f)) {
            git -C $Wt rm -- "$f"
        }
    }
}

# Commit only if the worktree has changes (avoids empty-commit errors)
function Commit-IfDirty([string]$Wt, [string]$CommitMsg) {
    $dirty = git -C $Wt status --porcelain
    if ($dirty) {
        $msgFile = Join-Path $Wt ".syncmsg.tmp"
        $sw = New-Object System.IO.StreamWriter($msgFile, $false, (New-Object System.Text.UTF8Encoding($false)))
        $sw.Write($CommitMsg); $sw.Close()
        git -C $Wt add -A
        git -C $Wt commit --file=$msgFile
        Remove-Item $msgFile -ErrorAction SilentlyContinue
        return $true
    }
    return $false
}

# ---------------------------------------------------------------
# 0. resolve source branch / repo root
# ---------------------------------------------------------------
if (-not $Branch) { $Branch = git branch --show-current }
if (-not $Branch) { throw "Cannot determine current branch." }
git rev-parse --verify --quiet $Branch *> $null
if ($LASTEXITCODE -ne 0) { throw "Branch '$Branch' does not exist." }

$RepoRoot = git rev-parse --show-toplevel
if (-not $RepoRoot) { throw "Not inside a git repository." }

Write-Host "== Sync source branch : $Branch"
Write-Host "== Repo root          : $RepoRoot"

# source branch working tree must be clean
$status = git status --porcelain
if ($status) {
    Write-Host "Working tree of '$Branch' has uncommitted changes:" -ForegroundColor Yellow
    Write-Host $status
    throw "Please commit or stash changes first."
}

if (-not $Message) { $Message = "sync: sync skills/dev content to gitee master and github main" }

$WtMaster = Join-Path $RepoRoot ".tmp-push-master"
$WtGithub = Join-Path $RepoRoot ".tmp-push-github"
Remove-WorktreeDir $WtMaster
Remove-WorktreeDir $WtGithub

try {
    # =============================================================
    # gitee (master)
    # =============================================================
    if (-not $GithubOnly) {
        Write-Host "[1/2] syncing to gitee master ..." -ForegroundColor Cyan

        if ($Branch -eq "master") {
            GitIn "" @("push", "origin", "master")
        }
        else {
            git worktree add $WtMaster master *> $null
            if ($LASTEXITCODE -ne 0) { throw "Cannot create worktree for 'master' (maybe checked out elsewhere)." }

            # try fast-forward merge first
            git -C $WtMaster merge --ff-only $Branch *> $null
            $ff = ($LASTEXITCODE -eq 0)
            if (-not $ff) {
                Write-Host "  master cannot fast-forward, falling back to content sync" -ForegroundColor Yellow
                foreach ($p in $SyncPaths) { GitIn $WtMaster @("checkout", $Branch, "--", $p) }
                Sync-DeletedFiles $WtMaster $Branch
            }

            $changed = Commit-IfDirty $WtMaster $Message
            if ($changed) { Write-Host "  committed on master: $Message" }
            else          { Write-Host "  master already up to date (nothing to commit)" }

            GitIn $WtMaster @("push", "origin", "master")
            git worktree remove --force $WtMaster *> $null
            git worktree prune *> $null
        }
        Write-Host "  [gitee] DONE" -ForegroundColor Green
    }

    # =============================================================
    # github (main via github-main)
    # =============================================================
    if (-not $GiteeOnly) {
        Write-Host "[2/2] syncing to github main ..." -ForegroundColor Cyan

        if ($Branch -eq "github-main") {
            GitIn "" @("push", "github", "HEAD:main")
        }
        else {
            git worktree add $WtGithub github-main *> $null
            if ($LASTEXITCODE -ne 0) { throw "Cannot create worktree for 'github-main' (maybe checked out elsewhere)." }

            foreach ($p in $SyncPaths) { GitIn $WtGithub @("checkout", $Branch, "--", $p) }
            Sync-DeletedFiles $WtGithub $Branch

            $changed = Commit-IfDirty $WtGithub $Message
            if ($changed) { Write-Host "  committed on github-main: $Message" }
            else          { Write-Host "  github-main already up to date (nothing to commit)" }

            GitIn $WtGithub @("push", "github", "HEAD:main")
            git worktree remove --force $WtGithub *> $null
            git worktree prune *> $null
        }
        Write-Host "  [github] DONE" -ForegroundColor Green
    }

    Write-Host "== All done ==" -ForegroundColor Green
}
finally {
    Remove-WorktreeDir $WtMaster
    Remove-WorktreeDir $WtGithub
}
