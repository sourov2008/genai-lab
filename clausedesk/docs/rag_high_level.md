# RAG — ClauseDesk কীভাবে প্রশ্নের উত্তর দেয়

**একটা সহজ বাংলা ব্যাখ্যা — গল্পের মতো পড়ার জন্য।**

---

## গল্পের শুরু: আমরা কী বানালাম, আর কেন?

ClauseDesk একটা AI কন্ট্র্যাক্ট অ্যানালাইজার। এর কাজ হলো — কেউ প্রশ্ন করলে উত্তর দেওয়া, আর সাথে দেখানো **কোথা থেকে** উত্তরটা এসেছে (হুবহু কোন কন্ট্র্যাক্টের কোন অংশ)।

সোজাসাপ্টা LLM-কে জিজ্ঞেস করলে তিনটা সমস্যা হয়:

1. **Hallucination** — LLM নিজের মতো বানিয়ে বলতে পারে।
2. **কোনো প্রমাণ নেই** — কোন কন্ট্র্যাক্টের কোন অংশ থেকে উত্তর দিল, তা জানা যায় না।
3. **স্কেল** — ৫০টা কন্ট্র্যাক্টের পুরো টেক্সট LLM-কে দিলে খরচ ও context window দুটোই বাড়ে।

তাই আমরা বেছে নিয়েছি **RAG (Retrieval-Augmented Generation)** — মানে "আগে খুঁজে বের করো, তারপর উত্তর দাও"।

---

## ধাপ ১: ৫০টা কন্ট্র্যাক্ট → ১,৭৩৯টা চাঙ্ক

প্রথমে **CUAD** (৫০টা পাবলিক আইনি কন্ট্র্যাক্টের ডেটাসেট) ডাউনলোড করেছি।

তারপর প্রতিটা কন্ট্র্যাক্টের **পুরো টেক্সট** ছোট ছোট **চাঙ্কে** ভাগ করেছি — প্রতিটা প্রায় ৫১২ টোকেনের (৩–৪ লাইনের মতো)। পাশাপাশি চাঙ্কের একটু **ওভারল্যাপ** (৬৪ টোকেন) রেখেছি, যাতে সীমানায় কোনো বাক্য কাটলেও অর্থ না হারায়।

⚠️ **গুরুত্বপূর্ণ:** আমরা ক্লজ বের করে ক্লজ-ভিত্তিক চাঙ্ক করিনি — সরাসরি পুরো টেক্সটকেই ভাগ করেছি। (প্রজেক্টে আরেকটা আলাদা ইনডেক্স আছে — extracted clause quotes-এর embedding; আর এই RAG-এর `contract_chunks` হলো পুরো ডকুমেন্টের জন্য।)

ফলাফল: **৫০টা কন্ট্র্যাক্ট → ১,৭৩৯টা চাঙ্ক**।

---

## ধাপ ২: ১০টা র‍্যান্ডম চাঙ্ক (উদাহরণের জন্য)

পুরো ১,৭৩৯টা চাঙ্কের মধ্যে থেকে ১০টা দেখাচ্ছি, যাতে বুঝতে সুবিধা হয়। (প্রতিটা আসলে ৫১২ টোকেন পর্যন্ত হতে পারে; বোঝার জন্য ২ লাইনে দেখাচ্ছি।)

**চাঙ্ক ১** *(LIMEENERGYCO কন্ট্র্যাক্ট, ১ম চাঙ্ক)*
> EXHIBIT 10.6 / DISTRIBUTOR AGREEMENT / THIS DISTRIBUTOR AGREEMENT (the "Agreement") is made by and between Electric City Corp...

**চাঙ্ক ২** *(CUROGROUP কন্ট্র্যাক্ট, ১৯তম চাঙ্ক)*
> Section 16. Governing Law. THIS AGREEMENT SHALL BE GOVERNED BY AND CONSTRUED IN ACCORDANCE WITH THE LAWS OF THE STATE OF NEW YORK...

**চাঙ্ক ৩** *(ZEBRA কন্ট্র্যাক্ট, ৭৭তম চাঙ্ক)*
> Section 4.4 Effect of Termination. Upon termination of this IP Agreement pursuant to Section 4.3...

**চাঙ্ক ৪** *(Reynolds কন্ট্র্যাক্ট, ২০তম চাঙ্ক)*
> Exclusion of Indirect Damages; Waiver of Claim for Insured Damage or Loss. A Party that breaches this Agreement will only be liable...

**চাঙ্ক ৫** *(ZEBRA কন্ট্র্যাক্ট, ৮৭তম চাঙ্ক)*
> Section 6.6 Governing Law; Forum. (a) The Laws of the State of Delaware (without reference to its principles of conflicts of law)...

**চাঙ্ক ৬** *(CHERRYHILL কন্ট্র্যাক্ট, ১৫তম চাঙ্ক)*
> (g) This Agreement shall be governed by the laws of the State of New York, without giving effect to its principles of conflicts...

**চাঙ্ক ৭** *(LIMEENERGYCO কন্ট্র্যাক্ট, ২য় চাঙ্ক)*
> 1.1 Grant and Acceptance. Company hereby appoints Distributor as Company's exclusive distributor...

**চাঙ্ক ৮** *(LIMEENERGYCO কন্ট্র্যাক্ট, ৩য় চাঙ্ক)*
> 1.2 License. The Company hereby grants the Distributor the right to do business...

**চাঙ্ক ৯** *(PACIRA কন্ট্র্যাক্ট, ৬১তম চাঙ্ক)*
> 10.5 Settlement of Claims. The indemnified Party shall not admit liability in respect of, or compromise...

**চাঙ্ক ১০** *(ON2TECH কন্ট্র্যাক্ট, ১৯তম চাঙ্ক)*
> 9.4 Sections which Survive Termination or Expiration of this Agreement. Articles 1, 4, 5, 6, 7, 8, 9 and 10...

---

## ধাপ ৩: প্রতিটা চাঙ্কের এমবেডিং

এখন প্রতিটা চাঙ্ককে **এমবেডিং** বানানো হলো — মানে OpenAI-র `text-embedding-3-small` দিয়ে প্রতিটা চাঙ্ককে **১৫৩৬টা সংখ্যার একটা লিস্টে** বদলে দেওয়া। এই সংখ্যাগুলো এমনভাবে বানানো হয় যাতে **অর্থ কাছাকাছি হলে সংখ্যাগুলোও কাছাকাছি** হয়।

উদাহরণ:

```text
চাঙ্ক ২ ("Governing Law... New York")  →  [0.14, -0.02, 0.38, ..., 0.07]
চাঙ্ক ৫ ("Governing Law... Delaware")  →  [0.13, -0.03, 0.37, ..., 0.06]
চাঙ্ক ৬ ("governed by... New York")    →  [0.15, -0.01, 0.39, ..., 0.08]
```

লক্ষ্য করো — তিনটাই "governing law" সংক্রান্ত, তাই তাদের সংখ্যাগুলো কাছাকাছি। বাকি চাঙ্কগুলোর (termination, liability) সংখ্যা আলাদা।

এই embedding গুলো ডেটাবেসের `contract_chunks.embedding` কলামে সেভ করা আছে।

---

## ধাপ ৪: ইউজারের প্রশ্ন

ধরো একজন ইউজার প্রশ্ন করল:

> **"What is the governing law?"**

---

## ধাপ ৫: প্রশ্নের এমবেডিং

প্রশ্নটাকেও একই মডেল দিয়ে এমবেডিং বানানো হলো:

```text
"What is the governing law?"  →  [0.14, -0.02, 0.38, ..., 0.07]
```

---

## ধাপ ৬: ম্যাথের খেলা (Cosine Similarity)

এখন **pgvector** (ডেটাবেসের ভেতরের একটা এক্সটেনশন) প্রশ্নের embedding-কে সব ১,৭৩৯টা চাঙ্কের embedding-এর সাথে তুলনা করে। তুলনার মাপকাঠি **cosine similarity** — শূন্য থেকে একের মধ্যে একটা স্কোর, যত বেশি তত মিল।

আমাদের ১০টা চাঙ্কের মধ্যে মিল এই রকম দাঁড়াল:

| চাঙ্ক | বিষয় | Similarity |
|---|---|---|
| চাঙ্ক ২ | Governing Law (NY) | **0.54** ← সর্বোচ্চ |
| চাঙ্ক ৫ | Governing Law (DE) | **0.50** |
| চাঙ্ক ৬ | Governed by (NY) | **0.49** |
| চাঙ্ক ৩ | Termination | 0.32 |
| চাঙ্ক ৪ | Liability | 0.31 |
| চাঙ্ক ৯ | Settlement | 0.30 |
| চাঙ্ক ১০ | Survive Termination | 0.29 |
| চাঙ্ক ১ | Title | 0.27 |
| চাঙ্ক ৭ | Grant | 0.25 |
| চাঙ্ক ৮ | License | 0.24 |

**গুরুত্বপূর্ণ:** এই তুলনাটা একদমই গাণিতিক — কোনো LLM বা মানুষের সিদ্ধান্ত নয়। শুধু সংখ্যার হিসাব।

---

## ধাপ ৭: Top-k বাছাই

`k=5` দিলে (সবচেয়ে মিলে যাওয়া ৫টা চাঙ্ক) ডেটাবেস থেকে ফেরত আসে:

```text
[1] চাঙ্ক ২ — Governing Law (NY) — sim 0.54
[2] চাঙ্ক ৫ — Governing Law (DE) — sim 0.50
[3] চাঙ্ক ৬ — Governed by (NY) — sim 0.49
[4] চাঙ্ক ৩ — Termination — sim 0.32
[5] চাঙ্ক ৪ — Liability — sim 0.31
```

উপরের ৩টা আসলেই governing law সংক্রান্ত। বাকি ২টা একটু কম মিললেও যোগ হলো কারণ আমরা `k=5` চেয়েছি। **এই বাছাইটাই "Retrieval"** — পুরো ১,৭৩৯টা চাঙ্ক থেকে সেরা ৫টা।

---

## ধাপ ৮: প্রম্পট বানানো

এখন এই ৫টা চাঙ্ককে একটা প্রম্পটে বসানো হলো — প্রতিটাকে `[1]` থেকে `[5]` নাম্বার দিয়ে:

```text
SYSTEM:
  You are a contract analyst. Answer using ONLY the provided chunks.
  Cite each chunk you use as [n]. If not present, say so.
  Do not fabricate citations.

USER:
  Question: What is the governing law?

  Context chunks:
  [1] Section 16. Governing Law. THIS AGREEMENT SHALL BE GOVERNED BY... NEW YORK...
  [2] Section 6.6 Governing Law; Forum. (a) The Laws of the State of Delaware...
  [3] (g) This Agreement shall be governed by the laws of the State of New York...
  [4] Section 4.4 Effect of Termination. Upon termination...
  [5] Exclusion of Indirect Damages; Waiver of Claim...
```

---

## ধাপ ৯: LLM-এর উত্তর

OpenAI-র `gpt-4o-mini` (বা Groq fallback) এই প্রম্পট পেয়ে উত্তর দিল:

> "Based on the provided contracts, the governing law varies:
> - [1] specifies the State of New York;
> - [2] specifies the State of Delaware;
> - [3] specifies the State of New York.
>
> Different contracts specify different governing laws."

**লক্ষ্য করো:** LLM শুধু `[1]`, `[2]`, `[3]` index দিয়েছে। **সে কখনো `source`, `char_start`, `char_end` লিখেনি।**

---

## ধাপ ১০: ব্যাকএন্ড Citation যাচাই

এখন আমাদের কোড LLM-এর লেখার ভেতর `[1]`, `[2]`, `[3]` খুঁজে বের করে, প্রতিটার index দিয়ে আসল metadata বসায়।

```text
LLM-এর লেখায় [1]  →  regex: \[(\d+)\] → n=1
                    →  chunks[n-1] = chunks[0] = চাঙ্ক ২
                    →  Citation(
                          source="CUROGROUPHOLDINGSCORP... (#49)",
                          contract_id=49,
                          chunk_id=1112,
                          chunk_index=19,
                          char_start=24810,
                          char_end=27165,
                          similarity=0.54
                       )
```

একইভাবে `[2]` → চাঙ্ক ৫ (ZEBRA), `[3]` → চাঙ্ক ৬ (CHERRYHILL)।

**তিনটা সুরক্ষা-নিয়ম কাজ করে:**
- LLM যদি `[99]` বলত → বাদ + warning (আমাদের কাছে মাত্র ৫টা চাঙ্ক)
- LLM একই `[1]` দুইবার বললে → একটা citation-ই থাকত (dedup)
- প্রথম যেখানে এসেছে সেই অনুযায়ী সাজানো

---

## ধাপ ১১: চূড়ান্ত উত্তর

সব মিলিয়ে ইউজার পায়:

```json
{
  "answer": "Based on the provided contracts, the governing law varies: [1] specifies the State of New York; [2] specifies the State of Delaware; [3] specifies the State of New York.",
  "citations": [
    {"source": "CUROGROUPHOLDINGSCORP... (#49)", "contract_id": 49, "chunk_id": 1112,
     "chunk_index": 19, "char_start": 24810, "char_end": 27165, "similarity": 0.54},
    {"source": "ZEBRATECHNOLOGIESCORP... (#27)", "contract_id": 27, "chunk_id": 987,
     "chunk_index": 87, "char_start": 39105, "char_end": 41588, "similarity": 0.50},
    {"source": "CHERRYHILLMORTGAGE... (#45)", "contract_id": 45, "chunk_id": 1603,
     "chunk_index": 15, "char_start": 10822, "char_end": 13045, "similarity": 0.49}
  ],
  "rag_enabled": true,
  "prompt_run_id": 987
}
```

UI-তে দেখায়:

```text
উত্তর: Based on the provided contracts, the governing law varies:
       [1] specifies the State of New York;
       [2] specifies the State of Delaware;
       [3] specifies the State of New York.

সূত্র:
[1] CUROGROUPHOLDINGSCORP... (#49) — chars 24810–27165 — sim 0.54
[2] ZEBRATECHNOLOGIESCORP... (#27) — chars 39105–41588 — sim 0.50
[3] CHERRYHILLMORTGAGE... (#45) — chars 10822–13045 — sim 0.49
```

ইউজার `[1]`-এ ক্লিক করলে ওই কন্ট্র্যাক্টের `raw_text`-এর ২৪৮১০–২৭১৬৫ অক্ষরের অংশটুকু হাইলাইট হয়ে দেখায় — **হুবহু সেই টেক্সট যা চাঙ্কে আছে**।

---

## 🔑 মূল নীতি: ডিসিশন কে নেয়, আর LLM কী করে?

এটাই সবচেয়ে গুরুত্বপূর্ণ কথা।

**আমরা LLM-এর হাতে কোনো ডিসিশন ছাড়িনি।** LLM শুধু **উত্তর লেখার কাজ** করে (answer generation)। বাকি সব সিদ্ধান্ত আমাদের কোড আর ম্যাথের:

| কাজ | কে করে |
|---|---|
| কোন চাঙ্ক সবচেয়ে প্রাসঙ্গিক | **pgvector (গাণিতিক হিসাব)** |
| কতগুলো চাঙ্ক LLM-কে দেখাব | **আমাদের কোড (`k=5`)** |
| `[n]`-এর সাথে আসল `char_start`/`char_end` মেলানো | **আমাদের কোড (DB lookup)** |
| LLM ভুল `[n]` দিলে সেটা বাদ দেওয়া | **আমাদের কোড (regex + validation)** |
| শুধু উত্তর লেখা | **LLM** |

**কেন এটা জরুরি?**

- LLM যদি "কোন চাঙ্ক দেখব" সিদ্ধান্ত নিত → প্রতি প্রশ্নে সব ১,৭৩৯টা চাঙ্কের টেক্সট prompt-এ পাঠাতে হতো → context window ও খরচ দুটোই বিস্ফোরিত হতো
- LLM যদি সরাসরি `char_start`/`char_end` লিখত → ভুল সংখ্যা বানিয়ে দিত (hallucination) → legal citation-এ ভুল = বিপদ
- Cosine similarity ম্যাথে বাছাই দ্রুত (মিলিসেকেন্ড), ফ্রি, deterministic — LLM-এর মতো ওঠানামা করে না

**এটাই RAG-এর মূল ভিত্তি: "LLM প্রস্তাব দেয়, কোড যাচাই করে।"**

---

## দুটো বোনাস কথা

**RAG বন্ধ করা যায় (`rag=false`):** একই প্রশ্ন, কিন্তু retrieval ছাড়া — LLM শুধু নিজের সাধারণ জ্ঞান থেকে উত্তর দেয়, কোনো citation দেয় না। পরবর্তী মূল্যায়নে (evaluation) এই দুই মোডের পার্থক্য দেখে বুঝব RAG আসলে কতটা যোগ করছে (ablation)।

**প্রতিটা LLM কলে PromptRun সেভ হয়:** provider, model, prompt_version, tokens, cost, latency — সব DB-তে থাকে। মূল্যায়ন এবং খরচের হিসাব রাখার জন্য।

---

## সারসংক্ষেপ

```text
৫০টা কন্ট্র্যাক্ট
    ↓ (৫১২ টোকেনে ভাগ)
১,৭৩৯টা চাঙ্ক
    ↓ (OpenAI embedding)
প্রতিটা চাঙ্কের ১৫৩৬-সংখ্যার ভেক্টর
    ↓ (ইউজার প্রশ্ন + প্রশ্নের embedding)
    ↓ (pgvector cosine similarity)
Top-5 চাঙ্ক (সবচেয়ে মিলে যাওয়া)
    ↓ (প্রম্পটে [1]..[5] নাম্বার দিয়ে)
LLM (gpt-4o-mini) → উত্তর + [n] citation
    ↓ (backend: [n] → chunks[n-1] → আসল metadata)
চূড়ান্ত উত্তর + verified citation
```

**শেষ কথা:** ClauseDesk-এ RAG আছে যাতে LLM কন্ট্র্যাক্টের বাইরের কিছু বানিয়ে না বলে, আর প্রতিটা উত্তরের সাথে হুবহু প্রমাণ দেখানো যায়। LLM-এর কাজ শুধু উত্তর লেখা — সিদ্ধান্ত সব আমাদের কোডের।