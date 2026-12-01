<#
Sets up a computer for WeSports development, or brings one up to date.
Safe to run again: personal files are preserved; shared instructions are refreshed.

  powershell -ExecutionPolicy Bypass -File bootstrap.ps1
  powershell -ExecutionPolicy Bypass -File bootstrap.ps1 -Personal yourname/dev-env
  powershell -ExecutionPolicy Bypass -File bootstrap.ps1 -DryRun

-Root and -Personal are remembered in ~/.ws-dev-env.json, so a re-run needs
no arguments. Secrets and SSH keys are never copied: each computer logs in and
gets a key of its own.
#>
param(
    [string]$Personal,  # owner/repo of your own layer, same layout as this repo
    [string]$Root,      # where repos are cloned, default ~/source/repos
    [switch]$DryRun     # show what would happen, change nothing
)

$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
. (Join-Path $here 'lib.ps1')

$config = Get-DevEnvConfig
if ($Root) { $config.root = $Root }
if ($Personal) { $config.personal = $Personal }

function Step($text) { Write-Host "`n=== $text" -ForegroundColor Cyan }

function Act($what, [scriptblock]$do) {
    if ($DryRun) { Write-Host "   would: $what" -ForegroundColor DarkGray }
    else { Write-Host "   $what"; & $do }
}

function Refresh-Path {
    # winget writes PATH to the registry, not into this running window.
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# Adds a folder to the user's PATH for good, not just this window. Written
# through the registry so that entries like %USERPROFILE% stay unexpanded;
# [Environment]::SetEnvironmentVariable would write them out in full.
function Add-UserPath($dir) {
    if (-not $dir -or -not (Test-Path $dir)) { return }
    $key = Get-Item 'HKCU:\Environment'
    $raw = $key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
    if (($raw -split ';') -contains $dir.TrimEnd('\')) { return }
    # Keep the value's own type: PATH is normally REG_EXPAND_SZ, and writing it
    # back as REG_SZ would stop any %VAR% in it from expanding.
    $kind = try { $key.GetValueKind('Path') } catch { 'ExpandString' }
    Act "add $dir to your PATH" {
        $value = if ($raw) { "$raw;$dir" } else { $dir }
        Set-ItemProperty -Path 'HKCU:\Environment' -Name Path -Value $value -Type $kind
    }
    $env:Path += ";$dir"
}

# Layers: this repo, then the personal one once it is cloned.
function Layers {
    $l = @($here)
    if ($config.personal) {
        $p = Join-Path $config.root ($config.personal.Split('/')[1])
        if (Test-Path $p) { $l += $p }
    }
    $l
}

# --- 1. Programs -------------------------------------------------------------
# packages.json is shared with bootstrap.sh (Mac): one list, one winget id and
# one brew id per native package. npm packages run after Node and PATH refresh.
function Install-Packages($layer) {
    $file = Join-Path $layer 'packages.json'
    if (-not (Test-Path $file)) { return }
    $manifest = Get-Content $file -Raw | ConvertFrom-Json
    foreach ($pkg in $manifest.packages) {
        if (-not $pkg.winget) { continue }
        Act "winget install $($pkg.name)" {
            winget install --id $pkg.winget -e --accept-package-agreements --accept-source-agreements
        }
    }
    Refresh-Path
    foreach ($pkg in $manifest.packages) {
        if (-not $pkg.windows_script) { continue }
        if (Has $pkg.name) { Write-Host "   exists: $($pkg.name)"; continue }
        Act "install $($pkg.name) with its official installer" {
            & (Join-Path $layer $pkg.windows_script)
        }
    }
    Refresh-Path
    foreach ($pkg in $manifest.packages) {
        if (-not $pkg.npm) { continue }
        if (Has $pkg.name) { Write-Host "   exists: $($pkg.name)"; continue }
        Act "npm install -g $($pkg.npm)" {
            if (-not (Has 'npm.cmd')) { throw 'npm is missing; Node.js installation must succeed first.' }
            npm.cmd install -g $pkg.npm
            if ($LASTEXITCODE -ne 0) { throw "npm installation failed: $($pkg.npm)" }
            Add-UserPath ((npm.cmd prefix -g) | Select-Object -Last 1)
        }
    }
}

Step 'Programs'
Install-Packages $here
if (-not (Has 'pnpm')) { Act 'npm install -g pnpm@9' { npm install -g pnpm@9 } }

# --- 2. Git and GitHub -------------------------------------------------------
Step 'Git and GitHub'
if (-not (git config --global user.email)) {
    Write-Warning "git has no user.email. Set it with: git config --global user.email you@wesportsgroup.com"
}
if (-not (git config --global user.name)) {
    Write-Warning "git has no user.name. Set it with: git config --global user.name 'Your Name'"
}
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { Act 'gh auth login (a browser window opens)' { gh auth login --hostname github.com --git-protocol https --web } }
Act 'gh auth setup-git' { gh auth setup-git }

# Protect local project secrets in every repository. Preserve any configured
# excludes file and append a clearly marked, idempotent block to it.
$excludeFile = git config --global --path --get core.excludesFile 2>$null
if ($LASTEXITCODE -ne 0 -or -not $excludeFile) {
    $excludeFile = Join-Path $HOME '.ws-dev-env-gitignore'
    Act "git config --global core.excludesFile $excludeFile" {
        git config --global core.excludesFile $excludeFile
    }
}
$ignoreStart = '# ws-dev-env local secret files'
$ignoreEnd = '# end ws-dev-env local secret files'
$ignoreContent = if (Test-Path $excludeFile) { Get-Content $excludeFile -Raw } else { '' }
if ($ignoreContent -notmatch [regex]::Escape($ignoreStart)) {
    Act "add local secret ignores to $excludeFile" {
        $parent = Split-Path -Parent $excludeFile
        if ($parent) { New-Item -ItemType Directory -Force $parent | Out-Null }
        $block = @(
            $ignoreStart, '.hidden', '.env', '.env.*', '!.env.example',
            '.dev.vars', '.dev.vars.*', '!.dev.vars.example', $ignoreEnd, ''
        ) -join "`n"
        $prefix = if ($ignoreContent -and -not $ignoreContent.EndsWith("`n")) { "`n" } else { '' }
        [System.IO.File]::AppendAllText($excludeFile, $prefix + $block, [System.Text.UTF8Encoding]::new($false))
    }
}

# --- 3. Repos ----------------------------------------------------------------
function Clone($repo) {
    $path = Join-Path $config.root ($repo.Split('/')[1])
    if (Test-Path $path) { Write-Host "   exists: $repo"; return }
    Act "clone $repo" { gh repo clone $repo $path }
}

Step "Repos in $($config.root)"
Act "mkdir $($config.root)" { New-Item -ItemType Directory -Force $config.root | Out-Null }
if ($config.personal) { Clone $config.personal }
foreach ($layer in Layers) {
    if ($layer -ne $here) { Install-Packages $layer }
    $list = Join-Path $layer 'repos.txt'
    if (Test-Path $list) {
        Get-Content $list | Where-Object { $_ -match '^\s*[^#\s]' } | ForEach-Object { Clone $_.Trim() }
    }
}

# --- 4. Shared instructions and agent skills ---------------------------------
Step 'Claude and Codex instructions'
if (-not (Has 'python')) { throw 'Python is required to synchronize the shared instructions.' }
$syncArgs = @((Join-Path $here 'sync-instructions.py'))
if ($DryRun) { $syncArgs += '--dry-run' }
python @syncArgs
if ($LASTEXITCODE -ne 0) { throw 'Instruction synchronization failed.' }
$claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }

# Personal layers keep their existing Claude-specific imports.
$memory = Join-Path $claude 'CLAUDE.md'
$current = if (Test-Path $memory) { Get-Content $memory -Raw } else { '' }
foreach ($layer in Layers) {
    if ($layer -eq $here) { continue }
    $file = Join-Path $layer 'claude\CLAUDE.md'
    if (-not (Test-Path $file)) { continue }
    $line = '@' + (Get-ImportPath $file)
    if ($current -and $current.Contains($line)) { Write-Host "   imported: $line"; continue }
    Act "add $line to $memory" { Add-Content -Path $memory -Value "`n$line" -Encoding UTF8 }
}

# wsg: Microsoft 365, Teams, Arena and one-time secret links, with its own skill.
Step 'wsg-cli'
if (-not (Has 'python')) {
    Write-Warning "python is missing, so wsg-cli was skipped. Open a new terminal and run this script again."
} else {
    python -m wsg --version *> $null
    if ($LASTEXITCODE -ne 0) {
        Act 'pip install wsg-cli' { python -m pip install --user --upgrade git+https://github.com/Wesports-Scandinavia-AB/wsg-cli }
    } else {
        Write-Host '   exists: wsg-cli (update it with: wsg update)'
    }
    # pip --user puts wsg.exe in a Scripts folder the Python installer leaves
    # off PATH, so the bare 'wsg' the rules and the skill use would not run.
    if (-not (Has 'wsg')) {
        Add-UserPath (python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))")
    }
}

# One shared installer handles all coding agents declared in packages.json.
Step 'Agent skills'
$skillArgs = @((Join-Path $here 'sync-skills.py'), '--with-wsg')
foreach ($layer in Layers) {
    if ($layer -ne $here) { $skillArgs += @('--layer', $layer) }
}
if ($DryRun) { $skillArgs += '--dry-run' }
python @skillArgs
if ($LASTEXITCODE -ne 0) { throw 'Skill synchronization failed.' }

# --- 5. SSH key for this computer --------------------------------------------
Step 'SSH key'
$key = Join-Path $HOME '.ssh\id_ed25519'
if (Test-Path $key) {
    Write-Host "   exists: $key"
} else {
    Act "ssh-keygen $key" {
        New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
        # '""' because Windows PowerShell drops a bare empty argument.
        ssh-keygen -t ed25519 -f $key -N '""' -C "$env:USERNAME@$env:COMPUTERNAME"
    }
}
if (Test-Path "$key.pub") {
    Write-Host "   public key, safe to send to whoever adds it on a server:"
    Write-Host "   $(Get-Content "$key.pub")" -ForegroundColor Yellow
}

# --- 6. Done -----------------------------------------------------------------
if (-not $DryRun) { Save-DevEnvConfig $config }

Step 'Installed'
foreach ($cmd in 'git', 'gh', 'node', 'pnpm', 'python', 'wsg', 'code', 'claude', 'codex', 'herdr') {
    if (Has $cmd) { Write-Host "   OK       $cmd" -ForegroundColor Green }
    else { Write-Host "   MISSING  $cmd  (open a new terminal and run again)" -ForegroundColor Yellow }
}
Write-Host "`nNext: run 'claude' or 'codex' and log in to the corresponding account, then 'wsg graph login'." -ForegroundColor Cyan
