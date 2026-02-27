# Technical Requirements Document (TRD)

## Project: RTI Mitra – AI-Assisted YouTube Outreach Agent

**Version:** 1.0
**Owner:** RTI Mitra (Non-Profit Civic Tech Initiative)
**Primary Goal:** Ethical discovery, analysis, and assisted outreach for RTI-related discussions on YouTube

---

## 1. Objective & Scope

### 1.1 Objective

Build an AI-assisted system that:

* Discovers RTI-related YouTube videos
* Analyzes user comments for RTI pain points
* Identifies high-intent civic help seekers
* Drafts **helpful, non-spammy, non-political** replies
* Supports **human-in-the-loop** posting (no full automation)

### 1.2 Explicit Non-Goals

* ❌ No mass automated commenting
* ❌ No web scraping or browser automation
* ❌ No political persuasion
* ❌ No legal advice delivery
* ❌ No monetization or affiliate links

---

## 2. High-Level System Architecture

```text
YouTube Data API
   ↓
Video Discovery Service
   ↓
Comment Ingestion Service
   ↓
AI Analysis Layer
   ├─ RTI Relevance Classifier
   ├─ Intent Detection
   ├─ Sentiment Analysis
   ↓
Ethical Rules Engine
   ↓
Reply Drafting Agent
   ↓
Human Review Dashboard
   ↓
Manual / Controlled Posting
```

---

## 3. Technology Stack (Recommended)

### 3.1 Backend

* Language: **Python 3.11+**
* Framework: **FastAPI**
* Async HTTP: `httpx`
* Task Queue: **RQ**
* Scheduler: **APScheduler**

### 3.2 AI / NLP

* LLM: GPT-4 / GPT-4.1 / Claude (abstracted via adapter)
* Embeddings: OpenAI / Sentence-Transformers
* Language Detection: `langdetect` or fastText
* Vector DB (optional): FAISS

### 3.3 Data Storage

* Primary DB: PostgreSQL
* Cache: Redis
* Logs: 

### 3.4 Frontend (Admin Dashboard)

* Framework: Next.js
* Auth: Role-based (Admin)

---

## 4. External Integrations

### 4.1 YouTube Data API v3 (Read-Only)

**Used for discovery and analysis only**

#### Required API Scopes

```text
https://www.googleapis.com/auth/youtube.readonly
```

#### Endpoints Used

* `search.list` – discover RTI-related videos
* `videos.list` – metadata & stats
* `commentThreads.list` – comments + replies
* `channels.list` – creator credibility

⚠️ `comments.insert` **MUST NOT be auto-triggered**

---

## 5. Core Functional Requirements

---

### FR-1: Video Discovery Service

**Description:**
Discover RTI-relevant videos from Indian YouTube space.

**Inputs:**

* Keywords (Hindi + English + Hinglish)
* Region = IN
* Language preference
* Time window (e.g., last 30 days)

**Output Schema:**

```json
{
  "video_id": "string",
  "title": "string",
  "channel_id": "string",
  "published_at": "datetime",
  "view_count": "int",
  "comment_count": "int"
}
```

---

### FR-2: Comment Ingestion Service

**Description:**
Fetch and normalize comments for analysis.

**Constraints:**

* Max 100 comments/video per run
* Respect API quota limits

**Normalized Comment Model:**

```json
{
  "comment_id": "string",
  "video_id": "string",
  "author": "string",
  "text": "string",
  "language": "string",
  "like_count": "int",
  "published_at": "datetime"
}
```

---

### FR-3: RTI Relevance Classification (AI)

**Purpose:**
Identify comments related to RTI usage, problems, or intent.

**Model Output:**

```json
{
  "rti_relevance_score": 0.0 - 1.0,
  "rti_topic": [
    "drafting",
    "appeal",
    "delay",
    "denial",
    "corruption",
    "procedure"
  ]
}
```

**Threshold:**
Only process comments with `score >= 0.75`

---

### FR-4: Intent & Sentiment Detection

**Intent Labels:**

* seeking_help
* procedural_question
* frustration
* general_discussion
* irrelevant

**Sentiment:**

* negative
* neutral
* positive

Only allow:

```text
intent IN (seeking_help, procedural_question)
```

---

### FR-5: Ethical Rules Engine (Mandatory)

**Hard Constraints (Must Pass All):**

* No political content
* No legal advice phrasing
* No calls to action like “sign up now”
* One reply per thread max
* No links in first reply
* Non-profit disclosure required

**Output:**

```json
{
  "eligible_for_reply": true | false,
  "rejection_reason": "string | null"
}
```

---

### FR-6: Reply Drafting Agent

**Tone Requirements:**

* Helpful
* Civic-first
* Non-promotional
* Informational

**Example Output:**

```json
{
  "draft_reply": "Helpful RTI guidance + soft mention of RTI Mitra"
}
```

**Mandatory Disclosure Line (if RTI Mitra mentioned):**

> “RTI Mitra is a non-profit initiative to help citizens with RTI drafting.”

---

### FR-7: Human Review Dashboard

**Features:**

* View flagged comments
* See AI confidence & reasoning
* Edit reply text
* Approve / Reject / Skip
* Audit log of decisions

**RBAC:**

* Admin: Full access (Approve/Edit)

---

## 6. Data Models (PostgreSQL)

### comments

```sql
id UUID PK
video_id TEXT
comment_text TEXT
language TEXT
rti_score FLOAT
intent TEXT
sentiment TEXT
processed BOOLEAN
```

### drafted_replies

```sql
id UUID PK
comment_id UUID FK
draft_text TEXT
approved BOOLEAN
approved_by TEXT
```

### audit_logs

```sql
id UUID PK
action TEXT
actor TEXT
timestamp TIMESTAMP
```

---

## 7. Security & Compliance

* OAuth tokens encrypted at rest
* API quota monitoring
* No storage of personal emails
* No profiling of political opinions
* Logs anonymized

---

## 8. Rate Limiting & Safety Controls

* Max 20 videos/day
* Max 200 comments/day
* Max 10 drafted replies/day
* Max 2 approved replies/day/account

---

## 10. Success Metrics (Non-Marketing)

* % RTI-relevant comments identified
* Draft approval rate
* Replies not removed by YouTube
* RTI Mitra traffic via **direct search**, not links
* Qualitative trust feedback

---

## 11. Ethical Declaration (Required)

> This system is designed for **public interest civic support**, not advertising, manipulation, or political persuasion. All outreach is human-reviewed and compliant with platform policies.

---