"""Demo for explain_change.

python demo_explain.py             real LLM picks the tool (any OpenAI-compatible endpoint)
python demo_explain.py --offline   no LLM: tool calls are scripted, to check the plumbing
"""

from __future__ import annotations

import json
import sys
from types import SimpleNamespace

from router import router

SCRIPT = [
    ("Why did our usage jump in June 2026?",
     {"metric": "billable_units", "current_period": "2026-06", "break_down_by": "customer"}),
    ("What drove the change in Acme's bill in July 2026?",
     {"metric": "billable_amount", "current_period": "2026-07", "break_down_by": "event_type",
      "filters": {"customer": "Acme"}}),
]


def _stub(arguments):
    """Stands in for the LLM: first turn calls the tool, second turn replies."""
    def chat(messages, tools=None):
        if messages[-1]["role"] == "tool":
            message = SimpleNamespace(content="[offline: no LLM wrote a summary]", tool_calls=None)
        else:
            call = SimpleNamespace(id="c1", function=SimpleNamespace(
                name="explain_change", arguments=json.dumps(arguments)))
            message = SimpleNamespace(content="", tool_calls=[call])
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])
    return chat


def main() -> None:
    offline = "--offline" in sys.argv
    if offline:
        print("OFFLINE MODE: tool choice is scripted, not made by a model.")
    for index, (question, arguments) in enumerate(SCRIPT):
        if offline:
            router._chat = _stub(arguments)
        result = router.handle_user_message(question, session_id=f"explain-{index}", tenant_id="tenant_a")
        print(f"\nQ: {question}")
        for call in result["tool_calls"]:
            print(f"Tool: {call['name']} {json.dumps(call['arguments'])}")
            print(json.dumps(call["result"], indent=2))
        for c in result["tool_calls"]:
            if "total_change" in c["result"]:
                print("Verified by code: total change", format(c["result"]["total_change"], ",.2f"), "| percent", c["result"]["total_change_pct"])
        print(f"Reply: {result['reply']}")


if __name__ == "__main__":
    main()
