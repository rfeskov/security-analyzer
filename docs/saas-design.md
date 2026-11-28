# Practical Work 5 — Design Brief

## Dependency Security SaaS

Dependency Security SaaS помогает небольшим командам разработки и security-консультантам регулярно проверять dependency graphs своих приложений. Организация создаёт проекты, отправляет dependency manifest и получает отчёт о graph structure и известных advisories. В прототипе используются только synthetic packages и synthetic advisories, поэтому демонстрация не зависит от внешних API и не делает утверждений о реальных продуктах. Платный план позволяет выполнять больше анализов на одну организацию.

## Customer organisations

- **Northwind Retail (tenant A)** — synthetic команда интернет-магазина, которой нужно периодически проверять зависимости одного приложения.
- **Contoso Consulting (tenant B)** — synthetic security-консультант, который проверяет несколько приложений и нуждается в большем analysis allowance.

Обе организации используют один запущенный application и одну БД, но не должны видеть или изменять данные друг друга.

## Main workflow

1. Клиент вызывает `POST /api/v1/projects` с Bearer token и именем проекта.
2. Server определяет tenant по token и сохраняет project с его `tenant_id`.
3. Клиент вызывает `POST /api/v1/projects/{project_id}/analyses` с synthetic dependency manifest.
4. Server проверяет принадлежность project, plan allowance и manifest.
5. Analyzer синхронно вычисляет graph metrics и synthetic advisory findings без сети.
6. Server сохраняет analysis/report и увеличивает usage в одной транзакции.
7. Клиент получает собственный report через `GET /api/v1/analyses/{analysis_id}` и список через `GET /api/v1/analyses`.

Также поддерживаются `GET /health`, `GET /api/v1/me` и `GET /api/v1/projects`. Invalid token получает `401`, invalid manifest — `422`. Update/delete не входят в prototype scope.

## Stored records

| Record | Назначение и основные поля |
|---|---|
| `plans` | `code`, `analysis_limit` |
| `tenants` | `id`, `name`, `plan_code` |
| `api_tokens` | `id`, `tenant_id`, `token_hash` |
| `projects` | `id`, `tenant_id`, `name`, `created_at` |
| `analyses` | `id`, `tenant_id`, `project_id`, `status`, `input_json`, `report_json`, `created_at` |
| `tenant_usage` | `tenant_id`, `analyses_used` |

Projects, analyses и usage всегда связаны с tenant. Synthetic reference catalog общий, неизменяемый и не принадлежит организации.

## Shared application diagram

```text
Northwind Retail ── test-token-a ─┐
                                  │
                                  ▼
                         ┌──────────────────┐
                         │ Shared FastAPI   │
                         │ token → tenant   │
                         │ plan enforcement │
                         └────────┬─────────┘
                                  │
                     tenant-scoped project/analysis access
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │ Shared SQLite on volume   │
                    │ tenant_id на customer data│
                    └───────────────────────────┘
                                  ▲
Contoso Consulting ─ test-token-b ┘
```

Server получает tenant только из проверенного Bearer token. `tenant_id` из request body или headers не является authority. Каждый project/analysis lookup включает `id` и текущий `tenant_id`; чужая запись возвращает `404`, чтобы не раскрывать её существование.

## Plans и allowance

| Plan | Tenant | Максимум успешных analyses |
|---|---|---:|
| Community | Northwind Retail (A) | 2 |
| Team | Contoso Consulting (B) | 5 |

Allowance расходуется при успешном `POST /api/v1/projects/{project_id}/analyses`. Server атомарно увеличивает `tenant_usage` только если `analyses_used < analysis_limit`, затем создаёт analysis в той же транзакции. Ошибка analysis откатывает обе операции.

При превышении возвращается `429 Too Many Requests` с `detail.code = plan_limit_exceeded`, текущими `plan`, `limit` и `used`. Новые records не создаются, usage не меняется.

## Acceptance checks

### Check 1 — Normal use

**Starting conditions:** контейнер запущен, synthetic seed выполнен, A и B имеют usage 0.

**Action:** A и B создают собственный project, запускают analysis и читают свои reports и lists.

**Expected result:** оба workflow успешны; reports содержат вычисленные synthetic findings; lists содержат только собственные записи.

### Check 2 — Tenant isolation

**Starting conditions:** B создал analysis с известным ID.

**Action:** A запрашивает этот ID со своим token и открывает собственный list; затем B повторно читает analysis.

**Expected result:** A получает `404` и не видит запись в list. B получает `200`; report и число записей B остались неизменными.

### Check 3 — Plan limit

**Starting conditions:** A имеет Community с limit 2, B — Team с limit 5.

**Action:** A создаёт analyses до лимита и пытается создать ещё один. B создаёт analysis при том же количестве уже созданных records.

**Expected result:** запрос A сверх лимита получает `429`, количество analyses и usage остаются равны 2. Соответствующий запрос B успешен, его третий analysis доступен.

Дополнительно реализация проверит параллельные requests: суммарное число успешных analyses не должно превышать allowance.

## Implementation notes

Достаточно HTTP API и Swagger; отдельный SaaS Web UI не требуется. Docker image собирается из source, приложение работает под non-root user, SQLite находится на writable Docker volume. Acceptance evidence сохраняется после реальных HTTP requests к контейнеру; изменения относительно этого design будут перечислены при сдаче Practical Work 6.

## Practical Work 6 implementation changes

Основной workflow, tenant model, plans и acceptance criteria не изменились. Реализация использует отдельные SaaS SQLAlchemy metadata и Alembic migrations, чтобы customer data не смешивались с исследовательской БД. Graph report вычисляется до резервирования allowance; затем conditional usage update и analysis insert выполняются атомарно, а injected commit-failure test подтверждает rollback.

Явный `saas-init` дополнен автоматическим idempotent initialization при старте контейнера. Добавлен tenant-scoped `GET /api/v1/projects/{project_id}` как read-only convenience endpoint. Отдельный SaaS UI, live external APIs и background workers не добавлялись, поскольку они не требуются заданием.

Фактические container results: [acceptance-results](saas-acceptance-results.md). Репозиторий для сдачи: [github.com/rfeskov/security-analyzer](https://github.com/rfeskov/security-analyzer).
