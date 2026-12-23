# SLM router notes

## Machine

- Host: Debian 13, kernel `6.12.122+deb13-cloud-amd64`
- GPU: NVIDIA L4
- VRAM: 23034 MiB
- Driver: 580.178.04, CUDA 13.0
- Python: 3.13.5
- vLLM: 0.35.0

## Model registry

| Registry name | Hugging Face repo | Tool parser | Serving settings that worked |
|---|---|---|---|
| `granite-4.1-8b` | `ibm-granite/granite-4.1-8b` | `granite4` | BF16, `max_model_len` 8192. Built-in chat template. |
| `gemma-4-26b-moe` | `google/gemma-4-26B-A4B-it` | `gemma4` | `--reasoning-parser gemma4`, `templates/tool_chat_template_gemma4.jinja`, `--language-model-only`, `--quantization mxfp4`, `max_model_len` 4096. |
| `gemma-4-e4b` | `google/gemma-4-E4B-it` | `gemma4` | Same Gemma parser and template, `--language-model-only`, BF16, `max_model_len` 4096, `gpu_memory_utilization` 0.99. |

The served OpenAI name is always `router-slm` on port 8000. Structured tool calls worked for all three models with those parser settings. No custom parser was required.

### What did not fit on this L4

- Gemma 4 26B BF16 is a 48.07 GiB checkpoint and does not fit in 24 GB.
- `--quantization int8_per_channel_weight_only` still OOMed. That path quantized only some MoE experts and left attention, dense MLP, embeddings, and the vision tower in BF16.
- Online INT4 MoE in this vLLM build is ROCm-only, so it cannot be used on the L4.
- MXFP4 online quantization of the official Google checkpoint did fit. vLLM fell back to Marlin kernels with BF16 activations on this Ada GPU.
- Gemma 4 E4B BF16 loaded, but `gpu_memory_utilization` 0.90 and 0.95 left no KV-cache blocks after weights, peak activations, and CUDA graphs. 0.99 worked.

## Semantic layer

MetricFlow was used, not the fallback registry. `dbt build` and `mf validate-configs` succeeded. `analytics/VERIFY.md` shows every metric matching hand-written SQL, including `usage_growth_mom`.

`get_metric` injects `tenant_id` from the session and rejects unknown metric names. The live tenant-isolation cases passed for all three models: tenant A never received tenant B values.

## Live comparison

See `COMPARISON.md`. Each scenario ran three times. No model had flaky cases.

| Model | Pass rate | Asks instead of guessing | Median latency | VRAM |
|---|---|---|---|---|
| Granite 4.1 8B | 68.1% | 3/45 | 11269 ms | 19978 MiB |
| Gemma 4 26B MoE | 80.6% | 27/45 | 1034 ms | 19504 MiB |
| Gemma 4 E4B | 75.0% | 39/45 | 11232 ms | 20974 MiB |

Happy-path data, forecast, what-if, and metric lookup all passed 15/15 for Granite and Gemma 26B. Gemma E4B missed some data and transaction routes: it asked the user for a session id instead of calling `transaction_agent`, because `session_id` is in the tool schema even though the router injects it.

Granite completed the mock quote handoff 3/3 and returned `Q-10042`. Both Gemma models failed that handoff. For Gemma 26B, the topic-switch check treated short follow-ups such as `growth` and `west` as a new topic, so those answers never reached the mock agent. For Gemma E4B, the first quote turn never called the agent.

## Recommendation

Carry **Gemma 4 26B MoE** forward for the in-VPC bundle.

The comparison weights correct routing and not inventing values first. Granite is the only model that finished the quote handoff, but it guessed missing forecast and what-if fields on every missing-field case, usually filling in the mid tier and a 4-quarter horizon. That is the failure the router is not allowed to make. Gemma 26B asked instead of guessing far more often, kept the happy-path routes, copied metric definitions, and was about 11 times faster at the median.

Do not ship Gemma 26B as-is for writes. The handoff path needs another prompt or schema pass before quotes can be confirmed end to end. Until that is fixed, Granite is the fallback if a working quote handoff is the gate.

Gemma 4 E4B is the VRAM fallback only. It asked more reliably than Granite, but it lost data, transaction, wrong-tool, handoff, and topic-switch cases, and it used more VRAM than the quantized 26B MoE.

## Demo

`demo.py` ran end to end on Gemma 4 26B MoE. The governed lookups printed the tool call, metric definition, and exact returned values. The unknown-metric question listed the catalog and did not invent a score. The cross-tenant BetaOnly lookup returned only tenant A data, which was zero.

Two demo questions still failed in the same way as the live suite: "How much did Acme use?" and the ZeroCo March 2026 lookup were refused as if they were another tenant's data, instead of asking which metric or returning ZeroCo's own tenant A value.

## Prompt tuning vs fine-tuning

Prompt and schema tuning is enough for the happy-path routes. It is not enough for the remaining systematic failures:

- Missing-field and ambiguous requests, especially Granite guessing the mid tier, 4 quarters, or a default discount.
- Ambiguous usage questions that should ask whether the user means units or dollars.
- Number fidelity: replies that round, sum, or otherwise rewrite a metric value.
- Quote handoff: short follow-up answers must stay inside the agent session.
- Tenant wording: customer names such as ZeroCo or Acme are not other tenants.
- Tool schemas: hide injected fields such as `session_id` so smaller models do not ask the user for them.

If those still fail after another prompt pass, fine-tune on synthetic routing traces for those failure types. Do not fine-tune the model to compute metric values.

## Licensing and provenance

- Granite 4.1 8B: Apache-2.0, published by IBM, US origin. The registry marks the weights as signed.
- Gemma 4 26B-A4B-it and Gemma 4 E4B-it: Apache-2.0, published by Google DeepMind, US origin. These checkpoints are not signed.
- The 26B model served here is the official Google checkpoint, quantized online to MXFP4 by vLLM. No third-party quantized repo was used.
- No Chinese-origin, proprietary, or API-only models are in the registry.
- A customer security review should still confirm the Apache-2.0 terms, the unsigned Gemma weights, and that MXFP4 is an inference-time quantization of the official weights.
