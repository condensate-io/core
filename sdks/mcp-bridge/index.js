#!/usr/bin/env node

/**
 * Condensate MCP Bridge (@condensate-io/core)
 *
 * Exposes Condensate as a standard MCP server over Stdio.
 * Connects to a running Condensate Core HTTP server when CONDENSATE_URL is
 * reachable, or falls back transparently to a zero-config embedded causal
 * memory store (~/.condensate/mcp-memory.json).
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import axios from "axios";
import { EmbeddedMcpStore } from "./embedded.js";
import { executeEmbeddedToolCall, executeToolCall, isConnectionError } from "./handlers.js";
import {
    BRIDGE_ONLY_TOOLS,
    SERVER_PROXY_TOOL_NAMES,
    fetchServerTools,
    mapToServerTool,
    mergeToolCatalog,
    proxyServerToolCall,
} from "./tools.js";

const CONDENSATE_URL = process.env.CONDENSATE_URL || "http://localhost:8000";
const API_KEY = process.env.CONDENSATE_API_KEY;
const USE_EMBEDDED = process.env.CONDENSATE_EMBEDDED === "1";
const ALLOW_EMBEDDED_FALLBACK = !process.env.CONDENSATE_URL || process.env.CONDENSATE_EMBEDDED === "auto";

const embeddedStore = new EmbeddedMcpStore();

const EMBEDDED_SERVER_TOOLS = [
    {
        name: "store_memory",
        description: "Store an observation and resolve contradictions in the embedded causal graph.",
        inputSchema: {
            type: "object",
            properties: {
                content: { type: "string" },
                type: { type: "string", default: "episodic" },
                source: { type: "string" },
                project_id: { type: "string" },
            },
            required: ["content"],
        },
    },
    {
        name: "query_graph",
        description: "Query active conflict-resolved assertions and SHA-256 provenance.",
        inputSchema: {
            type: "object",
            properties: {
                query: { type: "string" },
                limit: { type: "integer" },
            },
            required: ["query"],
        },
    },
];

const server = new Server(
    {
        name: "condensate-mcp-bridge",
        version: "0.1.0",
    },
    {
        capabilities: {
            tools: {},
        },
    }
);

server.setRequestHandler(ListToolsRequestSchema, async () => {
    if (USE_EMBEDDED) {
        return { tools: mergeToolCatalog(EMBEDDED_SERVER_TOOLS, BRIDGE_ONLY_TOOLS) };
    }
    try {
        let serverTools = [];
        try {
            serverTools = await fetchServerTools(axios, CONDENSATE_URL, API_KEY);
        } catch (error) {
            console.error("Could not fetch /mcp/tools from server, using embedded/bridge catalog:", error.message);
            if (ALLOW_EMBEDDED_FALLBACK) {
                serverTools = EMBEDDED_SERVER_TOOLS;
            }
        }
        return { tools: mergeToolCatalog(serverTools, BRIDGE_ONLY_TOOLS) };
    } catch (error) {
        console.error("Failed to list tools:", error);
        return { tools: mergeToolCatalog(EMBEDDED_SERVER_TOOLS, BRIDGE_ONLY_TOOLS) };
    }
});

server.setRequestHandler(CallToolRequestSchema, async (request) => {
    try {
        const deps = {
            axios,
            condensateUrl: CONDENSATE_URL,
            apiKey: API_KEY,
            useEmbedded: USE_EMBEDDED,
            allowEmbeddedFallback: ALLOW_EMBEDDED_FALLBACK,
            embeddedStore,
        };
        const toolName = request.params.name;
        const args = request.params.arguments ?? {};

        if (toolName === "add_memory" || SERVER_PROXY_TOOL_NAMES.has(toolName)) {
            if (USE_EMBEDDED) {
                return executeEmbeddedToolCall(toolName, args, embeddedStore);
            }
            const mapped = mapToServerTool(toolName, args);
            try {
                return await proxyServerToolCall(mapped.name, mapped.arguments, deps);
            } catch (error) {
                if (ALLOW_EMBEDDED_FALLBACK && isConnectionError(error)) {
                    return executeEmbeddedToolCall(toolName, args, embeddedStore);
                }
                throw error;
            }
        }

        return await executeToolCall(toolName, args, deps);
    } catch (error) {
        return {
            content: [{ type: "text", text: `Error: ${error.message}` }],
            isError: true,
        };
    }
});

const transport = new StdioServerTransport();
await server.connect(transport);
