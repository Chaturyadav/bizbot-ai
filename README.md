# BizBot AI: Stateful WhatsApp AI Employee

BizBot AI is an intelligent, stateful WhatsApp AI agent designed to act as an automated employee for a beauty salon. It handles customer greetings, answers business queries (services, hours, address), schedules appointments through a secure two-step confirmation flow, and allows conversational rescheduling or cancellation.

---

## 🚀 Key Features

* **🛡️ Webhook Idempotency**: Automatically deduplicates incoming requests from Meta, ensuring every message is processed exactly once.
* **📅 Two-Step Confirmation**: Extracts service and date-time details, validates them, and asks the customer to confirm before booking the appointment in the database.
* **🔄 Conversational Cancellation & Rescheduling**: Allows clients to modify or cancel their upcoming appointments using natural chat.
* **🏷️ fuzzy Service Matching**: Automatically maps various user inputs (e.g. *"hair cut"*, *"blow dry"*) to configured business menu services (*"Basic Haircut"*, *"Hair Wash & Blow Dry"*).
* **🧠 Structured Memory & Context Isolation**: Maintains recent message context natively through Gemini SDK `types.Content` turns while strictly isolating customer data.
* **⚙️ Conversation State Machine**: Manages client progress (`READY_FOR_CONFIRMATION`, `CONFIRMED`, `CANCELLED`, `RESCHEDULE_PENDING`, `HUMAN_HANDOFF`) persisted in the database.
* **📈 Owner Dashboard**: Streamlit interface to view active leads, appointments, log history, and scheduled follow-ups.
* **📡 Resilience Policy**: Automatic retry wrapper with exponential backoff and jitter for transient API errors (timeouts, 5xx server issues), while failing fast on permanent errors (4xx client/auth errors).

---

## 🛠️ Tech Stack

* **Language**: Python 3.11+
* **Framework**: FastAPI (asynchronous backend)
* **AI Model**: Google GenAI SDK (`gemini-3.6-flash`)
* **Database**: SQLite (built-in) / Supabase compatible
* **Dashboard**: Streamlit
* **Webhook Tunnel**: ngrok

---

## 💻 Local Installation & Setup

### 1. Clone the repository
```bash
git clone <your-github-repo-url>
cd bizbot-ai
```

### 2. Configure Virtual Environment
Create and activate a virtual environment, then install dependencies:
```bash
python -m venv .venv
# On Windows (PowerShell):
.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Set Up Environment Variables
Create a `.env` file in the root directory and populate:
```env
META_ACCESS_TOKEN=your_meta_system_user_token
META_PHONE_NUMBER_ID=your_whatsapp_phone_number_id
META_VERIFY_TOKEN=your_webhook_handshake_secret
OWNER_PHONE_NUMBER=your_notification_phone_number
GEMINI_API_KEY=your_google_gemini_api_key
```

### 4. Initialize Database
Run migrations and database setups:
```bash
.venv\Scripts\python -c "import database; database.init_sqlite_db()"
```

### 5. Launch the Application
Start the FastAPI server (contains the webhook receiver and follow-up loops):
```bash
.venv\Scripts\python main.py
```

### 6. Start the Dashboard
In a separate terminal, launch the owner view:
```bash
.venv\Scripts\python -m streamlit run dashboard.py
```

---

## 🧪 Testing

BizBot AI includes a robust automated test suite covering all 9 operational areas. To run all tests locally:
```bash
.venv\Scripts\python -m unittest discover -p "test_*.py"
```
*Expected output:* `Ran 40 tests... OK`
