# Claude Code Context - yt-dlp REST API

**Last Updated**: 2026-12-27
**Branch**: `develop`
**Current Task**: none. The backlog holds two demand-gated items (TECH-007
adoption, FEAT-004 external STT contract) plus TECH-009 (a failed weekly publish
tells nobody), TECH-011 (a pass with logged-in cookies), DEBT-004 (gates outside
CI), DEBT-007 (TestClient on httpx2), DEBT-009 (curl_cffi pin against the weekly
refresh), DEBT-010 (cleanup skips subdirectories and dot-files), DEBT-011 (mock
ignores the output template), DEBT-012 (containment unchecked against a newer
yt-dlp) and DEBT-013 (a line spoken twice without a pause appears once in transcripts)
**Repo**: https://github.com/fvadicamo/yt-dlp-api
**Latest Release**: v0.2.9 - API key required everywhere

@../.s2s/CONTEXT.md

---

## 🔒 Public Repo Privacy

This repository is PUBLIC. Never commit references to private infrastructure
(internal hostnames, private IPs, personal domains, absolute home paths).
Deployment specifics for private hosts live outside this repo. A pre-commit
guard is active: `scripts/check_privacy.sh` reads a gitignored local denylist
(`.local/privacy-denylist.txt`) and blocks offending commits; `gitleaks` scans
for generic secrets. This applies to file contents, commit messages, branch
names, and PR/issue text.

---

## 📊 Status Tracker (UPDATE AD OGNI TASK)

### Task Completati
- [x] Task 1: Project setup and core infrastructure
- [x] Task 2: Provider abstraction layer
- [x] Task 3: Cookie management system (100% coverage)
- [x] Task 4: YouTube provider (all subtasks including retry logic)
- [x] Task 5: Input Validation and Security (PR #5 merged)
  - 5.1: Input validation utilities (URLValidator, FormatValidator)
  - 5.2: Template processor (path traversal prevention)
  - 5.3: API key authentication
  - 5.4: Security tests (102 tests)
- [x] Task 6: Rate Limiting System (PR #6 merged)
  - 6.1: Token bucket rate limiter
  - 6.2: Rate limiting middleware
  - 6.3: Rate limiter tests
- [x] Task 7: Storage and File Management (PR #7 merged)
  - 7.1: Storage manager with disk monitoring
  - 7.2: Automatic cleanup with age-based deletion
  - 7.3: Cleanup scheduler
  - 7.4: Storage management tests
- [x] Task 8: Job Management System (PR #9 merged)
  - 8.1: Job data model (JobStatus enum, Job dataclass)
  - 8.2: JobService with in-memory storage and TTL
  - 8.3: DownloadQueue with priority and concurrency control
  - 8.4: DownloadWorker with retry logic
  - 8.5: Job management tests (57 tests)
- [x] Task 9: API Endpoints Implementation (PR #10 merged)
  - 9.1: Health check endpoints (GET /health, /liveness, /readiness)
  - 9.2: Video info endpoint (GET /api/v1/info)
  - 9.3: Formats endpoint (GET /api/v1/formats)
  - 9.4: Download endpoint (POST /api/v1/download)
  - 9.5: Job status endpoint (GET /api/v1/jobs/{job_id})
  - 9.6: Admin endpoints (existing from Task 8)
  - 9.7: API endpoint tests (18 tests)
- [x] Task 10: Error Handling and Monitoring (PR #11 merged)
  - 10.1: Error codes and global exception handler
  - 10.2: Prometheus metrics collection
  - 10.3: YouTube connectivity health check
  - 10.4: Monitoring tests (40 tests)
- [x] Task 11: Startup Validation and Initialization (PR #12 merged)
  - 11.1: StartupValidator class with component checks
  - 11.2: Degraded mode support (allow_degraded_start)
  - 11.3: yt-dlp Node.js runtime configuration
  - 11.4: Startup validation tests (38 tests)
- [x] Task 12: FastAPI Application Assembly (PR #13 merged)
  - 12.1: FastAPI app with middleware, routers, exception handlers
  - 12.2: Dependency injection with lifespan context manager
  - 12.3: OpenAPI documentation with examples and error codes
  - 12.4: Integration tests (22 tests)
- [x] Task 13: Docker Containerization (PR #14 merged)
  - 13.1: Multi-stage Dockerfile with Python 3.11-slim, ffmpeg, nodejs >= 20
  - 13.2: docker-compose.yml with service configuration
  - 13.3: .dockerignore file
  - 13.4: Docker tests passed (build, components, health, auth, resources, shutdown)
- [x] Task 14: Documentation (completed 2025-12-25)
  - 14.1: README.md with quick start and API usage
  - 14.2: DEPLOYMENT.md with Docker/K8s guide
  - 14.3: CONFIGURATION.md with 30+ env vars
  - 14.4: CHANGELOG.md following Keep a Changelog format

### Releases
- v0.1.0 (2025-12-25): Initial MVP Release
- v0.1.1 (2025-12-26): Bug fixes from v0.1.0 review
- v0.1.2 (2025-12-26): OSS files for public release
- v0.1.3 (2025-12-26): Security hardening (CodeQL fixes) + Dependabot
- v0.1.5 (2025-12-26): Dependency updates and maintenance

### MVP Critical Completed
- [x] Task 1.4: Configuration and logging tests
- [x] Task 3.4: Cookie management tests (CRITICAL)
- [x] Task 4.7: YouTube provider tests (CRITICAL)
- [x] Task 5.4: Security tests (CRITICAL) - 102 tests
- [x] Task 11.4: Startup validation tests (CRITICAL) - 38 tests

### MVP Critical Completed (continued)
- [x] Task 15.3: Basic security validation - Trivy scan passed (0 CRITICAL, Issue #15 for starlette)

---

## 📚 Quick Links to Source of Truth

### Live Tracking (Spec2Ship)
- **Backlog**: [.s2s/BACKLOG.md](../.s2s/BACKLOG.md) - work items correnti (source of truth per il lavoro nuovo)
- **Context**: [.s2s/CONTEXT.md](../.s2s/CONTEXT.md) - dominio, obiettivi, vincoli, scope
- **Ideas**: [.s2s/ideas.md](../.s2s/ideas.md) - idee valutate/parcheggiate con rationale

### Project Specifications (archivio storico Kiro, MVP v0.1.x)
- **Requirements**: [.kiro/specs/yt-dlp-rest-api/requirements.md](../.kiro/specs/yt-dlp-rest-api/requirements.md)
  47 requisiti funzionali con pattern EARS
- **Design**: [.kiro/specs/yt-dlp-rest-api/design.md](../.kiro/specs/yt-dlp-rest-api/design.md)
  Architettura completa, data models, provider interface
- **Tasks**: [.kiro/specs/yt-dlp-rest-api/tasks.md](../.kiro/specs/yt-dlp-rest-api/tasks.md)
  15 task principali con 80+ subtask, completati (v0.1.0-v0.1.5)

### Workflow & Standards
- **Contributor guide**: [CONTRIBUTING.md](../CONTRIBUTING.md)
  **CRITICAL**: NEVER commit to main/develop, feature branches ALWAYS.
  Copre anche venv obbligatorio, conventional commits e policy di
  documentazione minimalista (ex steering files Kiro, consolidati qui)

### Code Review & Standards
- **Style Guide**: [.gemini/styleguide.md](../.gemini/styleguide.md)
  Python 3.11+, PEP 8, Black 100 chars, type hints obbligatori
- **Gemini Config**: [.gemini/config.yaml](../.gemini/config.yaml)
  Auto-review su PR, coverage 80%+ enforcement
- **Cursor Rules**: [.cursorrules](../.cursorrules)
  Operational rules for Cursor AI: commit format, code style, Git workflow, venv requirement
---

## 🤖 Cursor Configuration

### Cursor Rules File
The project includes a `.cursorrules` file in the root directory that configures Cursor AI to automatically follow project guidelines:

- **Conventional Commits**: Enforces commit message format (`type: description`)
- **Code Style**: Python PEP 8, 100 char line length, type hints, Google-style docstrings
- **Git Workflow**: Prevents commits to main/develop, enforces feature branches
- **Virtual Environment**: Reminds to use venv before Python/pip commands
- **Documentation Policy**: Minimalist approach, avoid unnecessary doc files

**Reference**: See [.cursorrules](../.cursorrules) for complete operational rules.

For detailed guidelines, refer to:
- Git workflow, venv, documentation policy: `CONTRIBUTING.md`
- Code style: `.gemini/styleguide.md`

---

## 🚀 Quick Reference Commands

### Development Setup
```bash
# Virtual environment (ALWAYS required)
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### Testing
```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test file
pytest tests/unit/test_youtube_provider.py -v

# Run with coverage for specific module
pytest tests/unit/test_youtube_provider.py \
  --cov=app/providers/youtube \
  --cov-report=term-missing

# Open HTML coverage report
open htmlcov/index.html
```

### Quality Checks
```bash
# Run all checks (format, lint, type, security, test)
make check

# Individual checks
make format         # Black + isort
make lint           # Flake8
make type-check     # Mypy
make security       # Bandit
```

### Git Workflow
```bash
# BEFORE starting work - verify branch
git branch --show-current
git branch -vv  # Check tracking

# Create new feature branch (from develop)
git checkout develop
git pull origin develop
git checkout -b feature/<task-name>
git push -u origin feature/<task-name>  # CRITICAL: Set tracking

# Commit with conventional format
git add <files>
git commit -m "type: description"
# Types: feat, fix, docs, style, refactor, perf, test, build, ci, chore

# Push (tracking already set)
git push
```

### After PR Merge (manual by user)
```bash
git checkout develop
git pull origin develop
git branch -d feature/<task-name>
git push origin --delete feature/<task-name>
```

---

## ✅ Resolved Issues

### Issue #1: Retry Logic (Task 4.6) - RESOLVED
**Status**: ~~NOT IMPLEMENTED~~ **FIXED in Task 4.8** (2025-12-06)

**Resolution**:
- Added `_is_retriable_error()` method to classify errors
- Added `_execute_with_retry()` method with exponential backoff [2, 4, 8]s
- Integrated retry in `get_info()` (10s timeout per attempt)
- Integrated retry in `download()` (no timeout)
- Added 13 new retry tests in `TestRetryLogic` class
- Requirement 18 now fully satisfied

---

## 📊 Project Status

**Coverage**: 94% (gate: 90%, enforced in CI and pre-push) ✅
**Tests Passing**: 1086 tests ✅
**Latest Release**: v0.2.9 (2026-12-26)

### MVP Status: COMPLETE ✅

All tasks (1-15) completed. Project is public on GitHub.

**Post-MVP Tasks:**
- [x] Task 15.1: Test mode configuration ✅ (app/testing/, 2025-12-25)
- [x] Task 15.2: End-to-end tests ✅ (tests/e2e/, 2025-12-25)
- [x] Task 15.3: Basic security validation ✅
- [x] Task 15.4: Resource requirements validation ✅ (app/core/resources.py, 2025-12-25)

### Production Readiness Waves (2026-07, tracked in .s2s/BACKLOG.md)
1. ✅ Repo hygiene and privacy guardrails (versions, deps alignment, gitleaks + privacy hook) - PR #56
2. ✅ CI with real gates + dependabot unblock + security alerts fixed - PRs #57 #58, release v0.1.6
3. ✅ Test robustness (weak modules to 100%, 0 warnings, coverage gate 90) - PR #61
4. ✅ Differentiating features (GHCR multi-arch, yt-dlp pin, transcript endpoint, job webhooks) - PRs #62 #63 #64
5. ✅ Private production deployment (out of repo scope; runs from the `weekly` GHCR tag)
6. ✅ s2s history (ADRs), README overhaul, release v0.2.0 - PRs #65 #67, tag v0.2.0 published on GHCR

**All six waves closed.** Everything after them is maintenance plus the two
demand-gated items in the backlog (TECH-007 adoption, FEAT-004 external STT).

### Maintenance pass 2026-07-13 (release v0.2.3)

Both production bugs were found by calling the *deployed image* against real
YouTube, not by the suite. Test mode masks this class of defect: fixtures carry
clean integers where yt-dlp returns floats.

- BUG-005: `/api/v1/formats` returned 500 on every video (yt-dlp `abr` is a
  fractional float, response model wanted `int`) - PR #88
- BUG-006: `/health` reported `unhealthy` while healthy (probe timeout hardcoded
  at 2s vs a ~1.7s real yt-dlp call); now `APP_TIMEOUTS_HEALTH_CHECK`, default
  10s - PR #87
- DEBT-002: flake8 pinned below its own plugins, blocking dependabot; the bugbear
  bump surfaced B042 on `APIError` - PR #86
- Dependency and CI action bumps - PRs #78 #79 #80 #81 #82 #83

**Rule of thumb this produced**: before closing any release, exercise the built
image against real YouTube (`/info`, `/formats`, `/transcript`), not only the
suite and the container smoke test.

### Maintenance pass 2026-08-04 (release v0.2.4)

Dependency-only release: no application code changed. Eight dependabot PRs had
been sitting since 2026-07-20 with both queues saturated (pip 5/5,
github-actions 3/3), so nothing new could be proposed, including the next
yt-dlp release. PRs #94-#101 absorbed, DEBT-003 opened.

**Two things a green CI did not measure**, both found by looking instead of
trusting the checkmarks:

- `docker-publish.yml` never runs on `pull_request` (triggers: tag, schedule,
  dispatch). The bumps to `setup-qemu-action` and `login-action` live *only*
  there, so their green PR checks exercised `ci.yml` and nothing else. Verified
  before tagging with `gh workflow run docker-publish.yml --ref develop`, which
  publishes only the rolling `weekly` tag: that is the way to test the publish
  path without minting a release.
- `make check` had been failing on a clean checkout while CI stayed green,
  because the CI Lint job runs `mypy app/` and the Makefile runs `mypy .`. Two
  test helpers annotated `-> "TestClient.post"` (a method, not a type) plus the
  in-tree venv being scanned. Pre-existing, not a regression of the mypy 2.x
  bump: mypy 1.19.1 reports the same 19 errors.

**Rule of thumb this produced**: when a check is green, ask which files it
actually read. A required check that never triggers on the workflow it is
supposed to guard, or that scans a narrower path than the documented local
command, reports a pass over work it never did.

### DEBT-003 closed 2026-08-05 (PR #110)

The blocking type gate now calls `make type-check`, so CI and the documented
local command are the same definition and not two copies of one string. The
`tests.*` override lost `disable_error_code` and `check_untyped_defs = false`;
the 70 errors they were hiding are fixed. Only `disallow_untyped_defs = false`
survives (turning it on costs 444 errors and catches nothing new).

**Two things a local run did not measure**, and both matter for the next
session:

- **A widened gate is not automatically a working gate.** Scope and strictness
  are separate axes: with the override untouched, `mypy .` was green over
  `tests/` while 70 real errors sat there. The only honest check is to watch
  the gate fail on a deliberate error, which is what PR #109 (closed) did.
- **The local venv can be a different dependency set from CI.** starlette was
  unpinned; the venv in the tree had 0.50.0 while a fresh `pip install -r
  requirements-dev.txt` resolved 1.3.1, and the two disagree about which type
  errors exist. Reproduce CI with a throwaway env
  (`uv venv` + `uv pip install -r requirements-dev.txt`) before trusting a
  green local `make check` on anything type-related. The pin closed the
  starlette instance of this (DEBT-005); the habit stays, because any unpinned
  transitive dependency reopens it.

### DEBT-005 closed 2026-08-05

starlette is pinned (`==1.4.0`) in `requirements.txt` and `pyproject.toml`. It
arrives through fastapi, which declares `starlette>=0.46.0` with **no ceiling**,
so a fresh install took whatever was newest: the backlog entry recorded 1.3.1
and a resolve days later returned 1.4.0, in a repo that pins everything else
exactly.

**httpx2 was measured and rejected for now.** It does not address the failure
mode (starlette still floats with it installed) and it turns `make type-check`
red: `TestClient.post` returns `httpx2._models.Response` against helpers
annotated `httpx.Response`, a `return-value` error the DEBT-003 ignores do not
cover. The backlog entry had claimed httpx2 would make those ignores
unnecessary. Split to DEBT-007, which also owns the one remaining
`StarletteDeprecationWarning`.

**Rule of thumb this produced**: a pin verified by an install that would have
resolved the same version anyway is a check that cannot fail. Perturb the pin
to a different version and watch the resolver follow it, then put it back.

### DEBT-006 closed 2026-08-05

Four assertions that could not fail, fixed and each verified by breaking the
behaviour underneath and watching the colour: `1 failed, 3 passed` before,
`4 failed` after, same breaks. The entry's own classification held up under
measurement, which is not the same as having been measured.

**Coverage over test code finds candidate dead asserts, it does not confirm
them.** Pointing coverage at `tests/` (its own `[run] source = tests`, since
pyproject omits `*/tests/*`) flagged 7 never-executed asserts. Five were false
positives: they sit right after an `await` on a cancelled task in
`test_download_worker.py`, and deliberately breaking `stop()` and `_run()`
turned every owning test red. Trusting the report would have meant "fixing"
five working tests. The greppable half of the scan is
`grep -rnE "^\s*assert .*\bor\b" tests/`; the non-greppable half needs the same
deliberate break as the sites themselves.

### Maintenance pass 2026-12-24 (release v0.2.6)

Three bugs, none visible to the suite: downloads ignored
`APP_STORAGE_OUTPUT_DIR` (#127, BUG-007), the weekly image build had been
failing for three Mondays (BUG-008), and the image shipped a Node.js that
yt-dlp refuses (BUG-009, found by the independent review of the first two).
Details in the backlog.

- **The mock executor must take its inputs from the command, never from its
  own configuration.** It used to write downloads into a directory handed to
  its constructor, so a command with no destination looked correct in test
  mode. Any new yt-dlp flag the provider relies on gets the same treatment:
  the mock reads it from the argv, and a test fails when the argv lacks it.
- **Do not pin a package that yt-dlp already pins exactly.** `yt-dlp-ejs`
  arrives through the `default` extra with `==`. A second line can only
  disagree with it, and the weekly refresh rewrites the yt-dlp line alone.
  `curl_cffi` is the remaining case (a range upstream, so our pin is real):
  take its version from yt-dlp's `pin-curl-cffi` extra, see DEBT-009.
- **The Node.js in the image must be one yt-dlp accepts, and only yt-dlp
  knows which.** Its minimum moves with its releases, and below it yt-dlp
  solves no challenge while `/health` stays green. The smoke test asks yt-dlp
  (`yt-dlp --ignore-config --js-runtimes node -v`, line `JS runtimes:`): when
  that check goes red, raise the Node major in the `Dockerfile` and
  `MIN_NODEJS_VERSION` in `app/core/checks.py`, do not relax the check.
- **A real-YouTube pass with anonymous cookies does not cover logged-in
  cookies.** yt-dlp picks different clients for the two, and the anonymous
  ones survive a missing JS runtime. Read `yt-dlp -v` inside the image for
  `unsupported` and `No supported JavaScript runtime` as well.
- **Look at the scheduled runs, not only at the PR checks**:
  `gh run list --workflow docker-publish.yml --limit 5`. A failed weekly
  publish notifies nobody (TECH-009) and a deployment following `weekly` keeps
  reporting healthy on the old image.

### Security releases 2026-12-26 (v0.2.7, v0.2.8, v0.2.9)

BUG-010, output templates. Three rules for the next change in that area:

- **Validate a foreign language with an allowlist, never by searching for bad
  strings.** yt-dlp reads more syntax than its README shows. If a legitimate
  template is refused, extend the grammar in `app/core/template.py` and rerun
  `tests/unit/test_output_containment.py`, which uses the real yt-dlp.
- **Start every yt-dlp command with `ytdlp_command()`.** Without
  `--ignore-config` yt-dlp takes options from a `yt-dlp.conf` in the output
  directory, and a file there can have any name.
- **Metadata is input too.** The title and the channel are chosen by whoever
  uploads the video, and yt-dlp cleans them less than one expects.

BUG-011 (v0.2.9): the check on missing API keys had its own tests and no caller,
and the admin endpoints had no authentication. Test startup and access on the
real application: `with TestClient(create_app()):` (without `with`, the startup
does not run).

Merging stacked PRs one by one can leave the last one `dirty` on GitHub while
`git merge-tree` is clean (two merge bases). Merge `develop` into that branch
and check that the tree did not change.

---

## 🔍 Key Implementation Patterns

### Async Test Pattern (from Task 3.4)
```python
@pytest.mark.asyncio
async def test_method_name(self, youtube_provider):
    """Test description."""
    with patch("asyncio.create_subprocess_exec") as mock_subprocess:
        mock_process = AsyncMock()
        mock_process.returncode = 0
        stdout = json.dumps(sample_data).encode()
        mock_process.communicate = AsyncMock(return_value=(stdout, b""))
        mock_subprocess.return_value = mock_process

        result = await youtube_provider.method()

        assert result["expected_key"] == "expected_value"
```

### Error Test Pattern
```python
@pytest.mark.asyncio
async def test_error_scenario(self, youtube_provider):
    """Test error handling."""
    with patch("asyncio.create_subprocess_exec") as mock_subprocess:
        mock_process = AsyncMock()
        mock_process.returncode = 1
        mock_process.communicate = AsyncMock(
            return_value=(b"", b"ERROR: Specific error message")
        )
        mock_subprocess.return_value = mock_process

        with pytest.raises(SpecificError, match="error message"):
            await youtube_provider.method()
```

### Parametrized Test Pattern
```python
@pytest.mark.parametrize("url,expected", [
    ("https://youtube.com/watch?v=abc", True),
    ("https://vimeo.com/123", False),
])
def test_validate_url(self, youtube_provider, url, expected):
    """Test URL validation."""
    assert youtube_provider.validate_url(url) == expected
```

---

## 📝 Workflow Notes

### When to Commit
- After each major test class implementation
- After coverage improvements
- Before running `make check`
- Use conventional commit format: `test: add X tests for Y`

### Before Opening PR
- [ ] All tests passing: `pytest tests/unit/test_youtube_provider.py`
- [ ] Coverage >= 95% for youtube.py
- [ ] `make check` passes (lint, type, security)
- [ ] `tasks.md` updated (Task 4.7 marked complete)
- [ ] Branch tracking configured: `git branch -vv`
- [ ] Conventional commit messages used

### PR Template
See plan file § 4.1 for complete PR body template with:
- Test coverage summary
- Note on missing retry logic
- Checklist
- Testing commands

---

## 🔗 Important Files

### Source Files
- `app/providers/youtube.py` - YouTube provider implementation
- `app/providers/base.py` - Provider abstract interface
- `app/providers/exceptions.py` - Exception types
- `app/models/video.py` - Data models (VideoFormat, DownloadResult)
- `app/core/validation.py` - URL and format validation
- `app/core/template.py` - Template processor with security
- `app/middleware/auth.py` - API key authentication

### Test Files
- `tests/conftest.py` - Shared fixtures
- `tests/unit/test_cookie_service.py` - Cookie service tests
- `tests/unit/test_youtube_provider.py` - YouTube provider tests
- `tests/unit/test_security.py` - Security tests (102 tests)
- `tests/unit/test_validation.py` - Validation tests
- `tests/unit/test_template.py` - Template processor tests
- `tests/unit/test_auth.py` - Authentication tests

### Config Files
- `pyproject.toml` - Pytest config, coverage settings
- `requirements-dev.txt` - Test dependencies
- `Makefile` - Development commands

---

## 💡 Claude-Specific Tips

### Context Refresh
When starting a new session, read:
1. This file (`.claude/CLAUDE.md`) for overview
2. `.kiro/specs/yt-dlp-rest-api/tasks.md` for current task status
3. Plan file if active: `.claude/plans/*.md`

### Common Commands
```bash
# Check current branch and tracking
git branch -vv

# Quick test of YouTube provider
pytest tests/unit/test_youtube_provider.py -v -k "test_validate_url"

# Coverage of specific file
pytest --cov=app/providers/youtube --cov-report=term-missing

# Find test pattern examples
grep -r "@pytest.mark.asyncio" tests/unit/test_cookie_service.py
```

### Documentation Philosophy
Per le Documentation guidelines in `CONTRIBUTING.md`:
- Evitare doc files non necessari
- Code comments solo dove logica non è self-evident
- Docstrings per public APIs (Google-style)
- README only for deployment/setup

---

## 📚 References

### Requirements
- **Req 17A**: Command logging con redaction (CRITICAL - security) ✅
- **Req 18**: Retry logic con exponential backoff ✅
- **Req 27**: Rate limiting (Task 6 - CURRENT)
- **Req 35**: YouTube provider implementation ✅

### Design Patterns
- Provider abstraction: `VideoProvider` ABC
- Async operations: FastAPI + asyncio
- Structured logging: structlog (JSON)
- Testing: pytest + pytest-asyncio + pytest-mock

### Tools & Versions
- Python: 3.11+
- FastAPI: Latest
- pytest: 7.4.4
- pytest-asyncio: 0.23.3
- pytest-mock: 3.12.0
- Black: 100 char line length
- Coverage target: 85% minimum, 90% goal

---

**Note**: Questo file è un quick reference per Claude Code. Source of truth: `.s2s/` (tracking vivo) + `CONTRIBUTING.md` (workflow); `.kiro/specs/` resta come archivio storico MVP.

**Handoff completato**: Kiro AWS → Claude Sonnet 4.5 (2025-12-05)
