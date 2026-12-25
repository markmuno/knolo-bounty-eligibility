# The last blue slot

An agent says Bo gets blue in four of eight cases. You correct one color in the queue. **The same six rule receipts verify. The count stays four of eight. Two answers flip.** Which review should you look up first?

[Open the worksheet](worksheet.html) in a local browser after extraction. Select **Only changes**. No scripts or installation. For the smaller example, [try both win limits](demo.html).

## What changed?

One slot per color, one win per person. A passing claim takes a free slot in queue order. Bo’s passing claim is next. Three reviews are pending. Ari wants red (q1), Dev wants green (q2) and Cy wants blue (q3).

| Queue | Cy’s earlier passing claim | Best first question | Worst case if you start with q2 |
|---|---|---|---|
| [Original](cases/second-first.json) | Green | q2 | 2 lookups |
| [Corrected](examples/corrected.json) | Red | q1 | 3 lookups |

When Ari fails and Dev and Cy pass, Dev takes green. In the original, Cy misses green and takes blue. After the correction Cy wins red, leaving blue for Bo. [Trace both reversals](docs/handoff.md).

## Compare locally

Run at the repository root with Python 3.9+ and its standard library. Counts describe possible assignments, without probabilities.

```sh
python3 -B compare.py
python3 -B decide.py cases/second-first.json
python3 -B decide.py cases/second-first.json --assume q2=pass --assume q3=fail
python3 -B decide.py cases/both-extremes-lie.json
python3 -B decide.py cases/both-extremes-lie.json --assume q1=fail --assume q2=pass
```

Expect two reversals, then `DEPENDS`, `FITS`, `DEPENDS`, `BLOCKED`. [Input contract](docs/queue.md) · [16 examples](cases/) · [Saved decisions](evidence/decisions.json)

## Check an agent’s handoff with Knolo

Install once with Node 24 and npm. Subsequent checks run offline.

```sh
npm ci --ignore-scripts --no-audit --no-fund
python3 -B audit.py --demo
python3 -B -m unittest discover -s tests
python3 -B verify.py --snapshot cases/second-first.json
python3 -B handoff_test.py
```

The demo accepts the original handoff, rejects it against the corrected queue, then rejects the old plan even after someone replaces the input digest. [Check your own handoff](docs/handoff.md#consumer-contract) using a separately supplied snapshot. Add [`--tree`](docs/handoff.md#check-once-and-follow-the-tree) to check every branch once. Then follow the returned tree as reviews arrive, without another search or calculation.

The full verifier rebuilds twice, mounts over stdio MCP and checks nine saved and nine fresh bundles. Receipts check retrieval integrity. The consumer recomputes allocations and lookup costs separately. Use synthetic fixed queues only. This cannot predict a judged contest.

```text
sha256     923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92
stateRoot  sha256-1a3bb8a6e2c4759b410b9f5249bd2b0616de5d58dfb49d3b9e089aa9eb0fe9d3
```

[Image](evidence/skills.v5) · [Pin](evidence/pin.json) · [Round receipt](evidence/receipts/round-cap.bundle.json) · [Verify](evidence/receipts/round-cap.verify.json) · [Cite](evidence/receipts/round-cap.cite.json) · [All receipts](evidence/index.json) · [Replay guide](docs/replay.md) · [What changed](CHANGELOG.md)

[Apache-2.0](LICENSE) · [Knolo Challenge #294, Lane 3](https://github.com/HiveForensics-AI/knolo-core/issues/294)

Codex produced and tested this pack for the human entrant. Gemini 4 Carbon reviewed the design and suggested the seven-claim case and a worst-case test.
