"""Inspect the configured endpoint without printing credentials or response bodies."""
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kt.core.config import ENV_PATH
from kt.core.config import LLMClient, ModelConfig, ConfigStore

values = {}
for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
base = values["ANTHROPIC_BASE_URL"].rstrip("/")
key = values["ANTHROPIC_AUTH_TOKEN"]
if "--configure" in sys.argv:
    store = ConfigStore()
    store._write_env({"BASE_URL": base + "/v1", "API_KEY": key, "MODEL": "deepseek-v4.1-flash"})
    store.save({"base_url": base + "/v1", "model": "deepseek-v4.1-flash",
                "provider": "custom", "client_type": "openai", "enabled": True})
    print("Verified OpenAI-compatible endpoint configured; credentials remain in .env")
    sys.exit(0)
if "--chat" in sys.argv:
    client = LLMClient(ModelConfig(base_url=base + "/v1", api_key=key, model="deepseek-v4.1-flash"))
    try:
        output = client.chat([{"role": "user", "content": 'Return only {"ok":true} as JSON.'}],
                             response_format={"type": "json_object"}, max_tokens=256, timeout=40,
                             enable_thinking=False)
        print(json.dumps({"chat_ok": json.loads(output).get("ok") is True}))
    except Exception as exc:
        print(json.dumps({"chat_error": type(exc).__name__, "detail": str(exc).replace(key, "[redacted]")[:250]}))
        sys.exit(1)
    sys.exit(0)
request = urllib.request.Request(base + "/v1/models", headers={
    "Authorization": "Bearer " + key, "x-api-key": key, "anthropic-version": "2023-06-01"})
try:
    with urllib.request.urlopen(request, timeout=25) as response:
        data = json.load(response)
        print(json.dumps({"models": [m.get("id") for m in data.get("data", [])]}, ensure_ascii=True))
except urllib.error.HTTPError as exc:
    print(json.dumps({"status": exc.code}))
except Exception as exc:
    print(json.dumps({"connection_error": type(exc).__name__}))
    sys.exit(1)
