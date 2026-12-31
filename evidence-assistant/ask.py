"""Evidence lookup for the bundled synthetic invoice and ERP replay."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "erp-simulator"))
from simulator import SOURCE, replay

POLICY = {
    "RESERVED": "An earlier active draft consumes available units until release.",
    "QUANTITY": "A claim must fit the received quantity less previously billed units.",
    "VENDOR": "The supplier must match the purchase order.",
    "TOTAL": "The total must equal quantity times unit price.",
    "DUPLICATE": "The same vendor and invoice number cannot be billed twice.",
    "Ambiguous": "Repeated fields require manual verification.",
    "DRAFT": "A simulated draft reserves units without proving posting or payment.",
}


def load():
    book = json.loads((SOURCE / "casebook.json").read_text(encoding="utf-8"))
    return book, replay(book)


def field(case, name):
    values = [e["source"].partition(":")[2].strip().upper()
              for e in case["evidence"] if e["field"] == name]
    return values[0] if len(values) == 1 else None


def unknown(reason):
    return {"status": "abstained", "answer": reason, "sources": {}}


def answer(book, state, vendor, invoice, po, intent):
    if intent not in ("initial", "current", "history"):
        return unknown("No posting or payment evidence. Only review events are recorded.")
    identity = (vendor.upper(), invoice.upper(), po.upper())
    cases = {c["case_id"]: c for c in book["cases"]}
    found = [c for c in cases.values()
             if tuple(field(c, k) for k in ("vendor", "number", "po")) == identity]
    if len(found) != 1:
        return unknown("Supply one exact vendor, invoice and order combination.")
    case = found[0]
    claims = [e for e in state["events"] if e["action"] == "park"
              and e["target"] == case["case_id"]]
    if not claims:
        return unknown("No matching claim in the replay.")
    sources = {e["ref"]: e["source"] for e in case["evidence"]}
    sentences = []
    current = None

    def cite(event):
        ref = "event:" + str(event["sequence"])
        sources[ref] = {k: v for k, v in event.items() if k != "evidence"}
        return ref

    def policy(issue):
        code = issue.split()[0]
        ref = "policy:" + code
        sources[ref] = POLICY.get(code, "Manual review required.")
        return sources[ref].rstrip(".") + " [" + ref + "]."

    if intent in ("initial", "history"):
        first = claims[0]
        ref = cite(first)
        issues = first["issues"]
        detail = ", ".join(issues) or first["status"]
        sentences.append(f"Initial decision: {detail} [{ref}].")
        qty = next((e for e in case["evidence"] if e["field"] == "quantity"), None)
        if qty:
            sentences.append(f"{qty['source']} with {first['before']} available "
                             f"[{qty['ref']}, {ref}].")
        for issue in issues:
            sentences.append(policy(issue))
        if "RESERVED" in issues:
            active = {}
            for event in state["events"]:
                if event["sequence"] >= first["sequence"]:
                    break
                if event["status"] == "simulated_draft":
                    active[event["key"]] = event
                elif event["action"] == "release":
                    active.pop(event["target"], None)
            for event in active.values():
                prior = cases[event["target"]]
                line = next(e for e in prior["evidence"] if e["field"] == "number")
                sources[line["ref"]] = line["source"]
                units = event["before"] - event["after"]
                sentences.append(f"{field(prior, 'number')} reserved {units} units "
                                 f"[{cite(event)}, {line['ref']}].")
                if intent == "history":
                    for release in state["events"]:
                        if release["action"] == "release" and release["target"] == event["key"]:
                            sentences.append(f"Released {event['key']} [{cite(release)}].")

    if intent in ("current", "history"):
        sources["snapshot"] = {k: state[k] for k in ("available", "active")}
        live = [e for e in claims if e["key"] in state["active"]]
        if len(live) > 1:
            return unknown("Multiple active claims require reconciliation.")
        if live:
            event = live[0]
            current = "active_draft"
            sentences.append(f"Active simulated draft {event['key']} [{cite(event)}, snapshot].")
        else:
            last = claims[-1]
            releases = [e for e in state["events"] if e["action"] == "release"
                        and e["target"] == last["key"]]
            if releases:
                current = "released"
                sentences.append(f"Draft {last['key']} released [{cite(releases[-1])}, snapshot].")
            elif last["status"] == "held":
                current = "held"
                sentences.append(f"On hold: {', '.join(last['issues'])} [{cite(last)}].")
            else:
                return unknown("Draft and current snapshot disagree.")
        sentences.append(f"Available now: {state['available']} units [snapshot].")
        sentences.append(policy("DRAFT"))
    return {"status": "supported", "identity": "/".join(identity), "current": current,
            "answer": " ".join(sentences), "sources": sources}


def local_brief(result, path):
    """Optional extractive generation. Only a complete retrieved sentence can pass."""
    if result["status"] != "supported":
        return None
    if not path.is_file():
        raise ValueError("Model file unavailable")
    from llama_cpp import Llama
    model = Llama(model_path=str(path), n_ctx=2048, verbose=False)
    prompt = ("Copy one complete sentence with its citations verbatim as the lead "
              "for this invoice review. Return only the sentence.\n" + result["answer"] + "\nLead:")
    candidate = model(prompt, max_tokens=90, temperature=0, stop=["\n"])["choices"][0]["text"].strip()
    allowed = [s + "." for s in result["answer"].rstrip(".").split(". ")]
    return candidate if candidate in allowed and "[" in candidate else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intent", choices=["history", "initial", "current", "paid", "posted"])
    parser.add_argument("vendor")
    parser.add_argument("invoice")
    parser.add_argument("po")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--model", type=Path, help="Optional local GGUF file")
    args = parser.parse_args()
    result = answer(*load(), args.vendor, args.invoice, args.po, args.intent)
    if args.model and result["status"] == "supported":
        try:
            result["lead"] = local_brief(result, args.model)
        except (ImportError, OSError, ValueError, RuntimeError):
            result["lead"] = None
        if not result["lead"]:
            print("No verified model lead. Showing retrieved facts only.", file=sys.stderr)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result.get("lead"):
            print("Local model selection:", result["lead"])
        print(result["status"].upper(), result.get("identity", ""), result["answer"])
        for ref, source in result["sources"].items():
            print(f"  [{ref}] {source}")


if __name__ == "__main__":
    main()
