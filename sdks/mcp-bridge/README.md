# @condensate-io/core — MCP Bridge

Expose [Condensate](https://condensate.io) as a **Model Context Protocol (MCP)** server with zero external dependencies. Lets Claude, Cursor, Windsurf, and any MCP-compatible agent use Condensate's causal memory graph and cryptographic provenance — with a single `npx` command.

[![npm](https://img.shields.io/npm/v/@condensate-io/core)](https://www.npmjs.com/package/@condensate-io/core)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](../../LICENSE)

## Zero-Config Embedded Mode (Default)

When no `CONDENSATE_URL` server is configured or reachable, `@condensate-io/core` automatically runs an **embedded local causal graph** (`~/.condensate/mcp-memory.db`) with automatic contradiction resolution and SHA-256 provenance chains.

## Quick Start (Claude Desktop)

Add to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "condensate": {
      "command": "npx",
      "args": ["-y", "@condensate-io/core"]
    }
  }
}
```

Or connect to a self-hosted Postgres + Qdrant Condensate Core server by setting `env`:

```json
{
  "mcpServers": {
    "condensate": {
      "command": "npx",
      "args": ["-y", "@condensate-io/core"],
      "env": {
        "CONDENSATE_URL": "http://localhost:8000",
        "CONDENSATE_API_KEY": "sk-your-api-key"
      }
    }
  }
}
```

Restart Claude Desktop. The `add_memory`, `record_assertion`, and `retrieve_memory` tools will appear automatically.

## Quick Start (Cursor)

Add to `.cursor/mcp.json` in your project root:

```json
{
  "mcpServers": {
    "condensate": {
      "command": "npx",
      "args": ["-y", "@condensate-io/core"]
    }
  }
}
```

## Quick Start (Windsurf / Codeium)

Add to your Windsurf MCP settings:

```json
{
  "condensate": {
    "command": "npx",
    "args": ["-y", "@condensate-io/core"]
  }
}
```

## Environment Variables

| Variable | Description | Required | Default |
|---|---|---|---|
| `CONDENSATE_URL` | Base URL of your Condensate server | No | `http://localhost:8000` |
| `CONDENSATE_API_KEY` | API key from the admin dashboard | Yes (if auth enabled) | — |

## Available MCP Tools

Once connected, the following tools are exposed to your agent:

### `add_memory`

Store a raw memory item (observation, chat log, decision).

| Parameter | Type | Required | Description |
|---|---|---|---|
| `text` | string | ✅ | The memory content to store |
| `source` | string | No | Source label (e.g. `"user"`, `"tool"`) |
| `project_id` | string | No | Project UUID (uses default if omitted) |

### `retrieve_memory`

Retrieve relevant knowledge from Condensate using semantic search + graph traversal.

| Parameter | Type | Required | Description |
|---|---|---|---|
| `query` | string | ✅ | Natural language question |

## Getting Your API Key

1. Start the Condensate stack: `./start.sh` (from repo root)
2. Open the admin dashboard: [http://localhost:3010](http://localhost:3010)
3. Go to **API Keys** → **Create Key**
4. Copy the `sk-...` key and set it as `CONDENSATE_API_KEY`

## Self-Hosting

The MCP bridge connects to your own Condensate server. See the [main README](../../README.md#getting-started) for Docker Compose setup.

For a cloud-hosted Condensate instance, replace `http://localhost:8000` with your server URL.

## Running Manually (without npx)

```bash
git clone https://github.com/condensate-io/core
cd core/sdks/mcp-bridge
npm install
CONDENSATE_URL=http://localhost:8000 CONDENSATE_API_KEY=sk-xxx node index.js
```

## License

Apache 2.0 — see [LICENSE](../../LICENSE).
