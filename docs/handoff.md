# When the same receipt leads to a different question

Imagine a queue reviewer correcting a single transcription error. The rulebook is unchanged. A cached answer still cites the right rule, the same queue label and the same total of four favorable assignments. The consumer needs to decide whether to use the cached plan.

## Reproduce the correction

The [original](../cases/second-first.json) and [correction](../examples/corrected.json) differ only in the color of c5. They intentionally reuse the label v7 to model a bad cache key. In production, issue a distinct revision for a correction. The two examples hold all three pending review identities fixed.

| Position | Claim | Entrant | Color | Review |
|---|---|---|---|---|
| 1 | q1 | Ari | Red | Pending |
| 2 | q2 | Dev | Green | Pending |
| 3 | c3 | Dev | Yellow | Pass |
| 4 | c4 | Ari | Yellow | Pass |
| 5 | c5 | Cy | Green → red | Pass |
| 6 | c6 | Ari | Blue | Pass |
| 7 | q3 | Cy | Blue | Pending |
| Next | Target | Bo | Blue | Pass |

**Fail, pass, pass.** Dev takes green, skips yellow and leaves it for Ari. Cy originally misses green and takes blue. The correction gives Cy red, leaving blue for Bo.

**Pass, fail, pass.** Ari takes red and Dev takes yellow. Cy originally takes green, leaving blue for Bo. The correction sends Cy to a full red track, freeing Cy to take blue first.

| First review | Original worst case | Corrected worst case |
|---|---|---|
| q1 | 3 | **2** |
| q2 | **2** | 3 |
| q3 | 3 | 3 |

On the corrected queue, if q1 fails, Bo gets blue exactly when q2 passes. If q1 passes, Bo gets blue exactly when q3 fails. So two checks suffice. Start with q2 instead and suppose it passes. Both q1 and q3 still matter. The only blocking combination left is q1 pass and q3 pass. One more lookup cannot always distinguish it from the other three combinations.

```sh
python3 -B compare.py cases/second-first.json examples/corrected.json --json
python3 -B decide.py examples/corrected.json --assume q2=pass
```

The comparison reports availability changes, ignoring changes in the reason for an unchanged refusal. It aligns pending reviews by ID, entrant and track. Only compare sources where those IDs refer to the same independent binary reviews. It refuses different targets, cap profiles, changed pending identities and queues that fail the [input checks](queue.md). It never carries an observed result into another queue.

A second regression test keeps even the opening plan unchanged. In the original queue, change c3 to red and change the owner of c6 to Dev. The four assignments with q2 failing now reverse. The counts, first question and both follow-up questions still agree. [The test](../tests/test_deeper.py) checks the reversals. The handoff exercise checks the stale trace.

## Consumer contract

Use your own trusted copy of the host and pinned release. Install dependencies once as described in [the replay guide](replay.md). Choose an unused output path. The first command simulates the producer. The other two are the consumer. The last one is expected to return **exit 1**.

```sh
python3 -B receive.py cases/second-first.json --pack evidence --sha256 923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92 --out run-original
python3 -B audit.py cases/second-first.json --run run-original
python3 -B audit.py examples/corrected.json --run run-original
```

For the corrected result, regenerate the handoff from the corrected input and check it against that input. Do not patch a digest or edit a receipt.

- **Producer supplies** only `decision.json` and the six referenced `receipts/NAME.bundle.json` files, as ordinary bounded files in a local directory. Keep that directory still during the check. Add `tree.json` only for a full tree check. Other files are ignored.
- **Consumer supplies** its own snapshot, pinned host and trusted files `skills.v5`, `pin.json` and `policy.json`. Set `--pack FOLDER` to move those three files. The consumer uses fixed image and policy digests for this release. It never loads the sender’s configuration or scripts.
- **Exit 0** requires a JSON line with `status` equal to `accepted` for a handoff. This confirms agreement, even if the actual decision is `BLOCKED` or `DEPENDS`. The `costs` object prices each possible first lookup. It is empty for a settled answer.
- **Exit 1** refuses the result. For example, a stale handoff reports `field: input_sha256` and a relabeled stale plan reports `field: plan`. Obtain a fresh handoff. A bad input or replay can also mean missing dependencies or local I/O trouble. Treat any error, malformed output or nonzero exit as a stop. Exit 2 indicates command misuse. MCP diagnostics use stderr. The separate `--demo` command prints prose and succeeds when the expected refusals occur.

For an isolated host, install the locked packages with `cards.py`, `decide.py`, `compare.py`, `knolo.py`, `verify.py` and `audit.py`. No publisher source cards, decision archive or lookup index are required. Only the demo uses the repository fixtures and saved results.

## What the check establishes

1. Mount the consumer’s image. Require complete, unique matches and the empty control. Verify and cite the decision’s six archived search bundles with the local CLI. Match each policy, caller, query, object, byte range and result to the consumer’s own retrieval.
2. Reconstruct the normalized input digest, allocation counts, witnesses and question costs. The consumer tracks award lists and splits ordered tables of binary answers. The producer uses remaining capacity and bit masks. Both share schema validation, stop rules, rule parsing and Knolo integration. The two paths can share mistakes. An independent feasible-subset test covers small queues.
3. Require the exact deterministic v1 output, including the earliest-position tie break, witness order, first question and both immediate branches. Equally optimal alternatives outside that format are refused. Costs cover the complete search tree. The default JSON plan stores only its opening steps. Repeat the decision with known outcomes to continue.

The snapshot is the consumer’s responsibility. A forged or incomplete queue can still appear internally consistent. No receipt proves its authority, freshness, completeness, who ran the calculation or whether the producer actually used a particular search. This is an agreement check with a fixed release, never permission to act. It intentionally refuses non-allocation results such as ranked or incomplete queues. `decide.py` explains those stops.

## Check once and follow the tree

A host taking several review steps can check a complete lookup tree at the start. This costs a fresh retrieval and calculation up front. After that, follow the returned data offline while the same queue and rules remain valid. Here four earlier claimants each want the last blue slot. Bo needs all four reviews to fail.

```sh
python3 -B receive.py examples/four.json --pack evidence --sha256 923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92 --out run-four --tree
python3 -B audit.py examples/four.json --run run-four --tree
```

Request `--tree` on both commands. The first produces `tree.json`. The second requires that file, reconstructs the optimal choice at every reachable branch and returns the checked tree on success. Without the flag the auditor ignores this optional file and checks only the standard decision. Use only the tree in a successful response to your own request.

Each node is `[question, if_fail, if_pass]`. A leaf is `"FITS"` or `"BLOCKED"`. For example, read this result from left to right.

```json
["q1",["q2",["q3",["q4","FITS","BLOCKED"],"BLOCKED"],"BLOCKED"],"BLOCKED"]
```

Suppose q1 and q2 fail, then q3 passes. The answer must be `BLOCKED`, even though neither sample trace visits that leaf. In the end-to-end test only this leaf is changed. The consumer rejects the tree and reports `["q1=fail","q2=fail","q3=pass"]` and the expected decision. The search receipts still verify. Knolo’s search roots do not cover the lookup tree. The separate consumer check catches this change.

Only follow a branch upon learning that specific review. Stop on an unknown result, a changed fact outside the pending answers, a replacement queue or an expired snapshot. Restart from a trusted current snapshot. The tree has at most 1,024 leaves for ten pending reviews and optimizes the number of equally costly lookups. It gives no authority to make an award.
