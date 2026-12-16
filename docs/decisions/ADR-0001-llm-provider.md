# ADR-0001: LLM provider
Status: accepted (operator instruction). Brief named Claude; operator supplied an OpenRouter key and asked for Gemini.
Decision: provider chosen by `LLM_PROVIDER` (default `openrouter`, model `google/gemini-4-hydrogen`); Anthropic client retained. Consequence: cost comes from OpenRouter usage, not a local price table.
