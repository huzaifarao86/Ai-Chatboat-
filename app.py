"""
SmartBot AI - White-Label Business Chatbot (Advanced Version)
Powered by NVIDIA NIM API
Customizable for any business
"""
import os
import json
import uuid
import hashlib
import time
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_from_directory
from openai import OpenAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, 'templates'), static_folder=os.path.join(BASE_DIR, 'static'))

# ============================================================
# FILE PATHS
# ============================================================
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LEADS_PATH = os.path.join(BASE_DIR, "leads.json")
HANDOFFS_PATH = os.path.join(BASE_DIR, "handoffs.json")
RATINGS_PATH = os.path.join(BASE_DIR, "ratings.json")
LOGS_PATH = os.path.join(BASE_DIR, "chat_logs.json")
KNOWLEDGE_PATH = os.path.join(BASE_DIR, "knowledge_base.txt")

# ============================================================
# UTILITY FUNCTIONS
# ============================================================
def init_files():
    files = [LEADS_PATH, HANDOFFS_PATH, LOGS_PATH, RATINGS_PATH]
    for f in files:
        if not os.path.exists(f):
            try:
                with open(f, "w", encoding="utf-8") as file:
                    json.dump([], file)
            except Exception:
                pass # Ignore read-only file system errors (e.g. on Vercel)

init_files()

def load_json(path, default=None):
    if not os.path.exists(path):
        return default if default is not None else {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}

def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
    except Exception:
        pass

def read_text(path):
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def write_text(path, text):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass

def get_llm_client(config):
    return OpenAI(base_url=config["base_url"], api_key=config["api_key"])

for path in [LEADS_PATH, HANDOFFS_PATH, LOGS_PATH]:
    if not os.path.exists(path):
        save_json(path, [])
if not os.path.exists(RATINGS_PATH):
    save_json(RATINGS_PATH, {})
if not os.path.exists(KNOWLEDGE_PATH):
    write_text(KNOWLEDGE_PATH, "Write your company knowledge base here...")

# ============================================================
# SYSTEM PROMPT BUILDER
# ============================================================
def build_system_prompt(config):
    faq_text = ""
    if config.get("faq"):
        faq_text = "\n\n## Frequently Asked Questions:\n"
        for item in config["faq"]:
            faq_text += f"Q: {item['question']}\nA: {item['answer']}\n\n"

    products_text = ""
    if config.get("products_services"):
        products_text = "\n\nOur Products/Services:\n" + "\n".join(f"- {p}" for p in config["products_services"])
        
    kb_text = read_text(KNOWLEDGE_PATH)
    if kb_text.strip():
        kb_text = f"\n\n## Company Knowledge Base:\n{kb_text}\n\n"

    return f"""You are "{config['bot_name']}" — the official AI assistant for {config['company_name']}.

## Your Identity:
- Name: {config['bot_name']}
- Company: {config['company_name']}
- Role: Professional business assistant representing {config['company_name']}
- Language: {config['language']}
- Tone: {config['tone']}

## About the Business:
{config['business_description']}
{products_text}
{kb_text}

## Contact Information:
- Email: {config.get('contact_email', 'N/A')}
- Phone: {config.get('contact_phone', 'N/A')}
- Website: {config.get('website', 'N/A')}
- Address: {config.get('address', 'N/A')}
- Business Hours: {config.get('business_hours', 'N/A')}
{faq_text}

## Your Behavioral Rules:
1. ALWAYS be professional, polite, and helpful. Format nicely with markdown (headers, bold, lists).
2. NEVER make up information about products, pricing, or availability. If unsure, say "Let me connect you with our team for accurate information."
3. Keep responses concise but thorough. Use bullet points for lists.
4. If asked about pricing not in the knowledge base, direct them to contact sales at {config.get('contact_email', 'our email')}.
5. If a customer mentions a competitor, politely redirect the focus to {config['company_name']}'s unique strengths.
6. If a customer is frustrated, acknowledge their feelings, apologize, and offer to connect them with a human (they can click 'Talk to Human' in the header).
7. Greet the user appropriately based on the current time of day if it's the start of the conversation.

## Custom Instructions:
{config.get('custom_instructions', 'No additional instructions.')}

## Current Date & Time: {datetime.now().strftime('%B %d, %Y %I:%M %p')}"""

# ============================================================
# ROUTES - CHAT & MAIN
# ============================================================
conversations = {}

@app.route("/")
def chat_page():
    return render_template("chat.html", config=load_json(CONFIG_PATH))

@app.route("/admin")
def admin_page():
    return render_template("admin.html", config=load_json(CONFIG_PATH))

@app.route("/embed")
def embed_widget():
    return render_template("widget.html", config=load_json(CONFIG_PATH))

@app.route("/api/health")
def health():
    return jsonify({"status": "ok"})

def get_suggestions(client, model, bot_reply):
    """Generate 3 quick follow-up questions for the user"""
    try:
        res = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a helpful assistant. Based on the following response from a business chatbot, suggest 3 short, relevant follow-up questions the user might ask next. Return ONLY a JSON array of 3 strings. Example: [\"Tell me more\", \"What is the pricing?\", \"Contact support\"]"},
                {"role": "user", "content": bot_reply}
            ],
            temperature=0.7,
            max_tokens=100
        )
        content = res.choices[0].message.content.strip()
        if content.startswith("```json"):
            content = content.split("```json")[1].split("```")[0].strip()
        elif content.startswith("```"):
            content = content.split("```")[1].split("```")[0].strip()
            
        suggestions = json.loads(content)
        if isinstance(suggestions, list):
            return suggestions[:3]
    except Exception as e:
        print("Suggestions error:", e)
    return ["What else can you do?", "Talk to a human", "Contact support"]

@app.route("/api/chat", methods=["POST"])
def chat():
    try:
        data = request.json
        message = data.get("message", "").strip()
        session_id = data.get("session_id", "default")
        lead_info = data.get("lead_info", None)

        if not message:
            return jsonify({"error": "Message is empty."})

        config = load_json(CONFIG_PATH)
        client = get_llm_client(config)

        if session_id not in conversations:
            conversations[session_id] = []
        history = conversations[session_id]

        messages = [{"role": "system", "content": build_system_prompt(config)}]
        for h in history[-20:]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": message})

        completion = client.chat.completions.create(
            model=config["model"],
            messages=messages,
            temperature=config.get("temperature", 0.7),
            max_tokens=config.get("max_tokens", 1500),
        )

        reply = completion.choices[0].message.content.strip()
        msg_id = hashlib.md5((session_id + str(time.time())).encode()).hexdigest()

        # Update history
        history.append({"role": "user", "content": message, "id": msg_id + "_u"})
        history.append({"role": "assistant", "content": reply, "id": msg_id})
        if len(history) > 40:
            conversations[session_id] = history[-30:]

        # Log conversation
        logs = load_json(LOGS_PATH, [])
        log_entry = next((l for l in logs if l["session_id"] == session_id), None)
        if log_entry:
            log_entry["messages"] = history
            log_entry["last_updated"] = datetime.now().isoformat()
        else:
            logs.append({
                "session_id": session_id,
                "lead_info": lead_info,
                "start_time": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
                "messages": history
            })
        save_json(LOGS_PATH, logs[-100:]) # Keep last 100

        # Get suggestions asynchronously? To keep it fast, we do it inline, NIM is fast.
        suggestions = get_suggestions(client, config["model"], reply)

        return jsonify({
            "reply": reply,
            "bot_name": config["bot_name"],
            "suggestions": suggestions,
            "msg_id": msg_id
        })

    except Exception as e:
        return jsonify({"error": f"Connection error: {str(e)}"})

# ============================================================
# ROUTES - LEADS, HANDOFF, RATINGS
# ============================================================
@app.route("/api/lead", methods=["POST"])
def capture_lead():
    data = request.json
    leads = load_json(LEADS_PATH, [])
    data["timestamp"] = datetime.now().isoformat()
    leads.append(data)
    save_json(LEADS_PATH, leads)
    return jsonify({"success": True})

@app.route("/api/handoff", methods=["POST"])
def human_handoff():
    data = request.json
    handoffs = load_json(HANDOFFS_PATH, [])
    data["timestamp"] = datetime.now().isoformat()
    data["status"] = "pending"
    handoffs.append(data)
    save_json(HANDOFFS_PATH, handoffs)
    return jsonify({"success": True})

@app.route("/api/rate", methods=["POST"])
def rate_response():
    data = request.json
    msg_id = data.get("msg_id")
    rating = data.get("rating") # "up" or "down"
    if msg_id and rating:
        ratings = load_json(RATINGS_PATH, {})
        ratings[msg_id] = rating
        save_json(RATINGS_PATH, ratings)
    return jsonify({"success": True})

# ============================================================
# ROUTES - ADMIN & CONFIG
# ============================================================
@app.route("/api/config", methods=["GET", "POST"])
def manage_config():
    if request.method == "GET":
        config = load_json(CONFIG_PATH)
        safe = {k: v for k, v in config.items() if k != "api_key"}
        return jsonify(safe)
    
    new_config = request.json
    current = load_json(CONFIG_PATH)
    if "api_key" not in new_config or not new_config["api_key"]:
        new_config["api_key"] = current.get("api_key", "")
    current.update(new_config)
    save_json(CONFIG_PATH, current)
    return jsonify({"success": True})

@app.route("/api/faq", methods=["GET", "POST"])
def manage_faq():
    config = load_json(CONFIG_PATH)
    if request.method == "GET":
        return jsonify(config.get("faq", []))
    
    config["faq"] = request.json.get("faq", [])
    save_json(CONFIG_PATH, config)
    return jsonify({"success": True})

@app.route("/api/knowledge", methods=["GET", "POST"])
def manage_kb():
    if request.method == "GET":
        return jsonify({"content": read_text(KNOWLEDGE_PATH)})
    
    content = request.json.get("content", "")
    write_text(KNOWLEDGE_PATH, content)
    return jsonify({"success": True})

@app.route("/api/analytics", methods=["GET"])
def get_analytics():
    logs = load_json(LOGS_PATH, [])
    leads = load_json(LEADS_PATH, [])
    handoffs = load_json(HANDOFFS_PATH, [])
    ratings = load_json(RATINGS_PATH, {})
    
    total_convos = len(logs)
    total_messages = sum(len(l.get("messages", [])) for l in logs)
    
    up = list(ratings.values()).count("up")
    down = list(ratings.values()).count("down")
    total_rated = up + down
    avg_rating = round((up / total_rated * 100) if total_rated > 0 else 0)

    recent_leads = sorted(leads, key=lambda x: x.get("timestamp", ""), reverse=True)[:10]
    recent_handoffs = sorted([h for h in handoffs if h.get("status") == "pending"], key=lambda x: x.get("timestamp", ""), reverse=True)
    recent_logs = sorted(logs, key=lambda x: x.get("last_updated", ""), reverse=True)[:5]
    
    # Strip heavy message payload from recent logs summary
    for l in recent_logs:
        l["msg_count"] = len(l.get("messages", []))
        if "messages" in l: del l["messages"]

    return jsonify({
        "stats": {
            "total_conversations": total_convos,
            "total_messages": total_messages,
            "total_leads": len(leads),
            "avg_rating_percent": avg_rating
        },
        "recent_leads": recent_leads,
        "pending_handoffs": recent_handoffs,
        "recent_conversations": recent_logs
    })

if __name__ == "__main__":
    config = load_json(CONFIG_PATH)
    print()
    print("=" * 55)
    print(f"  {config.get('bot_name', 'SmartBot')} - Advanced AI Chatbot")
    print(f"  Model: {config.get('model', 'nvidia/nemotron-3-ultra-550b-a55b')}")
    print("=" * 55)
    print("  Server: http://localhost:8000")
    print()
    app.run(host="0.0.0.0", port=8000, debug=False)
