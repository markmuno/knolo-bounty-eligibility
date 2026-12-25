# Changes in 1.2.0

The decision format, 16 original examples, image, pins, policy, source cards and archived receipts are unchanged from 1.1.0. The new checks use the same locked dependency versions.

- [Compare two queues](worksheet.html) even when the total number of favorable assignments stays the same. Run `python3 -B compare.py` or pass two JSON paths. The comparison shows the assignments that reverse availability and the worst-case cost of each opening question.
- [Audit a handoff](docs/handoff.md) with a consumer-supplied snapshot and a trusted local copy of the release. The consumer independently recomputes the opening plan and allocation traces. It verifies the six cited searches with the CLI before comparing the decision.
- The text guide now shows two lookups, including the results of all eight assignments in the original seven-claim example. The receiver rejects malformed pins and duplicate rule keys.
- [The second counterexample](tests/test_deeper.py) keeps the first two questions and counts intact. Change Dev’s yellow claim to red and give Ari’s blue claim to Dev. Four of the eight answers now reverse. The full handoff exercise rejects an old trace relabeled with the new input digest.

The standalone HTML files are local worksheets. They do not run Knolo. See [the reproduction steps](README.md) for the actual checks.

For a multi-step review, [check every branch once](docs/handoff.md#check-once-and-follow-the-tree) with `--tree`. A revised snapshot still requires a new check.
