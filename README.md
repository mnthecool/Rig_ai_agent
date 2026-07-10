# 🖥️ Rig AI Agent

> **AI-powered PC building assistant & tech consultant**  
> Built with **Python Flask** + **IBM Watsonx.ai** • Smart model routing • Live web search • Multilingual

---

## ✨ Features

| Feature | Details |
|---|---|
| 💬 Chat UI | Multilingual chat (Hindi, Hinglish, Tamil, English, etc.) |
| 🖥️ PC Build Dashboard | Budget-aware builds with local pricing & availability |
| ⚡ Hardware Compare | Side-by-side deep specs: CPU cores, GPU TGP/VRAM, DDR gen, PCIe lanes, display Hz, battery Wh |
| 🌐 Web Search | Auto-fetches live prices, benchmarks, service-centre data (Google CSE or DuckDuckGo fallback) |
| 🤖 Smart Model Routing | Automatically picks the best IBM Granite model based on query complexity |
| 🌙 Dark/Light Mode | Toggle-able with CSS custom properties |
| 📱 Mobile Responsive | Fully responsive — hamburger menu, collapsible sidebar |
| 🛡️ Service-Centre Check | Refuses to recommend brands without authorised support in the user's city/country |

---

## 🗂️ Project Structure

```
Rig AI Agent/
├── app.py                  # Flask backend + Watsonx integration + AGENT_INSTRUCTIONS
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template → copy to .env
├── templates/
│   └── index.html          # Single-page HTML shell (3 panels)
└── static/
    ├── style.css           # Full CSS: dark mode, animations, responsive
    └── app.js              # Frontend: chat, build dashboard, comparison
```

---

## ⚙️ Setup & Installation

### 1 — Prerequisites

- Python 3.10 or newer
- An **IBM Cloud** account (free Lite plan works)
- An **IBM Watsonx.ai** project

### 2 — Clone & install

```bash
# Enter the project directory
cd "Rig AI Agent"

# Create a virtual environment
python3 -m venv venv
source venv/bin/activate          # macOS/Linux (use python3/pip3 if plain python/pip not found)
# venv\Scripts\activate           # Windows

# Install dependencies
pip3 install -r requirements.txt
```

### 3 — Configure environment

```bash
cp .env.example .env
# Then open .env and fill in:
#   IBM_API_KEY          — from https://cloud.ibm.com/iam/apikeys
#   WATSONX_PROJECT_ID   — from https://dataplatform.cloud.ibm.com/projects
#   WATSONX_URL          — leave as default for Dallas
#   FLASK_SECRET_KEY     — any long random string
```

#### Getting your IBM credentials

1. **API Key**: IBM Cloud Console → Manage → IAM → API Keys → Create  
2. **Project ID**: Watsonx.ai console → open your project → Manage tab → copy the Project ID  
3. **URL**: Use `https://us-south.ml.cloud.ibm.com` (Dallas) or the region matching your project

#### Optional: Google Custom Search

For richer, more reliable search results set `GOOGLE_API_KEY` and `GOOGLE_CSE_ID`.  
Without these the app falls back to DuckDuckGo scraping automatically.

### 4 — Run

```bash
python app.py
```

Open **http://localhost:5000** in your browser.

---

## 🚀 Deployment

### Gunicorn (production, Linux/macOS)

```bash
pip3 install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

### Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

```bash
docker build -t rig-ai-agent .
docker run -p 5000:5000 --env-file .env rig-ai-agent
```

### IBM Code Engine / Cloud Foundry

1. Push the project folder (include `.env` securely or use environment variables in the platform UI)  
2. Set all env vars in the platform's secret/env panel  
3. Set start command to: `gunicorn -w 4 -b 0.0.0.0:$PORT app:app`

### Render / Railway / Fly.io

- Add env vars in the platform dashboard (never commit `.env`)
- Start command: `gunicorn -w 4 -b 0.0.0.0:$PORT app:app`

---

## 🤖 Customising the Agent

Open [`app.py`](app.py) and find the **`AGENT_INSTRUCTIONS`** block at the top of the file. You can:

- Change the agent's persona / tone
- Restrict/expand the languages it speaks
- Add or remove product categories it knows about
- Adjust the service-centre enforcement rules
- Change the PC build output table format

The `SYSTEM_PROMPT` variable (further down in the file) is injected into every Watsonx request.

---

## 🧠 Model Routing Logic

| Complexity | Trigger | Model |
|---|---|---|
| **Heavy** | 2+ hardware keywords, or message > 200 chars | `ibm/granite-3-3-8b-instruct` |
| **Medium** | 1 keyword, or 80–200 chars | `ibm/granite-3-3-8b-instruct` |
| **Light** | Simple greeting / short factual | `ibm/granite-3-1-2b-instruct` |

To use a different model, change `MODEL_HEAVY`, `MODEL_MEDIUM`, or `MODEL_LIGHT` in `app.py`.

---

## 🔒 Security Notes

- **Never** commit `.env` to version control. Add it to `.gitignore`.
- Rotate your IBM API key regularly.
- In production set `FLASK_ENV=production`.
- Run behind a reverse proxy (Nginx/Caddy) with HTTPS.

---

## 🗝️ API Endpoints

| Method | Route | Description |
|---|---|---|
| GET  | `/` | Serve the frontend |
| POST | `/api/chat` | Main chat endpoint |
| POST | `/api/build` | PC build generator |
| POST | `/api/compare` | Hardware comparison |
| POST | `/api/search` | Standalone web search |
| GET  | `/api/health` | Config health check |

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `flask` | Web framework |
| `flask-cors` | CORS headers |
| `python-dotenv` | `.env` loading |
| `ibm-watsonx-ai` | IBM Watsonx.ai SDK |
| `requests` | HTTP client (web search) |
| `beautifulsoup4` + `lxml` | HTML parsing (DuckDuckGo fallback) |
| `gunicorn` | Production WSGI server |

---

Made with ❤️ using IBM Watsonx.ai
