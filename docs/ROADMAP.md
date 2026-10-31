# AI Portfolio Roadmap (9 projects, mostly not chatbots, nearly free)

## Context
You've done basic AI work and want a portfolio that teaches the concepts the job market wants right now, isn't generic, rides timely topics for social views, and is deployed live. You asked for **fewer chatbots** and a plan that fits **a tiny budget** (about $3.70 of Anthropic API credit plus a Claude Pro subscription).

**Timing hook:** today is Oct 31, 2026. *Avengers: Doomsday* releases **Dec 18, 2026**. Projects 1–3 ship before or during release week. Project 8 targets IPL 2027 (March).

**Assumptions:** Python, about 10–15 hrs/week, a Mac laptop.

---

## Budget: you don't need to buy anything right now

**Claude Pro and the API are separate.** Pro covers chatting with Claude and using Claude Code to help you build and learn (like this session). It does **not** add API credit. Your projects' code calls the API, which bills separately.

**Strategy:** develop on free models, and save your Claude credit for final demos and evals. Route every LLM call through **LiteLLM** (or OpenRouter) so switching providers is a one-line config change. Model routing and fallbacks are themselves an industry skill.

| Need | Free option | Notes |
|---|---|---|
| LLM for development | **Google Gemini API free tier**, **Groq free tier** (fast Llama/Qwen), OpenRouter's free models | Free-tier limits change, so check them when you start |
| Local LLM | **Ollama** (Llama 3.x 8B / Qwen 7B-class on a 16GB Mac) | Zero cost; slower |
| Claude (your $3.70) | Use the cheapest Haiku-class model for final runs | Set a **spend limit** in the Anthropic console |
| Embeddings | sentence-transformers / bge running locally | Free |
| GPU (fine-tuning, diffusion) | Google Colab free T4, **Kaggle** free weekly GPU hours, HF ZeroGPU Spaces | Free |
| Hosting | Hugging Face Spaces, Vercel, Render (free tier sleeps), Cloudflare Workers | Free |
| Databases | Neo4j AuraDB Free, Qdrant Cloud free, Supabase/Neon Postgres free | Free |
| Observability | Langfuse Cloud free tier | Free |
| n8n | Self-host with Docker locally (free) or on Railway (~$5/mo) | Only cost you might choose |

**Expected spend:** $0–10/month. Top up $5–10 of API credit only if a public demo takes off.

### Who pays when strangers use your hosted site?
**By default, you do.** Your server calls the LLM with *your* key, so every visitor's request is billed to your account. A viral post could drain $3.70 in minutes. The fix is to design each project so serving visitors costs little or nothing:

| Pattern | How it works | Cost to you |
|---|---|---|
| **Runs in the visitor's browser** | Small models via transformers.js / WebLLM execute on the visitor's own device | $0 |
| **Batch, not per-visitor** | The LLM runs once a day on a schedule; visitors only view the stored results | Fixed and tiny |
| **Visitor's own AI does the reasoning** | MCP server: the visitor's Claude/Cursor runs the LLM; your server only answers database queries | $0 LLM |
| **Self-hosted small model on free hardware** | Your fine-tuned model runs on an HF Space; no paid API is called | $0 |
| **HF ZeroGPU** | GPU time largely counts against the logged-in visitor's HF quota | ~$0 |
| **Free-tier LLM + guards** | Gemini/Groq free tier, per-IP rate limits, answer caching, daily cap with a "demo limit reached" message | $0 until the free limits are hit |
| **Bring your own key (BYOK)** | Visitors paste their own key (kept in their browser, never stored), with a few free tries on yours | Visitors pay |

**How each project is served:**
- **1 Oracle:** free-tier LLM + caching + rate limits; BYOK for heavy users. Precompute answers to the top 200 questions.
- **2 Spoiler Shield:** the fine-tuned model runs **in the browser** (transformers.js/ONNX) → $0. A real advantage of small models, worth a post of its own.
- **3 Hype Box:** **batch** — tracked releases refresh daily. A movie requested on demand is computed once, cached, then added to the daily refresh.
- **4 Dushkal Saathi:** satellite and forecast data are computed in a **daily batch** for each taluka. Relief answers are cached per scheme and district (most farmers ask the same questions), and new questions use a free-tier LLM. Speech uses open AI4Bharat models on a free Space. The WhatsApp Business API includes a free tier of service conversations; check current Meta pricing, and use the WhatsApp test number for demos.
- **5 Fan Theory Court:** the most expensive (several agents per run). Free-tier LLM, 3 trials/day per visitor, then BYOK. Showcase the best past trials as a gallery.
- **6 Variant Forge:** HF ZeroGPU Space.
- **7 MCP server:** the visitor's own AI pays → $0.
- **8 IPL War Room:** free-tier LLM + query cache (cricket questions repeat a lot) + rate limits.

Always set a hard **spend limit** in each provider's console, so the worst case is your API dashboard showing "limit reached", not a surprise bill.

---

## The projects
Only #1 and #8 are chat-style. The rest are an extension, an analytics/ML system, computer vision, image generation, agents, and developer tooling.

### 1. Multiverse Oracle: a continuity-aware Marvel Q&A bot *(Weeks 1–3)*
Answers Marvel questions labelled by continuity (Earth-616 / MCU / other), with citations, plus a "catch up before Doomsday" mode.
- **Learn:** RAG end to end (chunking, hybrid search, reranking, citations) plus a **Neo4j** knowledge graph built from wiki infoboxes for multi-hop questions (GraphRAG).
- **Stack/Deploy:** Fandom/Wikipedia dumps → Qdrant + Neo4j AuraDB → FastAPI → HF Spaces / Vercel.

### 2. Spoiler Shield: a Chrome extension *(Weeks 3–5, ship by Dec 15)* — not a chatbot
Blurs Doomsday spoilers on X, Reddit and YouTube in real time.
- **Learn:** text classification. Have a free LLM label data, then **fine-tune a small model** (ModernBERT/DistilBERT) on Kaggle/Colab and compare accuracy, latency and cost against the LLM. You'll see why small models matter in production.
- **Deploy:** the model on an HF Space; the extension on the Chrome Web Store.
- **Why it gets views:** everyone wants this during release week.

### 3. Hype Box: a box office predictor for any upcoming movie *(Weeks 4–6)* — not a chatbot
Pick any upcoming release (Hollywood, Bollywood, South Indian) and get a live **hype score** plus a predicted opening-weekend range with a confidence band. Doomsday is the launch showcase; the tool keeps working for every release after it.
- **Signals:**
  - YouTube trailer views and likes (YouTube Data API free quota)
  - Wikipedia pageviews (free API, a strong hype signal)
  - Google Trends
  - Reddit/YouTube comment sentiment
  - genre, franchise, release date, competing releases
- **Model:** trained on a few hundred past films (Kaggle box office datasets + historical pageviews), so the prediction comes from data rather than vibes.
- **Pipeline:** an **n8n** workflow refreshes the tracked upcoming releases every day and posts a weekly "predictions vs actuals" leaderboard to Telegram/X.
- **Learn:**
  - n8n automation (cron, HTTP and LLM nodes, webhooks)
  - building a training dataset from scratch
  - feature engineering
  - **XGBoost** regression with prediction intervals
  - sentiment analysis and **BERTopic** clustering
  - explaining predictions with **SHAP** ("trailer views pushed this up by 18%")
  - backtesting on past films, dashboards
- **Why it gets views:** a prediction before every big release, then "how wrong was my AI?" after its opening weekend. It's content that repeats every week.

### 4. Dushkal Saathi: drought and loan relief help for Maharashtra farmers *(Weeks 7–10)* — works over WhatsApp voice in Marathi
Drought and debt hit together: crops fail, loan repayments fall due, and farmers often don't know which relief they're entitled to or how to claim it. A farmer sends a Marathi voice note (or text) on WhatsApp with their village, crop, land size and loan details. The project has four parts:

**a) Relief navigator (the core).** "Which relief can I get, and how do I apply?"
- RAG over official sources:
  - Maharashtra government GRs (drought-declared talukas, relief packages, input subsidies)
  - RBI natural-calamity guidelines on **crop-loan restructuring and rescheduling**
  - PMFBY crop-insurance rules and claim steps
  - PM-KISAN / state schemes
- It replies in Marathi, by voice and text, with **eligibility, the documents needed, where to go (bank / tehsil / CSC), deadlines and a citation to the exact GR.**
- It drafts the application or bank letter in Marathi, ready to print.

**b) Village drought monitor.** Rainfall deficit (IMD / Open-Meteo) plus **satellite crop health (Sentinel-2 NDVI) and soil moisture (Google Earth Engine, free for non-commercial use)** for each village. This gives early warnings, and gives the farmer evidence to attach to insurance claims.

**c) Water-smart rabi crop planner.** For the remaining soil moisture and water, it compares expected cost, water need and price forecast (Agmarknet mandi data) across crop options, as estimated ranges, not promises.

**d) Loan calendar + cashflow view.** It lists the farmer's loans, due dates and interest. It shows clearly how institutional restructuring compares with costly informal moneylender loans, and sends WhatsApp reminders before scheme and claim deadlines. It gives information and options, not financial instructions, and always points to the bank or district cooperative bank for the final decision.

- **Learn:**
  - **multilingual RAG over Marathi government PDFs** (OCR of scanned GRs, bge-m3 / multilingual embeddings, citations, keeping documents up to date as new GRs come out)
  - **geospatial ML / remote sensing** (Earth Engine, NDVI time series, anomaly detection)
  - **time-series forecasting** (mandi prices)
  - **Marathi speech in and out** (AI4Bharat IndicWhisper / Indic TTS)
  - document generation
  - WhatsApp webhooks built with **n8n** for reminders
  - **designing for vulnerable users** (guardrails below)
- **Guardrails (non-negotiable):**
  - Answers come only from cited official documents; if it's unsure, it says "confirm at your tehsil office / bank / KVK."
  - It never promises a loan waiver or a payout.
  - **Distress detection:** if a message signals hopelessness or self-harm, it immediately and gently shares **Tele-MANAS 14416** (free 24×7 mental-health helpline) and the **Kisan Call Centre 1800-180-1551**, and encourages talking to someone nearby. It doesn't try to counsel by itself.
  - Minimal data collection: no Aadhaar or bank numbers are stored.
- **Validate with real people:** test it with a local KVK, an agri NGO, or farmers you know before calling it "live". A dozen real conversations matter more than any eval score.
- **On social media:** frame it around the problem and the solution. Use farmers' stories only with their consent, never as distress content for views. A demo plus "here's what I learned from talking to 10 farmers" works well on LinkedIn.
- **Data:** maharashtra.gov.in GRs, RBI master directions, pmfby.gov.in, Agmarknet / data.gov.in, IMD / Open-Meteo, Sentinel-2 via Earth Engine. All open.

> **Alternate Project 4 (stock market): Concall Decoder.** It analyzes company earnings-call transcripts and audio, then flags changes in management tone, hedging language and dodged questions compared with past quarters. A **Promise Tracker** checks what management said they'd do against what they actually reported later. Learn: long-document structured extraction, comparing documents across time, audio analysis, financial NLP. It explains *what was said*; it never gives buy/sell calls (no investment advice).

### 5. Fan Theory Court: a multi-agent debate *(Weeks 8–10)* — agents, not chat
Submit a theory. A Researcher gathers evidence (web search + Project 1's knowledge base), a Prosecutor and Defender argue, and a Judge gives a cited verdict. You can step in mid-trial.
- **Learn:** **LangGraph** (state graphs, conditional routing, checkpointing, human-in-the-loop, streaming), tool calling, running several model providers through LiteLLM.

### 6. Variant Forge: an original-hero image generator *(Weeks 10–11)* — not a chatbot
Upload a selfie and get yourself as an **original** multiverse hero variant (new costume and name) with a generated trading-card backstory.
- **Learn:** diffusion models, **LoRA training**, ControlNet/IP-Adapter for identity, ComfyUI or diffusers pipelines, and structured LLM output for the card text.
- **Deploy:** HF Space with ZeroGPU (free).
- **Rule:** original designs only. No Marvel logos or recreations of real characters.

### 7. Marvel Graph MCP server *(Week 12)* — developer tool
Exposes Project 1's graph as an **MCP server**, so Claude Desktop, Cursor and other MCP clients can query Marvel lore as a tool.
- **Learn:** MCP protocol, designing tools and resources, remote server auth.
- **Deploy:** Cloudflare Workers (free); list it on MCP registries.

### 8. IPL War Room: a cricket data agent *(Weeks 13–15, before IPL 2027)*
Answers questions in plain English, e.g. "Best death-over economy vs left-handers at Wankhede?", with SQL-backed answers and auto-generated charts.
- **Learn:** text-to-SQL, schema grounding, self-correcting query loops, a code-execution tool for charts, caching.
- **Data:** Cricsheet ball-by-ball (free) → Supabase Postgres.

### 9. Capstone: evals + observability across everything *(Week 16 → ongoing)*
Add Langfuse tracing and an eval suite to projects 1, 5 and 8: golden datasets, LLM-as-judge, RAGAS, regression tests in GitHub Actions, cost and latency dashboards. The free-vs-Claude comparison is great material for this.
- **Post:** "I benchmarked free models vs Claude on my 3 AI apps. Here's what $3.70 buys."

---

## Concept coverage
RAG and GraphRAG (1) · fine-tuning and small models (2) · automation, classic ML, explainability (3) · multilingual RAG, geospatial ML, forecasting, Indic speech, responsible AI for vulnerable users (4) · agents and LangGraph (5) · generative image and diffusion (6) · MCP (7) · data agents and text-to-SQL (8) · evals, observability, cost control (9) · deployment and LLM routing (all).

## Standards for every repo
- A README with a live link, an architecture diagram, a 60-second demo video and an eval results section.
- Docker, a `.env.example`, no committed keys, and rate limits on public endpoints.
- Credit CC-BY-SA wiki sources; never host copyrighted images or footage.
- Build in public: a weekly progress clip plus a full write-up per project (LinkedIn, X, dev.to).

## Done criteria (verification per project)
1. Live at a public URL that works on a phone.
2. A 20–100 case eval set with a reported score.
3. Traced in Langfuse, with cost per run known (ideally $0 in development).
4. README and demo video published, plus at least one social post.

## First step
Get free Gemini and Groq API keys, install Ollama, set up LiteLLM, then start Project 1: download the Marvel Fandom dump and get basic RAG answering 20 test questions by the end of week 1.
