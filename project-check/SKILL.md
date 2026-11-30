---
name: project-check
description: "Run project tests, builds and ego-browser acceptance using existing project commands. Use for 验证改动、运行测试、检查构建、页面验收 or onboarding a project into .delivery/project.json. Scope checks to the requested change."
---

# Project Check

Use the entry at `D:/开发tool/project-check/scripts/check.py` (or `scripts/check.py` beside this skill after relocation). Read the project's applicable AGENTS.md, package/build files and current verification instructions first. Use existing commands; choose relevant groups for the requested work.

- For a new project, `init --project <root> --id <portable-id>` creates a draft `.delivery/project.json`. Review the discovered commands and package inputs. Ask only for missing information not available in the project. Explain draft versus validated fields.
- Read [configuration](references/project-config.md) when creating/editing configuration. Use `plan --config <file> --group <name>` before running unfamiliar commands; `run` uses the same arguments. Repeat `--group` to select several groups.
- For release verification, use `--source <candidate>` from release-package. Do not test one source and pack another. Preserve command logs and report path. A failure or timeout is not success; report skipped checks honestly from framework output.
- Browser work must first read the installed ego-browser skill and run `ego-browser skill`. Use the official nodejs API, the current goal's task space, and configured observed selectors. See the [browser procedure](README.md#浏览器). Read the generated report and log before continuing. Human takeover, CAPTCHA and login use ego's handoff; never bypass its control/session mechanisms.
- End successfully completed browser work with `browser-finish --report <path>` in a separate final invocation after inspecting results. Do not finish on a control/error stop. Screenshots only when useful; inspect every screenshot taken.

CLI output is JSON. `passed` means only the configured checks passed. Report limitations and artifacts; do not turn a verification request into deployment.
