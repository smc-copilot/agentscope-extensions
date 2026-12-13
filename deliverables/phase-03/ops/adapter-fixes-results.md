# Adapter Fixes — local mock results

Branch: `fix/adapter-session-model-result-skill`  
Baseline: `main` / 0.7.0  
Scope: Extension only; no intranet touch, no deploy, no live model calls.

## Config entry

| Env | Purpose |
| --- | --- |
| `ASEXT_CHAT_MODEL_CONFIG` | Default native `ChatModelConfig` JSON |
| `ASEXT_FALLBACK_CHAT_MODEL_CONFIG` | Optional fallback JSON |
| `ASEXT_EXPERT_CHAT_MODEL_CONFIGS` | Optional `{expert_id: ChatModelConfig}` |

Missing primary config → `MODEL_CONFIG_MISSING` (HTTP 400); native session is not created.  
Desensitized example: [chat-model-config.example.env](./chat-model-config.example.env).

## Sample skills

Development samples only (not production four-skill acceptance):

- `deliverables/phase-03/samples/skills/customer-profiling/`
- `deliverables/phase-03/samples/skills/industry-profiling/`

## Case results (01–07)

| ID | Coverage | Local mock |
| --- | --- | --- |
| 01 | Session create / ensure with `chat_model_config`; missing → `MODEL_CONFIG_MISSING` | PASS |
| 02 | Continue same native session; `request_id` idempotent; concurrent ensure keeps one `runtime_ref` | PASS |
| 03 | Poll uses input `Msg.id`; body loaded by `reply_id` (not last message) | PASS |
| 04 | `unknown`→`reply`→`finished` success; timeout / finished-without-reply fail | PASS |
| 05 | Async GET does not re-send chat; revoke after wait interrupts | PASS |
| 06 | Skill upload root + `entries[{path,size}]`; native 422 → assembly FAILED | PASS |
| 07 | Expert manage / authz / invoke without resource plan still works | PASS |

Commands:

```text
ruff check packages/python/src tests
ruff format --check packages/python/src tests
python scripts/check_openapi.py
python -m pytest tests/unit -q
```

## Changed areas

- `config.py` — model config parse + `resolve_chat_model_configs`
- `adapters/agentscope/client.py` — session create body; result poll states; `get_session_message`
- `sessions/binding.py` — pass model config on create/ensure; CAS `runtime_ref`
- `runtime/invocation.py` — poll `Msg.id`; finished + `reply_id` text; map `MODEL_CONFIG_MISSING`
- `resources/assembly_service.py` — UploadManifest-aligned skill push
- tests: `tests/unit/test_adapter_fixes.py` (+ invocation fixture updates)

## Leftovers (field / not this PR)

- Side-deploy to `192.168.99.69` and live gateway Basic probe
- Real credential / model smoke on native AgentScope
- Formal Phase-3 four-skill / WeKnora / runsc acceptance (still blocked items from prior handover)
- PATCH of existing native sessions when model config changes (explicitly out of scope)
