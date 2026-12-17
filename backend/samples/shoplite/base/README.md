# ShopLite

A small e-commerce system used as the DependenX demo. Four FastAPI services:

| Service | What it does | Talks to |
| --- | --- | --- |
| Order Service | Places customer orders | User Service (HTTP), Payment Service (HTTP), `customers` table |
| Payment Service | Processes payments | publishes `payment.completed` |
| Notification Service | Sends receipts by email and SMS | Payment Service (HTTP + event), `customers` table |
| User Service | Manages customer information | owns the `customers` table |

Each service has an OpenAPI contract (`openapi.yaml`) and a `dependenx.yaml` manifest.
The `customers` table is created by `services/user_service/db/migrations/`.
