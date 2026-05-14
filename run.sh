#!/bin/bash
# Invoked by AWS Lambda Web Adapter's bootstrap. The handler in serverless.yml
# is set to "run.sh"; LWA exec's this script and proxies invocations to the
# HTTP server it starts on $PORT.
set -euo pipefail
cd "${LAMBDA_TASK_ROOT:-$(dirname "$0")}"
exec python -m chess_mcp.lambda_app
