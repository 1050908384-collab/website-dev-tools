---
name: server-deploy
description: "Deploy a verified release package over OpenSSH, inspect active releases and verify online health, assets and optional database heads. Use for 部署上线、SSH 发布、检查线上版本. Supports configured Linux static and existing new-host release helpers."
---

# Server Deploy

Entry: `D:/开发tool/server-deploy/scripts/deploy.py` (or adjacent scripts). Read project AGENTS.md and the current deployment contract first. Reuse the user's existing SSH agent/config and approved deployment identity. Vibe-SSH is design reference only; this tool uses OpenSSH.

- Read [adapters](references/adapters.md) when onboarding or changing deployment configuration. `plan --config <file>` has no network side effects. Select the actual adapter; do not claim Compose or arbitrary services are implemented.
- A request to inspect or verify is read-only. A deployment requires the user's task authorization; existing explicit authorization persists, so do not ask again for routine steps already covered. Installation/global guidance is not standing permission to publish unrelated projects.
- `inspect` captures active state. `preflight --package <package.json>` verifies local evidence, uploads and checks the candidate. `deploy --receipt <preflight-report>` publishes the exact preflight package and rechecks baseline inside the project's release lock.
- `verify --receipt <deploy-report>` checks the published release. Report public HTTP/asset checks, database head coverage and limitations. If extra public acceptance fails after the existing helper completed, inspect actual state and follow the project's compatible rollback procedure; never pretend the service was automatically restored by this extra layer.
- Treat unknown SSH completion as unknown. Inspect logs, release links and jobs before any modifying retry. Do not replay a migration/deployment on connection loss. Preserve the previous release and the project's shared lock/health/rollback rules.

Only fixed read-only database head SELECT probes are provided; migrations remain a separate project procedure. Return report paths and observed versions without exposing credentials. See [commands and scope](README.md).
