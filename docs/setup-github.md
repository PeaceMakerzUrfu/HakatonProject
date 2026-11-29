# Настройка GitHub: ветки участников и защита `main`

Цель: **все участники могут работать с репозиторием в своих ветках, но попасть в
`main` можно только через PR с одобрением тимлида**.

Схема прав:

| Ветка / ресурс | Кто может менять напрямую | Как попадают изменения |
|---|---|---|
| `feature/*`, `fix/*`, `exp/*`, `docs/*` |любой участник с доступом `write`|свободный push в свою ветку|
| `dev` |никто, включая админа|только PR + зелёный CI `test`|
| `main` |никто, включая админа|только PR + зелёный CI `test` + одобрение `@PeaceMakerzUrfu/leads`|

Строки про `dev` и `main` становятся технически обязательными только после
включения публичного репозитория или платного тарифа — см. предупреждение ниже.

Это достигается тремя слоями:

1. Организация: `default_repository_permission=write` — каждый участник организации
   может пушить в **незащищённые** ветки репозитория.
2. Классическая защита веток `main` и `dev` через `branches/<branch>/protection`.
   Прямые push отклоняются GitHub (`GH006`); включено `enforce_admins: true`.
3. `.github/CODEOWNERS`: `* @witmop @PeaceMakerzUrfu/leads` — для любого файла
   требуется одобрение тимлида/заместителя при PR в `main`.

> **Важное ограничение, найденное на практике.** На **бесплатном приватном**
> репозитории GitHub не даёт включить ни repository rulesets, ни классическую
> защиту веток. Оба API отвечают
> `403 Upgrade to GitHub Pro or make this repository public to enable this feature`.
> Значит технически запретить прямой push можно только после того, как
> репозиторий станет **публичным** или организация перейдёт на **GitHub Team**
> (либо тимлид подключит **GitHub Pro**). Пока это не сделано, `main` защищён
> только процессом и CODEOWNERS, но **не принудительно GitHub**. Скажите об этом
> честно на защите.

> **Ограничения GitHub, о которых честно скажите на защите.**
> - Автор PR **не может одобрить свой PR**. Поэтому в команде `leads` должен быть
>   заместитель: он одобряет PR, которые открывает тимлид.
> - `enforce_admins: true` запрещает админу **push напрямую**, но админ всё равно
>   может изменить саму настройку защиты через API/UI. Держите `admin` только у
>   тимлида, остальным — `write`/`maintain`.
> - Required check должен хотя бы раз появиться на коммите. В каркасе CI уже
>   успешно отработал на `main` и `dev`, но если вы создаёте репозиторий заново —
>   сделайте тестовый PR.

## 0. Подготовка (один раз)

### Установка и вход

<details>
<summary>Linux</summary>

```bash
curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
  | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg
sudo chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
  | sudo tee /etc/apt/sources.list.d/github-cli.list >/dev/null
sudo apt update
sudo apt install gh
```

</details>
<details>
<summary>macOS / Windows</summary>

- macOS: `brew install gh`
- Windows: `winget install GitHub.cli`

</details>

```bash
gh auth login                       # GitHub.com → HTTPS → браузер
gh auth status                      # должен быть witmop и scopes repo, admin:org
```

Если `gh auth status` показывает не `witmop` или organization не видна:

```bash
gh auth refresh -s repo -s read:org -s admin:org -s workflow
```

### Создание репозитория

```bash
cd /path/to/HakatonProject

# Организация: у всех участников write-доступ к незащищённым веткам
gh api -X PATCH orgs/PeaceMakerzUrfu \
  -F default_repository_permission=write \
  -F members_can_create_repositories=false

# В старых версиях gh нет флага --org: ORGANIZATION пишется в названии
gh repo create PeaceMakerzUrfu/HakatonProject \
  --private \
  --source=. \
  --remote=origin \
  --push

# Вторая ветка для интеграции
git push -u origin dev
```

Если репозиторий уже есть или команда прервалась до создания remote:

```bash
git remote add origin git@github.com:PeaceMakerzUrfu/HakatonProject.git
git push -u origin main
git push -u origin dev
```

### Команды и роли

```bash
# Участники: push (работа в feature/*, PR в dev)
gh api -X POST orgs/PeaceMakerzUrfu/teams -f name=devs \
  -f description='Участники хакатона: работа в своих ветках' -f privacy=closed
gh api -X PUT orgs/PeaceMakerzUrfu/teams/devs/repos/PeaceMakerzUrfu/HakatonProject \
  -F permission=push

# Тимлид + заместитель: maintain (одобряют PR в main)
gh api -X POST orgs/PeaceMakerzUrfu/teams -f name=leads \
  -f description='Тимлид и заместитель: одобрение PR в main' -f privacy=closed
gh api -X PUT orgs/PeaceMakerzUrfu/teams/leads/repos/PeaceMakerzUrfu/HakatonProject \
  -F permission=maintain

gh api -X PUT orgs/PeaceMakerzUrfu/teams/leads/memberships/witmop -F role=maintainer
gh api -X PUT orgs/PeaceMakerzUrfu/teams/leads/memberships/DEPUTY_LOGIN -F role=maintainer

# Добавить всех участников в devs (повторить для каждого логина)
gh api -X PUT orgs/PeaceMakerzUrfu/teams/devs/memberships/USER_LOGIN -F role=member
```

> Для team API правильное значение — `permission=push`, а не `write`.
> `write` используется только для `default_repository_permission` и для
> collaborator API.

Проверка:

```bash
gh api repos/PeaceMakerzUrfu/HakatonProject/teams \
  --jq '.[] | .name + " " + .permission'
# ожидаемый вывод:
# leads maintain
# devs push
```

`CODEOWNERS` в репозитории уже указывает на `@witmop` и
`@PeaceMakerzUrfu/leads`. Замените `witmop`, если ваш логин другой.

## 1. Первый PR: «познакомить» GitHub со статусом `test`

В локальном каркасе `dev` уже содержит бутстреп-коммит
`ci: initialize required status check`, поэтому PR будет непустым. Пока
сделайте **тестовый PR из `dev` в `main`** (без защиты):

```bash
gh pr create --base main --head dev \
  --title "ci: initialize required status check" \
  --body "Первый PR: GitHub должен увидеть статус test перед включением защиты"

gh pr checks --watch
gh pr merge --squash               # лучше смержить до включения защиты
```

Если GitHub пишет `There are no changes between these branches`, обновите
`dev` и добавьте новый бутстреп-коммит:

```bash
git switch dev && git merge --ff-only main
git commit --allow-empty -m "ci: initialize required status check"
git push -u origin dev
```

## 2. Включить защиту

Перед запуском должен быть выполнено одно из условий:

- репозиторий **публичный**, либо
- у организации подключён **GitHub Team**, либо
- тимлид подключил **GitHub Pro**.

```bash
bash scripts/setup-github.sh
```

Скрипт идемпотентен: создаст или обновит защиту `main` и `dev` и выведет
итоговые настройки. Если тариф не подходит, он остановится с понятным
сообщением и не изменит настройки репозитория.

Если оставить репозиторий бесплатным и приватным, защиту включить нельзя.
В этом случае работайте по процессу: `feature/* → dev → main`, PR и одобрение
`@PeaceMakerzUrfu/leads`, но прямой push технически возможен — это надо
контролировать вручную.

## 3. Проверка (обязательно проделать до хакатона)

1. **Участник** в своей ветке:
   ```bash
   git checkout -b feature/check-rights
   echo test >> data/cases/README.md
   git commit -am "test: проверка прав" && git push -u origin feature/check-rights
   ```
   Push должен пройти. Затем `gh pr create --base dev` → CI зелёный → любой
   участник с доступом `push` мержит PR в `dev`.

2. **Прямой push в `dev`** должен быть отклонён:
   ```bash
   git checkout dev
   git pull
   echo x >> README.md && git commit -am "test: straight to dev" && git push
   ```
   Ожидается `GH006`. Откатите локальный коммит: `git reset --hard origin/dev`.

3. **Прямой push в `main`** должен быть отклонён так же (`GH006`); откат
   `git reset --hard origin/main`.

4. **PR в `main` без одобрения** не даёт кнопку Merge; после одобрения
   `@PeaceMakerzUrfu/leads` и зелёного `test` — даёт. Проверьте на тестовом PR.

5. Push в `main` от имени тимлида тоже блокируется; одобряет заместитель.

## 4. Ежедневная работа

```bash
git switch dev && git pull
git switch -c feature/<тема>          # или fix/*, exp/*, docs/*
# ...работа...
git push -u origin HEAD
gh pr create --base dev --fill        # PR в dev: нужен только зелёный CI
```

Готовую итерацию из `dev` в `main` отправляет тимлид:

```bash
gh pr create --base main --head dev --title "Release: <дата>" --fill
# одобряет @PeaceMakerzUrfu/leads (тимлид или заместитель — но не автор PR)
```

Детали — `docs/dev-process.md`.

## Возможные ошибки

| Симптом | Причина | Лечение |
|---|---|---|
| `GH006: Protected branch update failed` | прямой push в `main`/`dev` | это нормально: пушьте в `feature/*` и открывайте PR |
| `required status check "test" is not yet known` | статус ещё не запускался на коммите | сделайте тестовый PR, дождитесь `gh pr checks --watch` |
| PR в `main` не мержится | нет одобрения CODEOWNER или не зелёный CI | попросите `@PeaceMakerzUrfu/leads` одобрить, дождитесь `test` |
| тимлид не может одобрить свой PR | GitHub запрещает одобрять свой PR | одобряет заместитель из `leads` |
| `404` при добавлении в `teams/leads/memberships/...` | команда `leads` не создана или пользователь не участник организации | создайте команду и/или пригласите пользователя в organization |
| `422 Validation Failed` на доступе команды | использовали `permission=write` | для team API нужно `permission=push` |
| `Upgrade to GitHub Pro or make this repository public` | бесплатный приватный репозиторий: GitHub не даёт защиту веток | сделать репозиторий публичным или подключить GitHub Pro/Team; иначе защита только процессом |
| `Resource not accessible by integration` | не хватает прав у `gh` | `gh auth refresh -s repo -s read:org -s admin:org -s workflow` |
