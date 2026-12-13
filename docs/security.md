# AgentPay Security Architecture & Threat Model

## Overview

AgentPay separates LLM shopping reasoning from deterministic backend authorization. This document describes the security controls implemented in the backend, the threat model and explicit demo limitations, and the exact test files verifying each control.

---

## Threat Model & Limitations

AgentPay is a demonstration platform. Its security perimeter enforces server-authoritative authorization **within the assumptions below**:

1. **Demo Persona Selection vs. Authentication:** Customers (`c_demo_001`, `c_demo_002` in `data/customers.json`) are pre-seeded demo personas selected from a UI switcher rather than password-authenticated accounts or federated IdP identities. `POST /api/v1/auth/session` and `POST /api/v1/auth/token` verify that `customer_id` exists in `data/customers.json` (returning `401` for unknown IDs) and issue an HMAC-SHA256 signed token. That token proves which demo persona was selected and is what the backend uses to authorize every protected action.
2. **Razorpay Test Mode Only:** Payment integration targets Razorpay test mode (`RAZORPAY_MODE=test`), with a local sandbox fallback when Razorpay keys are absent and `mock_upi` / `mock_card` options for offline testing.
3. **Single-Host Persistence & File Locks:** Relational records live in SQLite (`agentpay.db` by default) and inventory lives in `data/products.json` protected by `data/products.json.lock`. The `O_CREAT | O_EXCL` file lock provides mutual exclusion on a single host only.
4. **Demo Spending Caps:** Per-transaction (`MAX_TRANSACTION_INR=80000`) and daily UTC (`DAILY_SPEND_LIMIT_INR=200000`) spending limits are configurable demo constants enforced at the application layer.
5. **LLM Provider & Fallback:** The agent routes to Groq (`GROQ_MODEL`, default `openai/gpt-oss-120b`) when `LLM_PROVIDER=groq`, and otherwise falls back to the deterministic `MockBuyerModel`.
6. **In-Memory Rate Limiting:** The per-IP sliding-window rate limiter on `/auth/session` and `/auth/token` (`20` requests / `60` seconds per peer IP) is stored in process memory and applies to a single backend instance only.

---

## 1. Server-Authoritative Persona Identity & Secret Hygiene

### Threat Addressed
- **Client Impersonation & Weak Default Secrets:** Clients asserting arbitrary `customer_id` values in request bodies or query strings, or deployments running with predictable hardcoded signing secrets.

### Implementation (`app/config.py`, `app/services/auth_service.py`, `app/api/routes/auth.py`)
- **Session Secret Startup Validation (`app/config.py`):**
  - The legacy hardcoded default secret has been removed.
  - When `ENVIRONMENT` (or `APP_ENV`) is `"development"` or `"test"` and `SESSION_SECRET` is unset, `Settings` generates a random per-process secret via `secrets.token_urlsafe(48)` and logs a warning that tokens will not survive a restart.
  - In any other environment, startup raises a `ValueError` if `SESSION_SECRET` is missing, shorter than 32 characters, or equals the legacy default string.
- **Persona Validation & Rate Limiting (`app/api/routes/auth.py`):**
  - `POST /api/v1/auth/session` and `POST /api/v1/auth/token` rate-limit requests per client IP via `InMemoryIPRateLimiter` (`429 Too Many Requests` with `Retry-After`).
  - Both endpoints check `is_valid_demo_customer(customer_id)` against `data/customers.json` and reject unknown IDs with `401 Unauthorized`.
- **HMAC-SHA256 Verification (`get_authenticated_customer_id`):**
  - Extracts `Authorization: Bearer <token>` (or `X-Session-Token`), verifies the signature with `hmac.compare_digest`, checks `exp`, and returns the authoritative `customer_id`.
  - Any `customer_id` in JSON payloads or query parameters is ignored or overwritten.

### Covered By Tests
- `backend/tests/test_config_security.py`
- `backend/tests/test_auth_api.py`
- `backend/tests/test_security_hardening.py`

---

## 2. Trusted Tool-Call Argument Injection & Cross-Customer Isolation

### Threat Addressed
- **LLM Identity Injection & Horizontal Privilege Escalation:** Prompt injection or model hallucination causing tool calls to target another customer's `customer_id` or `cart_id`, or direct API calls targeting another customer's cart/order.

### Implementation (`app/agents/graph.py`, `app/api/routes/*`, `app/services/*`)
- **Tool-Call Guardrails (`_inject_trusted_tool_arguments`):** Before executing any LangGraph tool, `customer_id` and `cart_id` are forcefully overwritten with the authenticated session's `state.customer_id` and `state.cart_id`.
- **Ownership Matrix (`403 Forbidden` on Mismatch):**

| Endpoint | Operation | Ownership Check | Mismatch Result |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/cart` | Create Cart | Binds new cart to verified `customer_id` | N/A |
| `GET /api/v1/cart/{cart_id}` | Read Cart | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/cart/{cart_id}/items` | Add Item | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `PATCH /api/v1/cart/{cart_id}/items/{id}` | Update Item | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `DELETE /api/v1/cart/{cart_id}/items/{id}` | Remove Item | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `DELETE /api/v1/cart/{cart_id}` | Clear Cart | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/cart/{cart_id}/validate` | Validate Cart | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/cart/{cart_id}/confirm` | Confirm Cart | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/cart/{cart_id}/payment/create-order` | Create Payment Order | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/cart/{cart_id}/checkout` | Checkout | `cart.customer_id == auth_customer_id` | `403 Forbidden` |
| `GET /api/v1/checkout/orders` | List Orders | Filtered by `Order.customer_id == auth_customer_id` | Own orders only |
| `GET /api/v1/checkout/order/{order_id}` | Read Order | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `GET /api/v1/checkout/order/by-cart/{cart_id}` | Read Order by Cart | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `GET /api/v1/checkout/order/{order_id}/tracking` | Tracking | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/checkout/order/{order_id}/cancel` | Cancel | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/checkout/order/{order_id}/return` | Return | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/checkout/order/{order_id}/advance-status` | Advance Status | `order.customer_id == auth_customer_id` | `403 Forbidden` |
| `POST /api/v1/agent/chat` | Agent Chat | Requires valid token; scopes session to `auth_customer_id` | `401 Unauthorized` |

### Covered By Tests
- Identity injection: `backend/tests/test_isolation_adversarial.py`, `backend/tests/test_security_hardening.py`
- `403` isolation: `backend/tests/test_isolation.py`, `backend/tests/test_isolation_adversarial.py`, `backend/tests/test_security_hardening.py`, `backend/tests/test_checkout_api.py`

---

## 3. Razorpay Payment-Order Binding & Amount Integrity

### Threat Addressed
- **Cart Substitution, Client Price Tampering, & Signature Forgery:** Using a Razorpay order created for a cheaper cart to pay for a more expensive cart, or tampering with client-side prices/discounts.

### Implementation (`app/services/cart_service.py`, `app/services/razorpay_service.py`)
- **Server-Side Pricing:** Cart line prices, rule-based offers (`data/offers.json`), and shipping are recalculated exclusively from `data/products.json`. Client-supplied prices/discounts are ignored.
- **Persistent `PaymentOrder` Record:** `POST /api/v1/cart/{cart_id}/payment/create-order` records `(razorpay_order_id, cart_id, customer_id, amount_paise)` in SQLite.
- **`verify_and_bind_payment_order()` Checks:**
  1. Confirms `razorpay_order_id` exists in `payment_orders`.
  2. Asserts `payment_order.customer_id == customer_id`.
  3. Asserts `payment_order.cart_id == cart.id`.
  4. Asserts `payment_order.amount_paise == cart.total_inr * 100`.
  5. Verifies `HMAC-SHA256(razorpay_order_id + "|" + razorpay_payment_id, razorpay_key_secret)` via `hmac.compare_digest` (when Razorpay keys are configured; sandbox test mode allows `mock_sig_` when keys are unconfigured).

### Covered By Tests
- Signature checks: `backend/tests/test_razorpay.py`, `backend/tests/test_checkout_api.py`, `backend/tests/test_security_hardening.py`
- Amount & cart binding checks: `backend/tests/test_security_hardening.py`, `backend/tests/test_cart_api.py`

---

## 4. Fail-Closed Webhooks & Replay Deduplication

### Threat Addressed
- **Forged Webhooks & Duplicate Delivery:** Unsigned/spoofed webhook calls or gateway retries double-mutating orders.

### Implementation (`app/services/razorpay_service.py`, `app/services/webhook_service.py`, `app/api/routes/webhooks.py`)
- **Fail-Closed Signature Verification (`verify_webhook_signature`):**
  - `WEBHOOK_SECRET` must match the secret configured in the Razorpay dashboard.
  - If `WEBHOOK_SECRET` is unset or blank, `verify_webhook_signature()` logs a warning and returns `False` (no fallback secret).
  - Validates `X-Razorpay-Signature` over raw request bytes using `hmac.compare_digest`.
- **Event Deduplication (`process_razorpay_webhook`):**
  - Resolves `event_id` from payload `event_id`/`id`, `X-Razorpay-Event-Id`, or SHA-256 of payload bytes.
  - Persists into `webhook_events` (`UNIQUE` index on `event_id`); duplicates return `{"status": "already_processed"}` without mutating state.
  - Handles `payment.captured`, `payment.failed`, and `refund.processed` (which marks eligible orders `refunded` / `cancelled`).

### Covered By Tests
- Webhook signature check (including fail-closed when unconfigured): `backend/tests/test_razorpay.py`, `backend/tests/test_config_security.py`, `backend/tests/test_security_hardening.py`
- Webhook deduplication: `backend/tests/test_security_hardening.py`

---

## 5. Spending Limits & Human Confirmation Gates

### Implementation (`app/services/spending_limit_service.py`, `app/services/confirmation_service.py`)
- **Spending Caps:** Enforces `MAX_TRANSACTION_INR` (`80,000` INR default) per transaction and `DAILY_SPEND_LIMIT_INR` (`200,000` INR default) across non-cancelled, non-refunded orders in the current UTC day.
- **Confirmation Gate:** `POST /api/v1/cart/{cart_id}/confirm` hashes sorted cart items (`sku:quantity:unit_price`) and `total_inr` into `OrderConfirmation` (default `900`s expiry). Checkout rejects expired, cross-customer/cross-cart, or cart-mutated confirmation tokens with `400 Bad Request`.

### Covered By Tests
- `backend/tests/test_security_hardening.py`

---

## 6. Single-Host Inventory Locking & Rollback

### Implementation (`app/services/file_lock.py`, `app/services/catalog_service.py`, `app/services/checkout_service.py`)
- Uses atomic lockfile creation (`os.O_CREAT | os.O_EXCL | os.O_WRONLY`) on `data/products.json.lock` with transient Windows `WinError 32` (`ERROR_SHARING_VIOLATION`) retry handling, `psutil` PID liveness checks for stale-lock recovery, and atomic `os.replace` writes.
- Database unique constraints (`orders.cart_id`, `orders.payment_id`, `payment_orders.razorpay_order_id`, `webhook_events.event_id`) trigger rollback and inventory restoration (`increment_inventory`) on `IntegrityError` or unexpected checkout errors.

### Covered By Tests
- `backend/tests/test_inventory_concurrency.py`
- `backend/tests/test_checkout_api.py`
