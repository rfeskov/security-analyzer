# Локальный multi-tenant SaaS для Practical Works 5–6

## Назначение и границы

Этот документ описывает отдельный учебный трек **Cloud Computing · Practical Works 5–6**. Цель — спроектировать, реализовать и продемонстрировать небольшой Dependency Security SaaS для двух независимых организаций на одном локальном Docker application.

План использует существующие FastAPI, SQLAlchemy, SQLite, NetworkX, Docker и test harness, но не требует завершения исследовательских milestones. Он не заменяет `roadmap.yaml`, не закрывает `public_jobs` и не подтверждает production readiness. Учебный сервис работает локально с двумя test tokens и synthetic data, без произвольных repository URLs и публичного доступа.

Текущее состояние: первые пять milestones завершены, включая реальный Docker acceptance (`docs/saas-acceptance-results.md`, overall PASS). Активен `saas_delivery`: README, evidence и repository URL `https://github.com/rfeskov/security-analyzer` готовы; выполняется публикация и проверка remote commit. Машинные статусы находятся в `roadmap-saas.yaml`.

## Предлагаемый сервис

**Dependency Security SaaS** помогает небольшим командам разработки и security-консультантам регулярно анализировать зависимости приложений. Клиент создаёт проект, отправляет synthetic dependency manifest и получает отчёт о graph metrics и известных synthetic advisories. Разные организации используют одно приложение, но видят только собственные проекты и отчёты. Платный план увеличивает количество доступных анализов.

Сервис не обещает обнаружение неизвестных уязвимостей и не использует synthetic findings как сведения о реальных пакетах.

## Осознанные ограничения scope

В учебную демонстрацию **не входят**:

- live GitHub, GHSA, OSV или deps.dev requests;
- arbitrary repository URLs, SSRF-sensitive fetching и выполнение кода репозиториев;
- background jobs, очередь и distributed workers;
- регистрация, password recovery, roles и платёжная интеграция;
- production HTTPS, публичный хостинг, SLO и backup/restore;
- survival analysis и исследовательская validation;
- обязательный Web/TUI graph viewer — HTTP API и Swagger достаточны;
- все lockfile formats и ecosystems.

Эти ограничения не устраняют обязательные требования задания: tenancy, server-enforced limits, Docker и фактические acceptance checks обязательны.

## Архитектурные решения

| Компонент | Решение для прототипа |
|---|---|
| Runtime | Один локальный Docker container |
| Interface | FastAPI HTTP API и Swagger |
| Storage | Общая SQLite database на writable Docker volume |
| Tenant identity | Проверенный Bearer test token; `tenant_id` не принимается как authority от клиента |
| Token storage | SHA-256 hash; открытые test tokens существуют только для synthetic demo |
| Customer data | `tenant_id` на каждой project/analysis/usage record |
| Reference data | Общий immutable synthetic advisory catalog, не принадлежащий tenant |
| Analysis | Синхронный расчёт по synthetic manifest без внешней сети |
| Plans | Preconfigured Community и Team, без оплаты |
| Cross-tenant read/write | `404 Not Found`, без раскрытия существования чужой записи |
| Missing/invalid credentials | `401 Unauthorized` |
| Limit exceeded | `429 Too Many Requests` с машинным error code и usage |

Отдельная БД на tenant не требуется. Изоляция обеспечивается tenant-scoped service operations и тестами каждого реализованного действия.

## Схема взаимодействия

```text
Tenant A ── Bearer test-token-a ─┐
                                 │
                                 ▼
                        ┌──────────────────┐
                        │ FastAPI service  │
                        │ token verification│
                        │ tenant resolution │
                        └────────┬─────────┘
                                 │
                    tenant-scoped service operations
                                 │
                                 ▼
                  ┌──────────────────────────────┐
                  │ Shared SQLite + Docker volume│
                  │ plans / tenants / tokens     │
                  │ projects / analyses / usage  │
                  │ tenant_id на customer records│
                  └──────────────────────────────┘
                                 ▲
Tenant B ── Bearer test-token-b ─┘
```

Сервер получает tenant только из verified token. Поля `tenant_id`, `X-Tenant-ID` или чужой `project_id` в request не позволяют сменить организацию.

## Основной workflow

1. Tenant вызывает `POST /api/v1/projects` со своим token и именем проекта.
2. Сервер сохраняет project с tenant ID из token.
3. Tenant вызывает `POST /api/v1/projects/{project_id}/analyses` с synthetic dependency manifest.
4. Service проверяет принадлежность project текущему tenant и оставшийся allowance.
5. В одной транзакции резервируется allowance и создаётся analysis; при ошибке вся операция откатывается.
6. Analyzer синхронно вычисляет graph metrics и synthetic advisory findings; сеть не используется.
7. Tenant получает analysis через tenant-scoped endpoint и может повторить workflow на собственных данных.

### Предлагаемый API

```text
GET  /health
GET  /api/v1/me
POST /api/v1/projects
GET  /api/v1/projects
POST /api/v1/projects/{project_id}/analyses
GET  /api/v1/analyses
GET  /api/v1/analyses/{analysis_id}
```

`GET /api/v1/me` возвращает tenant, plan, limit и current usage. List endpoints не показывают записи других tenants. Дополнительные update/delete/export operations не добавляются без tenant checks и отдельных tests.

## Хранимые записи

| Record | Основные поля | Назначение |
|---|---|---|
| `plans` | `code`, `analysis_limit` | Preconfigured allowances |
| `tenants` | `id`, `name`, `plan_code` | Customer organisations A и B |
| `api_tokens` | `id`, `tenant_id`, `token_hash` | Проверка test credentials |
| `projects` | `id`, `tenant_id`, `name`, `created_at` | Tenant-owned applications |
| `analyses` | `id`, `tenant_id`, `project_id`, `status`, `input_json`, `report_json`, `created_at` | Input и вычисленный tenant-owned report |
| `tenant_usage` | `tenant_id`, `analyses_used` | Атомарный allowance counter |

`tenant_id` обязателен для projects, analyses и usage. При создании analysis проверяется, что project принадлежит тому же tenant. Update/delete в базовом scope отсутствуют, поэтому usage не должен пересчитываться после удалений.

## Plans и измеримый лимит

| Plan | Test tenant | Analysis allowance |
|---|---|---:|
| Community | A | 2 |
| Team | B | 5 |

Allowance расходуется при **успешном создании analysis** через `POST /api/v1/projects/{project_id}/analyses`. Invalid input с `422` и неудачный расчёт не расходуют allowance: транзакция откатывается.

Проверка должна быть атомарной, а не отдельными неблокирующими `COUNT → INSERT` requests. Для SQLite counter обновляется условным `UPDATE` в той же transaction, что и analysis:

```text
UPDATE tenant_usage
SET analyses_used = analyses_used + 1
WHERE tenant_id = current_tenant
  AND analyses_used < current_plan_limit
```

Если затронуто 0 rows, лимит исчерпан. Если последующий analysis insert или расчёт не удался, транзакция откатывается. Concurrency test обязан проверить, что параллельные requests не превышают лимит.

Пример ответа на превышение:

```http
HTTP/1.1 429 Too Many Requests
Content-Type: application/json
```

```json
{
  "detail": {
    "code": "plan_limit_exceeded",
    "plan": "community",
    "limit": 2,
    "used": 2
  }
}
```

Analysis, report и usage не изменяются после отклонённого запроса.

## Acceptance checks

### 1. Normal use

**Начальные условия:** контейнер запущен, synthetic seed выполнен, A имеет Community, B — Team; оба usage равны 0.

**Действия:** A и B независимо создают project и analysis со своими tokens, затем запрашивают собственные lists и reports.

**Ожидаемый результат:** оба workflow завершаются успешно; отчёты содержат рассчитанные synthetic findings; каждый list содержит только записи своего tenant.

### 2. Tenant isolation

**Начальные условия:** B создал analysis с известным ID и сохранённым report.

**Действия:** A запрашивает этот analysis ID со своим token и просматривает собственный list. B повторно запрашивает тот же analysis.

**Ожидаемый результат:** A получает `404`, не видит ID в list и не может изменить запись. B получает `200`; report и количество записей B не изменились.

### 3. Plan limit

**Начальные условия:** A и B имеют usage 0 и собственные projects.

**Действия:** A создаёт два analyses и пытается создать третий. B создаёт третий analysis при своём более высоком allowance.

**Ожидаемый результат:** первые два запроса A успешны; третий получает `429` с `plan_limit_exceeded`; A остаётся с двумя analyses и usage 2. Третий запрос B успешен; B имеет три analyses и usage 3.

### Дополнительная concurrency проверка

Несколько одновременных requests не должны превышать allowance. Успешных analyses не больше лимита, failed requests не меняют records или usage.

## Milestones и Definition of Done

### `saas_design`

- Подготовлен `docs/saas-design.md` объёмом примерно 1–2 страницы.
- Есть идея в 3–5 предложениях, organisations, recurring problem и paid allowance.
- Зафиксированы workflow, records, diagram, tenant resolution, plans и три acceptance checks.
- API input/output и ошибки согласованы с этим планом.

### `saas_tenancy`

- Миграция создаёт plans, tenants, tokens, projects, analyses и usage.
- Idempotent seed настраивает A/B и разные plans.
- Server определяет tenant только из verified token.
- Все реализованные customer-data operations tenant-scoped.
- Tests подтверждают normal identity, invalid token и cross-tenant rejection.

### `saas_analysis_workflow`

- Оба tenant могут создать project и synthetic analysis через API.
- Report содержит реально вычисленные metrics/findings, а не пустой placeholder.
- Synthetic expected values проверены offline tests.
- Основной workflow не требует внешней сети.

### `saas_plan_limits`

- Limit enforced на сервере и расходуется только после успешного analysis.
- Ответ при лимите соответствует API contract.
- Отклонённый request не меняет records/usage.
- Tests проходят normal, boundary, above-limit и concurrent cases.

### `saas_docker_acceptance`

- Docker image собран из source и application запущен локально.
- Seed и run commands задокументированы.
- Acceptance script выполняет HTTP requests против container, а не только in-process client.
- Фактические normal/isolation/limit results сохранены в `docs/saas-acceptance-results.md` и `artifacts/saas/acceptance-results.json`.
- Все обязательные checks прошли; expected и actual записаны без подмены результатов.

### `saas_delivery`

- README содержит Docker build/start, init, test credentials и request examples для A/B.
- Описаны изменения относительно первоначального design.
- `docs/saas-design.md` и acceptance evidence включены в submission.
- GitHub repository содержит source, Dockerfile и README; фактическая ссылка записана в submission.
- `make lint`, offline tests, roadmap checks и container acceptance проходят.

## Проверка прогресса

```bash
uv run --no-sync python scripts/check_progress.py roadmap-saas.yaml
```

Статусы обновляются только после выполнения соответствующего Definition of Done. Пустые handlers, token fields без enforcement, in-process-only checks или собранный без запуска container не считаются завершением milestone.

GitHub remote creation и push требуют отдельного явного разрешения пользователя и не выполняются автоматически этим планом.
