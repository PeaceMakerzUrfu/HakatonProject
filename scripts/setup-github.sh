#!/usr/bin/env bash
# Настройка доступа и защиты веток PeaceMakerzUrfu/HakatonProject через gh CLI.
#
#   main → PR + зелёный CI + одобрение CODEOWNERS (@PeaceMakerzUrfu/leads)
#   dev  → PR + зелёный CI (одобрение тимлида НЕ нужно)
#   feature/*, fix/*, exp/*, docs/* → свободный push каждым участником
#
# Requires a public repository or a paid GitHub plan (Pro/Team/Enterprise):
# both rulesets and classic branch protection are unavailable on free private repos.
#
# Запуск: bash scripts/setup-github.sh  (значения по умолчанию уже заданы)
set -euo pipefail

OWNER="${OWNER:-PeaceMakerzUrfu}"
REPO="${REPO:-HakatonProject}"
CHECK_NAME="${CHECK_NAME:-test}"

if ! command -v gh >/dev/null 2>&1; then
  echo "Нужно установить gh: https://github.com/cli/cli#installation" >&2
  exit 1
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Сначала: gh auth login" >&2
  exit 1
fi

probe="$(gh api "repos/$OWNER/$REPO/branches/main/protection" 2>&1 || true)"
if grep -q "Upgrade to GitHub Pro" <<<"$probe"; then
  echo "ОШИБКА: GitHub не разрешает защиту веток в бесплатном приватном репозитории." >&2
  echo "Нужно одно из: сделать репозиторий публичным или подключить GitHub Pro/Team." >&2
  exit 1
fi

echo "==> Организация: все участники могут писать в незащищённые ветки"
gh api -X PATCH "orgs/$OWNER" \
  -F default_repository_permission=write \
  -F members_can_create_repositories=false \
  --jq '.login + " (default_repository_permission=write)"'

echo "==> Репозиторий: main по умолчанию, squash/rebase"
gh api -X PATCH "repos/$OWNER/$REPO" \
  -f default_branch=main \
  -F allow_squash_merge=true \
  -F allow_merge_commit=false \
  -F allow_rebase_merge=true \
  -F delete_branch_on_merge=true \
  --jq '.full_name + " (default=" + .default_branch + ")"'

echo "==> Labels"
while IFS='|' read -r name color description; do
  gh label create "$name" --color "$color" --description "$description" --force >/dev/null 2>&1 || true
done <<'LABELS'
bug|d73a4a|Ошибка или зависшие средства
enhancement|a2eeef|Улучшение агента или инфраструктуры
dataset|fbca04|Кейс сделки / ловушка
agent:interviewer|1d76db|Интервьюер
agent:composer|1d76db|Композер
agent:verifier|1d76db|Верификатор
agent:critic|1d76db|Критик
agent:emulator|1d76db|Эмулятор
metrics|0e8a16|Метрики и бенчмарк
docs|0075ca|Документация
good first issue|7057ff|Новичку в команде
LABELS

protect_branch() {
  local branch="$1"
  local require_code_owner="$2"
  local approvals="$3"
  local label="$4"
  local body

  body="$(cat <<JSON
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["$CHECK_NAME"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_review": $require_code_owner,
    "require_last_push_approval": $require_code_owner,
    "required_approving_review_count": $approvals
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": true,
  "required_linear_history": true
}
JSON
)"

  echo "==> Защита '$branch': $label"
  if printf '%s\n' "$body" | gh api -X PUT \
    "repos/$OWNER/$REPO/branches/$branch/protection" --input - >/dev/null; then
    return 0
  fi

  echo "  Повторяю без опциональных полей (старый GitHub API)" >&2
  body="$(cat <<JSON
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["$CHECK_NAME"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "require_code_owner_review": $require_code_owner,
    "required_approving_review_count": $approvals
  },
  "restrictions": null
}
JSON
)"
  printf '%s\n' "$body" | gh api -X PUT \
    "repos/$OWNER/$REPO/branches/$branch/protection" --input - >/dev/null
}

protect_branch "dev"  false 0 "PR + CI $CHECK_NAME"
protect_branch "main" true  1 "PR + CI $CHECK_NAME + CODEOWNERS"

echo "==> Итоговые правила"
echo "--- main"
gh api "repos/$OWNER/$REPO/branches/main/protection" \
  --jq '"statuses=" + (.required_status_checks.contexts|join(",")) + " reviews=" + (.required_pull_request_reviews.required_approving_review_count|tostring) + " codeowner=" + (.required_pull_request_reviews.require_code_owner_review|tostring) + " admins=" + (.enforce_admins.enabled|tostring)'
echo "--- dev"
gh api "repos/$OWNER/$REPO/branches/dev/protection" \
  --jq '"statuses=" + (.required_status_checks.contexts|join(",")) + " reviews=" + (.required_pull_request_reviews.required_approving_review_count|tostring) + " codeowner=" + (.required_pull_request_reviews.require_code_owner_review|tostring) + " admins=" + (.enforce_admins.enabled|tostring)'

echo
echo "Готово:"
echo "  • feature/* → можно пушить напрямую"
echo "  • feature/* → dev: PR + статус $CHECK_NAME"
echo "  • dev → main: PR + статус $CHECK_NAME + одобрение @PeaceMakerzUrfu/leads"
echo "Если статус $CHECK_NAME не появляется — сначала откройте тестовый PR (docs/setup-github.md)."
