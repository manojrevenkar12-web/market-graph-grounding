# 0003 Every change goes through one regression gate

**Context.** Cheaper models, terser prompts, new lexicon cues and "just use the best model" are all tempting, and each can quietly raise one error class while improving another number.

**Decision.** A change ships only if, on the regression set (the first half of the window), no error class rises by more than 1 point at the upper bound of a 95% paired bootstrap over the same outputs. The gate applies to mined fixes and to model or prompt changes alike.

**Consequences.** The gate blocked the frontier model without the claim checker and shipped the fast writer. Mined fixes are measured again on the second half, which they were not mined from. The tolerance is a product decision kept in `configs/stream.yml`.
