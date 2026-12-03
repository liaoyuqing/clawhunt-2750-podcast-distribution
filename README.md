# Podcast Distribution API (ClawHunt 2750 / S6-POD-034)

Backend service for a membership-space platform that records how each podcast
episode is distributed to external platforms and backfills the listening links
shown on the mini-program episode detail page.

## Stack

- Python 3.11, FastAPI, SQLAlchemy 2.0 (Mapped / mapped_column), Alembic, Pydantic 2
- PostgreSQL 16 as the production database, SQLite for the offline test run
- psycopg 3, PyYAML, pytest

## Project layout

```
alembic/                     Alembic environment and migrations
alembic.ini                  Alembic configuration (URL comes from env at runtime)
app/config.py                Environment + whitelist loading
app/db.py                    Engine, session factory, schema initialisation
app/models.py                Episode, DistributionRecord, TakedownTask
app/schemas.py               Pydantic bodies/responses and the external_url validator
app/timeutil.py              Timezone normalisation helpers
app/services/                distributions, takedown, external_links, reminders
app/routers/podcast.py       HTTP endpoints
app/tasks/weekly_reminder.py Weekly Monday reminder task
config/podcast_platforms.yaml   External-platform domain whitelist
tests/                       Unit and integration tests
```

## Configuration

Secrets and deployment-specific values are read from the environment only. No
credential, host or key is committed to the repository.

- PODCAST_DATABASE_URL (or DATABASE_URL): SQLAlchemy connection URL. When
  neither is set the app falls back to a local SQLite file for development.
- PODCAST_PLATFORMS_CONFIG: path to the platform whitelist YAML. Defaults to
  config/podcast_platforms.yaml.
- PODCAST_DEFAULT_OWNER: assignee used when a takedown task has no episode
  owner yet.
- PODCAST_REQUIRE_PRINCIPAL: 1/true/yes/on makes the X-Actor and X-Org-Id headers
  mandatory (401 when absent). Off by default; see the seam section.

The external-platform domain whitelist lives in
config/podcast_platforms.yaml:

```yaml
platforms:
  xiaoyuzhou:
    allowed_domains:
      - xiaoyuzhoufm.com
    allow_subdomains: true
  ximalaya:
    allowed_domains:
      - ximalaya.com
    allow_subdomains: true
  apple_podcasts:
    allowed_domains:
      - podcasts.apple.com
    allow_subdomains: true
  other:
    allowed_domains:
      - example-podcast.example
    allow_subdomains: true
```

external_url must use the https scheme and its host must match an allowed
domain of the target platform. Subdomain matching is opt-in through the
allow_subdomains flag; set it to false to accept only the exact listed domain.
Before the whitelist is consulted, normalize_host in app/config.py rejects any
host that carries percent-encoding, a userinfo component, a port or a path
separator, so encoded or double-encoded hostnames cannot bypass the whitelist.
Anything else is rejected with HTTP 422. Editing the YAML file changes the
whitelist without any code change.

## Database

Apply migrations with Alembic:

```bash
python -m alembic upgrade head
```

The initial revision 0001_create_podcast_distribution creates episodes,
distribution_records and takedown_tasks, including the unique constraint on
(episode_id, platform).

Enum columns are declared with native_enum=False (VARCHAR plus a CHECK
constraint) so one revision applies to both PostgreSQL 16 and SQLite. Every
business table carries id (UUID string), org_id, site_id, created_at,
created_by, updated_at and deleted_at; soft delete is enforced by filtering on
deleted_at IS NULL in every query.

The test suite runs on SQLite by default, so no external service is required.
PostgreSQL 16 is optional for the tests but is the intended production target.
The migration was verified against a real PostgreSQL 16.16 instance: alembic
upgrade head, alembic downgrade base and alembic upgrade head all succeeded,
and the CHECK constraints were read back from pg_constraint. See
docs/EVIDENCE.md.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/admin/podcast/episodes/{id}/distributions | List the episode's platform records, ordered by platform |
| PUT | /api/admin/podcast/episodes/{id}/distributions/{platform} | Upsert one record (status, external_url, note, live_at, submitted_at) |
| POST | /api/admin/podcast/episodes/{id}/takedown | Take the episode down: live records become pending_takedown and open tasks |
| POST | /api/admin/podcast/episodes/{id}/distributions/{platform}/confirm-takedown | Employee confirms the external takedown; the record becomes taken_down |
| GET | /api/mini/podcast/episodes/{id}/external-links | Mini-program episode detail external_links: live records only |
| GET | /api/admin/podcast/distributions/stale-submitted | Records submitted for more than 7 days and still not live |
| GET | /health | Liveness probe |

Admin and mini-program routes accept the headers X-Actor (acting employee) and
X-Org-Id / X-Site-Id (tenant); both are the temporary seam described below.

The upsert is keyed on (episode_id, platform): a repeated PUT for the same
platform updates the existing row instead of creating a second one.
Validation failures (non-https URL, host outside the platform whitelist,
unknown status, unknown platform path) are reported as HTTP 422 with a JSON
detail body.

external_url is mandatory for status submitted and live: a published record
must carry a listening link, so omitting it (or sending an empty string) is a
422 with reason "external_url is required when status is submitted or live".
Statuses that have no listening link yet (not_submitted, rejected,
pending_takedown, taken_down) may omit it, and an empty string is stored as
NULL so the column never holds "".

## Takedown workflow

1. An episode is taken down. Every live record of that episode moves to
   pending_takedown, and one 去外部平台下架 in-app task is created per
   record. The episode itself becomes taken_down. Episode.status uses its own
   EpisodeStatus enum (published / taken_down); the episode-level taken_down is
   the 下架 state required by this rule and is kept separate from the
   distribution status enum.
2. The responsible employee confirms the takedown on each platform. The record
   moves to taken_down and its task is marked done.
3. Mini-program external_links only ever exposes live records, so after the
   cascade the links disappear from the episode detail page.

The in-app task service is modelled with the takedown_tasks table and is a
stub: rows are persisted by the service so the workflow is testable. The
integration point to replace the stub with the real in-app task service is
app/services/takedown.py (takedown_episode and confirm_takedown).

## Weekly reminder

app/tasks/weekly_reminder.py is meant to run on Mondays. It lists distribution
records whose status is submitted and whose submitted_at is older than 7 days
(the threshold is configurable). The reference time is injectable so the rule
is unit testable without waiting for a real Monday.

## Tests

```bash
python -m pytest
```

The suite covers the three acceptance criteria:

- tests/test_validation.py: non-https URL and host outside the whitelist both
  return 422; whitelist matching is per platform; a valid whitelisted https URL
  is accepted; a percent-encoded host, a userinfo host and a non-443 port are
  rejected.
- tests/test_takedown_integration.py: the takedown cascade moves live records
  to pending_takedown, opens the tasks, and confirmation moves the record to
  taken_down and closes the task.
- tests/test_external_links.py: external_links contains only live records and
  is empty after the takedown cascade.
- tests/test_tenant_scope.py: a cross-org read and a cross-org write both return
  404 without writing a row, a same-org read sees its own records, the
  stale-submitted reminder list is filtered by org, and with
  PODCAST_REQUIRE_PRINCIPAL=1 a request without identity headers is 401 while a
  request with them succeeds.

The suite has 29 tests: 10 in test_validation.py, 6 in test_tenant_scope.py,
5 in test_distribution_api.py, 3 in test_weekly_reminder.py, 2 in
test_takedown_integration.py, 2 in test_external_links.py and 1 in
test_concurrent_upsert.py. All data used in tests is fictional.

## Authentication seam (S2-IAM)

This order delivers the distribution-record interfaces only. Authentication and
per-organization authorization belong to the S2-IAM order, which is why the
requirement allows a stub for interfaces owned by other orders.

Two dependencies in app/routers/podcast.py carry the seam:

- current_actor reads the acting employee from the X-Actor request header
  (falling back to the service identity podcast-ops when the header is absent);
  the value is written to DistributionRecord.updated_by.
- current_scope reads the tenant from the X-Org-Id and X-Site-Id request headers
  and returns a TenantScope. Every route passes that scope into the service
  layer, so a request can only read and write its own tenant's data.

When S2-IAM is integrated, these two dependencies are replaced by a lookup of
the principal (and of its tenant) resolved from the access token; the routes and
the service layer do not change.

Until then the headers are a trust boundary, so the service can be switched to
fail closed: with PODCAST_REQUIRE_PRINCIPAL=1 a request without X-Actor, or
without X-Org-Id, is rejected with 401 instead of falling back to the service
identity and the unscoped list. Set that variable before exposing the service
outside the trusted network; it is off by default so the local test run and the
single-tenant development setup work without headers.

## Tenant isolation

Every query in app/services/distributions.py, app/services/external_links.py and
app/services/reminders.py takes org_id and site_id and filters on both, and every
route supplies them from current_scope. An episode that belongs to another org is
answered with 404, the same response as a missing episode, so the API does not
disclose that the id exists elsewhere. When both headers are absent no tenant
filter is applied, which is the single-tenant default of the local test run.
tests/test_tenant_scope.py asserts that a cross-org read and a cross-org write
both answer 404, that a same-org read sees its own records, that the
stale-submitted list only returns the caller's org, and that the refused
cross-org write leaves no row behind.

## Concurrency

The PUT upsert is a single atomic statement. PostgreSQL and SQLite use
INSERT ... ON CONFLICT (episode_id, platform) DO UPDATE, so two concurrent PUTs
for the same episode and platform cannot both insert and cannot surface a
duplicate-key error as a 500. Other dialects fall back to a savepoint-protected
insert with one retry as an update. tests/test_concurrent_upsert.py races eight
threads on the same key and asserts exactly one row remains.

## Boundaries

- The in-app task store is a persisted stub, not a live IM or task-board
  integration.
- Authentication and per-organization authorization are delegated to S2-IAM;
  see the seam section above.
- Money amounts are not part of this feature, so no amount column exists; the
  integer-cents convention is noted for future monetary tables.