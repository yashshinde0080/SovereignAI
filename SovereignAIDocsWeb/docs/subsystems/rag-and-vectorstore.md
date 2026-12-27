---
title: RAG & Vector Store
description: Local FAISS vector index, chunking, embedding, and prompt context injection.
---

# RAG & Vector Store

SovereignAI Edge includes a 100% local Retrieval-Augmented Generation (RAG) pipeline backed by **FAISS** and SQLite metadata (`backend/app/vectorstore/`).

---

## Architecture (`backend/app/vectorstore/`)

| Component | Purpose |
| :--- | :--- |
| `manager.py` | Manages index lifecycle and exposes `build_context(top_k=5)` |
| `chunker.py` | Splits ingested documents into overlapping text chunks |
| `embedder.py` | Generates dense vector embeddings locally |
| `retriever.py` | Queries the FAISS index for nearest-neighbor chunks |

---

## Storage Layout

All live vector data is stored under `./workspace/data/vector_index/`:
- `index.faiss` — FAISS vector index
- `metadata.db` — Document/chunk metadata

:::note Legacy Paths
Older `workspace/vector_index/` and `workspace/vectors/` paths are obsolete; the live store is `workspace/data/vector_index/`.
:::

---

## Chat Integration

When RAG is enabled on a `POST /v1/chat/completions` request:
1. `chat.py` calls `vector_store.build_context(top_k=5)`.
2. Retrieved chunks are injected into the prompt context before `apply_chat_template` is executed.
3. Works seamlessly with **FullRAM**, **LayerStream**, and **CloudAPI**.

Documents can be uploaded, listed, and deleted via the `/v1/rag/*` endpoints.
