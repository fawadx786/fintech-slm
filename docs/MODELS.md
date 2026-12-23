# Models

The registry lives in `config.py`. `ACTIVE_MODEL` selects which local checkpoint `serve_model.sh` loads. The served API name is always `router-slm`.

## Registry

| Registry name | Hugging Face repo | Publisher | License | Tool parser |
|---|---|---|---|---|
| `granite-4.1-8b` | `ibm-granite/granite-4.1-8b` | IBM | Apache-2.0 | `granite4` |
| `gemma-4-26b-moe` | `google/gemma-4-26B-A4B-it` | Google DeepMind | Apache-2.0 | `gemma4` |
| `gemma-4-e4b` | `google/gemma-4-E4B-it` | Google DeepMind | Apache-2.0 | `gemma4` |

All three are US-origin, open-weight models that can run in a private VPC. The registry does not include Chinese-origin, proprietary, or API-only models.

## Download

```bash
./download_models.sh
./download_models.sh granite-4.1-8b gemma-4-26b-moe
```

Weights land in:

```
models/granite-4.1-8b
models/gemma-4-26b-moe
models/gemma-4-e4b
```

Each directory needs `config.json` and the safetensors files. These directories are gitignored. A checkout downloads them during `./deploy.sh` or `./setup.sh`.

If a download needs a token:

```bash
export HF_TOKEN=...
./download_models.sh
```

## Serving settings that worked on an NVIDIA L4 24 GB

### Granite 4.1 8B

- BF16 / auto dtype
- `max_model_len` 8192
- Built-in chat template
- Tool parser `granite4`

### Gemma 4 26B MoE

- Official Google checkpoint
- `--quantization mxfp4`
- `--language-model-only`
- `--reasoning-parser gemma4`
- chat template `templates/tool_chat_template_gemma4.jinja`
- `max_model_len` 4096

BF16 for this model is about 48 GB and does not fit on a 24 GB L4. INT8 weight-only also OOMed on that card. MXFP4 is inference-time quantization of the official weights.

### Gemma 4 E4B

- BF16
- `--language-model-only`
- same Gemma parser and template
- `max_model_len` 4096
- `gpu_memory_utilization` 0.99

On the L4, 0.90 and 0.95 left no KV-cache blocks after weights and activations.

## Switch models

```bash
./stop.sh
ACTIVE_MODEL=granite-4.1-8b ./start.sh
```

Or:

```bash
./deploy.sh --model gemma-4-e4b --skip-models --restart
```

Only one model is served at a time on port 8000.

## What the comparison found

See `COMPARISON.md` and `NOTES.md`.

On the prototype L4:

| Model | Pass rate | Median latency |
|---|---|---|
| Granite 4.1 8B | 68.1% | 11269 ms |
| Gemma 4 26B MoE | 80.6% | 1034 ms |
| Gemma 4 E4B | 75.0% | 11232 ms |

`deploy.sh` starts Gemma 4 26B MoE because that was the strongest routing result. Granite was the only model that completed the mock quote handoff in the original suite. Treat quote writes as unfinished until that path is tightened.
