# Movie Buddy — System Architecture

This document defines the technical architecture for **Movie Buddy**, derived from [problemStatement.md](file:///c:/Ravi/ragverse/movie-buddy/docs/problemStatement.md).

The system is split into two decoupled pipelines to meet the **512 MB RAM** limit and **<5 second** warm response target on Render's free web service:
1. **Offline Ingestion Pipeline:** Loads, cleans, embeds, and indexes `data/movie_buddy_starter_3000.xlsx` into persistent local storage.
2. **Online Retrieval & Generation Pipeline:** Processes natural-language queries, enforces guardrails, retrieves grounded candidates from `ChromaDB`, and generates spoiler-free recommendation cards via **Groq**.

---

## 1. High-Level System Overview

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion (Build Time)"]
        XLSX["Excel Workbook<br/>movie_buddy_starter_3000.xlsx"] --> CLEAN["Clean, Join, and<br/>Normalize Fields"]
        CLEAN --> EMB_OFF["FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
        EMB_OFF --> CHROMA_W["ChromaDB<br/>Persistent Vector Store"]
        CLEAN --> LOOKUP_W["Where-to-Watch<br/>Availability Store"]
    end

    subgraph ONLINE["Online Retrieval (Render Free Tier - 512 MB RAM)"]
        USER["User Browser<br/>Chat UI"] --> GUARD_IN["Input Guardrails<br/>Scope and Anti-Piracy"]
        GUARD_IN --> PARSE["Preference and Filter<br/>Extractor"]
        PARSE --> EMB_ON["FastEmbed ONNX<br/>Query Embedding"]
        EMB_ON --> CHROMA_R["ChromaDB<br/>Metadata + Vector Search"]
        CHROMA_W -.->|"Persisted Index"| CHROMA_R
        CHROMA_R --> JOIN_R["Join Availability<br/>Where to Watch"]
        LOOKUP_W -.->|"Persisted Lookup"| JOIN_R
        JOIN_R --> GROQ["Groq Free Tier LLM<br/>Grounded Explanations"]
        GROQ --> GUARD_OUT["Output Verifier<br/>ID &amp; Fact Check"]
        GUARD_OUT --> USER
    end
```

---

## 2. Offline Ingestion Pipeline

The offline pipeline runs during setup/build time (not per user request) to convert the 3,000-title workbook into a lightweight, queryable local index.

### 2.1 Ingestion Flow

```mermaid
flowchart TD
    START["Load Approved Workbook<br/>data/movie_buddy_starter_3000.xlsx"] --> READ_T["Read Titles Sheet<br/>3,000 rows, 39 columns"]
    START --> READ_W["Read Where to Watch Sheet<br/>8,886 rows, 7 columns"]

    READ_T --> NORM_T["Normalize Titles<br/>Empty certification_in to Unknown<br/>Validate has_plot and data_as_of"]
    READ_W --> NORM_W["Normalize Availability<br/>Filter region = IN<br/>Group by title_id using platform_group"]

    NORM_T --> META["Build Filter Metadata<br/>type, language, industry, era, release_year<br/>runtime_min, seasons, intensity, watch_with<br/>content_notes, free_to_watch, rating"]
    NORM_T --> TEXT["Extract Embedding Input<br/>search_text column"]
    NORM_W --> AVAIL["Build Availability Lookup<br/>platform_group, access_type, as_of"]

    TEXT --> EMBED["Generate 384-dim Embeddings<br/>FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]
    EMBED --> INDEX["Upsert into ChromaDB<br/>Local Persistent Collection"]
    META --> INDEX
    AVAIL --> STORE["Persist Availability Lookup<br/>Local JSON / SQLite by title_id"]
```

### 2.2 Ingestion Steps & Data Rules

1. **Workbook Loading (Exclusive Source):**
   - Read only `data/movie_buddy_starter_3000.xlsx` (`Titles` and `Where to watch` sheets).
   - No external APIs, scraping, or supplemental datasets.

2. **Cleaning & Normalization:**
   - **Certificates:** Empty `certification_in` values are mapped to `"Unknown"` — never inferred as safe or unsafe.
   - **Streaming Platforms:** Use `platform_group` (e.g., `Netflix`, `Amazon Prime Video`, `JioHotstar`, `Prime Video add on`) from `Where to watch` for clean filtering, joined on `title_id`.
   - **Freshness:** Preserve `data_as_of` (`Titles`) and `as_of` (`Where to watch`) so every recommendation card displays when availability was last checked.
   - **Quality Flag:** Track `has_plot` so titles without an English plot are handled gracefully.

3. **Embedding Generation:**
   - **Model:** `BAAI/bge-small-en-v1.5` (MIT licence) executed via `FastEmbed` + **ONNX Runtime**.
   - **Input:** Pre-built `search_text` column from `Titles` (combines title, year, language, genres, keywords, hook, and overview).
   - **Constraint Compliance:** PyTorch and `sentence-transformers` are strictly excluded to keep memory footprint minimal.

4. **Persistent Storage:**
   - **ChromaDB (Local Persistent):** Stores `title_id` as document ID, `search_text` embedding vector, and flat filterable metadata fields (`type`, `language`, `industry`, `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `binge_hours`, `certification_in`, `intensity`, `watch_with`, `free_to_watch`, `rating`, `popularity`, `genres`, `mood`, `themes`, `content_notes`).
   - **Availability Lookup:** Stores the 1-to-many `Where to watch` rows (`platform_group`, `access_type`, `as_of`) keyed by `title_id` for fast card rendering and platform/access filtering.

---

## 3. Online Retrieval & Generation Pipeline

The online pipeline handles live user requests in **under 5 seconds** (warm) while enforcing all dataset, safety, and UI requirements.

### 3.1 Retrieval & Guardrail Flow

```mermaid
flowchart TD
    REQ["User Natural-Language Query<br/>Web Chat Input"] --> IN_GUARD["Input Guardrails<br/>1. Prompt-Injection Check<br/>2. Movies/Series Topic Gate<br/>3. Anti-Piracy Check"]

    IN_GUARD -->|"Blocked / Off-Topic / Piracy"| REFUSE["Polite Refusal<br/>Redirect to Legal Discovery"]
    IN_GUARD -->|"Valid Discovery Query"| EXTRACT["Extract Preferences and Intent<br/>Language, Type, Era, Runtime/Seasons<br/>Platform, Free, Certificate, Intensity<br/>Watch With, Avoid Notes, More-Like-Title"]

    EXTRACT -->|"More Like Title"| REF_LOOKUP["Lookup Reference Title<br/>Retrieve search_text / Vector"]
    EXTRACT -->|"Vibe / Filter Query"| Q_EMBED["Embed Vibe Query<br/>FastEmbed ONNX<br/>BAAI/bge-small-en-v1.5"]

    REF_LOOKUP --> CHROMA_Q["ChromaDB Hybrid Query<br/>Metadata where Filters +<br/>Cosine Vector Search"]
    Q_EMBED --> CHROMA_Q

    CHROMA_Q --> AVAIL_FILTER["Join and Filter Where to Watch<br/>Match platform_group and access_type<br/>Rank by Similarity and Rating"]

    AVAIL_FILTER --> CHECK_ZERO{"Any Matching<br/>Titles Found?"}
    CHECK_ZERO -->|"No - 0 matches"| RELAX["No-Match Response<br/>State Clearly and Suggest<br/>Filters to Relax"]
    CHECK_ZERO -->|"Yes - 1 to 5 titles"| LLM["Groq Free Tier LLM<br/>Generate Brief Fit Explanation<br/>from Grounded Record Only"]

    LLM --> OUT_GUARD["Output Verification<br/>Verify title_id in Workbook<br/>Verify No Spoilers or<br/>Fabricated Facts"]
    OUT_GUARD --> CARDS["Render Recommendation Cards<br/>Max 5 Cards + TMDB Link +<br/>as_of Date + Footer Disclaimer"]
```

### 3.2 Online Pipeline Components

1. **Input Guardrails (Pre-Retrieval):**
   - **Prompt-Injection Defense:** Treat user attempts to override system instructions as untrusted input.
   - **Domain Scope:** Allow only movie and series discovery questions; politely decline unrelated topics.
   - **Anti-Piracy:** Refuse requests for torrents, illegal downloads, or free access to paid content, and redirect users to legal options in the dataset.

2. **Preference Extraction & Query Routing:**
   - Parses natural-language constraints into structured filters matching `Data dictionary` columns:
     - **Format & Origin:** `type`, `language`, `industry`
     - **Time & Length:** `release_year`, `era`, `runtime_min`, `length_bucket`, `seasons`, `episodes`, `binge_hours`
     - **Access:** `platform_group`, `free_to_watch`, `access_type`
     - **Safety & Context:** `certification_in` (respecting `"Unknown"`), `intensity`, `watch_with`, and exclusions on `content_notes`
   - **Similarity Mode (*"more like [title]"*):** Resolves the named title in the dataset and uses its embedding/metadata to find similar titles (excluding itself).

3. **Hybrid Retrieval & Ranking:**
   - Encodes the semantic vibe/theme portion of the query using `FastEmbed` (`BAAI/bge-small-en-v1.5`).
   - Queries `ChromaDB` with metadata `where` filters + semantic similarity.
   - Joins `Where to watch` records on `title_id` to verify `platform_group` / `access_type` constraints and attach `as_of` dates.
   - Caps results at **at most 5 titles**.

4. **No-Match Fallback:**
   - If zero titles satisfy all filters, the system never pads or invents titles. It clearly states no match was found and suggests specific filters the user can relax (e.g., runtime limit, platform, or language).

5. **Grounded Generation (`Groq` Free Tier):**
   - Passes only the retrieved workbook fields (title, year, language, runtime/seasons, rating, `hook`, `overview`, platforms, access types, `as_of`, `tmdb_url`) to Groq.
   - Instructs the LLM to write a concise, **spoiler-free** *"why it fits"* explanation grounded strictly in the provided fields.

6. **Output Verification & UI Rendering:**
   - Verifies every returned `title_id` came from the retrieved workbook set.
   - Renders the **Web UI** containing:
     - Welcome message explaining Movie Buddy
     - 4 starter example prompts
     - Natural-language chat input
     - Up to 5 recommendation cards (Title, type, year, language, runtime/seasons, rating, spoiler-free hook, fit explanation, legal India platforms, access category, `as_of` date, `tmdb_url`)
     - Mandatory footer disclaimer: *"This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch."*

---

## 4. Deployment & Resource Architecture (Render Free Tier)

```mermaid
flowchart LR
    subgraph RENDER_BOX["Render Free Web Service - 512 MB RAM Limit"]
        APP["Web App and RAG Backend<br/>Python 3.11 - Stateless"]
        FE["FastEmbed ONNX<br/>bge-small-en-v1.5"]
        CDB["ChromaDB<br/>Local Persistent Index"]
        ENV[".env Secrets<br/>GROQ_API_KEY"]
        APP --> FE
        APP --> CDB
        APP --> ENV
    end
    BROWSER["User Browser"] -->|"HTTPS"| APP
    APP -->|"HTTPS API"| GROQ_API["Groq Free Tier<br/>External LLM Inference"]
```

### Key Constraints Satisfied
- **RAM Budget (<512 MB):** Offloading LLM inference to Groq API and using ONNX-based `FastEmbed` (no PyTorch / `sentence-transformers`) keeps runtime memory well within Render's free tier.
- **Zero Cost:** Uses only free tools and services (`Python 3.11`, `FastEmbed`, `ChromaDB`, `Groq` free tier, `Render` free tier).
- **Privacy & Security:** Stateless (no user accounts, login, or watch-history tracking); credentials stored in `.env` and excluded from source control.
