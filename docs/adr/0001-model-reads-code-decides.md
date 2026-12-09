# 0001 The model reads, code decides

**Context.** Reflexivity's promise to institutional investors is explanations they can trust ("zero hallucination"). An LLM that both extracts relationships and decides what is true will sometimes read a denial as a deal, a rival as a customer, or an ended contract as live; an LLM that writes freely will sometimes add a cause or misprint a number.

**Decision.** The LLM proposes (edges with a cited sentence; sentences with structured claims). Code decides: the verifier and scorer decide which edges enter the graph; fitted sensitivities over graph paths decide the driver; the claim checker decides what ships, checking the rendered text against the graph and the vendor record.

**Consequences.** Quality stops depending on the writer model's tier (the study's routing table), so the cheap tier can write. Mistakes that remain are graph mistakes, which are visible, cited and fixable by the loop. The cost is code to maintain per claim type, and a review queue for edges code cannot settle.
