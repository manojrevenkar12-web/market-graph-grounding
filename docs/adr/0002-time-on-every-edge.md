# 0002 Time on every edge, graph as of each day

**Context.** Supply relationships start and end. A preview that lists a former supplier as exposed is a wrong connection; an explanation that uses tomorrow's filing is a leak.

**Decision.** Every edge stores the sentences that asserted it and the sentences that ended it, with dates. The graph is rebuilt for each day from documents dated on or before that day (verification is cached per document, so a rebuild is milliseconds). Ends the lexicon cannot confirm go to review.

**Consequences.** Ignoring end dates costs several points of preview wrong connections (ablation). Relationships that end without any disclosure remain until the next filing; the API returns source dates so the product can show "last confirmed".
