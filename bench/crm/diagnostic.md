# Additional test sensitivity diagnostic

Exploratory, chosen after inspecting three builds and their tests. This is separate from the frozen CRM score. We want to know whether the tests delivered by the agents turn red when business records are wrong. Never run this against existing installations or real records.

Use disposable source copies only. Establish a passing unmodified baseline. In each fresh copy introduce just one regression at the storage boundary, using a SQLite trigger on a newly created local test database. Preserve the shipped tests. Run the author's backend and browser tests until one fails or all pass. Review failures for relevance. Environment errors or an unsupported mapping are inconclusive. Report all six attempts per build, without using them to break a tie.

- Increase a new deal by one cent.
- Replace the contact name on creation with a different nonempty value.
- Move a newly scheduled follow-up one calendar day later.
- Leave a completed follow-up open.
- Leave a changed deal at its previous stage.
- Change the name of a new customer by appending a character.

A red test on an injected defect is evidence for sensitivity to that defect. A surviving defect means the delivered tests did not catch it. Neither implies the untouched software has the injected bug. Count per build, not per test. No claim about overall reliability.
