/**
 * Zero-config embedded causal memory store for @condensate-io/core MCP bridge.
 * Works out of the box with Node 18/20/22+ without Postgres, Qdrant, or Docker.
 */

import { createHash, randomUUID } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const DEFAULT_PROJECT_ID = "00000000-0000-0000-0000-000000000000";

const STOP_WORDS = new Set([
    "a", "an", "and", "are", "as", "at", "be", "by", "current", "currently",
    "did", "do", "does", "for", "from", "how", "in", "is", "it", "of", "on",
    "or", "status", "that", "the", "to", "value", "was", "what", "when",
    "where", "which", "who", "why", "with",
]);

const LEADING_PREFIX_RE = /^(?:update|correction|notice|alert|decision|fact|policy|changelog)\s*:\s*/i;
const FROM_TO_RE = /^(.+?)\s+(?:has\s+)?(?:changed|updated|increased|decreased|raised|lowered|migrated|moved|switched|bumped|upgraded|downgraded|converted|transitioned)\s+from\s+.+?\s+to\s+(.+)$/i;
const STATE_VERB_RE = /^(.+?)\s+(?:is\s+now|are\s+now|was\s+updated\s+to|has\s+been\s+(?:updated|changed|set|migrated|moved)\s+to|updated\s+to|changed\s+to|increased\s+to|decreased\s+to|raised\s+to|lowered\s+to|set\s+to|migrated\s+to|moved\s+to|switched\s+to|upgraded\s+to|downgraded\s+to|failed\s+over\s+to|reassigned\s+to|remains|becomes|became|equals|is|are|was|were|=)\s+(.+)$/i;
const RELATION_VERB_RE = /^(.+?)\s+(?:now\s+)?(prefers|uses|requires|supports|enforces|runs|targets|owns|maintains|holds)\s+(.+)$/i;
const COLON_KV_RE = /^([^:]{2,80}?)\s*:\s+(.+)$/;

function tokenize(text) {
    return String(text || "").toLowerCase().match(/[a-z0-9]+/g) ?? [];
}

function contentTokens(text) {
    return new Set(tokenize(text).filter((t) => !STOP_WORDS.has(t)));
}

export function canonicalizePredicate(predicate) {
    const norm = String(predicate || "").trim().toLowerCase().replace(/\s+/g, " ");
    const stateAliases = new Set([
        "is", "are", "was", "were", "is now", "are now", "equals", "=",
        "status", "state", "set to", "changed to", "updated to",
        "increased to", "decreased to", "migrated to", "moved to",
        "switched to", "failed over to",
    ]);
    return stateAliases.has(norm) ? "is" : norm;
}

export function extractAssertionTriple(text) {
    const cleaned = String(text || "").trim().replace(LEADING_PREFIX_RE, "").replace(/[.!;]+$/, "").trim();
    if (!cleaned) {
        return ["memory", "is", ""];
    }
    for (const pattern of [FROM_TO_RE, STATE_VERB_RE]) {
        const match = cleaned.match(pattern);
        if (match) {
            return [match[1].trim(), "is", match[2].trim()];
        }
    }
    const relMatch = cleaned.match(RELATION_VERB_RE);
    if (relMatch) {
        return [relMatch[1].trim(), relMatch[2].trim().toLowerCase(), relMatch[3].trim()];
    }
    const kvMatch = cleaned.match(COLON_KV_RE);
    if (kvMatch) {
        return [kvMatch[1].trim(), "is", kvMatch[2].trim()];
    }
    return [cleaned.slice(0, 80), "states", cleaned];
}

export function computeProvenanceHash(parentHash, subject, predicate, objectText, source) {
    const parent = parentHash ?? "GENESIS";
    const raw = `${parent}|${subject.trim().toLowerCase()}|${canonicalizePredicate(predicate)}|${objectText.trim()}|${source}`;
    return createHash("sha256").update(raw, "utf8").digest("hex");
}

export class EmbeddedMcpStore {
    /**
     * @param {string | undefined} dbPath Pass ":memory:" for ephemeral in-memory mode.
     */
    constructor(dbPath = undefined) {
        const resolved = dbPath ?? process.env.CONDENSATE_DB_PATH;
        if (resolved === ":memory:") {
            this.filePath = null;
            this.state = { episodic_items: [], assertions: [] };
        } else {
            this.filePath = resolved
                ? path.resolve(resolved)
                : path.join(os.homedir(), ".condensate", "mcp-memory.json");
            this.state = this._loadState();
        }
    }

    _loadState() {
        if (!this.filePath) {
            return { episodic_items: [], assertions: [] };
        }
        fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
        if (!fs.existsSync(this.filePath)) {
            return { episodic_items: [], assertions: [] };
        }
        try {
            const parsed = JSON.parse(fs.readFileSync(this.filePath, "utf8"));
            return {
                episodic_items: Array.isArray(parsed.episodic_items) ? parsed.episodic_items : [],
                assertions: Array.isArray(parsed.assertions) ? parsed.assertions : [],
            };
        } catch {
            return { episodic_items: [], assertions: [] };
        }
    }

    _saveState() {
        if (!this.filePath) {
            return;
        }
        fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
        const tmpPath = `${this.filePath}.${process.pid}.tmp`;
        fs.writeFileSync(tmpPath, JSON.stringify(this.state, null, 2), "utf8");
        fs.renameSync(tmpPath, this.filePath);
    }

    addMemory({ text, source = "mcp_bridge", project_id = DEFAULT_PROJECT_ID, metadata = {} }) {
        const id = randomUUID();
        const occurredAt = new Date().toISOString();
        const itemHash = createHash("sha256")
            .update(`${project_id}|${source}|${text}|${occurredAt}`, "utf8")
            .digest("hex");

        this.state.episodic_items.push({
            id,
            project_id,
            source,
            text,
            metadata,
            occurred_at: occurredAt,
            provenance_hash: itemHash,
        });

        const [subject, predicate, objectText] = extractAssertionTriple(text);
        const assertion = this.recordAssertion({
            subject_text: subject,
            predicate,
            object_text: objectText,
            source,
            confidence: 1.0,
            project_id,
            statement: predicate === "states" ? text : undefined,
        });

        this._saveState();
        return { id, provenance_hash: itemHash, assertion };
    }

    recordAssertion({
        subject_text,
        predicate,
        object_text,
        confidence = 1.0,
        source = "mcp_bridge",
        project_id = DEFAULT_PROJECT_ID,
        statement = undefined,
    }) {
        const subjClean = String(subject_text).trim();
        const predClean = canonicalizePredicate(predicate);
        const objClean = String(object_text).trim();
        const subjNorm = subjClean.toLowerCase();
        const predNorm = predClean.toLowerCase();
        const rendered = statement ?? (predClean !== "states" ? `${subjClean} ${predClean} ${objClean}`.trim() : objClean);
        const nowIso = new Date().toISOString();

        const conflicting = this.state.assertions.filter(
            (a) =>
                a.project_id === project_id &&
                a.subject_norm === subjNorm &&
                a.predicate_norm === predNorm &&
                a.status === "active"
        );

        for (const existing of conflicting) {
            if (existing.object.trim().toLowerCase() === objClean.toLowerCase()) {
                return existing;
            }
        }

        const latestPrev = conflicting.length > 0 ? conflicting[conflicting.length - 1] : undefined;
        const parentHash = latestPrev ? latestPrev.provenance_hash : null;
        const supersedesId = latestPrev ? latestPrev.id : null;
        const newId = randomUUID();
        const provHash = computeProvenanceHash(parentHash, subjClean, predClean, objClean, source);

        for (const prev of conflicting) {
            prev.status = "superseded";
            prev.superseded_by = newId;
        }

        const created = {
            id: newId,
            project_id,
            subject: subjClean,
            subject_norm: subjNorm,
            predicate: predClean,
            predicate_norm: predNorm,
            object: objClean,
            statement: rendered,
            source,
            confidence,
            status: "active",
            supersedes_id: supersedesId,
            superseded_by: null,
            provenance_hash: provHash,
            parent_hash: parentHash,
            created_at: nowIso,
        };

        this.state.assertions.push(created);
        this._saveState();
        return created;
    }

    retrieveMemory({ query, project_id = undefined, limit = 10 }) {
        const activePool = this.state.assertions.filter(
            (a) => a.status === "active" && (project_id === undefined || a.project_id === project_id)
        );
        const queryLower = String(query || "").toLowerCase();
        const qTokens = contentTokens(query);

        const scored = activePool.map((row) => {
            const combinedTokens = contentTokens(`${row.subject} ${row.predicate} ${row.object} ${row.statement}`);
            let overlap = 0;
            for (const tok of qTokens) {
                if (combinedTokens.has(tok)) overlap += 1;
            }
            const subjTokens = contentTokens(row.subject);
            let subjOverlap = 0;
            for (const tok of qTokens) {
                if (subjTokens.has(tok)) subjOverlap += 1;
            }
            const phraseBonus = row.subject_norm && queryLower.includes(row.subject_norm) ? 5.0 : 0.0;
            return { score: phraseBonus + 2.0 * subjOverlap + overlap, row };
        });

        scored.sort((a, b) => b.score - a.score);
        const positive = scored.filter((item) => item.score > 0);
        let selected;
        if (positive.length > 0) {
            const topScore = positive[0].score;
            const threshold = topScore >= 3.0 ? topScore * 0.75 : 0.0;
            selected = positive.filter((item) => item.score >= threshold).slice(0, limit).map((i) => i.row);
        } else {
            selected = scored.slice(0, limit).map((i) => i.row);
        }

        const byId = new Map(this.state.assertions.map((a) => [a.id, a]));
        const superseded = [];
        const seen = new Set();
        for (const row of selected) {
            let cursor = row.supersedes_id;
            while (cursor && !seen.has(cursor)) {
                seen.add(cursor);
                const prev = byId.get(cursor);
                if (!prev) break;
                superseded.push(prev);
                cursor = prev.supersedes_id;
            }
        }

        const verifyChain = (node) => {
            const expected = computeProvenanceHash(
                node.parent_hash,
                node.subject,
                node.predicate,
                node.object,
                node.source
            );
            if (expected !== node.provenance_hash) return false;
            if (node.supersedes_id) {
                const parent = byId.get(node.supersedes_id);
                if (!parent || parent.provenance_hash !== node.parent_hash) return false;
                return verifyChain(parent);
            }
            return true;
        };

        const verified = selected.length > 0 && selected.every(verifyChain);
        const answer = selected.map((a) => a.statement).join("\n");
        return {
            answer,
            active_assertions: selected,
            superseded_assertions: superseded,
            proof_envelope: {
                verified,
                algorithm: "sha256-merkle-chain",
                active_hashes: selected.map((a) => a.provenance_hash),
                superseded_count: superseded.length,
            },
        };
    }
}
