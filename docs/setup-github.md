# Настройка GitHub (для тимлида, по желанию)

Сейчас репозиторий `PeaceMakerzUrfu/HakatonProject` создан, приватный, макет
запушен в `main` и `dev`, CI работает и выдаёт статус `test`.

**Важно:** на бесплатном приватном репозитории GitHub не даёт включить ни
repository rulesets, ни классическую защиту веток. Оба API отвечают:

```text
403 Upgrade to GitHub Pro or make this repository public to enable this feature
```

Поэтому прямой push в `main`/`dev` и merge без одобрения технически возможны.
Правила работы — это договорённость команды, а не принудительная настройка
GitHub. Об этом честно говорится в [README.md](../README.md) и
[dev-process.md](dev-process.md).

## Целевая модель

| Ветка | Как работаем | Что гарантирует GitHub сейчас |
|---|---|---|
| `feature/*`, `fix/*`, `exp/*`, `docs/*` | свободный push в свою ветку | обычный push |
| `dev` | PR + зелёный `test` | CI показывает статус, но не блокирует merge |
| `main` | PR + зелёный `test` + одобрение тимлида | CI показывает статус; одобрение проверяется вручную |

`.github/CODEOWNERS` помечает `@witmop` и `@PeaceMakerzUrfu/leads`
ответственными за все файлы. Без защиты веток это **не блокирует** merge —
ведёт только как подсказка в интерфейсе PR.

## Если захотите включить настоящую защиту

Нужно одно из:

- сделать репозиторий публичным;
- подключить GitHub Team для организации;
- подключить GitHub Pro тимлиду.

После этого:

```bash
cd /path/to/HakatonProject
bash scripts/setup-github.sh
```

Скрипт:

1. выставит `default_repository_permission=write` в организации;
2. настроит squash/rebase и удаление веток после merge;
3. создаст label’ы;
4. включит защиту `dev`: PR + статус `test`;
5. включит защиту `main`: PR + статус `test` + одобрение CODEOWNERS.

Если тариф не подходит, скрипт остановится с понятным сообщением и ничего не
изменит.

## Проверка после включения защиты

Эти проверки имеют смысл **только если защита реально включена**:

1. Push в `feature/check-rights` должен пройти.
2. PR в `dev` должен требовать зелёный `test`.
3. Прямой push в `dev` должен вернуть `GH006`.
4. Прямой push в `main` должен вернуть `GH006`.
5. PR в `main` без одобрения CODEOWNERS не должен мержиться.

Пока репозиторий бесплатный и приватный, пункты 3–5 не выполняются — это
ожидаемо, а не ошибка.

## Полезные команды

Статус CI и PR:

```bash
gh run list -R PeaceMakerzUrfu/HakatonProject --limit 5
gh pr list -R PeaceMakerzUrfu/HakatonProject
gh pr checks <номер> -R PeaceMakerzUrfu/HakatonProject --watch
```

Просмотр настройки защиты (после включения):

```bash
gh api repos/PeaceMakerzUrfu/HakatonProject/branches/main/protection
gh api repos/PeaceMakerzUrfu/HakatonProject/branches/dev/protection
```

Ошибки:

| Симптом | Причина | Лечение |
|---|---|---|
| `Upgrade to GitHub Pro or make this repository public` | бесплатный приватный репозиторий | сделайте репозиторий публичным или подключите Pro/Team |
| `GH006` при push | защита ветки включена | работайте через `feature/*` и PR |
| `required status check "test" is not yet known` | статус ещё не запускался на коммите | откройте тестовый PR и дождитесь `gh pr checks --watch` |
| PR в `main` не мержится | нет одобрения CODEOWNERS или красный CI | попросите одобрить тимлида, дождитесь `test` |
| тимлид не может одобрить свой PR | GitHub запрещает одобрять свой PR | одобряет заместитель из `leads` |
| `422 Validation Failed` на доступе команды | для team API использовали `write` | нужно `permission=push` |
| `Resource not accessible by integration` | не хватает прав у `gh` | `gh auth refresh -s repo -s read:org -s admin:org -s workflow` |
