# AgentPay — Backend Engineering Guide

FastAPI + LangGraph backend service for AgentPay, a demo AI-native commerce platform built for the **Razorpay AI Buildathon 2026 (Track 1)**.

---

## 1. Backend Architecture

```mermaid
flowchart TD
    subgraph API_Routers["FastAPI Routers (/api/v1)"]
        AUTH_ROUTER["auth.py<br/>/auth/session, /auth/token, /auth/me"]
        AGENT_ROUTER["agent.py<br/>/agent/chat, /agent/sessions"]
        CART_ROUTER["cart.py<br/>/cart, /cart/{id}/items, /validate, /confirm"]
        CHECKOUT_ROUTER["checkout.py<br/>/cart/{id}/checkout, /order/{id}"]
        CATALOG_ROUTER["catalog.py<br/>/catalog/products, /categories"]
        WEBHOOK_ROUTER["webhooks.py<br/>/webhooks/razorpay"]
    end

    subgraph Agent_Core["Agentic Core (LangGraph)"]
        GRAPH["BuyerAgent Graph<br/>StateGraph(BuyerAgentState)"]
        INJECT["_inject_trusted_tool_arguments<br/>Trusted Identity Injection"]
        TOOLS["Tool Registry<br/>search_products, add_to_cart, checkout_cart, etc."]
    end

    subgraph Domain_Services["Domain Service Layer"]
        CATALOG_SVC["CatalogService<br/>113 products, search, inventory"]
        CART_SVC["CartService<br/>pricing, rule-based offers"]
        CHECKOUT_SVC["CheckoutService<br/>order creation, Razorpay binding"]
        TRACKING_SVC["TrackingService<br/>order timeline, returns, refunds"]
        WEBHOOK_SVC["WebhookService<br/>signature check, event dedupe"]
    end

    subgraph Security_Concur["Security and Concurrency Layer"]
        AUTHZ_CHK["Auth & Ownership Checks<br/>HMAC token + 403 isolation"]
        FILE_LOCK["file_lock.py<br/>Atomic O_CREAT | O_EXCL Lock"]
        HMAC_VERIFY["HMAC-SHA256<br/>hmac.compare_digest"]
    end

    subgraph Persistence["Storage Layer (Single Host)"]
        SQLITE[("SQLite Database<br/>SQLAlchemy 2.0 ORM")]
        JSON_DATA[("data/products.json<br/>data/offers.json<br/>data/customers.json")]
    end

    AUTH_ROUTER --> AUTHZ_CHK
    AGENT_ROUTER --> GRAPH
    GRAPH --> INJECT
    INJECT --> TOOLS
    TOOLS --> AUTHZ_CHK

    CART_ROUTER --> AUTHZ_CHK
    CHECKOUT_ROUTER --> AUTHZ_CHK
    CATALOG_ROUTER --> CATALOG_SVC
    WEBHOOK_ROUTER --> WEBHOOK_SVC

    AUTHZ_CHK --> CART_SVC
    AUTHZ_CHK --> CHECKOUT_SVC
    AUTHZ_CHK --> TRACKING_SVC

    CHECKOUT_SVC --> HMAC_VERIFY
    WEBHOOK_SVC --> HMAC_VERIFY
    CHECKOUT_SVC --> FILE_LOCK
    FILE_LOCK --> CATALOG_SVC
    CATALOG_SVC --> JSON_DATA

    CART_SVC --> SQLITE
    CHECKOUT_SVC --> SQLITE
    TRACKING_SVC --> SQLITE
    WEBHOOK_SVC --> SQLITE
```

---

## 2. Agent / LangGraph Flow

- **File Path:** `app/agents/graph.py`
- **State Schema:** `BuyerAgentState` (`app/agents/state.py`)
- **Model Selection (`app/api/routes/agent.py`):** Invokes `GroqBuyerModel` (`app/agents/model_provider.py`, defaulting to `openai/gpt-oss-120b` and configurable via `GROQ_MODEL`) when `LLM_PROVIDER=groq`, or falls back to the deterministic `MockBuyerModel` (`app/agents/model.py`).
- **Execution Loop:**
  1. `prepare_context`: Compacts historical tool outputs and prepares chat memory.
  2. `call_model`: Invokes the configured `GroqBuyerModel` or `MockBuyerModel`.
  3. `has_tool_calls`: Conditional edge checking if the model returned tool calls.
  4. `execute_tools`: Calls `_inject_trusted_tool_arguments()`, resolves contextual references, runs deterministic tool functions, compacts results, and loops back.
  5. `format_response`: Assembles final assistant text and persists session state.

---

## 3. Tool Architecture

- **File Paths:** `app/agents/tools.py`, `app/agents/tool_registry.py`, `app/tools/catalog_tools.py`, `app/tools/cart_tools.py`, `app/tools/payment_tools.py`
- **Tool Registry (`BUYER_TOOL_DEFINITIONS`):**
  - `search_products(query, category, min_price, max_price, min_rating, in_stock, sort_by, limit)`
  - `get_product(product_id)`
  - `compare_products(product_ids)`
  - `get_related_products(product_id)`
  - `get_cross_sell_recommendations(product_id)`
  - `create_cart(customer_id, merchant_id)`
  - `add_to_cart(cart_id, customer_id, product_id, quantity)`
  - `get_cart(cart_id, customer_id)`
  - `update_cart_item(cart_id, customer_id, product_id, quantity)`
  - `remove_from_cart(cart_id, customer_id, product_id)`
  - `validate_cart(cart_id, customer_id)`
  - `checkout_cart(cart_id, customer_id, payment_method)`
  - `get_order(order_id, cart_id, customer_id)`
  - `get_order_tracking(order_id, customer_id)`
  - `cancel_order(order_id, customer_id)`
  - `request_return(order_id, product_id, quantity, reason, customer_id)`

---

## 4. Trusted Argument Injection

- **File Path:** `app/agents/graph.py` (`_inject_trusted_tool_arguments`)
- **Mechanism:** Overwrites any model-supplied `customer_id` and `cart_id` with `state.customer_id` (from the verified HMAC session token) and `state.cart_id` before executing the tool function.

---

## 5. Domain Services

- **Auth Service (`app/services/auth_service.py`):** Validates demo personas against `data/customers.json` on `/auth/session` and `/auth/token`, applies a single-instance in-memory per-IP rate limiter, and issues/verifies HMAC-SHA256 session tokens.
- **Catalog Service (`app/services/catalog_service.py`):** Loads 113 products across 19 categories from `data/products.json`, supports multi-attribute filtering and full-text relevance scoring, and handles locked inventory mutations.
- **Cart Service (`app/services/cart_service.py`):** Handles cart lifecycle, line-item pricing snapshots, rule-based offer evaluation (`data/offers.json`), and shipping calculations.
- **Checkout & Spending Services (`app/services/checkout_service.py`, `app/services/spending_limit_service.py`, `app/services/confirmation_service.py`):** Enforce `MAX_TRANSACTION_INR` / `DAILY_SPEND_LIMIT_INR`, confirmation cart-hash validation, Razorpay `PaymentOrder` binding, atomic inventory decrement, and order persistence.
- **Tracking & Webhook Services (`app/services/tracking_service.py`, `app/services/webhook_service.py`):** Manage order timelines, cancellations, returns, and fail-closed idempotent Razorpay webhook handling.

---

## 6. Razorpay Service & Webhook Safety (Test Mode)

- **Integration (`app/services/razorpay_service.py`):** Uses `razorpay.Client` in test mode when `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are configured, with a local sandbox fallback when unset.
- **Payment Verification:** Validates `PaymentOrder` ownership (`customer_id`, `cart_id`, `amount_paise == cart.total_inr * 100`) and verifies `HMAC-SHA256(order_id + "|" + payment_id, key_secret)` using `hmac.compare_digest`.
- **Webhook Verification:** `verify_webhook_signature()` requires `WEBHOOK_SECRET` (matching the secret configured in the Razorpay dashboard) and fails closed (`False` + warning log) when `WEBHOOK_SECRET` is unset.

---

## 7. Inventory Locking & Concurrency

- **File Path:** `app/services/file_lock.py`
- **Mechanism:** Cross-process atomic lockfile creation via `os.O_CREAT | os.O_EXCL | os.O_WRONLY` on a single host.
- **Windows Safety:** Retries on transient `WinError 32` (`ERROR_SHARING_VIOLATION`) and checks PID liveness with `psutil.pid_exists(pid)` to recover stale locks.
- **Stress Test:** Run `scripts/mp_lock_stress.py` from `backend/`:
  ```powershell
  python -m scripts.mp_lock_stress
  # or: PYTHONPATH=. python scripts/mp_lock_stress.py
  ```

---

## 8. Testing, Linting & Demo Reset

Run from `backend/`:

```powershell
# Lint checks
.venv\Scripts\python -m ruff check .

# Offline test suite with coverage (159 passed, 2 live_groq deselected, 80% coverage of app/)
.venv\Scripts\python -m pytest -m "not live_groq" --cov=app --cov-report=term-missing

# Cross-customer isolation tests
.venv\Scripts\python -m pytest tests/test_isolation.py tests/test_isolation_adversarial.py -v

# Restore data/products.json from baseline data/products.seed.json
.venv\Scripts\python scripts/reset_demo.py
```

---

## 9. Running Locally

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

OpenAPI documentation: `http://127.0.0.1:8000/docs`
