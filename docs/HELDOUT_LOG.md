# Held-out log

The held-out universe (seed 2027: different companies, links, documents and luck) runs once, after the claims in `configs/claims.yml` are committed. This file records what happened.

## 9 December 2026: the one run

- Claims committed at `31934a0` (pre-registration commit); `mgg heldout` ran once; lock in `results/heldout.lock`.
- **24 of 24 claims held.** The closest calls: `mined_fixes_help_later` (live-link precision +1.4 points against a bar of +1.0) and `checked_fast_beats_frontier_alone` (+12.6 points against +10).
- Not claimed, and worth saying: on the held-out second half, preview wrong connections fell from 2.0% to 1.3% after the mined fixes, but the 95% paired interval (−2.0 to 0.0 points) includes no change. The precision gain on live links is the measured effect; the preview gain is too small to separate from luck at 150 previews.
- Explanations still omit the true driver in 8% of large moves. These are driver-ranking misses (a sensitivity fitted on dev, a share the graph does not know), not writer mistakes, and the checker cannot fix them because it trusts the evidence pack. That is the next thing to work on.
- The held-out loop also learned an alias for a customer's nickname; the dev loop did not.
