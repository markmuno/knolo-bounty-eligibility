# Verify one search or replay the complete example

## A single saved receipt

Run from the package root with the locked dependencies installed. These commands use only local files.

```sh
npm ci --ignore-scripts --no-audit --no-fund
node node_modules/@knolo/cli/bin/knolo.mjs verify evidence/skills.v5
node node_modules/@knolo/cli/bin/knolo.mjs receipt verify evidence/receipts/round-cap.bundle.json --pack evidence/skills.v5
node node_modules/@knolo/cli/bin/knolo.mjs receipt cite evidence/receipts/round-cap.bundle.json --pack evidence/skills.v5
```

Compare with [image verification](../evidence/image.verify.json), [receipt verification](../evidence/receipts/round-cap.verify.json) and [citation](../evidence/receipts/round-cap.cite.json). The citation digest covers the bundle file bytes. Reformatting changes that digest.

## A complete run

Tested on macOS with Node 24.24.0, npm 11.6.2 and Python 3.9.6. Use a writable extracted folder. The verifier uses Node’s permission flags and fresh temporary directories. It requires the local CLI, Box and MCP packages. The decision tool, browser example and Python tests have no third-party runtime dependencies.

```sh
python3 -B -m unittest discover -s tests -v
python3 -B render.py
python3 -B verify.py --snapshot cases/both-extremes-lie.json
```

1. Two isolated Box homes stage only the eight named [source cards](../skills/). Box 0.1.2 builds and exports the skills scope. The verifier requires zero findings, no overrides, eight chunks and byte equality across both builds and the checked-in [V5 image](../evidence/skills.v5). Only portable pins and policy leave the build directory.
2. A separate reader mounts a copy by SHA-256 with the [deny-by-default policy](../evidence/policy.json). MCP 0.2.4 checks status and identity, searches each card with a two-hit limit and reads the single exact result at its returned state root. Every match must cover the entire expected text and locator. The negative query must return zero.
3. CLI 6.2.11 exports nine fresh search bundles. It verifies and cites all nine plus the nine saved bundles. Only synthetic client and agent labels are used so the full record digest is retained. IDs, timestamps, duration and fresh bundle digests may vary. The saved CLI outputs must reproduce byte for byte.
4. The host compares the intended query and live plan, result, object ID, authorization and byte range. It refuses a valid per-track bundle in place of a round-wide one. Separately the CLI must refuse a one-byte image change and a shortened returned range. Failed citations must print no object.
5. The solver consumes checked MCP card text. The Python host implements the queue algorithm. Only the cap card supplies a machine-readable allocation key. The other cards explain the checks and are bound to the result as guidance. Its decisions must match the local source path and [saved traces](../evidence/decisions.json) for all 16 examples. A supplied `--snapshot` also gets a fresh decision and both live and saved receipt IDs, separately labeled. Live IDs are ephemeral in this comparison run. Use the receiver below to retain them. No snapshot fields enter the MCP query.

For new evidence use `python3 -B verify.py --record run-new` with a nonexistent destination. This mode checks fresh outputs without comparing them to a previous release. The default run leaves saved evidence untouched. After editing a demo source, `python3 -B render.py --write` refreshes the generated portions of [demo.html](../demo.html). Its 18 precomputed states use CSS `:has()` and local links.

## Receiver without publisher sources

On a second machine, use the host files `cards.py`, `decide.py`, `knolo.py`, `verify.py`, `receive.py`, `package.json` and `package-lock.json`. Install the locked dependencies as above. Place `skills.v5`, `pin.json` and `policy.json` together in a folder. The receiver does not open `skills/`, build an image or depend on an existing receipt index. Supply a synthetic input and the image digest from an independently trusted release. From the complete example, try

```sh
python3 -B receive.py cases/second-first.json --pack evidence --sha256 923da6cb6a969db44606ba050cae7e3ff0acf9d2c5d83db35802f1a7be991b92 --out run-receiver
```

Choose an unused output directory. Open `run-receiver/decision.json` for the pin, normalized input digest, trace and exact live receipt IDs. The same directory holds the image and receipt bundles. For the round rule, verify the saved result with

```sh
node node_modules/@knolo/cli/bin/knolo.mjs receipt verify run-receiver/receipts/round-cap.bundle.json --pack run-receiver/skills.v5
```

The receiver checks the supplied digest, image, MCP result, locator and policy record. Only the two supported winning keys are allowed. Full reproduction additionally compares all text with the publisher’s original files. Custom Python readers supplied directly to `decide` are responsible for equivalent authentication. The receiver never runs code from a card.

## Follow a decision to a receipt

Start with `round` in [decisions.json](../evidence/decisions.json). Its `cards.round-cap` includes the query, full chunk hash, object ID, receipt ID and bundle digest. Find that key in [index.json](../evidence/index.json). The entry gives the receipt ID, object ID, byte count and file digest. In [the bundle](../evidence/receipts/round-cap.bundle.json), compare the allowed object and returned range with the index. The [rule](../skills/round-cap/SKILL.md) uses the entrant as the winning key. Now repeat with [the other rule](../skills/track-cap/SKILL.md) and its [bundle](../evidence/receipts/track-cap.bundle.json). The pack pin stays the same while the matching object and answer change.

The portable receipt covers the search and authorization. The subsequent MCP read is checked by the host. The receipt cannot attest to that read, the truth of the input, the chosen scope, the decision algorithm or the identity of a publisher. A trusted pin must come from a trusted release.

## Independent checks

[The oracle](../tests/test_oracle.py) enumerates candidate winner subsets, taking the first feasible binary vector in descending queue priority. This gives each earlier claim priority over every combination of later claims. It checks outcomes, the optimal first question and the worst-case depth for 11,310 queues of length zero through three with two entrants, two tracks, three capacity pairs and both caps, covering 26,214 resolved scenarios. A separate recursive table splitter checks the chosen depth and first question for all 256 Boolean functions of three pending reviews. These finite checks leave larger inputs outside the exhaustive comparison.

Use Knolo’s upstream guides for [sharing and mounting](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/pack-share-mount.md), [portable bundles](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/receipt-bundle.md) and [verified citations](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/verified-answer.md). This example pins the challenge versions in [package-lock.json](../package-lock.json). Current upstream examples may use newer commands.
