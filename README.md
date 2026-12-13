# AgentPay — Agentic Commerce Platform (Demo)

[![FastAPI](https://img.shields.io/badge/FastAPI-0.116+-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-15.5-black?style=flat-square&logo=next.js)](https://nextjs.org)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-blueviolet?style=flat-square)](https://github.com/langchain-ai/langgraph)
[![Razorpay](https://img.shields.io/badge/Payments-Razorpay%20Test%20Mode-0C2340?style=flat-square&logo=razorpay)](https://razorpay.com)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?style=flat-square&logo=python)](https://python.org)
[![Node](https://img.shields.io/badge/Node.js-26.x-339933?style=flat-square&logo=node.js)](https://nodejs.org)
[![Tests](https://img.shields.io/badge/Pytest-159%20Passing%20(80%25%20cov)-success?style=flat-square)](https://pytest.org)
[![Security](https://img.shields.io/badge/Security-HMAC%20%7C%20Tenant%20Isolated-blue?style=flat-square)](docs/security.md)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

> **Built for Razorpay AI Buildathon 2026 — Track 1: AI Growth & Agentic Commerce**

An autonomous AI shopping agent must **never** be trusted to decide whose account, cart, order, or budget it operates on. **AgentPay** separates natural-language shopping reasoning from transactional authorization: a LangGraph agent handles product discovery, comparison, and tool routing, while a deterministic FastAPI backend enforces HMAC-signed session tokens, server-side identity injection, cross-customer isolation (`403 Forbidden`), Razorpay test-mode payment binding, webhook signature verification, spending caps, and file-locked inventory mutations.

---

## Capabilities & Implementation Status

| Capability | Architecture & Implementation | Status |
| :--- | :--- | :---: |
| **LangGraph Shopping Agent** | Cyclic `StateGraph` (`BuyerAgentState`) with Groq (`openai/gpt-oss-120b` default via `GROQ_MODEL`) and deterministic `MockBuyerModel` fallback | Implemented |
| **Demo Persona Switcher & Login** | Pre-seeded personas in `data/customers.json` validated at `POST /auth/session` and `/auth/token` (with per-IP in-memory rate limiting); issues HMAC-SHA256 session tokens | Demo only |
| **Trusted Identity Injection** | `_inject_trusted_tool_arguments()` overwrites LLM-supplied `customer_id` and `cart_id` with verified server session state | Implemented |
| **Cross-Customer Isolation** | Route and service ownership checks enforce `resource.customer_id == verified_customer_id`, returning `403 Forbidden` on mismatch | Implemented |
| **Transaction Spending Limits** | Configurable demo caps (`MAX_TRANSACTION_INR=80000` per transaction, `DAILY_SPEND_LIMIT_INR=200000` daily UTC budget) enforced in checkout & confirmation | Demo only |
| **Human Confirmation Gates** | `POST /api/v1/cart/{cart_id}/confirm` binds a SHA-256 cart hash to an expiring `OrderConfirmation` record | Implemented |
| **Server-Authoritative Inventory UI** | Stock-aware product badges backed by `data/products.json` (`113` products across `19` categories) | Implemented |
| **Razorpay Test-Mode Binding** | `PaymentOrder` binds `razorpay_order_id` to `(cart_id, customer_id, amount_paise)` and verifies HMAC-SHA256 payment signatures; includes `mock_upi` / `mock_card` test methods | Demo only |
| **Fail-Closed Webhooks & Dedupe** | `POST /api/v1/webhooks/razorpay` requires `WEBHOOK_SECRET` (rejects when unconfigured), verifies `X-Razorpay-Signature` with `hmac.compare_digest`, and deduplicates via `WebhookEvent` | Implemented |
| **Single-Host File-Locked Inventory** | Atomic lockfile creation (`O_CREAT \| O_EXCL`) on `data/products.json.lock` with Windows `WinError 32` retry, PID liveness checks, and atomic `os.replace` | Implemented |
| **Automated Test Coverage** | **159 passing** offline pytest tests (`2` `live_groq` tests deselected by default), **80% statement coverage** of `backend/app` via `pytest-cov` | Implemented |

---

## End-to-End System Architecture

```mermaid
flowchart TD
    subgraph Client["Frontend Layer (Next.js 15.5 / TypeScript)"]
        U["Buyer / Shopper"] --> UI["AI Buyer Workspace (/buyer)"]
        UI --> CART_UI["Persistent Cart (/cart)"]
        UI --> TRACK_UI["Order Tracking (/tracking/[id])"]
        SWITCHER["Demo Persona Switcher<br/>(c_demo_001 / c_demo_002)"] -->|"POST /auth/session"| AUTH_STORE["Session Token Storage"]
    end

    subgraph SecurityPerimeter["Trusted Backend Security Perimeter (FastAPI)"]
        AUTH_MW["HMAC-SHA256 Session Dependency<br/>get_authenticated_customer_id()"]
        SPEND_GATE["Spending Limit & Confirmation Gate<br/>₹80,000 Cap / Cart-Hash Token"]
        IDENTITY_INJECT["_inject_trusted_tool_arguments<br/>Overwrite customer_id & cart_id"]
    end

    subgraph AgenticCore["Agentic Core (LangGraph)"]
        AGENT["LangGraph Buyer Agent"]
        TOOLS["Catalog, Cart & Payment Tool Registry"]
    end

    subgraph Services["Domain Services & Persistence (Single Host)"]
        CATALOG["Catalog Service<br/>113 Products · 19 Categories"]
        CART_SVC["Cart Service (SQLite)"]
        RZP_SVC["Razorpay Service (Test Mode)<br/>PaymentOrder Intent Binding"]
        LOCK["Atomic File Lock<br/>products.json.lock"]
        WEBHOOK["Webhook Service<br/>Fail-Closed HMAC + Event Dedupe"]
    end

    UI -->|"Bearer HMAC Token"| AUTH_MW
    CART_UI -->|"Bearer HMAC Token"| AUTH_MW
    AUTH_MW --> SPEND_GATE
    SPEND_GATE --> IDENTITY_INJECT
    IDENTITY_INJECT --> AGENT
    AGENT <--> TOOLS
    TOOLS --> CATALOG
    TOOLS --> CART_SVC
    TOOLS --> RZP_SVC
    RZP_SVC -->|"Paise Amount Binding"| RZP_API["Razorpay API (Test Mode)"]
    RZP_API -->|"X-Razorpay-Signature"| WEBHOOK
    WEBHOOK --> LOCK
    CART_SVC --> LOCK
    LOCK --> PRODUCTS_JSON[("data/products.json<br/>Inventory")]
    CART_SVC --> SQLITE_DB[("agentpay.db<br/>Orders, Carts & Webhooks")]
```

---

## Threat Model & Limitations

This repository is a demonstration application. Keep the following design boundaries and limitations in mind:

1. **Demo Persona Selection (Not Real Authentication):** Customers in `data/customers.json` (`c_demo_001`, `c_demo_002`) are demo personas selected from a UI switcher. `POST /api/v1/auth/session` and `POST /api/v1/auth/token` verify that `customer_id` exists in `data/customers.json` (returning `401` otherwise) and issue an HMAC-SHA256 session token, but there are **no passwords and no external identity provider (IdP)**. The token proves which demo persona was selected and is what the backend uses to authorize every action.
2. **Razorpay Test Mode Only:** All Razorpay flows run in test mode (`RAZORPAY_MODE=test`), with a sandbox fallback when API keys are absent plus `mock_upi` and `mock_card` methods for local testing. Live money movement is not supported.
3. **Single-Host Persistence & File Locks:** Relational state uses SQLite (`agentpay.db`) by default, and inventory state lives in `data/products.json` guarded by local filesystem lockfiles (`data/products.json.lock`). Cross-process file locking works on a single host only and does not coordinate across multiple machines or shared network mounts.
4. **Demo Spending Constants:** The ₹80,000 per-transaction limit (`MAX_TRANSACTION_INR`) and ₹200,000 daily UTC spend limit (`DAILY_SPEND_LIMIT_INR`) are demo defaults configured via environment variables rather than per-account underwriting or bank-enforced limits.
5. **LLM Provider & Fallback:** `_build_model()` supports Groq (`LLM_PROVIDER=groq`, using `GROQ_MODEL`, defaulting to `openai/gpt-oss-120b`) and falls back to the rule-based `MockBuyerModel` for offline testing or when another provider is configured.
6. **In-Memory Rate Limiter:** The per-IP sliding-window limiter on `POST /auth/session` and `POST /auth/token` (`20` requests per `60` seconds per client IP) stores counters in process memory. It is single-instance only and resets on process restart.
7. **Secret Hygiene:** In `development` or `test` environments (`ENVIRONMENT` / `APP_ENV`), an unset `SESSION_SECRET` generates an ephemeral per-process secret (logging a warning that tokens will not survive restart). In any other environment, startup fails if `SESSION_SECRET` is missing, shorter than 32 characters, or matches the legacy default. `WEBHOOK_SECRET` has no fallback: `verify_webhook_signature` fails closed (`False`) and logs a warning whenever `WEBHOOK_SECRET` is unset.

---

## The Security Boundary: LLM Output != Trusted Identity

AgentPay treats the LLM as an untrusted reasoning layer:

```text
Untrusted LLM Output (Emits Tool Call):
{
  "customer_id": "c_demo_002",
  "cart_id": "cart_victim_456",
  "product_id": "ur_shoe_001"
}

             |
             v
[ BOUNDARY 1: Token-Derived Persona Identity ]
get_authenticated_customer_id() verifies HMAC-SHA256 token -> "c_demo_001"

             |
             v
[ BOUNDARY 2: Trusted Argument Injection ]
_inject_trusted_tool_arguments() overwrites caller arguments:
customer_id = "c_demo_001", cart_id = state.cart_id

             |
             v
[ BOUNDARY 3: Service-Level Tenant Ownership ]
Resource.customer_id == "c_demo_001"  -->  HTTP 403 Forbidden on mismatch

             |
             v
[ BOUNDARY 4: Spending Cap, Confirmation Hash & Payment Binding ]
Cart total <= ₹80,000 & daily spend <= ₹200,000;
PaymentOrder binds razorpay_order_id -> (cart_id, customer_id, amount_paise)
```

---

## Security Controls & Test Coverage Mapping

Every security claim above maps directly to automated tests in `backend/tests/` (measured at **80% statement coverage** across `backend/app` with `pytest-cov`):

| Security Control | What Is Enforced | Covered By Test File(s) |
| :--- | :--- | :--- |
| **Identity Injection** | `_inject_trusted_tool_arguments()` overwrites LLM-supplied `customer_id`/`cart_id`; API routes ignore body `customer_id` | [test_isolation_adversarial.py](backend/tests/test_isolation_adversarial.py), [test_security_hardening.py](backend/tests/test_security_hardening.py) |
| **403 Cross-Customer Isolation** | Accessing, mutating, checking out, cancelling, tracking, or returning another customer's cart/order returns `403 Forbidden` | [test_isolation.py](backend/tests/test_isolation.py), [test_isolation_adversarial.py](backend/tests/test_isolation_adversarial.py), [test_security_hardening.py](backend/tests/test_security_hardening.py), [test_checkout_api.py](backend/tests/test_checkout_api.py) |
| **Signature Checks** | HMAC-SHA256 verification on session tokens, Razorpay payment callbacks, and webhooks (`WEBHOOK_SECRET`, fail-closed when unset) | [test_razorpay.py](backend/tests/test_razorpay.py), [test_checkout_api.py](backend/tests/test_checkout_api.py), [test_security_hardening.py](backend/tests/test_security_hardening.py), [test_config_security.py](backend/tests/test_config_security.py) |
| **Amount & Cart Binding Checks** | Server recalculates prices/discounts (`client` overrides ignored); `PaymentOrder` rejects cart substitution and amount mismatches; spending limits enforced | [test_security_hardening.py](backend/tests/test_security_hardening.py), [test_cart_api.py](backend/tests/test_cart_api.py) |
| **Webhook Deduplication** | `WebhookEvent.event_id` unique constraint prevents duplicate webhook state transitions on replay | [test_security_hardening.py](backend/tests/test_security_hardening.py) |
| **File-Locked Inventory** | Atomic `O_CREAT \| O_EXCL` lock on `data/products.json.lock`, concurrent multi-thread/multi-process decrements, stale dead-PID lock recovery, and rollback | [test_inventory_concurrency.py](backend/tests/test_inventory_concurrency.py) |
| **Persona Validation, Rate Limit & Secret Config** | Unknown `customer_id` rejected with `401`, per-IP rate limit returns `429`, missing/short/legacy `SESSION_SECRET` refuses startup outside dev/test | [test_auth_api.py](backend/tests/test_auth_api.py), [test_config_security.py](backend/tests/test_config_security.py) |

### Full Offline Backend Suite (`pytest -m "not live_groq" --cov=app`)

- **CI (`backend` job):** 159 offline tests run on every push and pull request.
- **CI (`live-groq` job):** 2 live Groq integration tests run on pushes to `main` when the `GROQ_API_KEY` repository secret is configured (and skip cleanly if empty, such as on forks).
- **Locally:** run `pytest -m live_groq` with `GROQ_API_KEY` loaded from `backend/.env` (for example in PowerShell: `Get-Content .env | ForEach-Object { if ($_ -match '^GROQ_API_KEY=(.+)$') { $env:GROQ_API_KEY = $Matches[1].Trim().Trim('"') } }; pytest -m live_groq`).

| Test Module | Scope | Test Count |
| :--- | :--- | :---: |
| `test_cart_api.py` | Cart CRUD, pricing/offer rules, inventory & merchant checks | 21 |
| `test_security_hardening.py` | Session tokens, 403 isolation, payment binding, webhooks, limits, confirmations | 20 |
| `test_agent_api.py` | Agent chat API, session endpoints, Groq retry behavior | 15 |
| `test_checkout_api.py` | Checkout validation, idempotency, Razorpay verification flow | 12 |
| `test_inventory_concurrency.py` | Thread & multiprocess locking, dead-PID recovery, rollbacks | 11 |
| `test_catalog_api.py` | Catalog search, filters, categories, product details | 10 |
| `test_agent_session_service.py` | Agent session & message persistence | 9 |
| `test_razorpay.py` | Order creation, sandbox fallback, payment & webhook signatures | 8 |
| `test_auth_api.py` | Demo persona validation (`200`/`401`) and per-IP rate limiting (`429`) | 7 |
| `test_config_security.py` | `SESSION_SECRET` startup validation & fail-closed webhook endpoint | 6 |
| `test_model_provider.py` | Groq tool/message conversion and argument parsing | 6 |
| `test_tool_registry.py` | Buyer tool schema definitions | 6 |
| `test_isolation_adversarial.py` | Cross-tenant API, tool, and `_inject_trusted_tool_arguments` tests | 5 |
| `test_cross_sell.py` | Complementary & upsell recommendations | 4 |
| `test_generalization.py` | Multi-category natural-language queries | 4 |
| `test_tracking_api.py` | Order tracking, status advancement, cancellation, returns | 4 |
| `test_buyer_graph.py` | End-to-end LangGraph buyer flow | 3 |
| `test_buyer_tools.py` | Catalog & cart tool unit tests | 3 |
| `test_buyer_model.py` | `MockBuyerModel` response behavior | 2 |
| `test_disambiguation.py` | Multi-item clarification behavior | 1 |
| `test_isolation.py` | Cross-customer order/tracking/cancel/return isolation | 1 |
| `test_merchant.py` | Merchant validation and mismatch checks | 1 |
| **Total (offline suite)** | **159 passed (`2` `live_groq` tests deselected), 80% coverage of `app/`** | **159** |

---

## Quick Start Guide

### Prerequisites
- **Python 3.11+** (CI runs Python 3.12)
- **Node.js 26.x** / npm (see [frontend/.nvmrc](frontend/.nvmrc))

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

cp .env.example .env
# Edit .env to set SESSION_SECRET, WEBHOOK_SECRET, and optionally GROQ_API_KEY / Razorpay test keys
uvicorn app.main:app --reload --port 8000
```

Verify backend health: `http://127.0.0.1:8000/api/v1/health`

### 2. Frontend Setup

```powershell
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open application: `http://localhost:3000/buyer`

### 3. Useful Utility & Verification Commands

Run from `backend/`:

```powershell
# Lint & backend test suite with coverage (offline)
ruff check .
pytest -m "not live_groq" --cov=app --cov-report=term-missing

# Multi-process file lock stress test
python -m scripts.mp_lock_stress
# or: PYTHONPATH=. python scripts/mp_lock_stress.py

# Restore data/products.json from baseline data/products.seed.json
python scripts/reset_demo.py
```

Run from `frontend/`:

```powershell
npm run lint
npm run build
```

---

## Interactive Demo Walkthrough

1. **AI Buyer Chat (`/buyer`):**
   - Ask `"Find road running shoes under ₹5,000 with high ratings"`.
   - The agent queries `data/products.json` and renders product cards with live inventory badges (`In stock · X available`).
2. **Multi-Attribute Comparison:**
   - Ask `"Compare the first two shoes"` to generate a structured comparison.
3. **Cart Persistence & Review (`/cart`):**
   - Add items via chat or product cards; totals, rule-based offers (`data/offers.json`), and shipping thresholds persist in SQLite.
4. **Checkout (Razorpay Test Mode or Mock Methods):**
   - Click **Proceed to Checkout** and choose **Razorpay (Test Mode)** (or `mock_upi` / `mock_card` offline).
   - Completing checkout creates an order in `agentpay.db` and atomically decrements inventory in `data/products.json` under `data/products.json.lock`.
5. **Order Fulfillment & Tracking (`/tracking/[orderId]`):**
   - View the shipment timeline, advance simulated status, cancel eligible orders, or submit a return request.
6. **Verify Persona Isolation (`403 Forbidden`):**
   - Switch from **Customer A** (`c_demo_001`) to **Customer B** (`c_demo_002`) using the navbar **Demo Customer** switcher.
   - Navigating to Customer A's order or cart URL returns `403 Forbidden`.
7. **Reset Demo Inventory:**
   - Run `python scripts/reset_demo.py` from `backend/` to restore `data/products.json` from `data/products.seed.json`.

---

## Environment Variables

Generate strong random secrets for `SESSION_SECRET` and `WEBHOOK_SECRET`:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Backend (`backend/.env`)

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `ENVIRONMENT` / `APP_ENV` | `development` | Runtime environment (`development`, `test`, `production`). `ENVIRONMENT` takes precedence if set. |
| `APP_NAME` | `AgentPay Backend` | FastAPI service title. |
| `LOG_LEVEL` | `INFO` | Python logging level. |
| `API_V1_PREFIX` | `/api/v1` | API route prefix. |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | Comma-separated allowed CORS origins. |
| `DATABASE_URL` | `sqlite:///./agentpay.db` | SQLAlchemy database connection URL. |
| `LLM_PROVIDER` | `mock` (`groq` in `.env.example`) | `groq` uses `GroqBuyerModel`; any other value falls back to `MockBuyerModel`. |
| `GROQ_API_KEY` | `""` | Groq API key (required when `LLM_PROVIDER=groq`). |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model identifier used by `GroqBuyerModel`. |
| `RAZORPAY_MODE` | `test` | Razorpay mode label (test mode only). |
| `RAZORPAY_KEY_ID` | `""` | Razorpay test key ID; sandbox fallback is used when unset. |
| `RAZORPAY_KEY_SECRET` | `""` | Razorpay test key secret for order creation & payment signature checks. |
| `SESSION_SECRET` | *(unset in dev/test)* | HMAC-SHA256 key for session tokens. Generates ephemeral per-process secret in `development`/`test` with warning; required (`>= 32` chars, non-legacy) in all other environments. |
| `WEBHOOK_SECRET` | `""` | Must match the webhook secret in the Razorpay dashboard. `verify_webhook_signature()` fails closed (`False`) when unset. |
| `SESSION_EXPIRY_SECONDS` | `86400` | Session token TTL in seconds (24 hours). |
| `MAX_TRANSACTION_INR` | `80000` | Demo per-transaction limit in INR. |
| `DAILY_SPEND_LIMIT_INR` | `200000` | Demo daily UTC spend limit per customer in INR. |
| `CONFIRMATION_EXPIRY_SECONDS` | `900` | Human confirmation token TTL in seconds (15 minutes). |
| `SHIPPING_FREE_THRESHOLD_INR` | `5000` | Subtotal threshold for free shipping. |
| `SHIPPING_FLAT_RATE_INR` | `150` | Flat shipping fee below threshold. |

### Frontend (`frontend/.env.local`)

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | Backend API base URL consumed by frontend `fetch` calls. |

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE).
