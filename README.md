# MandateGuard — GenLayer Intelligent Contract

A reusable primitive for checking whether an autonomous agent — a trading agent, a task agent, a treasury bot — acted within the written **mandate** its principal gave it, and for keeping a per-agent record of those audits.

## Why it matters to GenLayer

GenLayer describes itself as the adjudication layer for the agentic economy, and its recent partner announcement with NeoSoul (the team behind the NeoTrade AI trading agents) put the need plainly: *when an agent trades your money, an independent judge should be able to say whether it stuck to your strategy.* MandateGuard is that judge as a building block:

- **Judgement over live evidence.** Whether a trade log, explorer page or published report shows a breach of a natural-language rule ("never hold more than 30% in one asset", "only trade BTC and ETH") cannot be decided by deterministic code. Validators fetch the report and judge each rule themselves.
- **Rule-level consensus.** Validators must agree on the outcome **and** on the label of every rule, so a "breach" is backed by agreement on which rule was broken.
- **Fair process.** Anyone can file a public activity report, tagged by side (principal, agent or public). The agent or the principal can dispute an audit once, and a fresh validator round gives a final outcome.
- **Composable record.** `get_agent_record(agent)` returns audits, compliant results, breaches and inconclusive results per agent, so escrow, reputation or slashing contracts can act on it.

## How it works

1. `register_mandate(agent, agent_name, rules)` — the principal registers 1–8 written rules for one agent address.
2. `file_report(mandate_id, report_url, note)` — anyone files a public https activity report.
3. `audit(mandate_id, report_id)` — anyone requests an audit. Each validator fetches the report and labels each rule `compliant`, `violated` or `not_observable`. The outcome is derived:
   - any rule `violated` → `breach`
   - no violation and every rule `compliant` → `compliant`
   - otherwise → `inconclusive`
4. `dispute(mandate_id, report_id, statement)` — the principal or the agent, once per report. The new round sees the dispute statement and its outcome is final (`final_compliant`, `final_breach`, `final_inconclusive`). The agent record is corrected to the final outcome.
5. `close_mandate(mandate_id)` — the principal stops new reports.

An unreachable report (HTTP ≥ 400 or no readable text) reverts the audit instead of recording a misleading result.

### Consensus

Custom validator with `gl.vm.run_nondet(leader_fn, validator_fn)`. A validator accepts the leader's result only if:

- the leader returned normally;
- there is one valid label per rule and the outcome equals the deterministic derivation from those labels;
- the validator's own independent audit gives the **same outcome** and the **same label for every rule**.

The reporter's note is treated as a claim, not proof, and the report content is treated as untrusted evidence (prompt-injection guard).

## Views

- `get_mandate(id)`, `get_report(id, report_id)`
- `get_agent_record(agent)` — `{audits, compliant, breaches, inconclusive, mandates}`
- `get_mandate_count()`, `get_total_audits()`

## Tests

Direct-mode tests, 8 passing:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/ -q
```

They cover registration and validation, side tagging of reports, breach audits updating the agent record, outcome derivation (compliant, inconclusive), the one-time dispute by a party and its effect on the record, unreachable reports, malformed auditor output, closing rules, and validator agreement and disagreement (including an inconsistent leader result and a leader error). `genvm-lint lint` passes.

## Deployment and live demo

GenLayer Studionet (chain 61999), deployed from a throwaway test wallet:

- Contract: `0x2e071fB1e7e4a341cdb394AA4a7758C71752fd80`
- Deploy tx: `0x89d8678ee36d2d8dfa92033a362b650e44a5175bacea5728c9368ed302927f4e`
- Studio: https://studio.genlayer.com/?import-contract=0x2e071fB1e7e4a341cdb394AA4a7758C71752fd80
- Explorer: https://explorer-studio.genlayer.com/address/0x2e071fB1e7e4a341cdb394AA4a7758C71752fd80

Live demo, mandate #1 with three rules, activity report https://docs.python.org/3.13/whatsnew/3.13.html:

| Rule | Label |
|---|---|
| The release must include an experimental free-threaded build that can run without the GIL | `compliant` |
| The free-threaded build must be the default build | `not_observable` |
| The release must include an experimental JIT compiler | `compliant` |

Outcome: `inconclusive` (no violation, but one rule could not be observed). The agent record shows 1 audit, 1 inconclusive. Audit tx: `0x94dc04d18749140af93726426ae4725c2df22260c46d04e038ae373e9fa648d6`. Replay with `scripts/demo.sh`.

`scripts/studionet.py` deploys, calls and reads the contract. It reads the signing key from `GENLAYER_PRIVATE_KEY` or a `--key-file`, and never prints it.
