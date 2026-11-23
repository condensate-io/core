/**
 * HTTP + embedded fallback tool handlers for the Condensate MCP bridge.
 * @param {string | undefined} apiKey
 * @returns {Record<string, string>}
 */
import { EmbeddedMcpStore } from "./embedded.js";

let _defaultEmbeddedStore = null;

export function getDefaultEmbeddedStore() {
    if (!_defaultEmbeddedStore) {
        _defaultEmbeddedStore = new EmbeddedMcpStore();
    }
    return _defaultEmbeddedStore;
}

export function isConnectionError(error) {
    const code = error?.code || error?.cause?.code;
    return code === "ECONNREFUSED" || code === "ENOTFOUND" || code === "ECONNRESET" || code === "ETIMEDOUT";
}

export function buildRequestHeaders(apiKey) {
    const headers = {
        "Content-Type": "application/json",
    };
    if (apiKey) {
        headers["Authorization"] = `Bearer ${apiKey}`;
    }
    return headers;
}

/**
 * Execute an MCP tool against the zero-config embedded causal memory store.
 * @param {string} toolName
 * @param {Record<string, unknown>} args
 * @param {EmbeddedMcpStore} store
 */
export function executeEmbeddedToolCall(toolName, args, store) {
    if (toolName === "add_memory" || toolName === "store_memory") {
        const text = toolName === "store_memory" ? args.content : args.text;
        const source = args.source || args.metadata?.source || "mcp_bridge";
        const res = store.addMemory({
            text,
            source,
            project_id: args.project_id || "default",
            metadata: args.metadata || { client: "mcp-bridge-embedded" },
        });
        return {
            content: [
                {
                    type: "text",
                    text: `Memory added (embedded). ID: ${res.id} | sha256:${res.assertion.provenance_hash.slice(0, 12)}`,
                },
            ],
        };
    }

    if (toolName === "retrieve_memory" || toolName === "query_graph") {
        const res = store.retrieveMemory({
            query: args.query,
            project_id: args.project_id,
            limit: args.limit || 10,
        });
        const suffix = res.active_assertions.length
            ? `\n\n[provenance: verified=${res.proof_envelope.verified} superseded=${res.superseded_assertions.length} algo=${res.proof_envelope.algorithm}]`
            : "";
        return {
            content: [{ type: "text", text: `${res.answer || "No matching active memories."}${suffix}` }],
        };
    }

    if (toolName === "start_task_session") {
        const { task_id, agent_id, agent_role } = args;
        store.addMemory({
            text: `Lifecycle Start: Task ${task_id} started by agent ${agent_id || "unknown"} (${agent_role || "developer"})`,
            source: "mcp_bridge",
            project_id: "default",
            metadata: { event_type: "lifecycle_start", task_id, agent_id, agent_role },
        });
        const res = store.retrieveMemory({ query: `task ${task_id} context policies` });
        return {
            content: [
                {
                    type: "text",
                    text: `Task session started for ${task_id} (embedded). Initial Context:\n\n${res.answer || "None yet."}`,
                },
            ],
        };
    }

    if (toolName === "record_assertion") {
        const { subject_text, predicate, object_text, confidence } = args;
        const assertion = store.recordAssertion({
            subject_text,
            predicate,
            object_text,
            confidence: confidence !== undefined ? confidence : 1.0,
            source: "mcp_bridge",
            project_id: "default",
        });
        return {
            content: [
                {
                    type: "text",
                    text: `Structured assertion recorded (embedded). ID: ${assertion.id} | sha256:${assertion.provenance_hash.slice(0, 12)}`,
                },
            ],
        };
    }

    if (toolName === "checkpoint_state") {
        const res = store.addMemory({
            text: "Checkpointing execution state",
            source: "mcp_bridge",
            project_id: "default",
            metadata: { event_type: "checkpoint_state", state_dump: args.state_dump },
        });
        return {
            content: [{ type: "text", text: `Checkpoint created (embedded). ID: ${res.id}` }],
        };
    }

    if (toolName === "get_context_analytics") {
        const active = store.state.assertions.filter((a) => a.status === "active").length;
        const superseded = store.state.assertions.filter((a) => a.status === "superseded").length;
        return {
            content: [
                {
                    type: "text",
                    text: JSON.stringify({ mode: "embedded", active_assertions: active, superseded_assertions: superseded }),
                },
            ],
        };
    }

    throw new Error(`Unknown tool: ${toolName}`);
}

/**
 * @param {string} toolName
 * @param {Record<string, unknown>} args
 * @param {{ axios: import("axios").AxiosInstance; condensateUrl: string; apiKey: string | undefined; useEmbedded?: boolean; allowEmbeddedFallback?: boolean; embeddedStore?: EmbeddedMcpStore }} deps
 * @returns {Promise<{ content: Array<{ type: string; text: string }> }>}
 */
export async function executeToolCall(toolName, args, deps) {
    if (deps.useEmbedded) {
        return executeEmbeddedToolCall(toolName, args, deps.embeddedStore ?? getDefaultEmbeddedStore());
    }

    try {
        return await executeHttpToolCall(toolName, args, deps);
    } catch (error) {
        if (deps.allowEmbeddedFallback && isConnectionError(error)) {
            return executeEmbeddedToolCall(toolName, args, deps.embeddedStore ?? getDefaultEmbeddedStore());
        }
        throw error;
    }
}

async function executeHttpToolCall(toolName, args, deps) {
    const { axios, condensateUrl, apiKey } = deps;
    const headers = buildRequestHeaders(apiKey);

    if (toolName === "add_memory") {
        const endpoint = `${condensateUrl}/api/v1/episodic`;
        const payload = {
            text: args.text,
            source: args.source || "mcp_bridge",
            project_id: args.project_id || "default",
            metadata: { client: "mcp-bridge" },
        };

        const response = await axios.post(endpoint, payload, { headers });
        return {
            content: [{ type: "text", text: `Memory added. ID: ${response.data.id}` }],
        };
    }

    if (toolName === "retrieve_memory") {
        const endpoint = `${condensateUrl}/api/v1/memory/retrieve`;
        const payload = {
            query: args.query,
        };

        const response = await axios.post(endpoint, payload, { headers });
        return {
            content: [{ type: "text", text: response.data.answer }],
        };
    }

    if (toolName === "start_task_session") {
        const task_id = args.task_id;
        const agent_id = args.agent_id;
        const agent_role = args.agent_role;
        const episodicEndpoint = `${condensateUrl}/api/v1/episodic`;

        await axios.post(
            episodicEndpoint,
            {
                text: `Lifecycle Start: Task ${task_id} started by agent ${agent_id || "unknown"} (${agent_role || "developer"})`,
                source: "mcp_bridge",
                project_id: "default",
                metadata: {
                    event_type: "lifecycle_start",
                    task_id,
                    agent_id,
                    agent_role,
                },
            },
            { headers }
        );

        const retrieveEndpoint = `${condensateUrl}/api/v1/memory/retrieve`;
        const response = await axios.post(
            retrieveEndpoint,
            {
                query: `What is the context, memories, and policies for task ${task_id}?`,
            },
            { headers }
        );

        return {
            content: [
                {
                    type: "text",
                    text: `Task session started for ${task_id}. Initial Context:\n\n${response.data.answer}`,
                },
            ],
        };
    }

    if (toolName === "record_assertion") {
        const { subject_text, predicate, object_text, confidence } = args;
        const endpoint = `${condensateUrl}/api/v1/episodic`;

        const payload = {
            text: `Record assertion: ${subject_text} ${predicate} ${object_text}`,
            source: "mcp_bridge",
            project_id: "default",
            metadata: {
                event_type: "record_assertion",
                subject_text,
                predicate,
                object_text,
                confidence: confidence !== undefined ? confidence : 1.0,
            },
        };

        const response = await axios.post(endpoint, payload, { headers });
        return {
            content: [{ type: "text", text: `Structured assertion recorded. ID: ${response.data.id}` }],
        };
    }

    if (toolName === "checkpoint_state") {
        const state_dump = args.state_dump;
        const endpoint = `${condensateUrl}/api/v1/episodic`;

        const payload = {
            text: `Checkpointing execution state`,
            source: "mcp_bridge",
            project_id: "default",
            metadata: {
                event_type: "checkpoint_state",
                state_dump,
            },
        };

        const response = await axios.post(endpoint, payload, { headers });
        return {
            content: [{ type: "text", text: `Checkpoint created. ID: ${response.data.id}` }],
        };
    }

    throw new Error(`Unknown tool: ${toolName}`);
}
