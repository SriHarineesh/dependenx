# Demo script (about 4 minutes)

Start the app (`./start.sh` or `start.bat`) and open http://localhost:8000. The static demo file replays the same results without a backend.

## 1. Landing (20 s)

"Microservices break each other through renamed fields and columns, and nobody can see who reads what in a pull request. DependenX reads the change, maps the services and shows who may break, with the file and line." Press **Get started**.

## 2. Dashboard (20 s)

Point at the five numbers (services, changes detected, affected services, high-risk changes, analyses run) and the dependency overview coloured by risk.

## 3. Scenario 1: API field rename (90 s)

**02 Repository** → press `rename-payment-status.diff` under the drop zone.

- Score: **HIGH, 72**.
- **Change workspace**: the diff, the two renamed fields in Payment's OpenAPI, the changed `process_payment` signature.
- **Impact results**: Notification Service is *confirmed* (it reads `payment["payment_status"]` at `notification_service/app/main.py:17`). Order Service is only *possible*: it calls `POST /payments` but never reads the field. "A dependency is not a failure; we only say confirmed when code reads what changed."
- **Dependency graph**: red, orange, green by risk.
- **AI recommendations**: keep a deprecated alias, update Notification, and the exact tests to run.
- **Risk**: 30 breaking API + dependents + criticality + missing tests, each explained.

## 4. Scenario 2: safe change (20 s)

Press `add-transaction-description.diff`: **LOW, 2**. Consumers are still listed, now as *compatible*.

## 5. Scenario 3: database column rename (45 s)

Press `rename-customer-phone-column.diff`: **HIGH, 62**.

- The workspace shows the migration and the `customers` table before and after.
- Notification Service is *confirmed* (its SQL names `phone_number`). Order Service is *possible* because it uses `SELECT *`.

## 6. History and compare (25 s)

**04 History** → tick Scenario 1 and Scenario 3 → **Compare**: risk delta, what each service got, factor by factor. Reports download as PDF or JSON.

## Closing line

"It never runs your code, every claim has a file and line, and it says *may be affected*, never *safe*."

## Questions to expect

- *Is it AI deciding?* No. The engine is static analysis; the AI (optional Gemini) only rewords its evidence.
- *Other languages?* Contracts, manifests and SQL files work for any language; code-level call detection is Python today.
- *Is the score a probability?* No, it orders reviews.
