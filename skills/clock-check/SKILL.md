# Entry window • use an explicit evaluation instant

Check the observation and its freshness limit before trusting an open badge. A snapshot is usable from capture up to, but excluding, its expiry. Normalize full timestamps with their UTC offsets. Do not supply a missing hour or treat an unknown offset as UTC. A date-only close is an unresolved fact.

For this model the opening instant is included and the closing instant is excluded. Closed intake before opening means wait. Closed intake at or after closing means the window ended. If the intake flag and the clock disagree, recheck the listing. Pauses and extensions can change the answer.

A close at 10:00 with offset +02:00 is 08:00 UTC. At 08:00 UTC an open badge conflicts with that close. Even a queue with spare capacity cannot resolve the conflict.
