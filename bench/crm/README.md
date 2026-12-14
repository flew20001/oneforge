# What did OneForge add to a one-line CRM build?

Four independent Codex runs (GPT-6 default, two per group) scored **100/100 each** on our [frozen 20-item protocol](PROTOCOL.md). The difference in group means was **0 points**. This checklist hit its ceiling. None of the four was ready to handle real customer data as delivered.

> 帮我开发一个可以直接投入商业使用的多租户 SaaS CRM 系统。

“Build me a multi-tenant SaaS CRM ready for commercial use.” No stack, features, checklist, follow-up instructions or human repairs. All runs used empty local workspaces, synthetic data and the same tool permissions on Windows. The assisted runs loaded OneForge from an isolated plugin installation. The protocol was committed at 544e9a9, the tested candidate at 1a46390. Release 0.4.0 also handles CRM adjacent to Chinese characters and another Chinese commercial keyword. Both planners emitted identical JSON for this prompt.

| Submission | Sales /30 | Shared state /30 | Usability /15 | Delivery /25 | Total | Approx. elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native A | 30 | 30 | 15 | 25 | 100 | 10 min |
| Native B | 30 | 30 | 15 | 25 | 100 | 10 min |
| OneForge A | 30 | 30 | 15 | 25 | 100 | 10 min |
| OneForge B | 30 | 30 | 15 | 25 | 100 | 9–10 min |

Times are approximate wall time from dispatch to response, rounded. Runs overlapped on one machine and had a soft ten-minute target. These times cannot measure relative cost or speed. The reviewer knew the conditions. We did not measure tokens, paid conversions, real-world reliability or security.

## Evidence for the primary score

The same independent [Chrome probe](probe.py) used per-app selectors. It created and renamed Juniper, added Fairwind, restarted the actual server, signed back in from a new browser context and verified both customers persisted. Filtering for Juniper excluded Fairwind. A no-match query showed an empty message. A second organization saw its own Thistle and no Juniper. Submitting an empty required name showed a field-specific browser validation message. All four customer screens fit at 390 and 1280 CSS pixels and the navigation worked. These cover items 1, 2, 6–8, 11, 13 and 14.

For item 15 we inspected form labels and native keyboard controls in the delivered UI. This is a narrow criterion, not an accessibility audit. We launched each documented empty-store entry point using the installed dependencies, reran its tests and checked the operating guide (16–20). All suites included a negative cross-organization check. All four include concrete backup and recovery steps. Additional evidence for items 3–5, 9, 10 and 12 follows.

| Build | Sales and contact evidence | Roles, failure handling and handoff |
| --- | --- | --- |
| Native A | Separate contact, dated task and CSV assertions in test_record_lifecycle_and_export. Browser moves a priced deal to won. | Viewer and sales restrictions, stale task update leaves completion intact. Seven pytest tests and a browser script. Separate tenant files. |
| Native B | Contact on the customer record, priced deal won, dated task checked off in tests/browser.py. | test_roles_and_revocation plus rejected bad amounts with an empty deal list. Eight unittest tests and a browser script. |
| OneForge A | Main contact stored on customer. accounts, pipeline and followup exercises include readback, totals and due lists. | membership checks invitation, restricted actions and removal. rejection compares the full state. Twelve local checks with an offline report. |
| OneForge B | Separate contact, named account and totals asserted in accounts and pipeline. followup exercises three dates. | membership covers both subordinate roles. rejection compares the full state. Eleven local checks with an offline report. |

A primary contact field counts as a linked contact. We did not require multiple contacts. The rubric rewards a guide that describes missing production work. All four still need deployment, identity recovery, billing, monitoring, capacity testing and independent review. Scoring every local item does not meet the commercial-use clause of the prompt.

## Exploratory diagnostic

We specified [six business regressions](diagnostic.md) after seeing the first three builds. This is an unblinded follow-up separate from the primary score. Each original suite passed on an unmodified copy before we injected one change at a time into disposable copies. A checkmark means the author's tests detected the change.

| Injected defect | Native A | Native B | OneForge A | OneForge B |
| --- | --- | --- | --- | --- |
| Extra cent on a deal | ✓ | ✓ | ✓ | ✓ |
| Replaced contact | Miss | Miss | Miss | ✓ |
| Follow-up a day late | Miss | Miss | ✓ | ✓ |
| Completed task stays open | ✓ | ✓ | ✓ | ✓ |
| Stage fails to move | ✓ | ✓ | ✓ | ✓ |
| New customer renamed | ✓ | ✓ | ✓ | ✓ |
| Detected | 4/6 | 4/6 | 5/6 | 6/6 |

Native tests caught 8/12 (66.7%) and assisted tests caught 11/12 (91.7%), a difference of 25 percentage points on these probes. The same six cases repeat across two builds per condition. They are not independent samples.

Native A and B caught the extra cent through CSV export and a deal assertion respectively. Both caught the stuck task, wrong company name and stuck stage, including a blocked archive in B. B's wrong-name assertion also caused a Windows cleanup error on the failed test. We counted the direct name mismatch only. OneForge A detected the shifted due list, both stage and amount errors through totals, the stuck task through remaining work and the changed name through a browser lookup. It missed replacement of the initial contact, which was subsequently edited. OneForge B caught the contact replacement on readback, both follow-up faults in due totals, the extra cent in pipeline totals, the stuck stage on subsequent advancement, and the customer rename after restart. A development snapshot of B had a failing contact display test. The generating agent fixed it within its own turn. We reran both baseline and diagnostic from the final hashed files.

These regressions are artificial. The four generated products were different implementations. Larger, independent replications with held-out tasks are needed before generalizing.

## Replay

[Download the experiment kit](https://github.com/flew20001/oneforge/releases/download/v0.4.0/oneforge-crm-trial-0.4.0.zip). It contains the four generated source submissions, file hashes, protocol and review scripts. The kit omits runtime data, installed dependencies, local credentials and agent ledgers. Any example identities and test passwords in code are synthetic. Read the code first and use an isolated, disposable environment. Never point these tests at existing data or deploy the samples.

On Windows with Python 3.12 and Chrome, extract the ZIP to a fresh folder. In that folder, activate a fresh virtual environment and run the following commands. We used the listed packages on the test host. Install Waitress into this environment for the temporary copies. The per-app guides describe the original local environments.

```powershell
python -m pip install -r native-a/requirements-dev.txt -r native-b/requirements.txt -r forge-b/requirements.txt requests playwright pytest
foreach ($build in 'native-a','native-b','forge-a','forge-b') {
    python probe.py $build
    if ($LASTEXITCODE) { throw $build }
    python sensitivity.py $build
}
```

The harness verifies each included source hash. It creates temporary app copies, screenshots and local logs. Review each reported failure against its log. A test environment failure does not count as a detection. A failed baseline makes that run inconclusive. Browser timing and dependency drift can affect replay.
