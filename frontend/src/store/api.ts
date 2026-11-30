import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react'
import type { Analytics, Conversation, DocumentRecord, Evaluation, Example, IndexRecord, Job, Params, Preview, Projection, SearchHit, Settings, Strategy } from './types'

export const base = import.meta.env.VITE_API_BASE_URL || '/api/v1'
type Source = {text?: string; document_id?: string}
type IndexRequest = {document_id: string; strategy_id: string; params: Params; name?: string}

export const api = createApi({
  reducerPath: 'workspaceApi',
  baseQuery: fetchBaseQuery({ baseUrl: base }),
  tagTypes: ['Documents', 'Indexes', 'Jobs', 'Analytics', 'Conversations', 'Evaluations', 'Settings'],
  endpoints: (b) => ({
    analytics: b.query<Analytics, void>({query: () => '/analytics', providesTags: ['Analytics']}),
    settings: b.query<Settings, void>({query: () => '/settings', providesTags: ['Settings']}),
    preferences: b.mutation<Settings, Pick<Settings,'default_retrieval_k'|'max_context_tokens'>>({
      query: (body) => ({url:'/settings',method:'PATCH',body}), invalidatesTags:['Settings'],
    }),
    docs: b.query<DocumentRecord[], void>({query: () => '/documents', providesTags: ['Documents']}),
    document: b.query<DocumentRecord, string>({query: (id) => '/documents/' + id, providesTags: ['Documents']}),
    page: b.query<{text: string; filename: string; is_pdf: boolean}, {id: string; page: number}>({
      query: ({id, page}) => '/documents/' + id + '/pages/' + page,
    }),
    upload: b.mutation<{job_id: string; document: DocumentRecord}, FormData>({
      query: (body) => ({url: '/documents', method: 'POST', body}), invalidatesTags: ['Documents', 'Jobs', 'Analytics'],
    }),
    process: b.mutation<{job_id: string}, string>({
      query: (id) => ({url: '/documents/' + id + '/process', method: 'POST'}), invalidatesTags: ['Documents', 'Jobs'],
    }),
    deleteDocument: b.mutation<void, string>({
      query: (id) => ({url: '/documents/' + id, method: 'DELETE'}), invalidatesTags: ['Documents', 'Indexes', 'Jobs', 'Analytics', 'Conversations', 'Evaluations', 'Settings'],
    }),
    indexes: b.query<IndexRecord[], void>({query: () => '/indexes', providesTags: ['Indexes']}),
    createIndex: b.mutation<{index: IndexRecord; job_id: string}, IndexRequest>({
      query: (body) => ({url: '/indexes', method: 'POST', body}), invalidatesTags: ['Indexes', 'Jobs', 'Analytics'],
    }),
    deleteIndex: b.mutation<void, string>({
      query: (id) => ({url: '/indexes/' + id, method: 'DELETE'}), invalidatesTags: ['Indexes', 'Analytics'],
    }),
    jobs: b.query<Job[], void>({query: () => '/jobs', providesTags: ['Jobs']}),
    cancel: b.mutation<Job, string>({
      query: (id) => ({url: '/jobs/' + id + '/cancel', method: 'POST'}), invalidatesTags: ['Jobs', 'Documents', 'Indexes'],
    }),
    strategies: b.query<Strategy[], void>({query: () => '/chunking/strategies'}),
    preview: b.mutation<Preview, Source & {strategy_id: string; params: Params}>({
      query: (body) => ({url: '/chunking/preview', method: 'POST', body}),
    }),
    compare: b.mutation<Record<string, Preview>, Source & {strategy_ids: string[]; params: Record<string, Params>}>({
      query: (body) => ({url: '/chunking/compare', method: 'POST', body}),
    }),
    conversations: b.query<Conversation[], string>({query: (q) => ({url:'/conversations',params:{q}}), providesTags: ['Conversations']}),
    conversation: b.query<Conversation, string>({query: (id) => '/conversations/' + id, providesTags: ['Conversations']}),
    rename: b.mutation<Conversation, {id: string; title: string}>({
      query: ({id, title}) => ({url: '/conversations/' + id, method: 'PATCH', body: {title}}),
      invalidatesTags: ['Conversations', 'Analytics'],
    }),
    deleteConversation: b.mutation<void, string>({
      query: (id) => ({url: '/conversations/' + id, method: 'DELETE'}), invalidatesTags: ['Conversations', 'Analytics'],
    }),
    projection: b.query<Projection, {ids: string[]; q: string; section: string}>({
      query: ({ids, q, section}) => {
        const params = new URLSearchParams({q})
        ids.forEach((id) => params.append('index_id', id))
        if (section) params.set('section', section)
        return '/vectors/projection?' + params.toString()
      }, providesTags: ['Indexes'],
    }),
    search: b.mutation<{results: SearchHit[]}, {query: string; index_ids: string[]}>({
      query: (body) => ({url: '/retrieval/search', method: 'POST', body}),
    }),
    evaluation: b.query<Evaluation, string>({query: (id) => '/evaluations/' + id, providesTags: ['Evaluations']}),
    evaluations: b.query<Evaluation[], void>({query: () => '/evaluations', providesTags: ['Evaluations']}),
    evaluate: b.mutation<{evaluation: Evaluation; job_id: string}, {name: string; index_ids: string[];
      examples: Example[]; top_k: number; mode: string; rerank: boolean; evaluate_answers: boolean}>({
      query: (body) => ({url: '/evaluations', method: 'POST', body}), invalidatesTags: ['Evaluations', 'Jobs', 'Analytics'],
    }),
  }),
})
