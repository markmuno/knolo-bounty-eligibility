# Model a queue without assuming every pass gets a slot

Use this model only for a fixed queue in official priority order. A successful review qualifies a claim on merit. It takes a slot only if the destination has capacity and the entrant still has an allowance. Skipped claims do not transfer, return later or consume an allowance. A proposed claim goes last and is assumed to pass. Each pending review can independently pass or fail.

This is a **snapshot question**. Later arrivals, linked reviews, shared pools across tracks, appeals, displaced winners, reserved positions and score-based judging require different models. In particular, the Knolo challenge itself uses judging. This example makes no prediction about it.

## Enter a synthetic snapshot

Copy [the two pending claims](../cases/both-extremes-lie.json). Use opaque synthetic labels only. The tool reads one UTF-8 JSON object with exactly the fields below. Label syntax is a lowercase letter followed by up to 30 lowercase letters, digits or hyphens. Keep the same label for an entrant appearing in several tracks.

| Field | Meaning |
|---|---|
| `revision` | The queue version, a label shared by every row. |
| `as_of` | Required evaluation instant. The solver never reads a clock. |
| `captured`, `expires` | Observation and exclusive freshness limit, supplied by the caller. Unknown values use `null`. |
| `opens`, `closes` | Opening inclusive, closing exclusive. Use `null` for unknown instants, including date-only deadlines. |
| `intake` | `open`, `closed` or `unknown`. A contradiction with the clock requires a new check. |
| `rights` | Exact keys `entrant`, `method`, `terms`. Each is `yes`, `no` or `unknown`. Include disclosure requirements in terms. These inputs describe feasibility only. |
| `profile` | `round` uses one win overall. `track` uses one win per track. `unknown` and `ranked` stop the calculation. |
| `slots` | One to 32 labeled tracks with integer starting capacities from 0 to 1,000,000. Use capacities before any queue allocations. |
| `ahead`, `complete` | Independent count of 0 to 256 earlier claims, or `null`, and a boolean attestation that the prefix is complete. An empty list alone cannot establish a zero. |
| `queue` | Up to 256 earlier claims. Each has a 1-based `position`, unique `id`, `revision`, `entrant`, declared `track` and `review` of `pass`, `fail` or `pending`. Claim IDs are labels. |
| `target` | The proposed `entrant` and `track`. An earlier win by the same entrant can block the target even with spare capacity. |

Supply whole-second instants such as `2030-06-02T09:00:00Z` or `2030-06-02T11:00:00+02:00`. Offsets through ±14:00 are supported. The unknown offset `-00:00` is rejected. Invalid calendar times, extra fields, duplicate JSON keys, bad types, reversed intervals and inputs over 128 KiB fail with exit 2. A well-formed decision exits 0, including a refusal to calculate.

## Read the result

The first applicable stop takes precedence. Fix that problem and rerun to expose any remaining issues.

1. **CHECK** asks for a fresh observation, precise window or consistent intake status. A consistent closed flag yields **WAIT** before opening and **CLOSED** from the deadline onward.
2. **INELIGIBLE** identifies an explicit prohibition on the proposed route. Otherwise an unknown eligibility, method or terms check gives **CHECK**.
3. **UNSUPPORTED** covers ranked contests. An unknown cap, missing rows, count mismatch, duplicate claim, nonconsecutive position or mixed revision yields **CHECK**. More than ten pending reviews yields **UNSUPPORTED**. The tool never samples a subset.
4. **FITS** means every possible resolution admits the target. **BLOCKED** means none does. **DEPENDS** means both are possible. Counts describe assignments, with no weighting or probability interpretation.

For a conditional result, the plain-text decision tool prints up to two levels of instructions. Read only the line matching the observed review at each step. Stop at `FITS` or `BLOCKED`. A further `check` means the answer is still open. Rerun with one `--assume ID=pass` or `--assume ID=fail` per observation, retaining earlier assumptions. Start over on a changed revision. The example allocations below the instructions are witnesses, never additional steps.

For a full result, `--json` includes normalized input SHA-256, card queries and chunk hashes, scenario counts, an optimal first question with both branches, and allocation witnesses. The hash uses compact, key-sorted JSON after sorting rows by position. Timestamps retain their original spelling. A hypothetical rerun adds the original hash and its assumptions.

A step reports the review, result and remaining slots in that step’s track. If both a repeat and a full track block the same claim, the trace reports the repeat first. For a constant answer the solver shows one witness per distinct target reason. For a conditional answer the two witnesses agree everywhere except the proposed first review. They illustrate how it can matter. Other resolutions may still require more checks.

## How the question is chosen

For each assignment, scan the queue once. A round-wide key is the entrant alone. A per-track key pairs the entrant and track. Each successful allocation consumes one slot and its key. Track capacities never go below zero. The host parses only these two data records from pinned cards in the full demo.

Group the assignments that would still be possible after each hypothetical lookup. A group with one answer needs zero further checks. Otherwise try each unresolved question and take one plus the larger of the two remaining depths. Choose the smallest such cost and break ties by earlier position. This is exact for equally costly checks of independent unknowns. A best first question must affect at least one pair of outcomes, since a useless question would add a check to both branches.

With *p* pending reviews and *n* rows the solver replays 2ᵖ assignments in O(n · 2ᵖ) time. Memoization visits at most 3ᵖ partial assignments, trying at most *p* splits per state on bit sets of up to 2ᵖ bits. The ten-review limit bounds both the work and the evidence needed. Recheck the original revision before acting on any branch.

## Why checking the second review first can save a lookup

In [the seven-claim queue](../cases/second-first.json), Ari has a pending red claim (q1), Dev a pending green claim (q2) and Cy a pending blue claim (q3). Four passing claims in between compete for yellow, green and blue. Each track has one slot. Each person can win only once.

| Check q2 first | Which earlier claims matter | Bo gets blue when |
|---|---|---|
| Dev fails green | Dev takes yellow. Cy takes green. Ari can take blue unless Ari already took red. | q1 passes |
| Dev passes green | Ari takes either red or yellow. Cy can still take blue. | q3 fails |

Each branch needs one more check. Starting with either q1 or q3 can take all three. All are relevant, yet q2 alone identifies which other review matters. The tests enumerate all eight assignments and independently compare feasible winner sets. Use `python3 -B decide.py cases/second-first.json --assume q2=pass` to follow one branch. Assumptions require a supported, complete starting snapshot.

## Three useful traps

- [The irrelevant first review](../cases/one-question.json) concerns green. Checking red settles blue in a single lookup.
- [The red track is full](../cases/red-full.json) when Ari reaches it. That skipped claim leaves Ari free to take blue.
- [The blocker changes](../cases/mixed-blockers.json) between an earlier win and a full track. The decision stays blocked, so no further lookup is needed.
