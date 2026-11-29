# Настройка GitHub: защита `main` и работа команды

Цель: **никто не может запихнуть код в `main` мимо тимлида**. Реализуется тремя
слоями:

1. Ruleset на `main`: PR обязателен, 1 одобрение, одобрение CODEOWNERS,
   зелёный статус `test`, resolved-диалоги, запрет force push и удаления.
2. `.github/CODEOWNERS`: `* @witmop` (замените на свой логин), поэтому
   одобрение тимлида требуется для любого файла.
3. Практика: все изменения через feature-ветки и PR. Прямые push в `main`
   отклоняются GitHub с ошибкой `GH006`.

> Важное ограничение GitHub: автор PR **не может одобрить свой PR**. Поэтому PR,
> открытые тимлидом, должны одобрять назначенный заместитель (второй code owner)
> или любой участник с write-доступом при `required_approving_review_count=1`.
> Также owner/администратор может изменить repo-level ruleset. Rulesets уровня
> организации (которые редактируются только админами организации) доступны на
> тарифах GitHub Team/Enterprise; на бесплатном плане используйте ruleset из
> `scripts/setup-github.sh` и держите права `admin` только у себя. На защите
> скажите об этом честно.

## 0. Подготовка

Установите GitHub CLI и авторизуйтесь:

```bash
# Ubuntu/Debian
sudo apt install gh
# иначе: https://github.com/cli/cli/blob/trunk/docs/install_linux.md

gh auth login
gh auth status
```

### Организация (рекомендуется)

Для команды из 6 человек лучше создать организацию:

```text
https://github.com/organizations/new
```

Плюсы: команды и роли вместо 5 отдельных коллабораторов, общий доступ к секретам,
Audit log, чистая transferred-история после хакатона, `@ORG/leads` в CODEOWNERS.

Минусы: 10 минут на настройку и то, что owner всё равно может менять правила
репозитория на бесплатном тарифе (см. ограничение выше).

Создайте организацию через UI, затем:

```bash
gh api -X PATCH "orgs/$OWNER" -F default_repository_permission=read \
  -F members_can_create_repositories=false
```

Замените плейсхолдеры под себя:

```bash
export OWNER="<логин организации>"
export REPO="digital-ruble-contract-ai"
```

## 1. Создание репозитория из каркаса

Локальный каркас уже инициализирован и содержит первый коммит. Если вы
скопировали его в другую папку:

```bash
cd ~/digital-ruble-contract-ai

# Организация (рекомендуется):
gh repo create "$OWNER/$REPO" --private --org "$OWNER" --source=. --remote=origin --push

# Личный репозиторий, если организация ещё не создана:
# gh repo create "$OWNER/$REPO" --private --source=. --remote=origin --push
```

Если репозиторий создан вручную на GitHub:

```bash
git remote add origin "git@github.com:$OWNER/$REPO.git"
git push -u origin main
```

Проверьте, что default branch — `main`:

```bash
gh api -X PATCH "repos/$OWNER/$REPO" -f default_branch=main
```

## 2. Доступы команды

Личный репозиторий — коллабораторы с правом `push` (не `admin`):

```bash
gh api -X PUT "repos/$OWNER/$REPO/collaborators/LOGIN_1" -f permission=push
gh api -X PUT "repos/$OWNER/$REPO/collaborators/LOGIN_2" -f permission=push
# ... 5 участников
```

Организация — создайте две команды и добавьте людей:

```bash
gh api -X POST "orgs/$OWNER/teams" -f name=devs -f description="Команда разработки" -f privacy=closed
gh api -X POST "orgs/$OWNER/teams" -f name=leads -f description="Тимлид и заместитель" -f privacy=closed

gh api -X PUT "orgs/$OWNER/teams/devs/repos/$OWNER/$REPO" -F permission=push
gh api -X PUT "orgs/$OWNER/teams/leads/repos/$OWNER/$REPO" -F permission=maintain

gh api -X POST "orgs/$OWNER/teams/devs/memberships/LOGIN_1" -F role=member
gh api -X POST "orgs/$OWNER/teams/devs/memberships/LOGIN_2" -F role=member
gh api -X POST "orgs/$OWNER/teams/leads/memberships/witmop" -F role=member
gh api -X POST "orgs/$OWNER/teams/leads/memberships/DEPUTY_LOGIN" -F role=member
```

`devs` — write, `leads` — maintain/admin. В ruleset можно дополнительно
добавить `required_reviewers` на команду `leads`, но имейте в виду: автор не
может одобрить свой PR, поэтому в `leads` должен быть заместитель.

В `.github/CODEOWNERS` для организации укажите команду и замените логины:

```text
* @witmop @ORG/leads
```

## 3. Важный порядок: сначала CI, потом защита

GitHub может требовать статус `test`, только если он уже появлялся у коммита.
Поэтому:

1. Сделайте ветку `dev`, запушьте её и откройте первый PR `dev → main`.
2. Дождитесь зелёной проверки `test` в PR.
3. Только после этого применяйте ruleset из шага 4.

```bash
git checkout -b dev
git push -u origin dev
gh pr create --base main --head dev --title "chore: bootstrap CI and repo scaffold"
```

## 4. Применение ruleset скриптом (рекомендуется)

Скрипт идемпотентен: если ruleset с таким именем уже есть — обновит его.

```bash
OWNER="$OWNER" REPO="$REPO" bash scripts/setup-github.sh
```

Что он делает:

- выставляет `main` default branch и squash-merge;
- создаёт/обновляет лейблы;
- создаёт ruleset `main: only via approved PR` с правилами:
  `pull_request` (1 одобрение, CODEOWNERS, stale reviews, last push approval,
  resolved threads), `required_status_checks` (`test`, strict),
  `deletion`, `non_fast_forward`, `required_linear_history`;
- `bypass_actors: []` — обходов нет;
- печатает итоговые правила.

Проверка:

```bash
gh api "repos/$OWNER/$REPO/rules/branches/main" --jq '.[].type'
gh api "repos/$OWNER/$REPO/rulesets"
```

## 5. То же самое через UI (если нет gh)

Settings → Rules → Rulesets → **New ruleset** → Name: `main: only via approved PR`:

- Enforcement: **Active**.
- Target branches → Add include pattern → `~DEFAULT_BRANCH` (или `refs/heads/main`).
- Bypass list: **пусто**, галку «Do not allow bypassing the above settings»
  поставьте (в rulesets — не добавляйте bypass actors).
- Rules:
  - **Require a pull request before merging** → required approvals `1`,
    `Require approval from code owners`, `Dismiss stale pull request approvals`,
    `Require approval of the most recent reviewable push`,
    `Require conversation resolution`.
  - **Require status checks to pass** → `test`, `Require branches to be up to date`.
  - **Block force pushes**.
  - **Block branch deletion**.
  - **Require linear history** (включите squash merge в Settings → General).
- Create → убедитесь, что ruleset активен.

## 6. Секреты и переменные

```bash
gh secret set GIGACHAT_API_KEY
gh secret set GIGACHAT_SCOPE --body "GIGACHAT_API_PERS"
gh secret set GIGACHAT_RQUID
# для оффлайн-метрик можно положить кэш ответов в data/generated/ (в .gitignore)
```

Никогда не коммитьте `.env`, ключи и токены — они уже в `.gitignore`.

## 7. Чек-лист приёмки защиты (проверьте лично!)

| Проверка | Ожидаемый результат |
| --- | --- |
| `git push origin main` с изменением | `GH006: Protected branch update failed` |
| PR без одобрения | кнопка Merge неактивна |
| PR с красным CI | Merge заблокирован статусом `test` |
| PR с одобрением тимлида и зелёным CI | Merge доступен |
| `git push --force origin main` | отклонено |
| Удаление `main` | отклонено |
| PR с изменением `.github/CODEOWNERS` | требует одобрения тимлида |

## 8. Если тимлид недоступен

Обхода нет — это и есть цель. Назначьте заместителя во втором правиле
CODEOWNERS заранее и объявите команде. Для срочных правок откройте PR,
назначьте заместителя ревьюером; тимлид разберёт его после возвращения.

## Частые проблемы

- **Статус `test` не выбирается в UI** — значит workflow ещё ни разу не
  запускался на коммите этого репозитория. Откройте тестовый PR.
- **CODEOWNERS не назначает ревьюера** — убедитесь, что файл лежит в `main`,
  логин существует и у него есть `write`.
- **Ruleset не применяется к `main`** — проверьте `conditions.ref_name.include`
  и что enforcement = `active`.
- **Admin обошёл защиту** — вкладчик с `admin` может редактировать правила;
  держите `admin` только у тимлида.
