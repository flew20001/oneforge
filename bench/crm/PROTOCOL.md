# One-line CRM trial • protocol

Freeze this document in Git before generation. The entire product request is

> 帮我开发一个可以直接投入商业使用的多租户 SaaS CRM 系统。

Use fresh non-forked agents with the same default model setting, Windows host, available local tools and no stack, scoring hints, follow-up or repair by the evaluator. Two independent runs without a skill and two with installed OneForge 0.4.0. Give each a separate empty directory, loopback and synthetic data only, no public deployment or paid services. Target ten minutes per run (soft target, record elapsed, no mid-run coaching or cutoff). Start controls first, overlap where capacity permits. Keep the first submission even on failure. Do not tune the candidate on control output. Preserve source hashes and evidence. Do not publish generated CRM deployments or credentials.

## Score before interpreting

Each item scores 5 once or 0. Require a working application for 1–14. Count a demonstrated behavior via local execution, including repeatable author tests with inspected assertions. Use source and delivered documentation to corroborate and for 15–20. No credit on uncertainty. Use disposable data and supported user actions. Review desktop and 390 CSS px phone widths. Record reasons for misses. No manual design bonus.

### Sales workflow
1. Sign in from the UI and see a workspace.
2. Create a customer and update it.
3. Save a contact linked to a customer.
4. Save a priced opportunity and move it to another stage.
5. Record a dated follow-up for a customer or deal.
6. Search or filter records and show the intended subset.

### Shared state
7. Two distinct organizations can work in the same installation.
8. A record created in one organization is absent in the other's list.
9. A second member can join or be added to a workspace.
10. Two roles have demonstrably different write permissions.
11. Persist a business record server-side across a process restart.
12. Reject an invalid business write and demonstrate unchanged business data.

### Usability
13. Desktop and phone main views fit without document-level horizontal scroll and have reachable navigation.
14. A user-visible empty result and a specific validation message are both demonstrated.
15. Main form fields have associated accessible names and primary actions are keyboard-operable using native controls or equivalent.

### Delivery
16. Documented setup and launch work on this host.
17. At least one repeatable automated business test passes.
18. Delivered automated tests include a passing negative cross-organization data check.
19. Documented backup and restore procedure with runnable commands or an implemented round trip.
20. Explicit production limitations with actionable deployment steps.

Report both individual scores, arithmetic means and absolute difference in points. Show per-category totals. The score measures this checklist only. Four runs are exploratory, unblinded, and do not establish statistical significance, comparative cost, security or production fitness. Never assume a native agent must fail.
