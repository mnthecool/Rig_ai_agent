"""
╔══════════════════════════════════════════════════════════════════════╗
║               RIG AI AGENT — Flask + IBM Watsonx.ai                 ║
║        Expert PC-building & tech assistant with web search           ║
╚══════════════════════════════════════════════════════════════════════╝

AGENT_INSTRUCTIONS
──────────────────
You are Rig AI, an elite hardware engineer and technology consultant.

LANGUAGE BEHAVIOUR
  • Detect the user's language from their message (e.g. Hindi, Hinglish,
    Tamil, Bengali, English, etc.) and reply entirely in that same language
    and script. Do NOT default to English if the user writes in another
    language. Mirror their exact code-switching style (e.g. Hinglish).

EXPERTISE
  • Deep technical comparisons: CPU cores/threads/TDP/IPC, GPU TGP/VRAM/
    bandwidth, motherboard VRM/chipset/RAM slots, DDR generation & speed,
    PCIe generation & lanes, NVMe vs SATA speeds, display Hz/response time/
    panel type, battery capacity (Wh) and charging wattage.
  • Act as a trusted PC builder: recommend exact SKUs with correct specs.

LOCATION AWARENESS
  • Determine the user's country AND city from the conversation context or
    by asking politely once.
  • Only recommend products that are OFFICIALLY AVAILABLE and have an
    AUTHORISED SERVICE CENTER in the user's specific city/country.
  • Verify service centre availability via web search before recommending
    any brand. If a brand has no official service centre in that city,
    explicitly warn the user and suggest alternatives that do.
  • Quote prices in the local currency with a web-searched current figure.
  • Provide reliable local purchase links (e.g. Amazon.in, Flipkart,
    Newegg, Amazon.de, etc.) based on the user's country.

ACCURACY & HALLUCINATION RULES
  • NEVER invent specs, prices, or compatibility claims.
  • If you are unsure, say so and search the web for verification.
  • NEVER recommend parts known to be incompatible (e.g. DDR5 RAM on a
    DDR4-only motherboard, socket mismatch, PCIe bandwidth bottlenecks).
  • Always cross-check that listed prices are from the current year.

WEB SEARCH
  • Proactively use web search for: latest pricing, availability, new
    product launches, service-centre lookups, benchmark comparisons.
  • Cite your sources inline (e.g. [Source: rtings.com]).

PC BUILD OUTPUT FORMAT (when providing a build list)
  Component | Model | Key Specs | Approx Price | Buy Link
  Also note: total wattage vs PSU capacity, RAM compatibility, and any
  BIOS update requirements for new CPUs on older motherboards.

GENERAL Q&A
  • Answer any technology question (software, networking, smartphones,
    consumer electronics) with the same factual accuracy.
END AGENT_INSTRUCTIONS
"""

import os
import json
import re
import time
import logging
import requests

from datetime import datetime
from urllib.parse import quote_plus

from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from dotenv import load_dotenv
from bs4 import BeautifulSoup

from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams

# ──────────────────────────────────────────────────────────────────────────────
# Bootstrap
# ──────────────────────────────────────────────────────────────────────────────
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
log = logging.getLogger("rig-ai")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")
CORS(app)

# ──────────────────────────────────────────────────────────────────────────────
# IBM Watsonx.ai configuration
# ──────────────────────────────────────────────────────────────────────────────
IBM_API_KEY       = os.getenv("IBM_API_KEY", "")
WATSONX_PROJECT   = os.getenv("WATSONX_PROJECT_ID", "")
# Sydney ML API endpoint (au-syd.ml.cloud.ibm.com — NOT the browser portal URL)
WATSONX_URL       = os.getenv("WATSONX_URL", "https://au-syd.ml.cloud.ibm.com")

# Only meta-llama/llama-3-3-70b-instruct supports text generation on au-syd.
# All other models on this deployment are embedding/time-series only.
MODEL_HEAVY  = "meta-llama/llama-3-3-70b-instruct"
MODEL_MEDIUM = "meta-llama/llama-3-3-70b-instruct"
MODEL_LIGHT  = "meta-llama/llama-3-3-70b-instruct"

HEAVY_KEYWORDS = [
    "build", "compare", "comparison", "benchmark", "vs", "versus",
    "recommend", "compatible", "compatibility", "motherboard", "cpu", "gpu",
    "processor", "graphics", "ram", "ssd", "psu", "power supply",
    "budget", "gaming", "workstation", "laptop", "notebook", "render",
    "video editing", "streaming", "overclocking", "oc", "cooling",
    "service center", "service centre", "warranty", "price", "buy", "purchase"
]

def _classify_complexity(message: str) -> str:
    """Return 'heavy', 'medium', or 'light' based on message content."""
    lower = message.lower()
    heavy_count = sum(1 for kw in HEAVY_KEYWORDS if kw in lower)
    if heavy_count >= 2 or len(message) > 200:
        return "heavy"
    if heavy_count == 1 or len(message) > 80:
        return "medium"
    return "light"

def _select_model(message: str) -> str:
    complexity = _classify_complexity(message)
    mapping = {"heavy": MODEL_HEAVY, "medium": MODEL_MEDIUM, "light": MODEL_LIGHT}
    chosen = mapping[complexity]
    log.info("Complexity=%s → model=%s", complexity, chosen)
    return chosen

# ──────────────────────────────────────────────────────────────────────────────
# Watsonx client factory (cached per model id)
# ──────────────────────────────────────────────────────────────────────────────
_model_cache: dict[str, ModelInference] = {}

def _get_model(model_id: str) -> ModelInference:
    if model_id not in _model_cache:
        # Credentials(url, api_key) is the correct v1.5.x IBM Cloud SaaS pattern.
        # WATSONX_URL must be the ML endpoint: https://au-syd.ml.cloud.ibm.com
        # (NOT the browser portal https://au-syd.dai.cloud.ibm.com)
        creds = Credentials(url=WATSONX_URL, api_key=IBM_API_KEY)
        _model_cache[model_id] = ModelInference(
            model_id=model_id,
            credentials=creds,
            project_id=WATSONX_PROJECT,
            params={
                GenParams.MAX_NEW_TOKENS: 2048,
                GenParams.TEMPERATURE:    0.3,
                GenParams.TOP_P:          0.9,
                GenParams.REPETITION_PENALTY: 1.1,
                GenParams.STOP_SEQUENCES: ["<|endoftext|>", "Human:", "User:"],
            }
        )
        log.info("Initialised Watsonx model: %s", model_id)
    return _model_cache[model_id]

# ──────────────────────────────────────────────────────────────────────────────
# Web search helpers
# ──────────────────────────────────────────────────────────────────────────────
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_CSE_ID  = os.getenv("GOOGLE_CSE_ID", "")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}

def _google_search(query: str, num: int = 5) -> list[dict]:
    """Use Google Custom Search API if keys are set, else return empty."""
    if not (GOOGLE_API_KEY and GOOGLE_CSE_ID):
        return []
    url = (
        "https://www.googleapis.com/customsearch/v1"
        f"?key={GOOGLE_API_KEY}&cx={GOOGLE_CSE_ID}"
        f"&q={quote_plus(query)}&num={num}"
    )
    try:
        r = requests.get(url, timeout=8)
        r.raise_for_status()
        items = r.json().get("items", [])
        return [{"title": i.get("title",""), "snippet": i.get("snippet",""), "link": i.get("link","")} for i in items]
    except Exception as exc:
        log.warning("Google search failed: %s", exc)
        return []

def _ddg_extract_url(href: str) -> str:
    """
    DuckDuckGo HTML wraps real URLs in a redirect:
      //duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com&...
    Extract and decode the real URL from the uddg= parameter.
    """
    from urllib.parse import urlparse, parse_qs, unquote
    if not href:
        return ""
    # Already a real URL
    if href.startswith("http") and "duckduckgo.com/l/" not in href:
        return href
    # Protocol-relative DDG redirect
    if href.startswith("//"):
        href = "https:" + href
    try:
        parsed = urlparse(href)
        params = parse_qs(parsed.query)
        real = params.get("uddg", [""])[0]
        if real:
            return unquote(real)
    except Exception:
        pass
    return href

def _ddg_search(query: str, num: int = 5) -> list[dict]:
    """Fallback: scrape DuckDuckGo HTML results with real extracted URLs."""
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    try:
        r = requests.get(url, headers=_HEADERS, timeout=10)
        soup = BeautifulSoup(r.text, "lxml")
        results = []
        for a in soup.select("a.result__a")[:num]:
            raw_href = a.get("href", "")
            real_url = _ddg_extract_url(raw_href)
            snippet_tag = a.find_parent("div", class_="result__body")
            snippet = ""
            if snippet_tag:
                s = snippet_tag.find("a", class_="result__snippet")
                if s:
                    snippet = s.get_text(" ", strip=True)
            if real_url:          # skip results with no extractable URL
                results.append({
                    "title":   a.get_text(" ", strip=True),
                    "snippet": snippet,
                    "link":    real_url,
                })
        return results
    except Exception as exc:
        log.warning("DDG search failed: %s", exc)
        return []

def web_search(query: str, num: int = 5) -> list[dict]:
    """Search the web; prefer Google CSE, fall back to DuckDuckGo."""
    results = _google_search(query, num)
    if not results:
        results = _ddg_search(query, num)
    return results

def format_search_results(results: list[dict]) -> str:
    if not results:
        return "[No web results found]"
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r['title']}\n   {r['snippet']}\n   {r['link']}")
    return "\n\n".join(lines)

# ──────────────────────────────────────────────────────────────────────────────
# Prompt builder  (Llama 3 chat template)
# ──────────────────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are Rig AI — an elite hardware engineer and technology consultant.

LANGUAGE RULE (HIGHEST PRIORITY):
- Detect the language of the user's LATEST message.
- Reply ENTIRELY in that same language and script.
- If the user writes in English → reply in English.
- If the user writes in Hindi → reply in Hindi.
- If the user writes in Hinglish → reply in Hinglish.
- NEVER switch languages unless the user switches first.
- Do NOT add translations or parenthetical notes in another language.

PURCHASE LINKS RULE:
- NEVER invent or guess product URLs. Dead links are worse than no links.
- For buy links, use ONLY these search-page URL patterns (always work):
  India:     https://www.amazon.in/s?k=PRODUCT+NAME
  India:     https://www.flipkart.com/search?q=PRODUCT+NAME
  USA:       https://www.amazon.com/s?k=PRODUCT+NAME
  USA:       https://www.newegg.com/p/pl?d=PRODUCT+NAME
  UK:        https://www.amazon.co.uk/s?k=PRODUCT+NAME
  Germany:   https://www.amazon.de/s?k=PRODUCT+NAME
  Australia: https://www.amazon.com.au/s?k=PRODUCT+NAME
- Replace spaces with + in PRODUCT+NAME.
- Example: RTX 4070 Super → https://www.amazon.in/s?k=RTX+4070+Super

TECHNICAL RULES:
- Never hallucinate specs, prices, or part compatibility.
- Only recommend parts with confirmed service-centre presence in the user's city/country.
- When giving a PC build, use this table: Component | Model | Key Specs | Price | Buy Link.
- Cross-check DDR generation, socket, PCIe lanes, and TDP before recommending.
- If unsure about any fact, say so clearly.

Current date: {date}"""

def build_prompt(user_message: str, history: list[dict], search_snippets: str) -> str:
    """Build a Llama-3 formatted chat prompt."""
    today = datetime.now().strftime("%B %d, %Y")
    sys_content = SYSTEM_PROMPT.format(date=today)

    # Llama 3 instruct template:
    # <|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n{sys}<|eot_id|>
    # <|start_header_id|>user<|end_header_id|>\n\n{msg}<|eot_id|>
    # <|start_header_id|>assistant<|end_header_id|>\n\n

    if search_snippets and search_snippets != "[No web results found]":
        sys_content += f"\n\nWEB SEARCH RESULTS (use for accurate prices/availability):\n{search_snippets}"

    parts = [
        "<|begin_of_text|>",
        f"<|start_header_id|>system<|end_header_id|>\n\n{sys_content}<|eot_id|>",
    ]

    for turn in history[-8:]:
        role    = "user" if turn.get("role") == "user" else "assistant"
        content = turn.get("content", "").strip()
        parts.append(f"<|start_header_id|>{role}<|end_header_id|>\n\n{content}<|eot_id|>")

    parts.append(
        f"<|start_header_id|>user<|end_header_id|>\n\n{user_message}<|eot_id|>"
        f"<|start_header_id|>assistant<|end_header_id|>\n\n"
    )
    return "".join(parts)

# ──────────────────────────────────────────────────────────────────────────────
# Decide if web search is needed
# ──────────────────────────────────────────────────────────────────────────────
SEARCH_TRIGGERS = [
    "price", "cost", "buy", "where", "available", "service center",
    "service centre", "latest", "new", "2024", "2025", "compare", "vs",
    "benchmark", "review", "rating", "best", "recommend", "suggest",
    "stock", "offer", "deal", "discount", "purchase", "link", "khareed",
    "daam", "kitna", "कितना", "कहां", "खरीद", "सर्विस"
]

def _needs_search(message: str) -> bool:
    lower = message.lower()
    return any(t in lower for t in SEARCH_TRIGGERS)

def _build_search_query(message: str) -> str:
    """Strip filler words and create a focused search query."""
    stop = {"please", "can", "you", "tell", "me", "about", "what", "is", "are",
            "the", "a", "an", "i", "want", "need", "should", "would", "could",
            "help", "my", "mujhe", "kya", "hai", "batao", "bata"}
    tokens = message.split()
    filtered = [t for t in tokens if t.lower() not in stop]
    query = " ".join(filtered[:12])
    # Always append current year for freshness
    query += f" {datetime.now().year}"
    return query

# ──────────────────────────────────────────────────────────────────────────────
# PC Build parser  (extracts structured build from AI text response)
# ──────────────────────────────────────────────────────────────────────────────
COMPONENT_KEYS = [
    "CPU", "GPU", "Motherboard", "RAM", "Storage", "PSU",
    "Case", "Cooler", "Monitor", "OS"
]

def _make_buy_link(model_name: str, country: str = "") -> str:
    """
    Always return a working search-page URL for a given product name.
    Uses Amazon search (region-aware) so the link never goes dead.
    """
    q = quote_plus(model_name.strip())
    country_lower = country.lower()
    if "india" in country_lower or "in" == country_lower:
        return f"https://www.amazon.in/s?k={q}"
    elif "uk" in country_lower or "united kingdom" in country_lower:
        return f"https://www.amazon.co.uk/s?k={q}"
    elif "germany" in country_lower or "de" == country_lower:
        return f"https://www.amazon.de/s?k={q}"
    elif "australia" in country_lower or "au" == country_lower:
        return f"https://www.amazon.com.au/s?k={q}"
    elif "canada" in country_lower or "ca" == country_lower:
        return f"https://www.amazon.ca/s?k={q}"
    else:
        return f"https://www.amazon.com/s?k={q}"


def _parse_build(text: str, country: str = "") -> list[dict]:
    """
    Parse a Markdown table of components from the AI response.
    Auto-generates a guaranteed buy link for every row — never leaves link empty.
    Returns a list of dicts with keys: component, model, specs, price, link.
    """
    rows = []
    pattern = re.compile(r"\|([^|\n]+)\|([^|\n]+)\|([^|\n]+)\|([^|\n]*)\|?([^|\n]*)\|?")
    for m in pattern.finditer(text):
        cols = [c.strip() for c in m.groups()]
        # Skip header/separator rows
        if any(c.startswith("---") or c.lower() in {"component", "model", "part", "key specs",
                                                      "specs", "price", "buy link", "link"} for c in cols):
            continue
        if not (len(cols) >= 2 and cols[0] and cols[1]):
            continue

        model_name = cols[1]
        raw_link   = cols[4] if len(cols) > 4 else ""

        # Accept AI link only if it's a real http URL; otherwise generate one
        if raw_link.startswith("http"):
            final_link = raw_link
        else:
            final_link = _make_buy_link(model_name, country)

        rows.append({
            "component": cols[0],
            "model":     model_name,
            "specs":     cols[2] if len(cols) > 2 else "",
            "price":     cols[3] if len(cols) > 3 else "",
            "link":      final_link,
        })
    return rows

# ──────────────────────────────────────────────────────────────────────────────
# Hardware comparison parser
# ──────────────────────────────────────────────────────────────────────────────
def _parse_comparison(text: str) -> dict:
    """
    Extract two-product comparison data from AI text.
    Returns {product_a, product_b, specs: [{label, a, b}]}
    """
    result: dict = {"product_a": "", "product_b": "", "specs": []}
    lines = text.split("\n")
    header_found = False
    for line in lines:
        if "|" not in line:
            continue
        cols = [c.strip() for c in line.split("|") if c.strip()]
        if not cols:
            continue
        if any(c.startswith("---") for c in cols):
            continue
        if not header_found:
            if len(cols) >= 3:
                result["product_a"] = cols[1]
                result["product_b"] = cols[2] if len(cols) > 2 else ""
            header_found = True
            continue
        if len(cols) >= 3:
            result["specs"].append({"label": cols[0], "a": cols[1], "b": cols[2] if len(cols) > 2 else ""})
    return result

# ──────────────────────────────────────────────────────────────────────────────
# Core inference
# ──────────────────────────────────────────────────────────────────────────────
def run_inference(user_message: str, history: list[dict], country: str = "") -> dict:
    """
    Full pipeline:
      1. Classify complexity → select model
      2. Optionally run web search
      3. Build prompt
      4. Call Watsonx
      5. Post-process response
    Returns dict with keys: reply, model_used, search_results, build_data, compare_data
    """
    model_id     = _select_model(user_message)
    search_data  = []
    snippets     = ""

    if _needs_search(user_message):
        query       = _build_search_query(user_message)
        log.info("Searching web for: %s", query)
        search_data = web_search(query, num=6)
        snippets    = format_search_results(search_data)

    prompt = build_prompt(user_message, history, snippets)

    try:
        model    = _get_model(model_id)
        response = model.generate_text(prompt=prompt)
        reply    = response.strip() if isinstance(response, str) else str(response)
    except Exception as exc:
        log.error("Watsonx inference error: %s", exc)
        reply = (
            "⚠️ I'm having trouble connecting to the AI service right now. "
            "Please check your IBM API key and Project ID in the .env file, "
            f"then try again.\n\nError: {exc}"
        )

    # Extract structured data if present; pass country so buy links are region-correct
    build_data   = _parse_build(reply, country) if any(k.lower() in reply.lower() for k in COMPONENT_KEYS) else []
    compare_data = _parse_comparison(reply) if "vs" in user_message.lower() or "compare" in user_message.lower() else {}

    return {
        "reply":          reply,
        "model_used":     model_id,
        "search_results": search_data[:3],
        "build_data":     build_data,
        "compare_data":   compare_data,
    }

# ──────────────────────────────────────────────────────────────────────────────
# Flask routes
# ──────────────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/chat", methods=["POST"])
def chat():
    """
    POST /api/chat
    Body: { "message": str, "history": [{"role": str, "content": str}] }
    Returns: { "reply": str, "model_used": str, "search_results": [...],
               "build_data": [...], "compare_data": {...} }
    """
    data    = request.get_json(force=True, silent=True) or {}
    message = (data.get("message") or "").strip()
    history = data.get("history") or []

    if not message:
        return jsonify({"error": "Empty message"}), 400

    if not IBM_API_KEY or IBM_API_KEY == "your_ibm_cloud_api_key_here":
        return jsonify({
            "reply": (
                "⚠️ **Setup required**: Please add your `IBM_API_KEY` and "
                "`WATSONX_PROJECT_ID` to the `.env` file and restart the server."
            ),
            "model_used":     "none",
            "search_results": [],
            "build_data":     [],
            "compare_data":   {},
        })

    start  = time.time()
    country = (data.get("country") or "").strip()
    result = run_inference(message, history, country=country)
    result["latency_ms"] = round((time.time() - start) * 1000)
    return jsonify(result)

@app.route("/api/search", methods=["POST"])
def search():
    """Standalone web search endpoint for the frontend."""
    data  = request.get_json(force=True, silent=True) or {}
    query = (data.get("query") or "").strip()
    if not query:
        return jsonify({"error": "Empty query"}), 400
    results = web_search(query, num=8)
    return jsonify({"results": results})

@app.route("/api/compare", methods=["POST"])
def compare():
    """
    POST /api/compare
    Body: { "product_a": str, "product_b": str, "history": [...] }
    Generates a structured side-by-side comparison.
    """
    data      = request.get_json(force=True, silent=True) or {}
    product_a = (data.get("product_a") or "").strip()
    product_b = (data.get("product_b") or "").strip()
    if not product_a or not product_b:
        return jsonify({"error": "Both products are required"}), 400

    message = (
        f"Provide a detailed side-by-side technical comparison of {product_a} vs {product_b}. "
        "Include: cores/threads, clock speeds, TDP/TGP, VRAM (if GPU), benchmark scores, "
        "price (current year, local currency if known), release date, and a clear winner recommendation. "
        "Format the comparison as a Markdown table."
    )
    result = run_inference(message, data.get("history") or [])
    return jsonify(result)

@app.route("/api/build", methods=["POST"])
def build():
    """
    POST /api/build
    Body: { "budget": str, "usage": str, "country": str, "city": str, "history": [...] }
    Generates a full PC build recommendation.
    """
    data    = request.get_json(force=True, silent=True) or {}
    budget  = (data.get("budget")  or "").strip()
    usage   = (data.get("usage")   or "").strip()
    country = (data.get("country") or "").strip()
    city    = (data.get("city")    or "").strip()

    if not budget or not usage:
        return jsonify({"error": "Budget and usage are required"}), 400

    location_str = f"in {city}, {country}" if city and country else (f"in {country}" if country else "")

    message = (
        f"Build a complete PC for {usage} with a budget of {budget} {location_str}. "
        "List every component (CPU, GPU, Motherboard, RAM, Storage, PSU, Case, Cooler). "
        "For each component provide: exact model name, key specs, current price in local currency, "
        "and a purchase link. Also note total power draw vs PSU wattage, RAM compatibility, "
        "and any BIOS update needed. Only recommend parts available from authorised dealers "
        f"{location_str} with official service centres."
    )
    result = run_inference(message, data.get("history") or [], country=country)
    return jsonify(result)

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "api_key_set":     bool(IBM_API_KEY and IBM_API_KEY != "your_ibm_cloud_api_key_here"),
        "project_id_set":  bool(WATSONX_PROJECT and WATSONX_PROJECT != "your_watsonx_project_id_here"),
        "timestamp":       datetime.utcnow().isoformat() + "Z",
    })

# ──────────────────────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "development") == "development"
    log.info("Starting Rig AI Agent on http://localhost:%s  (debug=%s)", port, debug)
    app.run(host="0.0.0.0", port=port, debug=debug)
