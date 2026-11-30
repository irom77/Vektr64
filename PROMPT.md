Plan a Lichess BOT designed to compete and climb community Lichess bot leaderboards. Use my account Vektr64. I can make a Personal API access token available.

Goals &amp; Constraints:

- Budget &amp; Hardware Reality: I do not own a dedicated GPU and will only rent cloud GPUs (e.g., RunPod) for short, low-cost bursts of a few hours at a time. Design the engine, training, and self-improvement loop to be strictly budget-oriented—avoid architectures requiring multi-day GPU training from scratch.

- Must run seamlessly on both a local CPU-only laptop for everyday play and short-lived rented cloud GPU instances without manual config edits between runs.

- Automatically detect and utilize a GPU when available, falling back cleanly to CPU or a lightweight remote inference endpoint.

- Handle automated rated matchmaking, time management, and reconnects reliably enough to maintain leaderboard eligibility (50+ rated games, low rating deviation).

- Include a sample-efficient, low-compute self-improvement mechanism that learns from played games and experience to continuously increase playing strength (fitting within CPU idle windows or short 1–3 hour GPU bursts), with automated gating/validation so updates only promote if they improve performance.

- Persist and version-control learned state, game logs, and tuned parameters externally so ephemeral GPU instances resume from the latest checkpoint on boot and never lose progress on teardown.

- Propose the best stack, architecture, self-improvement approach, and deployment setup to make launching, monitoring, and upgrading the bot's playing strength effortless on a minimal budget.