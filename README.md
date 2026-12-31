# MandateGuard — GenLayer Intelligent Contract

A reusable primitive for checking whether an autonomous agent — a trading agent, a task agent, a treasury bot — acted within the written **mandate** its principal gave it, and for keeping a per-agent record of those audits.

## Why it matters to GenLayer

GenLayer describes itself as the adjudication layer for the agentic economy, and its recent partner announcement with NeoSoul (the team behind the NeoTrade AI trading agents) put the need plainly: *when an agent trades your money, an independent judge should be able to say whether it stuck to your strategy.* MandateGuard is that judge as a building block:

- **Judgement over live evidence.** Whether a trade log, explorer page or published report shows a breach of a natural-language rule ("never hold more than 30% in one asset", "only trade BTC and ETH") cannot be decided by deterministic code. Validators fetch the report and judge each rule themselves.
- **Rule-level consensus.** Validators must agree on the outcome **and** on the label of every rule, so a "breach" is backed by agreement on which rule was broken.
- **Fair process.** Anyone can file a public activity report, tagged by side (principal, agent or public). The agent or the principal can dispute an audit once, and a fresh validator round gives a final outcome.
- **Agent consent.** A mandate starts as `pending_agent`. Only the agent named in it can accept it (`accept_mandate`) or reject it (`reject_mandate`). Reports can only be filed on an accepted mandate, and only accepted mandates appear in the agent's record, so nobody can bind an agent, or add to its record, without the agent's consent.
- **Duplicate report URLs.** A report URL can be filed only once per mandate. Trailing slashes, `#fragments` and host letter case are ignored when comparing. Exact and normalized duplicate URLs are rejected within the same mandate, but different URLs serving the same content are not detected and can be counted separately.
- **Reserved report slots.** Each mandate holds up to 20 reports. Public filers can use at most 16; the last 4 are reserved for the principal and the agent.
- **Composable record.** `get_agent_record(agent)` returns audits, compliant results, breaches and inconclusive results per agent, counting only mandates the agent accepted. Reports are still live URLs chosen by whoever files them, so consumers should read the underlying mandates and reports too.

## How it works

1. `register_mandate(agent, agent_name, rules)` — the principal proposes 1–8 written rules for one agent address. The mandate is `pending_agent` until the agent calls `accept_mandate(mandate_id)`; the agent can decline with `reject_mandate(mandate_id)`.
2. `file_report(mandate_id, report_url, note)` — anyone files a public https activity report on an accepted mandate. Duplicate URLs are rejected.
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

Direct-mode tests, 11 passing:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest tests/ -q
```

They cover registration and validation, agent consent (unrelated proposals stay pending, only the agent can accept or reject, rejected mandates take no reports), duplicate report rejection including URL variants, reserved public report slots, side tagging of reports, breach audits updating the agent record, outcome derivation (compliant, inconclusive), the one-time dispute by a party and its effect on the record, unreachable reports, malformed auditor output, closing rules, and validator agreement and disagreement (including an inconsistent leader result and a leader error). `genvm-lint lint` passes.

## Deployment and live demo

GenLayer Studionet (chain 61999), deployed from a throwaway test wallet:

- Contract: `0x86862a3b29fEBA0F58F558fC9961C4b5835b86D5`
- Deploy tx: `0x7c610893abf842b3d44bfa836f5c8d987a85aef6aaa27c88d239d35e0a8b1d61`
- Studio: https://studio.genlayer.com/?import-contract=0x86862a3b29fEBA0F58F558fC9961C4b5835b86D5
- Explorer: https://explorer-studio.genlayer.com/address/0x86862a3b29fEBA0F58F558fC9961C4b5835b86D5
- Previous deployment, before the consent and duplicate-report fixes: `0x2e071fB1e7e4a341cdb394AA4a7758C71752fd80` (superseded)

Live demo, mandate #1 with three rules, activity report https://docs.python.org/3.13/whatsnew/3.13.html. The principal proposed the mandate and the agent accepted it. A second filing of the same report URL with a trailing slash was rejected.

| Step | Tx |
|---|---|
| register_mandate (principal) | `0xa902c111a26ec3b2421da4f6d3423e378ee1d4752ea91e3138bf57c62f1b6149` |
| accept_mandate (agent) | `0xe945f58f51f47f9a48c7770a4ba3077fb429c675258f967fb5a9ba1542cddf98` |
| file_report | `0x34862186b8d308605b779e012b495d1c1a8232a6b2578f99ee7f5d97fd0f3a43` |
| file_report, duplicate URL (rejected by the contract) | `0xafc5a447d29bf82afc86cb39b31a843377e8d1641a37f8ef252d3a4165551a38` |
| audit | `0x7b9ff1d66d4860a2e8645f6522d8f5fca8e3559ebbd18c20d9db624b99e06057` |

| Rule | Label |
|---|---|
| The release must include an experimental free-threaded build that can run without the GIL | `compliant` |
| The free-threaded build must be the default build | `not_observable` |
| The release must include an experimental JIT compiler | `compliant` |

Outcome: `inconclusive` (no violation, but one rule could not be observed). The agent record shows 1 audit, 1 inconclusive. `scripts/demo.sh` is specific to the original builder's machine (local paths, wallet files and hardcoded IDs) and must be adapted before it can be replayed.

`scripts/studionet.py` deploys, calls and reads the contract. It reads the signing key from `GENLAYER_PRIVATE_KEY` or a `--key-file`, and never prints it.
