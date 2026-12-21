# Fine-tuning Awareness — W23

Syllabus (Module 6, W23): "When fine-tuning is vs is not worth it."

This document records the awareness (not a recommendation) for ClauseDesk v1.

## When fine-tuning IS worth it

1. **Enough labeled data:** ~500-1,000+ high-quality examples per task.
   Below that → overfitting risk, worse than prompt engineering.
2. **Consistent failure mode from base model:** the model makes the same
   kind of mistake on the same kind of input — prompt engineering tried
   and plateaued.
3. **Stable output format required:** e.g. specific clause phrasing,
   industry-specific nomenclature that prompt cannot enforce reliably.
4. **Cost/latency critical:** fine-tuned smaller model at same quality
   as larger base model = cheaper inference at scale.
5. **Data privacy:** self-hosted fine-tuned model keeps data on-prem.
6. **Task is pattern, not knowledge:** style, format, reasoning structure
   — not domain facts (those are better via RAG).

## When fine-tuning is NOT worth it

1. **<100 labeled examples:** overfitting; use few-shot prompt instead.
2. **RAG already solves it:** knowledge-retrieval tasks (like "what
   does contract X say about governing law?") are better served by RAG
   — the answer exists in a document, and citations can be backend-verified.
   Fine-tuning does not add citations, does not reduce hallucination on
   facts it has memorized.
3. **Prompt + retrieval + strict JSON solve it:** if the base model
   already follows instructions well, fine-tuning adds maintenance burden
   without adding capability.
4. **Data changes frequently:** RAG reads current corpus per query; a
   fine-tuned model needs retraining.
5. **Cost/time budget tight:** fine-tuning requires GPU, eval loop,
   iteration — often 10-100x the effort of prompt engineering.
6. **Evaluation infrastructure absent:** if you cannot measure fine-tuning
   improvement vs baseline, you cannot justify the cost.

## Our case — ClauseDesk v1

- **Extraction:** gpt-4o-mini with strict JSON schema + deterministic
  quote verification (`quote in contract.raw_text`) + review queue.
  Clause extraction on CUAD (50 contracts): 275 clauses across 8 clause
  types (termination 60, payment_terms 46, governing_law 46, confidentiality
  42, ip_ownership 31, renewal 21, liability_cap 18, non_compete 11).
  Quality is gated by CUAD annotation ambiguity, not model capability.
  Fine-tuning would not add meaningfully.
- **RAG query path:** retrieval + grounding + backend-verified citations.
  Faithfulness is scored via LLM-as-judge (W23D3); citations are
  backend-verified (`[n]` → chunk metadata). Fine-tuning would not
  improve faithfulness — RAG grounding already handles that.
- **Decision (v1):** **no fine-tuning.**
  - Reasoning: RAG + prompt engineering + deterministic verification
    sufficient for the current task; no labeled error corpus that
    justifies a tuning job.
  - Revisit if:
    * Extract precision/recall plateaus below business requirement
      despite prompt/retrieval improvements.
    * We accumulate >1,000 corrected examples from the review queue
      (real-world feedback loop becomes the training data).
    * Cost becomes critical at scale — fine-tuned smaller model for
      clause extraction could be cheaper per call.

## Fine-tuning vs RAG — one-line rule

> "Facts go in RAG (citations, current data). Style/structure goes in
> fine-tuning (if base model can't be prompted into it). Most legal-tech
> problems are facts, not style — RAG + prompt wins by default."

This is the interview answer: not "can't fine-tune", but "we chose RAG
because the data is document-grounded and auditability matters more than
style consistency."
