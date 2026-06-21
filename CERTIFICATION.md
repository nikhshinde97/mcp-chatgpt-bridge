# Repository Certification

Repository: mcp-chatgpt-bridge
Certified date: 2026-06-16
Certified by: your-github-username
Default branch: main

## Checks

- [x] README.md present with purpose, install steps, configuration, and tool list
- [x] LICENSE present (MIT)
- [x] CODEOWNERS present
- [x] SECURITY.md present
- [x] CONTRIBUTING.md present
- [x] .gitignore present
- [x] .env.example present (no real credentials)
- [x] Dependabot configured (.github/dependabot.yml)
- [x] CI workflow configured (.github/workflows/ci.yml)
- [x] CodeQL scanning configured (.github/workflows/codeql.yml)
- [ ] Branch protection enabled (configure after upload in GitHub Settings)
- [ ] Pull request review required (configure after upload)
- [ ] Required CI status checks enabled (configure after upload)
- [ ] Secret scanning enabled (configure after upload)
- [ ] Dependabot alerts enabled (configure after upload)
- [x] No credentials or API keys in source files
- [x] No personal paths or internal hostnames in source files
- [x] No .env files committed
- [x] No database files committed

## Post-Upload Steps (GitHub Settings)

1. Settings ? Branches ? Add rule for main:
   - Require pull request before merging
   - Require 1 approval
   - Require status checks: CI
   - Restrict force pushes
   - Restrict branch deletion

2. Settings ? Code security and analysis:
   - Enable Dependabot alerts
   - Enable Dependabot security updates
   - Enable Secret scanning
   - Enable Push protection

## Notes

MCP server for Claude Desktop. No user-facing application — no authentication surface beyond what is documented in README.md.

## Approval

Approved by: your-github-username
Date: 2026-06-16