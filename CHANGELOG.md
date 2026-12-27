# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Correct times and text in transcripts, and a mark on automatic translations.

### Added

- `/api/v1/transcript` tells which language it is giving, with three new JSON
  fields, `null` when unknown: `auto_translated` (YouTube translated the text),
  `video_language` (language of the original audio) and `in_video_language`
  (false for translations into another language and for dubbed audio). The
  `text`, `srt` and `vtt` formats carry them as `X-Transcript-Auto-Translated`,
  `X-Transcript-Video-Language` and `X-Transcript-In-Video-Language` headers,
  left out when unknown
- `/api/v1/info?include_subtitles=true` lists the automatic captions in a new
  field, `automatic_captions`, one entry per language, with `auto_translated`
  to tell the recognized speech from the translations. `subtitles` still holds
  the manual ones only

### Fixed

- In automatic captions some segments lasted 0.01 seconds and started when the
  line had already been spoken: always the first one, and others along the video.
  Each segment now has the time of its line. `srt` had the same error
- Some lines of the automatic captions, those before a pause, were missing from
  the transcript. They are back, so `segment_count` and `text` can grow for a
  video already transcribed
- HTML entities stayed in the text (`&gt;&gt;`, `&amp;`, `&nbsp;`). They are now
  decoded, and `&nbsp;` becomes a normal space. `fmt=vtt` still returns the
  file as YouTube gives it
- On a dubbed video the automatic captions of a language could be a translation
  even when YouTube had recognized that language from an audio track. The
  recognized speech now comes first. Where YouTube has only translations, the one
  made from the original audio comes before those made from a dubbed one, when
  `video_language` is known
- `/api/v1/transcript` answered 500 for a private or unavailable video. It now
  answers as `/api/v1/info` does, with 404 and `VIDEO_UNAVAILABLE`
- A line spoken again after a pause was missing the second time

### Changed

- `/api/v1/transcript` extracts the video once and then downloads one caption
  track, with two runs of yt-dlp. A second track is downloaded only when the
  manual subtitles are empty. Without manual subtitles it used to extract the
  video twice. Requests with `source=auto`, or that find manual subtitles, take
  about half a second more
- With a playlist in the URL, `/api/v1/transcript` reads only the video of the
  request

## [0.2.9] - 2026-12-26

The API key is now required everywhere the documentation says so. Upgrading is
recommended for all deployments.

### Security

- `/api/v1/admin/validate-cookie` and `/api/v1/admin/reload-cookie` answered
  requests without an API key, in every earlier version. Anyone who could reach
  the service could start yt-dlp processes without a rate limit, and read the
  state and the path of the cookie file, not its content. They now answer 401
- With no API key configured the service started and accepted any non-empty
  `X-API-Key`. It now stops at startup with an error, also when the list holds
  only blank strings. `APP_SECURITY_ALLOW_DEGRADED_START=true` still starts it
  without a key, for local testing

### Changed

- The service does not start if the output directory contains the yt-dlp
  configuration file of the service user, for example when it is the home
  directory: a download could create that file. Use a subdirectory

## [0.2.8] - 2026-12-26

Completes the hardening of 0.2.7. Upgrading is recommended for all deployments.

### Security

- yt-dlp reads its options only from the command and from the configuration file
  of the service user (`~/.config/yt-dlp/config`, or the same path under
  `XDG_CONFIG_HOME`). It also looked in the output directory, where clients
  choose the file names, so a download could stop the following ones

### Changed

- The other yt-dlp configuration files, such as `/etc/yt-dlp.conf` and
  `~/yt-dlp.conf`, are no longer read. Move their options to the file above
- The service passes `--js-runtimes node` in the command, so that file does not
  need it

## [0.2.7] - 2026-12-26

Security release for every earlier version. Upgrading is recommended for all
deployments. If you gave API keys to clients you do not fully trust, after
upgrading rotate the API keys, the webhook secret and any other secret passed to
the service as an environment variable.

### Security

- A client with a valid API key could use the `output_template` of a download
  request to write files outside the output directory and to read settings of
  the service, API keys included. Templates are now limited to the syntax
  listed in `CONFIGURATION.md`, and anything else is refused with
  `INVALID_TEMPLATE`
- yt-dlp no longer receives the `APP_*` environment variables
- A download that ends up outside the output directory fails, and its path is
  not returned

### Changed

- Templates that use the less common yt-dlp syntax are refused, for example
  `%(series&{} - |)s`, a text such as `Live:` at the start, or a file name
  of several fields separated only by dots, dashes or spaces, without
  `.%(ext)s`. See `CONFIGURATION.md`
- `SECURITY.md` names 0.2.x as the supported series

### Fixed

- An empty `APP_STORAGE_OUTPUT_DIR`, or one starting with `~`, meant one
  directory for the downloads and another for the automatic cleanup. An empty
  value now means the default, and `~` is not expanded

## [0.2.6] - 2026-12-26

Fix release. Downloads now land in the configured output directory (#127), the
image ships a Node.js that yt-dlp accepts, so YouTube's JavaScript challenges
are solved, and the weekly image build works after three failed Mondays,
so the rolling `weekly` tag follows yt-dlp releases as before. The API surface
is unchanged. Deployments that run outside the image need Node.js 22 or newer.

### Changed

- Runtime dependencies: fastapi 0.141.1 (from 0.139.2), uvicorn 0.52.1 (from
  0.51.0)
- Dev toolchain: flake8-simplify 0.30.0, pre-commit 4.6.1
- CI actions: checkout v7, setup-python v7, build-push-action v7
- yt-dlp is pinned at 2026.12.12 (from 2026.7.4), which brings `yt-dlp-ejs`
  0.9.0 through its `default` extra, and `curl_cffi` at 0.17.0 (from 0.15.0),
  the version yt-dlp's own `pin-curl-cffi` extra names for that release.
  Release images had been shipping a five-month-old yt-dlp

### Fixed

- The weekly image build had been failing since 2026-12-07, so the rolling
  `weekly` tag stopped receiving new yt-dlp releases. `yt-dlp-ejs` was pinned
  twice: by yt-dlp itself, whose `default` extra requires the exact version
  each release was built against, and by a line of our own. The weekly
  refresh rewrites only the yt-dlp line, so the first yt-dlp release that
  moved to a newer `yt-dlp-ejs` made the two disagree and pip refused to
  install. Our line is gone: the scripts now follow the yt-dlp pin by
  construction, in release builds and in the weekly refresh alike, and the
  container smoke test fails if an image ships without them
- Downloads ignored `APP_STORAGE_OUTPUT_DIR`: the yt-dlp command never
  received the configured directory, so every file was written to the process
  working directory (`/app` in the image) and the job reported that path. A
  volume mounted on the output directory stayed empty, and the files sat
  outside the reach of the automatic cleanup. The directory is now passed to
  yt-dlp with `--paths`. Files downloaded by earlier versions stay in the
  container's writable layer until the container is recreated (#127). Because
  downloads now land where the automatic cleanup looks, it applies to them:
  when the disk holding the output directory is at least 80% full, files older
  than 24 hours are deleted. To keep them longer, raise
  `APP_STORAGE_CLEANUP_AGE` (hours) or `APP_STORAGE_CLEANUP_THRESHOLD`
  (percent)
- Test mode hid the bug above: the mock executor wrote into the configured
  directory by itself, whatever the command said. It now writes into the
  directory the command names, and into the working directory when the
  command names none, like the real binary
- The image shipped Node.js 20, which yt-dlp does not accept as a
  JavaScript runtime (it requires 22 or newer, at least since 2026.7.4). yt-dlp
  then reported the runtime as unsupported and solved no YouTube challenge:
  anonymous sessions fell back to a client that still works with fewer
  formats, while a session with logged-in cookies could be left with no
  audio or video formats at all. Nothing said so: the startup check and
  `/health` accepted Node.js 20 and reported healthy. The image now ships
  Node.js 24, the application requires 22, and the container smoke test asks
  yt-dlp itself whether it accepts the runtime. Outside the image, an
  installation on Node.js 20 or 21 now fails the startup check and does not
  start unless `APP_SECURITY_ALLOW_DEGRADED_START=true`
- In test mode, a download with `include_subtitles` failed: the mock took any
  command with `--write-subs` for a transcript request

### Security

- black 26.10.1 (from 26.5.1), closing the advisory on its GitHub Action
  installing an unvalidated `required-version` from `pyproject.toml`. Dev
  dependency only: black is not in the image

## [0.2.5] - 2026-11-27

Container fix release. Long-running containers no longer accumulate zombie
processes from health checks (#129), and the health check no longer counts a
slow but healthy `/health` as a failure. It also pins starlette, which used to
float through fastapi. The API surface is unchanged.

### Changed

- starlette is now pinned (`==1.4.0`) instead of arriving unbounded through
  fastapi, which declares it as `starlette>=0.46.0` with no upper limit. Every
  fresh install used to take the newest release in existence, so a build could
  change under a change that touched nothing; bumps now arrive as reviewable
  dependency PRs like the rest of the tree
- The blocking type gate is now the same command as the documented local one:
  CI calls `make type-check` instead of repeating `mypy .`, so the two cannot
  drift apart again. It used to run `mypy app/`, which read 46 files against
  the 79 `make check` reads, the delta being all of `tests/`
- The `tests.*` mypy override no longer disables `arg-type`, `union-attr`,
  `operator` and `misc`, nor skips the bodies of unannotated tests. Those
  relaxations were hiding 70 real errors, now fixed. Only the annotation
  requirement stays relaxed for tests
- mypy asks git which paths to skip (`exclude_gitignore`) instead of carrying a
  hand-written exclusion. The old one listed `venv/` and `.venv/` but not
  `env/`, a name `.flake8` and bandit both exclude, so a contributor using it
  got a red `make type-check` against a green CI, which is the asymmetry the
  same release set out to remove

### Fixed

- `cleanup_scheduler(interval=...)` was annotated `int` while the value is only
  ever forwarded to `asyncio.sleep`; it now accepts `float`, as its callers
  already did
- Long-running containers accumulated zombie `curl` processes, one for every
  health check slower than Docker's 5s timeout (#129). Docker killed the
  health check shell, curl was reparented to uvicorn as PID 1, and uvicorn
  never reaps children it did not spawn. The image now runs `tini` as
  `ENTRYPOINT`, curl has its own `--max-time 12`, and the health check
  timeout is 15s, above the app's own 10s YouTube probe, so a slow but healthy
  `/health` no longer counts as a failure. The container smoke test now fails
  if an orphaned process is left as a zombie

## [0.2.4] - 2026-08-04

Dependency maintenance release. No application code changed: the API surface,
behaviour and configuration are identical to 0.2.3.

### Changed

- Runtime dependencies: fastapi 0.139.2 (from 0.125.0, includes a thread-safety
  fix in router route building and a routing fix for dotted paths such as
  `/users/john.doe`), structlog 26.1.0 (from 25.5.0; the major only drops
  Python 3.8/3.9, never supported here)
- Dev toolchain: mypy 2.3.0, types-psutil 7.2.2.20260518 (the stubs were still
  on the 6.x line while `psutil` has been pinned at 7.2.2), types-PyYAML
  6.0.12.20260518
- CI actions: github-script v9, setup-qemu-action v4, login-action v4,
  gitleaks-action v3

### Fixed

- `make check` failed on a clean checkout: two test helpers were annotated
  `-> "TestClient.post"`, which is a method and not a type, and `mypy .`
  descended into the in-tree virtualenv. The CI gate never saw either, because
  it runs `mypy app/` while the Makefile runs `mypy .`
- `pyproject.toml` dev extras still pinned flake8 7.0.0 with flake8-bugbear
  24.1.17, so `pip install -e ".[dev]"` reproduced the exact incompatibility
  fixed in 0.2.3 (bugbear requires flake8 >= 7.2.0); the extras now match
  `requirements-dev.txt`

### Security

- The pre-commit privacy guard now scans only the lines a commit adds, so a
  token already present in a committed line no longer wedges every later edit
  to that file, and the commit that *removes* a leak is no longer rejected

## [0.2.3] - 2026-07-13

Maintenance release. Two bugs found by exercising the deployed v0.2.2 image
against real YouTube, plus dependency updates.

### Fixed

- **`GET /api/v1/formats` returned 500 for essentially every video**: yt-dlp
  reports the audio bitrate as a fractional float (`abr: 129.796`), the
  provider passed it straight into an int-typed field, and the response model
  rejected every format. Numeric fields from yt-dlp (`audio_bitrate`,
  `filesize`, `duration`) are now rounded at the provider boundary, and
  non-finite values (`Infinity`, `NaN`, both accepted by `json.loads`) degrade
  to `None` instead of raising. Test fixtures used integer bitrates, which is
  why the suite never caught it
- **`/health` reported `unhealthy` on a working deployment**: the YouTube
  connectivity probe had a hardcoded 2s timeout while a real yt-dlp invocation
  takes ~1.7s in the published image, so the check flipped on any jitter. The
  timeout is now configurable via `timeouts.health_check`
  (`APP_TIMEOUTS_HEALTH_CHECK`), default 10s
- `APIError` now forwards all arguments to `super().__init__()`, so it survives
  `copy` and `pickle` round-trips (surfaced by flake8-bugbear B042)

### Changed

- Dev toolchain: flake8 7.3.0, flake8-bugbear 25.11.29 (the two must move
  together: bugbear requires flake8 >= 7.2.0), bandit 1.9.4, pre-commit 4.6.0
- Dependencies: cachetools 7.1.4, pyyaml 6.0.3
- CI actions: upload-artifact v7, setup-buildx-action v4

## [0.2.2] - 2026-07-12

### Added

- Browser TLS-fingerprint impersonation in the image: yt-dlp is now
  installed with the `default` and `curl-cffi` extras, removing the
  "no impersonate target is available" warning and improving resilience
  against anti-bot blocks, especially from datacenter IPs

### Changed

- Contributor docs consolidated into CONTRIBUTING.md (setup, venv policy,
  git workflow, commit conventions, documentation guidelines); the Kiro
  steering files and docs/DEVELOPMENT_SETUP.md are removed, `.kiro/specs/`
  stays as the MVP spec archive

## [0.2.1] - 2026-07-12

Fixes from the first production deployment against real YouTube (all three
issues were structurally masked by test mode).

### Fixed

- **Read-only cookie mounts work again**: yt-dlp rewrites the cookie jar on
  every run, so the documented `:ro` cookies mount crashed every real
  invocation with `OSError: Read-only file system`. Executions now run
  against a private writable copy of the cookie file, discarded afterwards;
  the hot-reload endpoint remains the cookie refresh path (jar rotation is
  no longer persisted)
- **PO-token subtitle failures**: the hardcoded
  `--extractor-args youtube:player_client=web` triggered YouTube's PO-token
  requirement and got web-client subtitles discarded. The forced client is
  removed in favor of yt-dlp's maintained client selection
- **Signature solving**: pip installs of yt-dlp do not bundle the EJS
  challenge-solver scripts; `yt-dlp-ejs` is now installed in the image,
  fixing `/info` degrading to images-only

## [0.2.0] - 2026-07-12

First release with the differentiator features: transcripts as data, signed webhooks, published multi-arch images.

### Added

- **Transcript endpoint**: `GET /api/v1/transcript` returns manual subtitles
  or auto-captions as timed JSON segments, plain text, SRT or raw VTT,
  without downloading media (`lang`, `source=any|manual|auto`, `fmt`
  parameters; 404 `TRANSCRIPT_NOT_FOUND` when no captions exist). The WebVTT
  parser deduplicates YouTube auto-caption rolling cues and strips inline
  word-level tags
- **Job completion webhooks**: optional `webhook_url` on download requests;
  HMAC-SHA256-signed `job.completed`/`job.failed` POSTs with retries and
  exponential backoff; disabled by default with an exact-host allowlist
  (SSRF protection); `webhook_deliveries_total` metric; new
  `APP_WEBHOOKS_*` configuration section
- **Published images**: multi-arch (linux/amd64, linux/arm64) builds pushed
  to `ghcr.io/fvadicamo/yt-dlp-api` on every release (semver + `latest`)
  and weekly as `weekly` with the latest yt-dlp; every image passes the
  container smoke test before push
- yt-dlp pinned in `requirements-ytdlp.txt` (dependabot-managed) instead of
  installed unpinned at build time
- Architecture Decision Records in `.s2s/decisions/` (0001-0007)
- Repo-level gitleaks config with anchored placeholder allowlist

### Changed

- README repositioned as reference documentation: image-first quick start,
  positioning section, integration recipes, mermaid architecture diagram
- pydantic 2.5.3 -> 2.13.4, pydantic-settings 2.1.0 -> 2.14.2 (removes the
  fastapi Field(deprecated=...) warning storm); httpx 0.28.1 promoted to
  runtime dependency (webhook delivery client)
- Test suite: 893 tests at 94% coverage with zero warnings; coverage gate
  raised from 80 to 90; weak modules covered to 100% (provider manager,
  download worker, download/video endpoints)

### Fixed

- Unreadable cookie file/volume now degrades the provider instead of
  crashing startup with an uncaught `PermissionError`, even in degraded
  mode (found by the container smoke test)

## [0.1.6] - 2026-07-11

Maintenance and security release: real CI quality gates, dependency modernization, repo hygiene.

### Added

- CI workflow with blocking quality gates on PRs and pushes to develop/main,
  dependabot included: lint (black, isort, flake8, mypy, bandit), tests with
  90% coverage floor, secret scan (gitleaks), Docker build + container smoke test
- Container smoke test script (`scripts/docker_smoke.sh`): boots the image in
  test mode and exercises liveness, docs, metrics, auth rejection and mocked
  video info from outside the container
- Secret scanning (gitleaks) and local privacy guard hooks in pre-commit
- Spec2Ship project tracking (`.s2s/`): live backlog, context and ideas;
  `.kiro/specs/` remains as the original MVP spec archive

### Changed

- Test stack modernized: pytest 7.4.4 -> 9.1.1, pytest-asyncio 0.23.3 -> 1.4.0,
  pytest-cov 4.1.0 -> 7.1.0, pytest-mock 3.12.0 -> 3.15.1
- Tooling: mypy 1.8.0 -> 1.19.1, flake8-simplify 0.21.0 -> 0.22.0
- Runtime: structlog 24.1.0 -> 25.5.0; fastapi, uvicorn and psutil now pinned
  to exact tested versions (0.125.0, 0.51.0, 7.2.2)
- GitHub Actions: actions/checkout v4/v5 -> v6, actions/upload-artifact v4 -> v6
- Branch protection required checks switched from advisory AI review jobs to
  the blocking CI jobs (unblocks dependabot PRs, which previously never
  received the required contexts)
- pyproject.toml metadata fixed (real repository URLs, author) and
  dependencies aligned with requirements.txt as the canonical source
- Dockerfile: stale hardcoded version label replaced with OCI annotations and
  a `VERSION` build argument

### Fixed

- Application version now reports the released version (was hardcoded 1.0.0
  in `/health` and OpenAPI since v0.1.0)
- Makefile: deprecated pre-commit `--hook-type push` corrected to `pre-push`

### Security

- **run-gemini-cli** 0.1.18 -> 0.1.22: critical RCE advisory (workspace trust
  and tool allowlisting bypasses)
- **black** 24.3.0 -> 26.5.1: arbitrary file write from unsanitized user input
  in cache file name (high)
- **pytest** 7.4.4 -> 9.1.1: vulnerable tmpdir handling (medium)

## [0.1.5] - 2025-12-26

Dependency updates and maintenance release.

### Changed

- **GitHub Actions**: Updated to latest versions
  - `actions/setup-python` v5 -> v6
  - `actions/github-script` v7 -> v8
  - `google-github-actions/run-gemini-cli` v0.1.14 -> v0.1.18
- **Python Dependencies**: Updated to latest versions
  - `prometheus-client` 0.19.0 -> 0.23.1
  - `cachetools` 5.3.2 -> 6.2.4
  - `pre-commit` 3.6.0 -> 4.5.1
  - `flake8-comprehensions` 3.14.0 -> 3.17.0
  - `pep8-naming` 0.13.3 -> 0.15.1
  - `types-cachetools` 5.3.0.7 -> 6.2.0.20251022
- **Dependabot**: Now targets `develop` branch instead of `main`
- **Labels**: Simplified to use only `dependencies` label for all Dependabot PRs
- **Pre-commit**: Fixed deprecated `stages: [push]` to `stages: [pre-push]`

### Fixed

- Flaky test `test_request_increments_counter` now uses specific Prometheus counter parsing instead of content length comparison (#43, #44)

## [0.1.3] - 2025-12-26

Security hardening and CI/CD improvements.

### Added

- Dependabot configuration for automated dependency updates
  - Python packages (pip): weekly updates, limit 5 PRs
  - GitHub Actions: weekly updates, limit 3 PRs
  - Docker images: weekly updates, limit 3 PRs

### Security

- **codex-review.yml**: Convert all GitHub context interpolations to environment variables to prevent shell injection (fixes CodeQL #2)
- **codex-review.yml**: Restrict `@codex review` command to OWNER/MEMBER/COLLABORATOR only (fixes CodeQL #1)
- **gemini-review.yml**: Add explicit `permissions: contents: read` to lint job (fixes CodeQL #3)

## [0.1.2] - 2025-12-26

Public release preparation with OSS files.

### Added

- MIT License (Copyright 2025 Francesco Vadicamo)
- SECURITY.md with GitHub Private Vulnerability Reporting policy
- CONTRIBUTING.md with development setup and guidelines
- GitHub Issue Templates (bug report, feature request)
- Pull Request Template with checklist

## [0.1.1] - 2025-12-26

Bug fixes from v0.1.0 release review.

### Fixed

- Job cleanup TTL now correctly based on `completed_at` instead of `created_at` (#20)
- `hash_api_key` function accepts `Optional[str]` with `sha256:` prefix format (#21)
- Docker build optimization: yt-dlp installed in builder stage (#22)

### Changed

- Updated related tests to match new behavior

## [0.1.0] - 2025-12-25

Initial MVP release of yt-dlp REST API.

### Added

#### Core Infrastructure
- FastAPI application with async request handling
- Configuration management with YAML file and environment variable support
- Structured JSON logging with request ID propagation and sensitive data redaction
- Pydantic-based configuration validation

#### Video Provider System
- Abstract provider interface for multi-platform support
- YouTube provider implementation with full yt-dlp integration
- Cookie-based authentication with hot-reload support
- Automatic retry logic with exponential backoff (2s, 4s, 8s)
- Transient error detection and recovery

#### Cookie Management
- Netscape format cookie file parsing and validation
- Cookie expiry detection with 7-day warning threshold
- Hot-reload endpoint for updating cookies without restart
- Provider-specific cookie path configuration

#### Security
- API key authentication middleware
- Multi-key support for team access
- URL validation against injection attacks
- Format ID validation to prevent command injection
- Template processor with path traversal prevention
- Sensitive data redaction in logs (API keys, cookies)

#### Rate Limiting
- Token bucket rate limiter implementation
- Separate limits for metadata (100 rpm) and download (10 rpm) operations
- Burst capacity support for traffic spikes
- Retry-After header in 429 responses

#### Storage Management
- Configurable download directory with automatic creation
- Age-based file cleanup scheduler
- Disk usage threshold monitoring
- Maximum file size enforcement

#### Job Management
- Async download queue with priority support
- Job status tracking (pending, processing, completed, failed)
- Progress reporting during downloads
- Configurable job TTL for automatic cleanup
- Concurrent download limit enforcement

#### API Endpoints
- `GET /health` - Component health status
- `GET /liveness` - Kubernetes liveness probe
- `GET /readiness` - Kubernetes readiness probe
- `GET /metrics` - Prometheus metrics endpoint
- `GET /api/v1/info` - Video metadata extraction
- `GET /api/v1/formats` - Available format listing
- `POST /api/v1/download` - Async download job creation
- `GET /api/v1/jobs/{id}` - Job status retrieval
- `POST /api/v1/admin/validate-cookie` - Cookie validation
- `POST /api/v1/admin/reload-cookie` - Cookie hot-reload

#### Monitoring
- Prometheus metrics collection
- Request count, latency, and error rate metrics
- Download queue depth and job status metrics
- YouTube connectivity health check
- Structured logging with correlation IDs

#### Startup Validation
- Component initialization checks
- Cookie file validation on startup
- Degraded mode support for development
- Clear error reporting for missing dependencies

#### Docker Support
- Multi-stage Dockerfile with Python 3.11-slim
- Non-root container execution (UID 1000)
- Pre-installed ffmpeg and Node.js 20+
- Docker Compose configuration with resource limits
- Health check configuration
- Volume mounts for downloads, cookies, and logs

#### Testing Infrastructure
- Test mode configuration for development without YouTube access
- Mock yt-dlp executor with demo video data
- End-to-end test suite covering complete API workflow
- Resource monitoring and validation utilities

#### Documentation
- Comprehensive README with quick start guide
- API usage examples with curl
- Cookie export instructions for Chrome and Firefox
- Deployment guide for Docker and Kubernetes
- Complete configuration reference with 30+ environment variables
- Error codes and troubleshooting guide
- Resource requirements documentation (minimum, recommended, high-load tiers)

### Changed

- Admin endpoints now use JSON request body instead of query parameters (REST best practice)

### Security

- Container runs as non-root user by default
- API key authentication required for all API endpoints
- Input validation prevents command injection
- Path traversal protection in template processor
- Sensitive data redaction in all log output
- Trivy security scan passed (0 critical vulnerabilities)
- Fixed CVE-2024-47874 (DoS vulnerability in starlette) by upgrading FastAPI to 0.115.6

[Unreleased]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.9...HEAD
[0.2.9]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.8...v0.2.9
[0.2.8]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.7...v0.2.8
[0.2.7]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.6...v0.2.7
[0.2.6]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.6...v0.2.0
[0.1.6]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.5...v0.1.6
[0.1.5]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.3...v0.1.5
[0.1.3]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/fvadicamo/yt-dlp-api/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/fvadicamo/yt-dlp-api/releases/tag/v0.1.0
