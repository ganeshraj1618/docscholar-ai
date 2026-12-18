// Realistic Phase 1 mock documents, page-scoped chunks, and seeded Q&A threads.
// Mirrors the exact metadata shape the FastAPI backend will return in Phase 2-6.

export const INITIAL_MOCK_DOCUMENTS = [
  {
    document_id: 'doc-rag-survey-01',
    original_name: 'Retrieval_Augmented_Generation_Survey.pdf',
    file_size_bytes: 2_450_000,
    page_count: 18,
    indexed_pages: 18,
    skipped_pages: [],
    status: 'ready',
    uploaded_at: '2026-12-18T09:15:00Z',
    suggested_questions: [
      'How does RAG reduce LLM hallucinations?',
      'Compare TF-IDF retrieval with dense embeddings.',
      'What chunk size works best, and what accuracy did GPT-5 achieve?',
      'What does this paper say about quantum cryptography?',
    ],
  },
  {
    document_id: 'doc-os-notes-02',
    original_name: 'Operating_Systems_Memory_Notes.pdf',
    file_size_bytes: 4_120_000,
    page_count: 24,
    indexed_pages: 22,
    skipped_pages: [3, 9],
    status: 'ready',
    uploaded_at: '2026-12-18T09:20:00Z',
    suggested_questions: [
      'How does paging prevent external fragmentation?',
      'What is thrashing and how does the working-set model help?',
      'Why were pages 3 and 9 skipped?',
    ],
  },
]

export const INITIAL_MOCK_CHUNKS = {
  'doc-rag-survey-01': [
    {
      chunk_id: 'doc-rag-survey-01-p2-c1',
      document_id: 'doc-rag-survey-01',
      document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
      page_number: 2,
      keywords: [
        'rag',
        'llm',
        'llms',
        'gpt',
        'model',
        'hallucination',
        'hallucinations',
        'grounding',
        'citation',
        'reduce',
      ],
      content:
        'Retrieval-Augmented Generation (RAG) mitigates hallucinations in large language models (LLMs), including GPT-family generators, by retrieving external text passages at query time and conditioning generation strictly on verified source context. Unlike parametric-only memory, retrieved evidence remains inspectable through page-level citations.',
    },
    {
      chunk_id: 'doc-rag-survey-01-p5-c2',
      document_id: 'doc-rag-survey-01',
      document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
      page_number: 5,
      keywords: ['tfidf', 'tf-idf', 'dense', 'embedding', 'embeddings', 'lexical', 'semantic', 'compare'],
      content:
        'Sparse lexical retrievers such as TF-IDF score exact term frequency against inverse document rarity, requiring minimal CPU and zero GPU memory. Dense embedding models capture semantic paraphrases across synonyms, at the cost of vector indexing overhead and higher compute requirements.',
    },
    {
      chunk_id: 'doc-rag-survey-01-p8-c1',
      document_id: 'doc-rag-survey-01',
      document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
      page_number: 8,
      keywords: ['chunk', 'chunks', 'size', 'overlap', 'boundary', 'window', 'tokens'],
      content:
        'Empirical chunking benchmarks indicate that 600 to 1000 character chunks with 15 to 20 percent overlap preserve local paragraph coherence while keeping retrieved prompts compact. Keeping chunks bounded within page limits ensures every citation maps unambiguously to one page number.',
    },
    {
      chunk_id: 'doc-rag-survey-01-p12-c3',
      document_id: 'doc-rag-survey-01',
      document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
      page_number: 12,
      keywords: ['abstention', 'missing', 'insufficient', 'threshold', 'prompt', 'unverified'],
      content:
        'When retrieval scores fall below a calibrated similarity threshold, grounded QA pipelines should abstain rather than speculate. Explicitly separating supported claims from missing evidence builds user trust in academic workflows.',
    },
  ],
  'doc-os-notes-02': [
    {
      chunk_id: 'doc-os-notes-02-p4-c1',
      document_id: 'doc-os-notes-02',
      document_name: 'Operating_Systems_Memory_Notes.pdf',
      page_number: 4,
      keywords: ['paging', 'fragmentation', 'external', 'frame', 'frames', 'virtual', 'memory'],
      content:
        'Paging divides physical memory into fixed-size blocks called frames and logical memory into equal-sized blocks called pages. Because any free frame can be assigned to any process, external fragmentation is eliminated, leaving only minor internal fragmentation in the final page.',
    },
    {
      chunk_id: 'doc-os-notes-02-p11-c2',
      document_id: 'doc-os-notes-02',
      document_name: 'Operating_Systems_Memory_Notes.pdf',
      page_number: 11,
      keywords: ['tlb', 'translation', 'lookaside', 'buffer', 'cache', 'hit'],
      content:
        'A Translation Lookaside Buffer (TLB) is a small, fast hardware cache that stores recent virtual-to-physical page table mappings. On a TLB hit, physical address translation completes in a single memory cycle without walking the multi-level page table.',
    },
    {
      chunk_id: 'doc-os-notes-02-p16-c1',
      document_id: 'doc-os-notes-02',
      document_name: 'Operating_Systems_Memory_Notes.pdf',
      page_number: 16,
      keywords: ['thrashing', 'working', 'set', 'page', 'fault', 'swapping', 'cpu'],
      content:
        'Thrashing occurs when a system spends more time swapping pages between RAM and disk than executing instructions because total active memory demand exceeds available frames. The working-set model tracks the pages actively referenced within a recent window and suspends processes if aggregate working sets exceed physical frames.',
    },
  ],
}

export const INITIAL_MOCK_CHATS = {
  'doc-rag-survey-01': [
    {
      id: 'qa-seed-1',
      question: 'How does RAG reduce hallucinations compared to standard LLMs?',
      answer:
        'RAG reduces hallucinations by retrieving relevant text passages from the uploaded document at query time and instructing the language model to generate answers strictly from that retrieved evidence. This also enables page-level citations that users can verify directly.',
      supported_status: 'grounded',
      missing_info_note: '',
      citations: [
        {
          citation_id: 'cit-seed-1',
          chunk_id: 'doc-rag-survey-01-p2-c1',
          document_id: 'doc-rag-survey-01',
          document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
          page_number: 2,
          snippet: INITIAL_MOCK_CHUNKS['doc-rag-survey-01'][0].content,
        },
        {
          citation_id: 'cit-seed-2',
          chunk_id: 'doc-rag-survey-01-p12-c3',
          document_id: 'doc-rag-survey-01',
          document_name: 'Retrieval_Augmented_Generation_Survey.pdf',
          page_number: 12,
          snippet: INITIAL_MOCK_CHUNKS['doc-rag-survey-01'][3].content,
        },
      ],
      created_at: '2026-12-18T09:16:00Z',
    },
  ],
  'doc-os-notes-02': [],
}
