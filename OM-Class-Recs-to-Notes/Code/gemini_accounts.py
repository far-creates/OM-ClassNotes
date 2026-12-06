import json, urllib.request, urllib.error, urllib.parse, re, os
from pathlib import Path
from dotenv import load_dotenv
from config import settings, save_settings
load_dotenv(Path(__file__).resolve().parent / ".env", override=False)

def _migrate_legacy_key():
    s=settings()
    if not s.get("accounts") and os.environ.get("GEMINI_API_KEY","").strip():
        s["accounts"]={"Migrated API Key":{"api_key":os.environ["GEMINI_API_KEY"].strip()}}
        s["active_account"]="Migrated API Key"
        save_settings(s)
    return settings()

MODEL_RE = re.compile(r"[A-Za-z0-9._-]{1,80}")
NOT_CHAT = ("embedding", "tts", "image", "live", "audio", "robotics",
            "computer-use", "aqa", "imagen", "veo")

# These are shown only when live discovery cannot run (for example, before an API key is added).
# Same compatibility fallbacks as OM PDF Reader; never presented as the live catalog.
FALLBACK_MODELS = [
    {"id": "gemini-flash-latest", "label": "Gemini Flash (latest)"},
    {"id": "gemini-pro-latest", "label": "Gemini Pro (latest)"},
    {"id": "gemini-flash-lite-latest", "label": "Gemini Flash-Lite (latest)"},
    {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
    {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro"},
]

def accounts():
    return settings().get("accounts", {})
def active_account(name=None):
    s=settings(); a=s.get("accounts",{})
    selected=name if name in a else s.get("active_account")
    if selected not in a: selected=next(iter(a), "")
    return selected, a.get(selected,{})
def public_accounts():
    s=settings(); out=[]
    for name,item in s.get("accounts",{}).items():
        key=item.get("api_key","")
        out.append({"name":name,"key_hint":("…"+key[-4:]) if key else "",
                    "active":name==s.get("active_account")})
    return out
def save_account(name,key):
    name=str(name).strip()[:48]
    if not name or not isinstance(key,str) or not key.strip(): raise ValueError("Enter an account name and API key.")
    s=settings(); a=s.get("accounts",{})
    old=a.get(name,{})
    a[name]={**old,"api_key":key.strip()}
    s["accounts"]=a; s["active_account"]=name
    save_settings(s)
    return public_accounts()
def set_active(name):
    s=settings()
    if name not in s.get("accounts",{}): raise ValueError("Select a saved account.")
    s["active_account"]=name; save_settings(s)
    return public_accounts()
def delete_account(name):
    s=settings(); a=s.get("accounts",{})
    a.pop(name,None)
    s["accounts"]=a
    if s.get("active_account")==name: s["active_account"]=next(iter(a),"")
    save_settings(s)
    return public_accounts()
def model_list(account=None):
    """Fetch every page of models available to the selected API account.

    Mirrors OM PDF Reader's generateContent compatibility filter and latest-first sorting.
    Fallback entries are explicitly flagged and never masquerade as a live API result.
    """
    _, item = active_account(account)
    key = item.get("api_key", "")
    if not key:
        return FALLBACK_MODELS, True, "No API key on the selected account. Showing fallback models only."

    url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
    all_models = []
    try:
        while url:
            req = urllib.request.Request(url, headers={"x-goog-api-key": key})
            with urllib.request.urlopen(req, timeout=30) as response:
                data = json.load(response)
            for model in data.get("models", []):
                model_id = str(model.get("name", "")).removeprefix("models/")
                if not model_id.startswith("gemini") or not MODEL_RE.fullmatch(model_id):
                    continue
                if "generateContent" not in (model.get("supportedGenerationMethods") or []):
                    continue
                if any(token in model_id.lower() for token in NOT_CHAT):
                    continue
                all_models.append({
                    "id": model_id,
                    "label": str(model.get("displayName") or model_id)
                })
            token = data.get("nextPageToken")
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000&pageToken="
                + urllib.parse.quote(str(token), safe="")
            ) if token else None

        # De-duplicate by model id while preserving the API's display labels.
        unique = {item["id"]: item for item in all_models}
        models = list(unique.values())
        models.sort(key=lambda item: item["id"], reverse=True)
        models.sort(key=lambda item: not item["id"].endswith("-latest"))
        if models:
            return models, False, None
        return FALLBACK_MODELS, True, "The API returned no compatible generateContent models. Showing fallback models."
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        message = detail or f"Google API returned HTTP {exc.code}."
        return FALLBACK_MODELS, True, f"Live model discovery failed: {message}"
    except Exception as exc:
        return FALLBACK_MODELS, True, f"Live model discovery failed: {str(exc)[:240]}"
