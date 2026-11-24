import axios, { AxiosInstance } from 'axios';
import {
    DEFAULT_PROJECT_ID,
    EmbeddedCondensateStore,
    type EmbeddedAssertion,
    type ProofEnvelope,
    type RetrieveResult,
} from './embedded';

export { CondensateOrchestrationHooks } from './lifecycle';
export {
    EmbeddedCondensateStore,
    type EmbeddedAssertion,
    type ProofEnvelope,
    type RetrieveResult,
};

/**
 * Episodic Item Schema (V2)
 * Corresponds to src/db/schemas.py EpisodicItemCreate
 */
export interface EpisodicItem {
    id?: string;
    project_id?: string;
    source: string; // chatgpt_export | api | tool | note
    text: string;
    occurred_at?: string; // ISO-8601
    metadata?: Record<string, any>;
}

export interface Assertion {
    id: string;
    project_id: string;
    subject_text?: string;
    predicate: string;
    object_text?: string;
    confidence: number;
    status: 'active' | 'superseded' | 'contested';
    formatted_statement?: string; // For display convenience
}

export interface CondensateClientOptions {
    baseURL?: string;
    baseUrl?: string;
    apiKey?: string;
    timeout?: number;
    embedded?: boolean;
    dbPath?: string;
}

export interface StoreMemoryOptions {
    content: string;
    type?: 'episodic' | 'semantic' | 'note' | 'event';
    source?: string;
    project_id?: string;
    metadata?: Record<string, any>;
}

export interface AssertFactOptions {
    subject: string;
    predicate: string;
    object: string;
    source?: string;
    confidence?: number;
    project_id?: string;
}

export interface RetrieveOptions {
    project_id?: string;
    skip_llm?: boolean;
    limit?: number;
}

export class CondensateClient {
    private client: AxiosInstance | null = null;
    private embeddedStore: EmbeddedCondensateStore | null = null;
    public readonly embedded: boolean;

    constructor(baseURLOrOptions?: string | CondensateClientOptions, apiKey?: string) {
        let resolvedUrl: string | undefined;
        let resolvedKey: string | undefined;
        let timeout: number | undefined;
        let embeddedOpt: boolean | undefined;
        let dbPath: string | undefined;

        if (typeof baseURLOrOptions === 'object' && baseURLOrOptions !== null) {
            resolvedUrl = baseURLOrOptions.baseURL ?? baseURLOrOptions.baseUrl;
            resolvedKey = baseURLOrOptions.apiKey;
            timeout = baseURLOrOptions.timeout;
            embeddedOpt = baseURLOrOptions.embedded;
            dbPath = baseURLOrOptions.dbPath;
        } else {
            resolvedUrl = baseURLOrOptions;
            resolvedKey = apiKey;
        }

        const envUrl = process.env.CONDENSATE_URL;
        const useEmbedded =
            embeddedOpt === true ||
            dbPath !== undefined ||
            (embeddedOpt !== false && resolvedUrl === undefined && !envUrl);

        this.embedded = useEmbedded;

        if (useEmbedded) {
            this.embeddedStore = new EmbeddedCondensateStore(dbPath);
            return;
        }

        const baseURL = resolvedUrl ?? envUrl ?? 'http://localhost:8000';
        const effectiveKey = resolvedKey ?? process.env.CONDENSATE_API_KEY;
        this.client = axios.create({
            baseURL,
            ...(timeout !== undefined ? { timeout } : {}),
            headers: {
                'Content-Type': 'application/json',
                ...(effectiveKey && { 'Authorization': `Bearer ${effectiveKey}` }),
            },
        });
    }

    /**
     * Ingest a new Episodic Item into the Episodic Store.
     * @param item The raw item data.
     */
    async addItem(item: EpisodicItem): Promise<{ id: string }> {
        if (this.embeddedStore) {
            const res = this.embeddedStore.addEpisodicItem({
                text: item.text,
                source: item.source || 'api',
                project_id: item.project_id || DEFAULT_PROJECT_ID,
                metadata: item.metadata || {},
                occurred_at: item.occurred_at,
            });
            return { id: res.id };
        }

        const payload = {
            project_id: item.project_id || DEFAULT_PROJECT_ID,
            source: item.source || 'api',
            text: item.text,
            metadata: item.metadata || {},
            occurred_at: item.occurred_at,
        };
        const response = await this.client!.post('/api/v1/episodic', payload);
        return response.data;
    }

    async storeMemory(options: StoreMemoryOptions): Promise<{ id: string; provenance_hash?: string }> {
        const mergedMeta = { type: options.type ?? 'episodic', ...(options.metadata ?? {}) };
        if (this.embeddedStore) {
            const res = this.embeddedStore.addEpisodicItem({
                text: options.content,
                source: options.source || (options.metadata?.source as string) || 'sdk',
                project_id: options.project_id,
                metadata: mergedMeta,
            });
            return { id: res.id, provenance_hash: res.provenance_hash };
        }
        return this.addItem({
            text: options.content,
            source: options.source || (options.metadata?.source as string) || 'sdk',
            project_id: options.project_id,
            metadata: mergedMeta,
        });
    }

    async assertFact(options: AssertFactOptions): Promise<EmbeddedAssertion | { id: string }> {
        if (this.embeddedStore) {
            return this.embeddedStore.assertFact({
                subject: options.subject,
                predicate: options.predicate,
                object: options.object,
                source: options.source || 'sdk',
                confidence: options.confidence ?? 1.0,
                project_id: options.project_id,
            });
        }
        return this.storeMemory({
            content: `${options.subject} ${options.predicate} ${options.object}`,
            type: 'semantic',
            source: options.source || 'sdk',
            project_id: options.project_id,
            metadata: {
                event_type: 'record_assertion',
                subject_text: options.subject,
                predicate: options.predicate,
                object_text: options.object,
                confidence: options.confidence ?? 1.0,
            },
        });
    }

    async retrieve(query: string, options?: RetrieveOptions): Promise<RetrieveResult | Record<string, any>> {
        if (this.embeddedStore) {
            return this.embeddedStore.retrieve(query, options?.project_id, options?.limit ?? 10);
        }
        const payload: Record<string, unknown> = {
            query,
            ...(options?.project_id !== undefined ? { project_id: options.project_id } : {}),
            ...(options?.skip_llm !== undefined ? { skip_llm: options.skip_llm } : {}),
        };
        const response = await this.client!.post('/api/v1/memory/retrieve', payload);
        return response.data;
    }

    /**
     * Standardize injection of event_type metadata for Symphony-like orchestrations.
     */
    async addLifecycleEvent(
        eventType: string,
        taskId: string,
        agentId: string,
        text: string,
        metadata?: Record<string, any>,
    ): Promise<{ id: string }> {
        const fullMetadata = {
            event_type: eventType,
            task_id: taskId,
            agent_id: agentId,
            ...(metadata || {}),
        };
        return this.addItem({
            text,
            source: 'orchestrator',
            metadata: fullMetadata,
        });
    }

    /**
     * Search for Assertions (formerly Learnings).
     * @param query The search query.
     * @param limit Max results.
     */
    async queryAssertions(query?: string, limit: number = 20): Promise<Assertion[]> {
        if (this.embeddedStore) {
            const rows = query
                ? this.embeddedStore.retrieve(query, undefined, limit).active_assertions
                : this.embeddedStore.listActiveAssertions(undefined, limit);
            return rows.map((r) => ({
                id: r.id,
                project_id: r.project_id,
                subject_text: r.subject,
                predicate: r.predicate,
                object_text: r.object,
                formatted_statement: r.statement,
                confidence: r.confidence,
                status: r.status,
            }));
        }

        const response = await this.client!.get('/api/admin/learnings');

        return response.data.map((r: any) => ({
            id: r.id,
            project_id: r.project_id,
            predicate: 'unknown',
            formatted_statement: r.statement,
            confidence: r.confidence,
            status: r.status,
        }));
    }
}

export const CondensatesClient = CondensateClient;
export type CondensatesClient = CondensateClient;

/**
 * Helper to construct valid EpisodicItems
 */
export class ItemBuilder {
    private item: Partial<EpisodicItem> = {
        metadata: {},
    };

    constructor(projectId: string) {
        this.item.project_id = projectId;
        this.item.occurred_at = new Date().toISOString();
        this.item.source = 'api';
    }

    source(source: string): this {
        this.item.source = source;
        return this;
    }

    text(text: string): this {
        this.item.text = text;
        return this;
    }

    metadata(key: string, value: any): this {
        if (!this.item.metadata) this.item.metadata = {};
        this.item.metadata[key] = value;
        return this;
    }

    build(): EpisodicItem {
        if (!this.item.project_id || !this.item.text) {
            throw new Error('Missing required fields: project_id, text');
        }
        return this.item as EpisodicItem;
    }
}
