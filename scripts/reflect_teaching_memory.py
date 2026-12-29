"""Inspect/extract procedural memory for one learner; no global background job.

By default shows attempts and makes no LLM requests. --apply performs deterministic
grouping. --apply --llm requests cross-attempt reflection from the configured model.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kt.elm.service import ELMService
from kt.core.config import LLMClient, ModelConfig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--student", required=True)
    parser.add_argument("--root", type=Path, help="Optional isolated learner root")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--model", default="qwen3.8-27b")
    parser.add_argument("--base-url", default="http://172.16.41.254:30199/v1")
    args = parser.parse_args()
    if args.llm and not args.apply:
        parser.error("--llm requires --apply")
    svc = ELMService(root=args.root)
    if not args.apply:
        result = {"mode": "inspect", "attempts": svc.procedure_memory.attempts(args.student)}
    else:
        callback = None
        if args.llm:
            client = LLMClient(ModelConfig(model=args.model, base_url=args.base_url, api_key=""))
            callback = lambda messages: client.chat(messages, temperature=0, timeout=300)
        result = svc.reflect_teaching(args.student, llm=callback)
    print(json.dumps(result, ensure_ascii=False, indent=2))
