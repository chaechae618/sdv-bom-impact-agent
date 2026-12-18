<div align="center">

# 🚗 SDV BOM Impact Agent

### Tells a vehicle software team which hardware a change will break, before the pull request is merged

<img src="https://img.shields.io/badge/AUTOSAR-ARXML-0F766E?style=for-the-badge" alt="AUTOSAR ARXML"> <img src="https://img.shields.io/badge/Upstage-Solar%20Pro-7C3AED?style=for-the-badge" alt="Upstage Solar Pro"> <img src="https://img.shields.io/badge/GitHub-webhook-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub webhook"> <img src="https://img.shields.io/badge/Slack-alerts-4A154B?style=for-the-badge&logo=slack&logoColor=white" alt="Slack alerts">

[Journey](docs/JOURNEY.md)

</div>

| 🎯 Problem | 🛠️ What I built | 📈 Result |
|:--|:--|:--|
| One ECU software change ripples into interfaces, the comms stack and physical sensors, and today someone traces it by hand | A webhook agent that diffs ARXML at signal level, applies a rule floor, asks Solar for impact over the BOM, guards against invented parts and posts to Slack | A **31-line** diff becomes **6 signal-level changes**<br>Flags the **NTC temperature sensor** plus 4 software areas<br>Re-indented file: **0** false changes |

| | |
| --- | --- |
| Context | Upstage AI Ambassador, 2nd cohort, individual project, September to December 2025 |
| My role | Everything: problem definition, AUTOSAR context design, LLM reasoning, workflow and tool integration |
| Stack | Python, FastAPI, Upstage Solar Pro, GitHub webhooks and REST API, Slack incoming webhooks; the first PoC ran on n8n |
| Status | The PoC was an n8n workflow. This repository rebuilds the same pipeline in code (`sdv_agent/`), with tests and an evaluation, on the original data in `data/` |

## 📌 Overview

An agent that tells a vehicle software team which hardware a change will break, before the pull request is merged. When a PR touches an AUTOSAR `.arxml` file, a GitHub webhook starts the agent. It extracts what actually changed at signal level (port, interface, data type, bit width, encoding, value range). A deterministic rule floor and Upstage Solar then reason over the ECU's bill of materials, and the result goes to Slack: affected parts, why, and what to do.

On the reference change (a temperature signal moved from `uint8`, 0 to 100, to `float32`, with the port and interface renamed), a plain diff shows 31 changed lines. The agent reduces them to **6 signal-level changes** and flags the **NTC temperature sensor** plus four software areas (interface contract, communication stack, buffers, validation). The original PoC delivered this to Slack about **30 seconds** after the PR was opened.

## 💡 Why this exists

> 🔧 *Someone changes a temperature signal from `uint8` to `float32` and renames its port. The diff looks harmless. Three weeks later, a sensor on the other end no longer fits.*

In a software-defined vehicle, one change to an ECU's software description can ripple outward: the interface contract for every consumer, the PDU and signal mapping in the communication stack, buffer sizes, plausibility checks, and the hardware that produces the signal.

Today a developer traces this by hand: open the PR, open the ARXML, look up the bill of materials, ask the hardware team. The one dependency nobody remembers is the one that breaks.

**The hypothesis:** change detection, context extraction, impact reasoning and delivery can be chained into one agent that runs inside the developer's normal flow, without anyone having to ask it.

## 🏗️ Architecture

```mermaid
sequenceDiagram
    autonumber
    actor Dev as 👩‍💻 Developer
    participant GH as 🐙 GitHub
    participant API as ⚡ FastAPI webhook
    participant AG as 🧠 Impact agent
    participant LLM as ✨ Solar Pro
    participant SL as 💬 Slack
    Dev->>GH: open PR touching .arxml
    GH->>API: webhook (signed)
    API-->>GH: 202 accepted, work in background
    API->>AG: base and head ARXML
    AG->>AG: parse down to bits, encoding, range
    AG->>AG: signal-level diff, renames kept linked
    AG->>AG: rule floor over the BOM
    AG->>LLM: changes plus BOM context
    LLM-->>AG: impact reasoning
    AG->>AG: grounding guard, drop invented parts
    AG->>SL: affected hardware and software areas
```

| Module | Job |
| --- | --- |
| `sdv_agent/arxml.py` | Resolve each port to the signal it carries, down to bit width, encoding and limits |
| `sdv_agent/diff.py` | Compare two models signal by signal: port and interface renames, type, bit width, encoding, range, added and removed signals |
| `sdv_agent/rules.py` | Fixed change-to-artefact rules and literal BOM matching |
| `sdv_agent/llm.py` | Prompt, Solar call, JSON parsing, grounding guard |
| `sdv_agent/pipeline.py` | One report from rules and LLM; rule-only findings kept |
| `sdv_agent/server.py`, `github.py`, `slack.py` | Webhook, GitHub file access, Slack Block Kit message |

## 🧭 Design decisions

| Decision | Alternative we rejected | Why |
| --- | --- | --- |
| The pull request is the trigger | A chatbot the developer asks | Nobody asks about the dependency they forgot. The agent has to run where the change happens |
| Signal-level structured diff | Give the raw ARXML diff to the LLM | Renaming a port rewrites ids across the file. A raw diff of the reference change is 31 lines for 6 real changes, and re-indenting a file is 219 lines for none |
| Match signals by component, direction and element name | Match by interface or port name | A renamed interface would otherwise look like one signal deleted and another added, losing the link between before and after |
| LLM asked for impact, not a summary | "Summarise this change" | A summary repeats the diff. The question is what the change does to the BOM, interface contract, communication stack, buffers and validation rules |
| A rule floor under the LLM | LLM only | Fixed links (wider signal means larger buffer and PDU) should never depend on a model. Anything the rules find and the model omits is still reported |
| Grounding guard | Trust the model's part list | Part ids not in the BOM are removed and reported as unknowns |
| Acknowledge the webhook, analyse in the background | Analyse inside the request | GitHub stops waiting after 10 seconds; the analysis takes about 30 |

The reasoning behind each step is in [docs/JOURNEY.md](docs/JOURNEY.md).

## 🚀 Quick start

    pip install -r requirements.txt

Offline, on the bundled change (rules only, or with Solar if `UPSTAGE_API_KEY` is set):

    python -m sdv_agent.cli data/cooling_ctrl_v1.arxml data/cooling_ctrl_v2.arxml --no-llm
    python -m sdv_agent.cli data/cooling_ctrl_v1.arxml data/cooling_ctrl_v2.arxml

As a webhook service:

    export UPSTAGE_API_KEY=... SLACK_WEBHOOK_URL=... GITHUB_TOKEN=... GITHUB_WEBHOOK_SECRET=...
    uvicorn sdv_agent.server:app --port 8000

Point a GitHub webhook (pull request events, JSON, the same secret) at `/webhook/github`. The BOM is read from `data/bom_structure.json` in the PR's head commit (`BOM_PATH` to change it).

Tests and evaluation:

    python -m pytest tests
    python eval/run_eval.py          # parser and rules
    python eval/run_eval.py --llm    # also Solar

## 📊 Evaluation

> [!IMPORTANT]
> On the reference change, a plain diff shows **31 lines**. The agent reduces them to **6 signal-level changes** and names the **NTC temperature sensor** before merge.

### What the original PoC showed

The n8n PoC was checked end to end on the cooling ECU change: a PR on GitHub triggered the workflow, Solar derived the affected BOM part and the interface and communication impacts, and the Slack message arrived about 30 seconds after the PR was opened.

### Scenario evaluation of the rebuilt pipeline

`eval/run_eval.py` runs seven change scenarios built from the original ARXML. Labels were written by hand from the BOM: parts that must change, parts a reviewer should look at (not counted as false positives), and affected software areas. Output: [eval/results_rules.txt](eval/results_rules.txt).

| Scenario | Raw diff lines | Structured changes | Change kinds exact | Part recall (rules) | False positives | Area recall |
| --- | --- | --- | --- | --- | --- | --- |
| S1 real change: `uint8` 0~100 to `float32`, renamed | 31 | 6 | yes | 1.00 | 0 | 1.00 |
| S2 rename port and interface only | 10 | 2 | yes | no part expected | 0 | 1.00 |
| S3 range 0~100 to 0~150 | 2 | 1 | yes | 1.00 | 0 | 1.00 |
| S4 `uint8` to `uint16` | 12 | 2 | yes | 1.00 | 0 | 1.00 |
| S5 re-indented file, nothing changed | 219 | 0 | yes | no part expected | 0 | nothing expected |
| S6 new `SensorFault` element | 2 | 1 | yes | no part required | 0 | 1.00 |
| **S7 S1 with a reworded BOM** | 31 | 6 | yes | **0.00** | 0 | 0.80 |

What this shows:

1. **Structure removes the noise.** Change extraction was exact in all seven cases, including the re-indented file (219 changed lines, 0 changes) and the renames, which are matched as renames instead of a deleted and an added signal.
2. **Rules are precise but literal.** They never flagged a wrong part. In S7 the sensor is described as "8-bit digital output, 0 to 100 C" instead of "uint8, 0~100", and the rules miss it entirely. That is the case the LLM exists for: it has to recognise that an 8-bit output is affected when a signal becomes a 32-bit float.
3. **The labels are mine.** These scenarios test whether the pipeline handles the change types it was built for. They are not a measure of accuracy on real vehicle projects.

The LLM run (`--llm`) uses the same scenarios and scoring. Its results are not included here because the rebuild has not been run against Solar yet; the next step is to report S1 to S7 for Solar and to repeat each run to measure consistency.

### Limitations

- One ECU, one BOM and synthetic variants. No real vehicle project data.
- Sender-receiver interfaces only; client-server operations, CAN or Ethernet communication matrices (DBC, ARXML system descriptions) are not parsed yet.
- The BOM is a hand-written JSON file. Real BOMs live in PLM systems with many more parts and indirect links.
- The generator intended the new range to be -40 to 200 C, but the ARXML it produced has open limits (`-INF` to `INF`). The parser reports what the file says, which is what a reviewer should see.

## 🔭 What came next

The PoC was presented as an individual project in the Upstage AI Ambassador programme. Building it showed that the model was the smallest part: the hard decisions were when to run, what context to give and how to connect the result to the next tool. That framing carried into later agent work, where the same split between deterministic checks and LLM reasoning reappears (see [gongsiri](https://github.com/chaechae618/gongsiri) and [SeoulFit](https://github.com/chaechae618/seoulfit)).

Roadmap:

1. Run the LLM evaluation on S1 to S7, five repeats each, and report part recall, false positives and run-to-run agreement.
2. Parse communication matrices so the agent can name the exact PDU, signal position and bus load affected.
3. Read the BOM from a PLM export and follow indirect links (sensor, harness, connector).
4. Post the result as a PR review comment with a checklist, in addition to Slack, so it stays next to the code.
5. Build a set of real past changes with known downstream fixes, and measure recall against what engineers actually had to change.

## 🗂️ Repository layout

| Path | Contents |
| --- | --- |
| `data/` | Reference ARXML before and after the change, BOM of the cooling ECU |
| `generate_data.py` | Original script that generated the ARXML files with the `autosar` package |
| `sdv_agent/` | Parser, diff, rules, LLM, pipeline, webhook, Slack |
| `eval/` | Scenarios, labels, evaluation script and results |
| `tests/` | Unit and webhook tests |
| `docs/JOURNEY.md` | Decision log |

## 🧠 What I learned

The value of an automation agent is mostly decided outside the model: what triggers it, what it is allowed to see, and where its answer lands. Giving Solar six typed changes instead of 31 diff lines made its job a reasoning task instead of a parsing task. The evaluation also made the division of labour concrete: rules are exact and blind to paraphrase, the model sees through paraphrase and can be wrong, so the report needs both.
