#!/usr/bin/env bash
# Regenerate .secrets.baseline. Review the diff before committing it (plan §9.2: gate changes are reviewed).
#
# Excluded from scanning:
#   - the local secrets file (git-ignored, never committed; the no-env-file hook refuses it anyway)
#   - .claude/skills/  (third-party API reference text)
#   - Libraries.lock.json  (generated CODESYS 4 library lock files: public sha384 checksums that
#     detect-secrets reports as high-entropy strings; identical across all c4-ws projects)
set -euo pipefail
cd "$(dirname "$0")/.."
uvx --from detect-secrets==1.5.0 detect-secrets scan \
  --exclude-files '^\.env$' \
  --exclude-files '^\.claude[/\\]skills[/\\]' \
  --exclude-files 'Libraries\.lock\.json$' \
  > .secrets.baseline
python - <<'EOF'
import json
d = json.load(open(".secrets.baseline"))
r = d["results"]
print("files with findings:", len(r))
for k, v in r.items():
    print(" ", k, len(v), sorted({x["type"] for x in v}))
EOF
