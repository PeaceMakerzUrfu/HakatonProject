#!/usr/bin/env bash
# Настройка защиты main через GitHub Rulesets (gh CLI).
# Работает и с личным репозиторием, и с организацией (OWNER = логин организации).
# Команды devs/leads создаются отдельно — см. docs/setup-github.md.
# Использование: OWNER=... REPO=... bash scripts/setup-github.sh
set -euo pipefail

OWNER="${OWNER:?Укажите OWNER: OWNER=octocat bash scripts/setup-github.sh}"
REPO="${REPO:-digital-ruble-contract-ai}"
CHECK_NAME="${CHECK_NAME:-test}"
RULESET_NAME="${RULESET_NAME:-main: only via approved PR}"

if ! command -v gh >/dev/null 2>&1; then
  echo "Нужно установить gh: https://github.com/cli/cli#installation" >&2
  exit 1
fi
if ! gh auth status >/dev/null 2>&1; then
  echo "Сначала: gh auth login" >&2
  exit 1
fi

echo "==> Repo settings: default branch main, squash-only"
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

echo "==> Ruleset"
existing_id="$(gh api "repos/$OWNER/$REPO/rulesets" \
  --jq ".[] | select(.name == \"$RULESET_NAME\") | .id" | head -n 1)"

if [[ -n "$existing_id" ]]; then
  method="PUT"
  endpoint="repos/$OWNER/$REPO/rulesets/$existing_id"
  echo "Обновляю существующий ruleset id=$existing_id"
else
  method="POST"
  endpoint="repos/$OWNER/$REPO/rulesets"
  echo "Создаю новый ruleset"
fi

gh api --method "$method" "$endpoint" --input - <<JSON
{
  "name": "$RULESET_NAME",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": {
    "ref_name": {
      "include": ["~DEFAULT_BRANCH"],
      "exclude": []
    }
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

echo "==> Итоговые правила для main"
gh api "repos/$OWNER/$REPO/rules/branches/main" --jq '.[].type' || true
echo
echo "Готово. Теперь прямой push в main должен отклоняться с GH006."
echo "Если статус $CHECK_NAME не появляется — сначала откройте тестовый PR (см. docs/setup-github.md)."
