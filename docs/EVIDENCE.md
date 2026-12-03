# Evidence log

Offline-checkable evidence for order 2750 (S6-POD-034). Every command below is
reproducible from the repository root.

## 1. Test run

Command: python -m pytest (testpaths=tests, pythonpath=.)

Raw tail:

```
.............................                                            [100%]
============================== warnings summary ==============================
C:\Users\Administrator\.venvs\hf-bgm\Lib\site-packages\starlette\testclient.py:40
  C:\Users\Administrator\.venvs\hf-bgm\Lib\site-packages\starlette\testclient.py:40: DeprecationWarning: The anyio.abc.BlockingPortal alias is deprecated, use anyio.from_thread.BlockingPortal instead.
    _PortalFactoryType = typing.Callable[[], typing.ContextManager[anyio.abc.BlockingPortal]]

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
29 passed, 1 warning in 1.18s
```

Coverage of the three acceptance criteria:

- AC1 (422 on a bad external_url): tests/test_validation.py covers a non-https
  URL, a host outside the platform whitelist, a per-platform mismatch, a
  percent-encoded host, a userinfo host and a non-443 port, plus a valid
  whitelisted https URL for contrast. It also asserts that omitting external_url
  for status submitted or live is a 422 while statuses without a link may omit
  it (a model validator in app/schemas.py enforces the rule).
- AC2 (takedown cascade and task): tests/test_takedown_integration.py asserts
  the live records move to pending_takedown, two tasks are opened, and
  confirmation marks the record taken_down and the task done.
- AC3 (external_links only live): tests/test_external_links.py asserts only the
  live record appears and the list is empty after the takedown cascade.

## 2. Migration against PostgreSQL 16

Environment: PostgreSQL 16.16 (pgvector 0.8.7 available), psycopg 3.
The database URL is supplied through the PODCAST_DATABASE_URL environment
variable at run time; no URL or credential is stored in the repository.

Commands and raw output:

```
$ python -m alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_podcast_distribution, create podcast distribution tables

$ python -m alembic downgrade base
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running downgrade 0001_create_podcast_distribution -> , create podcast distribution tables

$ python -m alembic upgrade head
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_podcast_distribution, create podcast distribution tables
```

Schema read-back after upgrade head: tables episodes, distribution_records,
takedown_tasks and alembic_version; alembic_version = 0001_create_podcast_distribution.
The episodes and distribution_records tables both expose the updated_by column.

CHECK constraints read back from pg_constraint:

```
platform_enum -> CHECK ((platform)::text = ANY (ARRAY['xiaoyuzhou', 'ximalaya', 'apple_podcasts', 'other']))
distribution_status_enum -> CHECK ((status)::text = ANY (ARRAY['not_submitted', 'submitted', 'live', 'rejected', 'pending_takedown', 'taken_down']))
episode_status_enum -> CHECK ((status)::text = ANY (ARRAY['published', 'taken_down']))
task_status_enum -> CHECK ((status)::text = ANY (ARRAY['open', 'done']))
```

## 3. Key implementation points

- app/schemas.py DistributionUpsert.validate_external_url requires https and
  consults get_platform_whitelists(); app/schemas.py parse_upsert injects the
  platform taken from the PUT path into DistributionUpsert.model_validate, and
  the router maps the resulting ValidationError to HTTP 422.
- app/config.py normalize_host rejects percent-encoded, userinfo, port and
  path-separator hosts before the whitelist match; subdomain matching is
  opt-in through the allow_subdomains flag in the YAML file.
- app/services/takedown.py takes the episode down: live records become
  pending_takedown, one 去外部平台下架 task is created per record, and the
  episode becomes taken_down; confirm_takedown then moves the record to
  taken_down and closes the task.
- app/services/distributions.py get_live_external_links filters on
  status == live and deleted_at IS NULL, which is what feeds the mini-program
  external_links endpoint.
- app/services/reminders.py stale_submitted keeps status == submitted and
  submitted_at strictly older than the configured number of days; the reference
  time is injectable. The threshold is strict on purpose:
  tests/test_weekly_reminder.py::test_exactly_seven_days_is_not_stale asserts a
  record at exactly now - 7 days is NOT listed while now - 7 days - 1 second is.
- app/services/distributions.py upsert_distribution is one atomic statement:
  PostgreSQL uses postgresql.insert(...).on_conflict_do_update on
  (episode_id, platform), SQLite uses sqlite.insert(...).on_conflict_do_update,
  and other dialects use a savepoint-protected insert with one update retry.
  tests/test_concurrent_upsert.py races 8 threads on the same key and asserts a
  single row remains with no exception (SQLite serializes writers with a
  database lock, so the test proves no duplicate-key error rather than
  last-writer ordering).
- app/routers/podcast.py has two S2-IAM seams: current_actor reads the acting
  employee from the X-Actor header (stored in updated_by) and current_scope reads
  the tenant from the X-Org-Id / X-Site-Id headers. Every route passes the scope
  into the service layer, so an episode of another org answers 404 exactly like a
  missing one rather than disclosing that the id exists.
- tests/test_tenant_scope.py covers the tenant rules end to end: a cross-org read
  is 404, a cross-org upsert is 404 and writes no row, a same-org read returns
  its own record, and stale-submitted only lists the caller's org.
- The header identity is a trust boundary, so app/routers/podcast.py reads
  PODCAST_REQUIRE_PRINCIPAL on every request: when it is 1/true/yes/on, a request
  without X-Actor or without X-Org-Id is rejected with 401 instead of falling
  back to the service identity and the unscoped list. That is the fail-closed
  switch to set before the service is reachable from an untrusted network; the
  default is off so the local test run needs no headers.

## 4. Boundaries

- The in-app task service is a persisted stub (takedown_tasks table); see
  README.md for the integration point.
- PostgreSQL 16 is the production target and was used to verify the migration;
  the test suite itself uses SQLite and needs no external service.
- Authentication and per-organization authorization belong to the S2-IAM
  order; this repository exposes the seams (current_actor, current_scope) and
  enforces the tenant filter everywhere, instead of implementing them.
- All data used in tests is fictional.