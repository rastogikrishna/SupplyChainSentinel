"""
Evidence-grounded assistant (LLM + RAG).

Pipeline for one question:
  1. Find entities in the question: an order id, an M5 item id, a vendor name, or a topic.
  2. Read STRUCTURED FACTS live from the database / API outputs (never from documents).
  3. Get ML PREDICTIONS for those entities (calibrated probability, band, SHAP factors).
  4. RETRIEVE the most relevant sections of the approved documents (TF-IDF).
  5. Add RULE SUGGESTIONS from the transparent recommendation engine.
  6. Write the answer:
       * with an LLM, if one is configured in .env (Claude, OpenAI, Gemini or a local Ollama model),
         told to use ONLY the numbered evidence and to cite it, or
       * in OFFLINE mode (no LLM): an extractive answer built directly from the evidence.
  7. CHECK the answer: every citation must exist, and every number in the answer must
     appear in the evidence. Problems are reported next to the answer.

Every piece of evidence is labelled with its kind:
  [F#] DATABASE FACT   [P#] ML PREDICTION   [D#] DOCUMENT   [R#] RULE SUGGESTION
"""
from __future__ import annotations

import os
import re
import time
from typing import Callable, Optional

import httpx

from rag import KnowledgeBase

KIND_LABEL = {"F": "DATABASE FACT", "P": "ML PREDICTION", "D": "DOCUMENT", "R": "RULE SUGGESTION"}
SYSTEM_PROMPT = """You are the SupplyChain Sentinel assistant for supply-chain managers.
Rules you must follow:
- Use ONLY the numbered evidence given to you. Do not use outside knowledge for facts or numbers.
- After every sentence that states a fact, number or suggestion, cite the evidence ids in square brackets, e.g. [F1] or [P1][D2].
- Keep the four kinds separate: database facts [F], model predictions [P], document statements [D], rule suggestions [R].
- If you add an idea of your own, start that sentence with "Suggestion (assistant):" and still cite the evidence it is based on.
- Never invent order ids, scores, probabilities, vendors, dates or references.
- Model contributions (SHAP) are not proof of cause; say so if you discuss them.
- If the evidence does not answer the question, say clearly that the approved sources do not contain the answer.
- Use plain, simple English. At most about 150 words."""


# -------------------------------------------------------------------- LLM client
def llm_config() -> dict:
    p = os.getenv("LLM_PROVIDER", "none").strip().lower()
    defaults = {
        "anthropic": "claude-sonnet-5-5",
        "openai": "gpt-4o-mini",
        "gemini": "gemini-3.5-flash-lite",
        "ollama": "llama3.1",
    }
    key_ok = (p == "anthropic" and bool(os.getenv("ANTHROPIC_API_KEY"))) or \
             (p == "openai" and bool(os.getenv("OPENAI_API_KEY"))) or \
             (p == "gemini" and bool(os.getenv("GEMINI_API_KEY"))) or p == "ollama"
    return dict(provider=p if p in defaults else "none", model=os.getenv("LLM_MODEL") or defaults.get(p, ""),
                ready=p in defaults and key_ok)


def _post_with_retry(url: str, timeout: float, **kwargs) -> httpx.Response:
    """POST with backoff on HTTP 429/503; respects a numeric Retry-After header."""
    delays = (10, 20, 40, 60)
    for attempt in range(len(delays) + 1):
        r = httpx.post(url, timeout=timeout, **kwargs)
        if r.status_code not in (429, 503) or attempt == len(delays):
            r.raise_for_status()
            return r
        wait = float(delays[attempt])
        ra = r.headers.get("Retry-After")
        if ra:
            try:
                wait = max(1.0, float(ra))
            except ValueError:
                pass
        time.sleep(wait)
    raise RuntimeError("Unreachable")


def call_llm(system: str, user: str, timeout: float = 60.0) -> str:
    cfg = llm_config()
    if not cfg["ready"]:
        raise RuntimeError("No language model configured")
    if cfg["provider"] == "anthropic":
        r = _post_with_retry(
            "https://api.anthropic.com/v1/messages", timeout=timeout,
            headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": cfg["model"], "max_tokens": 600, "system": system,
                  "messages": [{"role": "user", "content": user}]},
        )
        return "".join(b.get("text", "") for b in r.json().get("content", []))
    if cfg["provider"] == "openai":
        r = _post_with_retry(
            "https://api.openai.com/v1/chat/completions", timeout=timeout,
            headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
            json={"model": cfg["model"], "temperature": 0,
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        )
        return r.json()["choices"][0]["message"]["content"]
    if cfg["provider"] == "gemini":
        r = _post_with_retry(
            f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent",
            timeout=timeout,
            headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0},
            },
        )
        parts = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
    url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    r = _post_with_retry(
        f"{url}/api/chat", timeout=timeout,
        json={"model": cfg["model"], "stream": False, "options": {"temperature": 0},
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
    )
    return r.json()["message"]["content"]


# -------------------------------------------------------------------- evidence
class Evidence:
    def __init__(self):
        self.items: list[dict] = []
        self.count = {"F": 0, "P": 0, "D": 0, "R": 0}

    def add(self, kind: str, text: str, **meta) -> str:
        self.count[kind] += 1
        eid = f"{kind}{self.count[kind]}"
        self.items.append(dict(id=eid, kind=kind, kind_label=KIND_LABEL[kind], text=text, **meta))
        return eid

    def block(self) -> str:
        return "\n".join(f"[{e['id']}] {e['kind_label']}: {e['text']}" for e in self.items)

    def ids(self) -> set[str]:
        return {e["id"] for e in self.items}


ORDER_RE = re.compile(r"\border\s*(?:id|#|no\.?|number)?\s*#?\s*(\d{1,7})\b", re.I)
ITEM_RE = re.compile(r"\b((?:FOODS|HOBBIES|HOUSEHOLD)_\d_\d{3})\b", re.I)


def find_entities(q: str, vendor_finder: Callable[[str], list[str]],
                  item_finder: Optional[Callable[[str], list[str]]] = None) -> dict:
    ql = q.lower()
    items = [m.upper() for m in ITEM_RE.findall(q)][:2]
    if item_finder:
        for it in item_finder(q):
            if it not in items and len(items) < 2:
                items.append(it)
    return dict(
        orders=[int(m) for m in ORDER_RE.findall(q)][:2],
        items=items,
        vendors=vendor_finder(q),
        topic_model=any(w in ql for w in ("model", "accuracy", "auc", "baseline", "machine learning", "calibrat", "threshold", "shap")),
        topic_supplier=any(w in ql for w in ("supplier", "vendor", "seller")),
        topic_inventory=any(w in ql for w in ("inventory", "stock", "shortage", "m5", "demand")),
    )


def _fmt_pct(p) -> str:
    v = round(100 * float(p))
    if v >= 100:
        return "over 99%"
    if v <= 0:
        return "under 1%"
    return f"{v}%"


def gather(question: str, tools: dict, kb: KnowledgeBase, use_retrieval: bool = True, dataset_id: str = "default") -> tuple[Evidence, dict, list[dict]]:
    ev = Evidence()
    ent = find_entities(question, tools["find_vendors"], tools.get("find_items"))
    recs: list[dict] = []
    for oid in ent["orders"]:
        order = tools["order"](oid)
        if not order:
            ev.add("F", f"Order {oid} was not found in the active dataset.", source="database" if dataset_id == "default" else dataset_id)
            continue
        sched_days = int(order["scheduled_days"])
        fact = (f"Order {oid}: placed {order['order_date']}, shipping mode {order['shipping_mode']} "
                f"(scheduled {sched_days} day{'s' if sched_days != 1 else ''}), market {order['market']}, region {order['order_region']}, "
                f"customer segment {order['customer_segment']}, order value {round(float(order['order_sales']), 2)}.")
        ev.add("F", fact, source="database: shipments" if dataset_id == "default" else f"upload: {dataset_id}")
        if order.get("in_test_period"):
            act_days = int(order["actual_days"])
            ev.add("F", f"Order {oid} is in the historical test period; its recorded outcome was "
                        f"{'late' if order['is_late'] else 'not late'} ({act_days} actual shipping day{'s' if act_days != 1 else ''}).",
                   source="database: shipments (replay)")
        pred = tools["predict"](order)
        top = (pred.get("explanation") or {}).get("top", [])[:3]
        ev.add("P", f"For order {oid} the model ({pred['model']}) gives a calibrated delay probability of "
                    f"{_fmt_pct(pred['probability'])} ({pred['band']} band); prediction set: {pred['prediction_set_text']}.",
               source="ML model")
        if top:
            ev.add("P", f"Largest SHAP contributions for order {oid}: " +
                   "; ".join(f"{c['label']} = {c['value']} ({'+' if c['contribution'] > 0 else ''}{round(100 * c['contribution'], 1)} points)" for c in top) +
                   ". These explain the model, not proven causes.", source="ML model (SHAP)")
        recs += tools["recs_shipment"](order, pred)
    for vname in ent["vendors"]:
        v = tools["vendor"](vname)
        if not v:
            continue
        vv = v["vendor"]
        ev.add("F", f"{vv['vendor']}: {vv['orders']} shipments, {vv['late_pct']}% handed to the carrier after the shipping deadline, "
                    f"smoothed late rate {_fmt_pct(vv['smoothed_late_rate'])}, average {vv['avg_days_late_when_late']} days late when late, "
                    f"median {vv['median_lead_time_days']} days from order to carrier.",
               source="outputs: Olist seller scores" if dataset_id == "default" else f"upload: {dataset_id}")
        ev.add("P", f"Supplier risk score for {vv['vendor']}: {vv['risk_score']} out of 100 ({vv['risk_level']}). "
                    f"This is a transparent weighted score, not a machine-learning prediction.", source="rule-based score")
        recs += tools["recs_supplier"](vv)
    for item in ent["items"]:
        it = tools["item"](item)
        if not it:
            ev.add("F", f"Item {item} is not among the modelled items.", source="outputs: m5" if dataset_id == "default" else f"upload: {dataset_id}")
            continue
        i = it["item"]
        a = it["assumptions"]
        if i.get("is_upload_item"):
            ev.add("F", f"Item {i['item_id']} ({i['dept_id']}): daily demand {i['recent_daily_sales']} units per day, "
                        f"stock on hand {i['assumed_on_hand']} units ({a['stock_cover_days']} days of supply).",
                   source=f"upload: {dataset_id}")
            ev.add("P", f"Status for {i['item_id']}: {i['status']} ({i['days_of_supply']} days of cover against a "
                        f"{a['lead_time_days']}-day lead time; estimated shortage risk {_fmt_pct(i['shortage_probability'])}).",
                   source="inventory rule")
        else:
            ev.add("F", f"Item {i['item_id']} ({i['dept_id']}): recent average sales {i['recent_daily_sales']} units per day. "
                        f"ASSUMED stock {i['assumed_on_hand']} units ({a['stock_cover_days']} days of cover assumption; M5 has no real stock data).",
                   source="outputs: m5")
            if i.get("sales_stopped_flag"):
                ev.add("F", f"Sales stopped: it usually sells about {i.get('longrun_daily_sales')} per day "
                            f"but sold {i['recent_daily_sales']} per day in the last 28 days - it may already be out of stock (M5 cannot confirm).",
                       source="outputs: m5")
            ev.add("P", f"Forecast for {i['item_id']}: {i['forecast_daily']} units per day; {i['days_of_cover']} days of cover against a "
                        f"{a['lead_time_days']}-day lead time; shortage probability {_fmt_pct(i['shortage_probability'])}; status {i['status']}.",
                   source="M5 forecast model")
        recs += tools["recs_inventory"](i)
    if ent["topic_model"] and not ent["orders"]:
        m = tools["model_summary"]()
        if m:
            ev.add("F", m, source="outputs: model_metrics.json" if dataset_id == "default" else f"upload: {dataset_id}")
    if ent["topic_supplier"] and not ent["vendors"]:
        s = tools["supplier_summary"]()
        if s:
            ev.add("F", s, source="outputs: Olist supplier summary" if dataset_id == "default" else f"upload: {dataset_id}")
    if ent["topic_inventory"] and not ent["items"]:
        s = tools["inventory_summary"]()
        if s:
            ev.add("F", s, source="outputs: m5 summary" if dataset_id == "default" else f"upload: {dataset_id}")
    if dataset_id != "default" and not ev.items and "overview_summary" in tools:
        ql = question.lower()
        if any(w in ql for w in ("overview", "summary", "dataset", "upload", "how many", "rows", "late", "order", "alert", "shipment")):
            ov_s = tools["overview_summary"]()
            if ov_s:
                ev.add("F", ov_s, source=f"upload: {dataset_id}")
    if use_retrieval:
        for h in kb.search(question, k=3):
            ev.add("D", h["text"], doc_id=h["id"], title=h["title"], section=h["section"], score=h["score"], source=h["path"])
        for r in recs:
            for d in r["docs"][:1]:
                if d not in {e.get("doc_id") for e in ev.items}:
                    hit = next((c for c in kb.chunks if c.cite_id == d), None)
                    if hit:
                        ev.add("D", hit.text, doc_id=hit.cite_id, title=hit.title, section=hit.section, score=None, source=hit.path)
    seen = set()
    for r in recs:
        if r["code"] in seen:
            continue
        seen.add(r["code"])
        ev.add("R", f"{r['text']} (rule {r['code']}, source {r['source']})", code=r["code"], source="recommendation rules")
    return ev, ent, recs


# -------------------------------------------------------------------- answer + checks
NUM_RE = re.compile(r"(?<![A-Za-z_#\d])(\d+(?:[.,]\d+)?)\s*(%|percent)?")


def _numbers_in(text: str) -> set[str]:
    out = set()
    for n, pct in NUM_RE.findall(text):
        n = n.replace(",", "")
        try:
            v = float(n)
        except ValueError:
            continue
        out.add(f"{v:g}")
        if pct or v > 1:
            out.add(f"{v / 100:g}")
        if v <= 1:
            out.add(f"{round(v * 100, 1):g}")
            out.add(f"{round(v * 100):g}")
    return out


def check_answer(answer: str, ev: Evidence) -> dict:
    cited = re.findall(r"\[([FPDR]\d+)\]", answer)
    bad = sorted(set(c for c in cited if c not in ev.ids()))
    allowed = _numbers_in(ev.block()) | _numbers_in(" ".join(KIND_LABEL.values()))
    body = re.sub(r"\[[FPDR]\d+\]", "", answer)
    unsupported = []
    for n, pct in NUM_RE.findall(body):
        v = n.replace(",", "")
        try:
            f = float(v)
        except ValueError:
            continue
        if f in (1, 2, 3, 4, 5) and not pct:   # list numbering / tiny counts
            continue
        if f"{f:g}" not in allowed:
            unsupported.append(n + (pct or ""))
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", answer.strip()) if len(s) > 25]
    uncited = [s for s in sentences if not re.search(r"\[[FPDR]\d+\]", s) and not s.lower().startswith(("i could not", "i don't have", "the approved sources"))]
    return dict(citations_used=sorted(set(cited)), invalid_citations=bad, unsupported_numbers=sorted(set(unsupported)),
                sentences_without_citation=len(uncited), grounded=not bad and not unsupported)


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def _cite_sentence(sentence: str, eid: str) -> str:
    s = sentence.strip()
    if s and s[-1] in ".!?":
        return f"{s[:-1]} [{eid}]{s[-1]}"
    return f"{s} [{eid}]."


def _clean_rule_text(text: str) -> str:
    return re.sub(r"\s*\(rule [^)]+\)\s*$", "", text.strip()).rstrip(".")


def _append_actions_and_context(lines: list[str], rules: list[dict], docs: list[dict]) -> None:
    if rules:
        lines.append("")
        lines.append("What you could do:")
        for r in rules[:2]:
            lines.append(f"- {_clean_rule_text(r['text'])} [{r['id']}].")
    if docs:
        first = _split_sentences(docs[0]["text"])
        if first:
            lines.append("")
            lines.append(_cite_sentence(first[0], docs[0]["id"]))


def offline_answer(question: str, ev: Evidence, dataset_id: str = "default") -> str:
    groups = {k: [e for e in ev.items if e["kind"] == k] for k in "FPDR"}
    if not any(groups[k] for k in "FPDR"):
        if dataset_id != "default":
            return ("I don't have that in this dataset or the general guides, so I will not guess. "
                    "Try asking about the orders, suppliers, inventory items, alerts, or model results in this dataset.")
        return ("I could not find evidence for this question in the project database, the model outputs or the approved "
                "documents, so I will not guess. Try naming an order id, an M5 item id (e.g. FOODS_3_090) or a seller id as shown in the Suppliers tab.")

    lines: list[str] = []
    p0 = groups["P"][0] if groups["P"] else None
    f0 = groups["F"][0] if groups["F"] else None

    # 1) Shipment order reply
    m_ord = re.match(r"For order (\d+) the model \(([^)]+)\) gives a calibrated delay probability of (.+?) \((\w+) band\)", p0["text"]) if p0 else None
    if m_ord:
        oid, _model, prob, band = m_ord.groups()
        lead = (f"Yes - order {oid} looks high risk ({prob} chance of being late) [{p0['id']}]." if band == "High"
                else f"Order {oid} has medium delay risk ({prob} chance of being late) [{p0['id']}]." if band == "Medium"
                else f"No - order {oid} looks low risk ({prob} chance of being late) [{p0['id']}].")
        lines.append(lead)
        why: list[str] = []
        for f_item in groups["F"]:
            mf = re.match(rf"Order {oid}: placed [^,]+, shipping mode ([^ (]+(?: [^ (]+)*) \(scheduled (\d+) days?\), market ([^,]+),", f_item["text"])
            if mf:
                mode, sched, market = mf.groups()
                why.append(f"It uses {mode} shipping ({sched} scheduled day{'s' if int(sched) != 1 else ''}) in {market} [{f_item['id']}].")
                break
        for p_item in groups["P"][1:]:
            if p_item["text"].startswith(f"Largest SHAP contributions for order {oid}: "):
                body = p_item["text"].split(": ", 1)[1].split(". These explain")[0]
                factors = " and ".join(part.strip() for part in body.split(";")[:2])
                why.append(f"The top model drivers are {factors} (model contributions, not proven causes) [{p_item['id']}].")
                break
        if why:
            lines.append(" ".join(why))
        _append_actions_and_context(lines, groups["R"], groups["D"])
        return "\n".join(lines)

    # 2) Supplier / seller reply
    m_sup = re.match(r"Supplier risk score for ([^:]+): ([\d.]+) out of 100 \((\w+)\)\.", p0["text"]) if p0 else None
    if m_sup:
        vendor, score, level = m_sup.groups()
        lead = (f"Yes - {vendor} is high risk with a score of {score} out of 100 [{p0['id']}]." if level == "High"
                else f"{vendor} is medium risk with a score of {score} out of 100 [{p0['id']}]." if level == "Medium"
                else f"No - {vendor} looks low risk with a score of {score} out of 100 [{p0['id']}].")
        lines.append(lead)
        why = []
        if f0:
            mf = re.match(r"[^:]+: (\d+) shipments, ([\d.]+)% handed to the carrier after the shipping deadline, smoothed late rate ([^,]+), average ([^ ]+) days late when late", f0["text"])
            if mf:
                orders, late_pct, _sm, avg_late = mf.groups()
                why.append(f"Out of {orders} shipments, {late_pct}% missed the shipping deadline (averaging {avg_late} days late when delayed) [{f0['id']}].")
        why.append(f"This is a transparent weighted score from past hand-overs, not a machine-learning prediction [{p0['id']}].")
        lines.append(" ".join(why))
        _append_actions_and_context(lines, groups["R"], groups["D"])
        return "\n".join(lines)

    # 3) Inventory M5 item reply
    m_item = re.match(r"Forecast for ([^:]+): ([\d.]+) units per day; ([\d.]+) days of cover against a (\d+)-day lead time; shortage probability (.+?); status (\w+)\.", p0["text"]) if p0 else None
    if m_item:
        item_id, fc, doc, lead_days, prob, status = m_item.groups()
        lead = (f"Yes - {item_id} is Critical with a {prob} chance of a shortage [{p0['id']}]." if status == "Critical"
                else f"Keep an eye on {item_id} - it is marked Reorder ({prob} chance of a shortage) [{p0['id']}]." if status == "Reorder"
                else f"No - {item_id} looks OK right now ({prob} chance of a shortage) [{p0['id']}].")
        lines.append(lead)
        why = []
        for f_item in groups["F"]:
            if f_item["text"].startswith("Sales stopped:"):
                why.append(_cite_sentence(f_item["text"], f_item["id"]))
                break
        why.append(f"Demand is forecast at {fc} units per day, leaving {doc} days of cover against a {lead_days}-day lead time [{p0['id']}].")
        if f0:
            mf = re.search(r"ASSUMED stock (\d+) units \((\d+) days of cover assumption", f0["text"])
            if mf:
                assumed, cover = mf.groups()
                why.append(f"This uses an assumed stock of {assumed} units ({cover} days cover), as M5 has no real stock records [{f0['id']}].")
        lines.append(" ".join(why))
        _append_actions_and_context(lines, groups["R"], groups["D"])
        return "\n".join(lines)

    # 4) General / topic / missing-entity reply (2-3 concise sentences)
    chosen: list[str] = []
    words = 0
    for item in (groups["F"][:1] + groups["P"][:1] + groups["D"][:2]):
        for sent in _split_sentences(item["text"])[:2]:
            w = len(sent.split())
            if chosen and words + w > 110:
                break
            chosen.append(_cite_sentence(sent, item["id"]))
            words += w
            if len(chosen) >= 3:
                break
        if len(chosen) >= 3:
            break
    if groups["R"]:
        lines.append(" ".join(chosen))
        _append_actions_and_context(lines, groups["R"], [])
        return "\n".join(lines)
    return " ".join(chosen)


def answer(question: str, tools: dict, kb: KnowledgeBase, use_retrieval: bool = True,
           force_offline: bool = False, dataset_id: str = "default") -> dict:
    t0 = time.time()
    ev, ent, recs = gather(question, tools, kb, use_retrieval, dataset_id=dataset_id)
    cfg = llm_config()
    mode = "offline"
    note = None
    text = None
    if cfg["ready"] and not force_offline:
        try:
            if ev.items:
                user = f"Question: {question}\n\nEvidence:\n{ev.block()}\n\nAnswer the question using only this evidence, with citations."
            else:
                msg = "I don't have that in this dataset." if dataset_id != "default" else "the approved sources do not contain the answer."
                user = f"Question: {question}\n\nEvidence: (none found)\n\nSay clearly: {msg}"
            text = call_llm(SYSTEM_PROMPT, user).strip()
            mode = f"llm:{cfg['provider']}:{cfg['model']}"
        except Exception as e:  # network, key, quota ...
            note = f"Language model unavailable ({type(e).__name__}); showing the offline evidence summary instead."
    if text is None:
        text = offline_answer(question, ev, dataset_id=dataset_id)
    checks = check_answer(text, ev)
    return dict(question=question, answer=text, mode=mode, note=note, retrieval_used=use_retrieval,
                evidence=ev.items, entities=ent, recommendations=recs, checks=checks,
                abstained=not ev.items, seconds=round(time.time() - t0, 2), dataset_id=dataset_id)


def answer_without_retrieval(question: str) -> dict:
    """Ablation: the language model alone, no database facts and no documents."""
    cfg = llm_config()
    if not cfg["ready"]:
        return dict(available=False, reason="No language model configured.")
    text = call_llm("You are a helpful supply-chain assistant. Answer briefly.", question)
    return dict(available=True, answer=text, mode=f"llm-only:{cfg['provider']}:{cfg['model']}")
