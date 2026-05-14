# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Model Context Protocol (MCP) server that exposes the Chess.com public Published Data API as MCP tools and resources. Designed to run under an MCP-compatible client (e.g. Claude Desktop) over `stdio` — either via `docker run pab1it0/chess-mcp` or `uv run src/chess_mcp/main.py`. There is no authentication and no persistent state.

## Toolchain

- Python `>=3.10` (CI runs on 3.12; `.python-version` pins 3.10.0 for local dev).
- [`uv`](https://github.com/astral-sh/uv) for environments, dependency resolution, and builds. `uv.lock` is committed.
- `pytest` + `pytest-asyncio` + `pytest-mock` + `pytest-cov` for tests (`addopts = -v`, `asyncio_mode = auto`).

## Commands

```sh
# environment
uv venv && source .venv/bin/activate
uv pip install -e ".[dev]"          # runtime + test deps

# run the server (stdio transport — what MCP clients use)
uv run src/chess_mcp/main.py
# or, if installed:
chess-mcp

# tests
pytest                                       # all
pytest tests/test_server.py::test_get_player_profile   # one test
pytest -k "online"                            # by keyword
pytest --cov --cov-report=term-missing       # coverage (90% gate from pyproject.toml)

# build wheel / sdist
uv build

# docker
docker build -t chess-mcp .
docker run --rm -i chess-mcp                  # stdio: -i is required, not -t
```

## Architecture

The whole server lives in two files under `src/chess_mcp/`:

- **`server.py`** — instantiates a single module-level `FastMCP("Chess.com API MCP")` and decorates async functions with `@mcp.tool(...)` and `@mcp.resource(...)`. Every handler delegates to one shared helper, `make_api_request(endpoint, params, accept_json)`, which constructs `https://api.chess.com/pub/<endpoint>` with an `httpx.AsyncClient`. Pass `accept_json=False` for PGN endpoints — they return plain text, not JSON. The `ChessConfig` dataclass at module scope holds `base_url`; override it for testing rather than monkey-patching the URL string.
- **`main.py`** — `run_server(transport)` is the package entry point (also wired as the `chess-mcp` console script via `[project.scripts]`). It calls `setup_environment()` to configure `structlog` + `dotenv`, then `mcp.run(transport=...)`. Default transport is `stdio`; `sse` is also accepted.

**Tools vs resources.** Each piece of data is exposed twice: as an `@mcp.tool` (callable by the LLM) and as an `@mcp.resource("chess://...")` (addressable URI returning JSON-stringified output). Resources wrap the tool functions and catch exceptions into a human-readable error string — tools let exceptions propagate. When adding a new endpoint, add both, and keep the resource thin (call the tool, `json.dumps`, return).

**Validation.** Input validation happens inside the tool (see `get_titled_players` rejecting non-FIDE titles). Don't add a separate validation layer.

**Logging.** Use `structlog.get_logger(__name__)` and pass context as kwargs (`logger.info("...", username=username)`) — never f-strings. `setup_environment` configures a `ConsoleRenderer` for dev; the format is JSON-key-value, not stack traces, so kwargs are what gets recorded.

## Testing patterns

`tests/test_server.py` mocks at two layers:

1. **`make_api_request`** is patched with `AsyncMock(return_value=...)` for tool/resource tests — fastest path, doesn't exercise HTTP.
2. **`httpx.AsyncClient`** is patched for `make_api_request` itself, using a `MagicMock` whose `__aenter__.return_value.get` returns a mocked response. Use this when verifying URL construction or error handling.

Coverage gate is **90%** (`fail_under = 90` in `pyproject.toml`); CI fails below that. Branch coverage is on.

## AWS Lambda deployment

A Serverless Framework v3 config (`serverless.yml`) deploys the server as a zip-package Lambda behind [AWS Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter). LWA proxies Function URL HTTPS requests to a local HTTP server, so the Lambda handler is `run.sh`, which `exec python -m chess_mcp.lambda_app`. That module starts FastMCP with `transport="streamable-http"` on `$PORT` (8080 by default). Runtime deps come from `requirements.txt` (kept in sync with `pyproject.toml`) via `serverless-python-requirements`.

When adding a runtime dep: bump both `pyproject.toml` and `requirements.txt` together, or regenerate the latter with `uv export --no-dev --no-hashes --format requirements-txt > requirements.txt`. The Lambda layer ARN in `serverless.yml` (`LambdaAdapterLayerX86:24`) is the LWA version pin — bump from [the LWA releases page](https://github.com/awslabs/aws-lambda-web-adapter/releases) when you need a newer build. Function URL auth is `NONE` by default — see the comment in `serverless.yml` before changing it.

## CI/CD

- `.github/workflows/tests.yml` (`CI`) — installs via `uv`, runs `pytest --cov --junitxml=junit.xml`, uploads to Codecov, then builds the wheel.
- `.github/workflows/docker-publish.yml` — multi-arch (`linux/amd64`, `linux/arm64`) build via Buildx, publishes to both Docker Hub (`pab1it0/chess-mcp`) and `ghcr.io/pab1it0/chess-mcp` on push to `main` or `v*` tags. Reads version from `pyproject.toml`.
- `.github/workflows/release.yml` — on `v*` tag: `uv build`, publishes to PyPI (trusted publishing), signs artifacts with Sigstore, creates a GitHub release, then publishes `server.json` to the MCP Registry via `mcp-publisher`.
- `.github/workflows/sync-version.yml` — keeps `server.json` version in sync.

Bumping the release version touches three files: `pyproject.toml`, `src/chess_mcp/__init__.py` (`__version__`), and `server.json` (both `.version` and the OCI `identifier`).

## Conventions

- Tool descriptions live in the `@mcp.tool(description="...")` decorator argument — the LLM reads these. Keep them short and action-oriented; the docstring is for humans.
- Months are passed as `int` to tools but zero-padded with `str(month).zfill(2)` before being put in the URL — preserve this when adding date-based endpoints.
- Don't import inside functions except for `json` in the resource wrappers (matches the existing pattern; it keeps the tool functions' import surface narrow).
