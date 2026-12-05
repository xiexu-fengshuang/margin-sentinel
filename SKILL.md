---
name: margin-sentinel
description: Review voltage, power and current derating margins of a JLCEDA Pro .eprj3 schematic and produce JSON plus Markdown findings, including explicit "needs manual confirmation" items.
---

# MarginSentinel Skill

Use this skill when a user asks for a schematic/BOM electrical safety-margin review of a JLCEDA Pro (嘉立创 EDA 专业版) `.eprj3` project, or asks whether voltage/power/current derating is satisfied.

The CLI is the source of truth. Do not invent measurements, ratings or conclusions. Run it, read the JSON, and report exactly what it found.

## Preconditions

- `lceda-pro` is installed and on `PATH` (tested with `4.1.126.e878aa07`).
- A non-root OS user (default `user`) and an X display (default `:1`, e.g. Xvfb) are available.
- Run `margin-sentinel doctor` first. If it fails, report the error and stop; do not fabricate a review.
- No API key is needed for `none`, `fixture` or `host` modes.

## One-shot workflow

1. Locate the `.eprj3` **folder project** (it contains an `<name>.eprj3` index file, `sch/`, `pcb/`).
2. Run:

   ```bash
   margin-sentinel scan \
     --project /absolute/path/to/MyBoard.eprj3 \
     --config configs/default.json \
     --out reports \
     --report-name myboard \
     --print-markdown
   ```

3. Read `reports/myboard.json`. Base every statement on `summary`, `findings` and `components`.
4. Report:
   - verdict (`pass` / `warn` / `fail`);
   - every `violation` and `critical` finding with designator, rule, measured value, limit, ratio, basis;
   - every `unknown` finding under **待人工确认**, with the missing-data reason;
   - export warnings and skipped pages.
5. Never describe an `unknown` item as passing. Never claim the design is safe overall.

Exit codes: `0` normal, `1` when `--fail-on` is triggered, `2` on environment/pipeline errors.

## Interpreting findings

| severity | meaning | agent behavior |
| --- | --- | --- |
| `violation` | ratio ≥ 1.0 | must be fixed before release |
| `critical` | 0.8 ≤ ratio < 1.0 | needs engineering review / stronger part |
| `pass` | ratio < 0.8 | still subject to the stated limitations |
| `unknown` | missing rating, unmapped net, or insufficient pins | must be listed for manual confirmation |

Rules:

- voltage: `max(pin rail voltage) - min(pin rail voltage)` / `voltage_limit_v`.
- power: `U² / R` / `power_limit_w`, resistors only.
- current: `U / R` / `current_limit_a`, only when a current rating exists.

Network voltages come from `config.rails` first, then GND aliases, then name patterns such as `VCC_5V` and `3V3`. An auto-generated net such as `$1N5` is **not** a voltage rail; map it explicitly or keep the item unknown.

## Host-held model mode

Use `host` when the calling agent (Qoder, Claude Code, Codex, etc.) owns the model and the CLI must not call an external API.

### Step 1 — request generation

```bash
margin-sentinel scan --project MyBoard.eprj3 \
  --out reports --report-name myboard \
  --llm host --llm-requests-out reports/llm-requests.json
```

`reports/llm-requests.json` has this shape:

```json
{
  "requests": [
    {
      "id": "datasheet:C14663",
      "type": "datasheet_extraction",
      "part": "C14663",
      "prompt": "...",
      "response_schema": {
        "voltage_max_v": "number|null",
        "power_w": "number|null",
        "current_rating_a": "number|null",
        "evidence": "string",
        "confidence": "0-1"
      }
    }
  ]
}
```

Requests are only created when a matching file exists at
`fixtures/datasheets/<supplier_part or part>.{txt,md,pdf}`.

### Step 2 — host fills responses

Write a JSON object keyed by request id:

```json
{
  "datasheet:C14663": {
    "voltage_max_v": 50,
    "power_w": null,
    "current_rating_a": null,
    "evidence": "DC voltage 50 V",
    "confidence": 0.9
  },
  "finding:power:R1": "更换为额定功率不低于 2.88 W 的电阻。"
}
```

Use the exact extraction prompt below, or an equivalent prompt that returns the same JSON keys. Return `null` when the datasheet does not state a value; do not guess.

```text
You are an electronics datasheet extraction tool.
Return ONLY a JSON object with these keys:
  voltage_max_v (number or null), power_w (number or null),
  current_rating_a (number or null), evidence (short quote), confidence (0-1).
Use absolute maximum ratings or rated values. If a value is not stated, use null.
Do not guess. Part: {part}
Datasheet text:
---
{text}
---
```

Remediation prompt:

```text
You are a hardware review assistant. Rewrite the remediation
advice for one review finding. Keep it under 80 Chinese characters, concrete,
and do not invent new measurements. Return plain text only.
Finding JSON: {finding}
```

### Step 3 — apply responses

```bash
margin-sentinel scan --project MyBoard.eprj3 \
  --out reports --report-name myboard \
  --llm host --llm-responses reports/llm-responses.json \
  --rewrite-suggestions
```

Extraction values only fill missing fields. Existing netlist/config values win. Every applied value records `source: "llm extraction"`; every report records `llm.mode` and `llm.extractions[].source`.

## Offline fixture mode

`--llm fixture` reads `fixtures/extractions/<part>.json` and `fixtures/suggestions/<id with ':' replaced by '__'>.md`. It is explicitly labelled `llm-fixture` in the report and requires no API key. Fixture data is for tests only; never present it as a real model result or a real datasheet.

The repository's datasheet fixture starts with `SYNTHETIC FIXTURE — NOT A MANUFACTURER DATASHEET`.

## OpenAI-compatible mode

```bash
export MARGIN_LLM_API_KEY='...'
margin-sentinel scan --project MyBoard.eprj3 --llm openai --rewrite-suggestions
```

Configure `llm.base_url`, `llm.model`, `llm.api_key_env` and `llm.timeout_s` in the rules config. Never print the key or put it in a command line or repository file.

## Error handling

| Symptom | Cause | Action |
| --- | --- | --- |
| `Running as root without --no-sandbox` | launched as root | run as `user`; the wrapper does this automatically when invoked as root |
| `SPAWN_OWNER_TIMEOUT`, `GLDisplayEGL::Initialize failed` | no X display | start Xvfb on the display and retry |
| `open` returns but project tree is stale | editor sync delay | already handled via `waitForReady`; if it persists, reopen |
| `project has no schematic page` | project has no page or creation not synced | open the project once and verify pages exist |
| netlist/BOM empty | document not activated | export script opens each page; if still empty, open/save in the GUI and retry |
| `PERSIST_TIMEOUT` | save took too long | retry with a larger timeout; check disk space |
| `no netlist could be exported` | all pages skipped | inspect `warnings`, verify the project in the editor |
| `MARGIN_LLM_API_KEY` not set | openai mode without key | switch to `none`/`fixture`/`host`; do not block the rule report |
| LLM HTTP error / invalid JSON | endpoint or model failure | keep rule-template suggestions, report the failure as a warning |
| PDF text extraction failed | no `pdftotext`, or scanned PDF | install `poppler-utils` or supply text; no OCR is performed |

If the environment cannot run `lceda-pro`, report the blocker. Do not produce a report from assumptions.

## Output contract

Always return:

- the project path you reviewed;
- the command and mode used (`none` / `fixture` / `host` / `openai`);
- JSON and Markdown paths;
- summary counts and verdict;
- violations/criticals with evidence;
- unknown items explicitly under **待人工确认**;
- skipped pages / warnings;
- the applicable limitations from `README.md` (active-document export, junctions, automatic net names, non-root/Xvfb, UTF-16 BOM, limited rule scope).

Use the user's language. Keep the report's measurement units (V, mW/W, mA/A) and do not round away a violation.
