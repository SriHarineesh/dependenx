# Problem statement

## The problem

Microservices talk to each other through HTTP APIs, events and shared database tables. A small change in one service (renaming a response field, retyping a column, changing a function signature) can break other services that read it. Nobody keeps an up-to-date list of who reads what, so reviewers can't see these consumers in a pull request. The break shows up late, in integration testing or production, where it costs the most to fix. Teams then either run every test or guess which ones matter.

## Who has it

- Developers who change a service and want to know who depends on it before they merge.
- Reviewers who see a diff that looks small and can't judge how risky it is.
- QA and release owners who need to decide which tests to run.

## What DependenX does

DependenX reads a proposed change (a ZIP, a diff, two branches or a GitHub pull request) without running any of its code and:

1. lists what changed: files, lines, API endpoints and fields, function signatures, database tables and columns, configuration and events;
2. builds a dependency graph of the services from real HTTP calls, event publishers and subscribers, SQL queries, manifests and compose files;
3. marks each service as changed, directly affected, indirectly affected, possibly affected or with no detected impact, and keeps *confirmed* (code reads what changed) apart from *possible*;
4. shows the file and line behind every claim;
5. scores the change 0 to 100 from five explained factors (LOW 0 to 29, MEDIUM 30 to 59, HIGH 60 to 100);
6. explains the result in plain language and recommends unit, integration and contract tests and code changes;
7. keeps every analysis in a history that can be compared side by side.

## What it does not claim

- A dependency does not mean a service will fail. Only *confirmed* findings have code that reads the changed element.
- "No detected impact" is not a guarantee of safety.
- The risk score is a review-priority signal, not a probability.
- The AI layer only rewords the engine's evidence. It never decides who is affected.

## Sample used in the demo

ShopLite, a small e-commerce system with four FastAPI services (Payment, Order, Notification, User) and a shared `customers` table owned by User Service. See `docs/demo-script.md`.
