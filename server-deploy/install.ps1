param(
    [switch]$Uninstall,
    [switch]$UpdateGlobalGuidance
)
$ErrorActionPreference = 'Stop'
$deliveryToolRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$deliveryToolName = Split-Path -Leaf $deliveryToolRoot
if ($deliveryToolName -notin @('project-check', 'release-package', 'server-deploy')) {
    throw 'Run this installer from one of the three tool directories.'
}
$deliverySkillsRoot = Join-Path $env:USERPROFILE '.agents\skills'
$deliveryLink = Join-Path $deliverySkillsRoot $deliveryToolName
New-Item -ItemType Directory -Force -Path $deliverySkillsRoot | Out-Null
$deliveryExisting = Get-Item -LiteralPath $deliveryLink -Force -ErrorAction SilentlyContinue
if ($deliveryExisting) {
    if ($deliveryExisting.LinkType -notin @('Junction', 'SymbolicLink') -or
        [System.IO.Path]::GetFullPath([string]$deliveryExisting.Target) -ne $deliveryToolRoot) {
        throw "Existing skill path is not this tool's link; retained: $deliveryLink"
    }
    if ($Uninstall) {
        # Delete only the checked junction itself; never recurse into its target.
        $deliveryExisting.Delete()
        Write-Output "Removed skill link: $deliveryLink"
    } else {
        Write-Output "Skill link already correct: $deliveryLink"
    }
} elseif (-not $Uninstall) {
    New-Item -ItemType Junction -Path $deliveryLink -Target $deliveryToolRoot | Out-Null
    Write-Output "Installed skill: $deliveryLink -> $deliveryToolRoot"
}
if ($UpdateGlobalGuidance -and -not $Uninstall) {
    $deliveryCodexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
    $deliveryGuidancePath = Join-Path $deliveryCodexRoot 'AGENTS.md'
    New-Item -ItemType Directory -Force -Path $deliveryCodexRoot | Out-Null
    $deliveryBegin = '<!-- delivery-tools:begin -->'
    $deliveryEnd = '<!-- delivery-tools:end -->'
    $deliveryBlock = @'
<!-- delivery-tools:begin -->
# Cross-project verification and delivery

- For tests, builds and web acceptance, prefer the available project-check skill; select checks appropriate to the requested change.
- For an isolated release candidate and certified package, prefer the available release-package skill.
- For an authorized deployment or online inspection, prefer the available server-deploy skill. A check or package request alone does not authorize publication.
- For a new project, first read its applicable AGENTS.md, README, manifests and deployment contract. Reuse existing scripts, then create/review .delivery/project.json if useful; ask only for necessary missing facts.
- Bind release checks to the actual candidate and artifacts. Preserve concurrent work, project release locks, target-platform validation and existing rollback rules.
- Tool source and the usage index live under D:/开发tool. Browser work continues to use the installed ego-browser skill and official ego-browser nodejs API, with its session, user-control and cleanup rules.
<!-- delivery-tools:end -->
'@
    $deliveryPrevious = if (Test-Path -LiteralPath $deliveryGuidancePath) { [IO.File]::ReadAllText($deliveryGuidancePath) } else { '' }
    $deliveryPattern = [regex]::Escape($deliveryBegin) + '[\s\S]*?' + [regex]::Escape($deliveryEnd)
    $deliveryNext = if ($deliveryPrevious.Contains($deliveryBegin)) {
        if (-not $deliveryPrevious.Contains($deliveryEnd)) { throw 'Unclosed delivery guidance marker; retained original file.' }
        [regex]::Replace($deliveryPrevious, $deliveryPattern, [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $deliveryBlock })
    } else { $deliveryPrevious.TrimEnd() + "`r`n`r`n" + $deliveryBlock + "`r`n" }
    if ($deliveryNext -ne $deliveryPrevious) {
        if (Test-Path -LiteralPath $deliveryGuidancePath) {
            $deliveryBackup = Join-Path $deliveryToolRoot ('runs\setup-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N') + '\AGENTS.before.md')
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $deliveryBackup) | Out-Null
            Copy-Item -LiteralPath $deliveryGuidancePath -Destination $deliveryBackup
            Write-Output "Previous guidance saved: $deliveryBackup"
        }
        [IO.File]::WriteAllText($deliveryGuidancePath, $deliveryNext, (New-Object Text.UTF8Encoding($false)))
        Write-Output "Updated global guidance: $deliveryGuidancePath"
    }
}
