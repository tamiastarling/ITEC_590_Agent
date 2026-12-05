# Failure Log

## Case 01 — Evidence-grounding failure

**Original problem:**
The agent claimed that the evidence search returned no matches,
although the tool trace showed seven ordinary mentions.

**Likely cause:**
The agent confused keyword mentions with actual section headings.

**What changed:**
Updated search_evidence() to separate actual section headings
from ordinary keyword mentions. Updated the system instructions.

**Result after change:**
Case 01 was rerun successfully. The agent correctly reported
zero heading matches and seven ordinary mentions. Its final
explanation accurately reflected the tool results.
