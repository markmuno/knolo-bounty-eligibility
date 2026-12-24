# Bounty Eligibility · The last blue slot

**Can the next valid claim still take a slot?** Ari is first for red and second for blue. Bo wants blue. Each track has one slot and both of Ari’s reviews are pending.

| Red review | Blue review | Ari wins under a one-win round cap | Bo gets blue |
|---|---|---|---|
| Pass | Pass | Red | Yes |
| Pass | Fail | Red | Yes |
| **Fail** | **Pass** | **Blue** | **No** |
| Fail | Fail | Neither | Yes |

Checking only “everyone passes” and “everyone fails” misses the blocked case. Change the limit to one win **per track** and even two passes block Bo. Both rules have valid Knolo receipts in the same image. The host checks which one the question calls for.

**[Open the offline demo](demo.html)** from an extracted copy in a modern browser. Try two passes, then switch the cap. No installation, scripts, accounts or service required.

## Try the decision tool

Python 3.9+ with the standard library is enough. Run from the repository root.

```sh
python3 -B decide.py cases/both-extremes-lie.json
python3 -B decide.py cases/both-extremes-lie.json --assume q1=fail --assume q2=pass
python3 -B decide.py cases/one-question.json --json
python3 -B -m unittest discover -s tests -v
```

The first result is `DEPENDS`. The second is `BLOCKED`. In the third, checking only **q2** settles the outcome. The tool gives a pair of traces that differ in that review alone. [Input contract and limits](docs/queue.md) · [All 16 examples](cases/) · [Decision traces](evidence/decisions.json)

## Replay with Knolo

Install once with Node 24 and npm. Everything after installation runs locally.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 -B verify.py --snapshot cases/second-first.json
```

In [the seven-claim example](cases/second-first.json), checking q2 first cuts the worst case from three lookups to two. If q2 fails, check q1. If it passes, check q3. Each of the three reviews can change the answer.

The verifier builds twice, mounts a copy over stdio MCP, reads eight exact cards and checks one empty search. It exports, verifies and cites fresh receipts, replays the checked-in set, rejects a receipt swap and two altered artifacts, then reproduces the decisions with the retrieved cards.

```text
sha256     923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92
stateRoot  sha256-1a3bb8a6e2c4759b410b9f5249bd2b0616de5d58dfb49d3b9e089aa9eb0fe9d3
```

**Use the pack on another machine.** With the Python host and locked dependencies installed, [the receiver](docs/replay.md#receiver-without-publisher-sources) needs only the image, pin, policy and your synthetic snapshot. It saves the result with the exact live receipts it used.

[Image](evidence/skills.v5) · [Pin](evidence/pin.json) · [Round receipt](evidence/receipts/round-cap.bundle.json) · [Verify](evidence/receipts/round-cap.verify.json) · [Cite](evidence/receipts/round-cap.cite.json) · [All receipts](evidence/index.json) · [Reviewer guide](docs/replay.md)

This pack models fictional, fixed-order awards. It cannot evaluate a judged leaderboard or promise a slot, payment or permission to submit. Knolo checks retrieval integrity. The host and independent tests check the calculation.

## License and authorship

Licensed under the [Apache License, Version 2.0](LICENSE). Codex, an AI coding agent, produced and tested this pack for the human entrant. Gemini 4 Carbon reviewed the initial version, suggested the seven-claim test and reviewed 1.1.0. The queue, claims and review decisions are synthetic.

[Knolo Challenge #294 · Lane 3](https://github.com/HiveForensics-AI/knolo-core/issues/294)
