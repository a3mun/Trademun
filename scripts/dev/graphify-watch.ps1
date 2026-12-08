$ErrorActionPreference = "Stop"

if (-not (Get-Command graphify -ErrorAction SilentlyContinue)) {
  throw 'Graphify is not installed. Run: uv tool install "graphifyy[watch]"'
}

if (-not (Test-Path "graphify-out/graph.json")) {
  graphify . --code-only
  if ($LASTEXITCODE -ne 0) { throw "Graphify initial build failed ($LASTEXITCODE)" }
}

graphify . --watch --code-only
if ($LASTEXITCODE -ne 0) { throw "Graphify watcher stopped with error ($LASTEXITCODE)" }
