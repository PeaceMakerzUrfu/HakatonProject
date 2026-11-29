#!/usr/bin/env bash
# Настройка защиты веток PeaceMakerzUrfu/HakatonProject через GitHub Rulesets (gh CLI).
#
#   main → только PR + зелёный CI + одобрение CODEOWNERS (@PeaceMakerzUrfu/leads)
#   dev  → только PR + зелёный CI (одобрение тимлида НЕ нужно)
#   feature/*, fix/*, exp/*, docs/* → freely pushable каждым участником
#
# Запуск: bash scripts/setup-github.sh  (значения по умолчанию уже заданы)
set -euo pipefail

OWNER="${OWNER:-PeaceMakerzUrfu}"
REPO="${REPO:-HakatonProject}"
CHECK_NAME="${CHECK_NAME:-test}"
MAIN_RULESET="${MAIN_RULESET:-main: only via approved PR}"
DEV_RULESET="${DEV_RULESET:-dev: PR + CI only}"

if ! command -v gh >/dev/null 2>&1; then
  echo "Нужно установить gh: https://github.com/cli/cli#installation" >&2
  exit 1
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Сначала: gh auth login" >&2
  exit 1
fi

echo "==> Организация: все участники могут писать в свои ветки"
gh api -X PATCH "orgs/$OWNER" \
  -F default_repository_permission=write \
  -F members_can_create_repositories=false \
  --jq '.login + " (default_repository_permission=write)"' || true

echo "==> Репозиторий: main по умолчанию, squash-only"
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

apply_ruleset() {
  local name="$1"
  local include="$2"
  local body="$3"
  local existing_id method endpoint

  existing_id="$(gh api "repos/$OWNER/$REPO/rulesets" \
    --jq ".[] | select(.name == \"$name\") | .id" | head -n 1)"

  if [[ -n "$existing_id" ]]; then
    method="PUT"
    endpoint="repos/$OWNER/$REPO/rulesets/$existing_id"
    echo "Обновляю ruleset '$name' (id=$existing_id)"
  else
    method="POST"
    endpoint="repos/$OWNER/$REPO/rulesets"
    echo "Создаю ruleset '$name'"
  fi

  printf '%s\n' "$body" | gh api --method "$method" "$endpoint" --input - >/dev/null
}

echo "==> Ruleset для main"
main_body="$(cat <<JSON
{
  "name": "$MAIN_RULESET",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": {
    "ref_name": { "include": ["refs/heads/main"], "exclude": [] }
  },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    {
      "type": "pull_request",
      "parameters": {
        "allowed_merge_methods": ["squash", "rebase"],
        "dismiss_stale_reviews_on_push": true,
        "require_code_owner_review": true,
        "require_last_push_approval": true,
        "required_approving_review_count": 1,
        "required_review_thread_resolution": true
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "do_not_enforce_on_create": false,
        "required_status_checks": [{ "context": "$CHECK_NAME" }]
      }
    }
  ]
}
JSON
)"
apply_ruleset "$MAIN_RULESET" "refs/heads/main" "$main_body"

echo "==> Ruleset для dev (PR + CI, без одобрения тимлида)"
dev_body="$(cat <<JSON
{
  "name": "$DEV_RULESET",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": {
    "ref_name": { "include": ["refs/heads/dev"], "exclude": [] }
  },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    {
      "type": "pull_request",
      "parameters": {
        "allowed_merge_methods": ["squash", "rebase"],
        "dismiss_stale_reviews_on_push": true,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_approving_review_count": 0,
        "required_review_thread_resolution": true
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "do_not_enforce_on_create": false,
        "required_status_checks": [{ "context": "$CHECK_NAME" }]
      }
    }
  ]
}
JSON
)"
apply_ruleset "$DEV_RULESET" "refs/heads/dev" "$dev_body"

echo "==> Итоговые правила"
echo "--- main"; gh api "repos/$OWNER/$REPO/rules/branches/main" --jq '.[].type' || true
echo "--- dev";  gh api "repos/$OWNER/$REPO/rules/branches/dev"  --jq '.[].type' || true

echo
echo "Готово:"
echo "  • feature/* → можно пушить напрямую"
echo "  • feature/* → dev: PR + статус $CHECK_NAME"
echo "  • dev → main: PR + статус $CHECK_NAME + одобрение @PeaceMakerzUrfu/leads"
echo "Если статус $CHECK_NAME не появляется — сначала откройте тестовый PR (docs/setup-github.md)."
