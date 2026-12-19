# Demo script (about 4 minutes)

Start the app (`./start.sh` or `start.bat`) and open http://localhost:8000. The static demo file replays the same results without a backend.

## 1. Landing (20 s)

"Microservices break each other through renamed fields and columns, and nobody can see who reads what in a pull request. DependenX reads the change, maps the services and shows who may break, with the file and line." Press **Get started**.

## 2. Dashboard (20 s)

Point at the five numbers (services, changes detected, affected services, high-risk changes, analyses run) and the dependency overview coloured by risk.

## 3. Scenario 1: gRPC field rename in real Google code (90 s)

"This is Google's open-source Online Boutique: 11 real services in five languages." **02 Repository** → press `rename-product-price.diff`.

- Score: **HIGH, 80**.
- **Change workspace**: one line in `protos/demo.proto`, `Money price_usd = 5` becomes `Money price = 5`.
- **Impact results**: Frontend is *confirmed* (`p.GetPriceUsd()` at `src/frontend/handlers.go:84`) and so is Checkout (`src/checkoutservice/main.go:355`). Recommendation Service calls the same catalog but never reads the price: *compatible*. "A dependency is not a failure; we only say confirmed when code uses what changed."
- **Dependency graph**: red, orange, green by risk; every edge came from a client constructor or a Kubernetes address.
- **AI recommendations**: add a new field number and deprecate the old one, update the two callers, and the tests to run.
- **Risk**: 30 breaking API + 20 dependents + 15 criticality + 15 missing tests, each explained.

## 4. Scenario 2: safe change (20 s)

Press `add-product-discount.diff`: **LOW, 2**. Adding field 7 is compatible.

## 5. Scenario 3: removed rpc (45 s)

Press `remove-empty-cart.diff`: **HIGH, 80**. Frontend (`src/frontend/rpc.go:63`) and Checkout (`src/checkoutservice/main.go:340`) call `EmptyCart`; both *confirmed*.

## 6. History and compare (25 s)

**04 History** → tick Scenario 1 and Scenario 3 → **Compare**: risk delta, what each service got, factor by factor. Reports download as PDF or JSON.

## Closing line

"It never runs your code, every claim has a file and line, and it says *may be affected*, never *safe*."

## Questions to expect

- *Is it AI deciding?* No. The engine is static analysis; the AI (optional Gemini) only rewords its evidence.
- *Other languages?* Contracts, manifests and SQL files work for any language; code-level call detection is Python today.
- *Is the score a probability?* No, it orders reviews.
