#!/usr/bin/env bash
# Needs the GitHub CLI: https://cli.github.com  (gh auth login first)
set -e
git init -q && git add -A && git commit -qm "Drone Security Analyst Agent prototype"
gh repo create drone-security-analyst --private --source=. --push
gh api -X PUT repos/:owner/drone-security-analyst/collaborators/assignments@flytbase.com -f permission=push \
  || echo "If that failed: GitHub > repo > Settings > Collaborators > add assignments@flytbase.com"
