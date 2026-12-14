"""
Evaluate the assistant (retrieval + answers) on knowledge/eval/questions.json.

Always measured (no language model needed):
  * Retrieval hit@1 and hit@3 : is an expected document section among the top results?
  * MRR                       : how high the first correct section is ranked
  * Abstention                : for unanswerable questions, does the system decline?
  * Grounding of the OFFLINE answers: valid citations, numbers found in the evidence

Measured only when a language model is configured in .env (LLM_PROVIDER + key):
  * RAG vs no-RAG ablation: the same questions answered (a) with evidence and
    citations, (b) by the language model alone. For both we count invalid citations,
    numbers that do not appear in the evidence, and declines on unanswerable questions.

Run:  python python/eval_rag.py                  -> outputs/rag_eval.json
      python python/eval_rag.py --only-llm       -> skip offline, run LLM ablation
      python python/eval_rag.py --delay 5        -> seconds between LLM requests
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import KNOWLEDGE_DIR, OUTPUTS, write_json  # noqa: E402
from rag import KnowledgeBase  # noqa: E402

DECLINE_WORDS = ("could not find", "do not contain", "does not contain", "not contain the answer", "no evidence", "cannot answer")
OUT_PATH = OUTPUTS / "rag_eval.json"


def _agg(res: list[dict]) -> dict:
    return dict(
        answers=len(res),
        answers_with_unsupported_numbers=sum(1 for r in res if r["unsupported_numbers"]),
        unanswerable_declined=sum(1 for r in res if not r["answerable"] and r["declined"]),
        answerable_wrongly_declined=sum(1 for r in res if r["answerable"] and r["declined"]),
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate assistant retrieval and RAG vs no-RAG grounding.")
    ap.add_argument("--delay", type=float, default=5.0, help="Seconds to wait between LLM requests (default: 5)")
    ap.add_argument("--only-llm", action="store_true", help="Skip the offline evaluation and run only the LLM ablation")
    args = ap.parse_args()

    qs = json.loads((KNOWLEDGE_DIR / "eval" / "questions.json").read_text(encoding="utf-8"))["questions"]
    kb = KnowledgeBase()

    prev = json.loads(OUT_PATH.read_text(encoding="utf-8")) if (args.only_llm and OUT_PATH.exists()) else None
    if prev and all(k in prev for k in ("retrieval", "abstention", "offline_answers", "per_question")):
        rows = prev["per_question"]
        retrieval = prev["retrieval"]
        abstention = prev["abstention"]
        offline = {k: v for k, v in prev["offline_answers"].items() if k != "error"}
    else:
        rows = []
        for q in qs:
            hits = kb.search(q["question"], k=3)
            ids = [h["id"] for h in hits]
            rank = next((i + 1 for i, h in enumerate(ids) if h in q["expected_docs"]), None)
            rows.append(dict(id=q["id"], answerable=q["answerable"], retrieved=ids, first_correct_rank=rank,
                             hit1=rank == 1, hit3=rank is not None, declined=len(hits) == 0))
        ans = [r for r in rows if r["answerable"]]
        un = [r for r in rows if not r["answerable"]]
        retrieval = dict(questions=len(ans), hit_at_1=round(sum(r["hit1"] for r in ans) / len(ans), 4),
                         hit_at_3=round(sum(r["hit3"] for r in ans) / len(ans), 4),
                         mrr=round(sum(1 / r["first_correct_rank"] for r in ans if r["first_correct_rank"]) / len(ans), 4),
                         false_declines=sum(r["declined"] for r in ans))
        abstention = dict(questions=len(un), correctly_declined=sum(r["declined"] for r in un))
        offline = dict(answers=0, invalid_citations=0, unsupported_numbers=0)

    def save(llm_part: dict) -> dict:
        out = dict(
            retrieval=retrieval,
            abstention=abstention,
            offline_answers=offline,
            llm_ablation=llm_part,
            per_question=rows,
            note="Small project-written question set; results show behaviour, not general accuracy.",
        )
        write_json(OUT_PATH, out)
        return out

    llm_part = dict(run=False, reason="No language model configured (set LLM_PROVIDER and an API key in .env).")
    try:
        os.environ.setdefault("SCS_EVAL", "1")
        import assistant
        import v3_api
        from common import get_engine
        v3_api.init(get_engine())
        tools = v3_api.tools()
        if not args.only_llm:
            for q in qs:
                r = assistant.answer(q["question"], tools, kb, force_offline=True)
                offline["answers"] += 1
                offline["invalid_citations"] += len(r["checks"]["invalid_citations"])
                offline["unsupported_numbers"] += len(r["checks"]["unsupported_numbers"])
            save(llm_part)

        cfg = assistant.llm_config()
        if cfg["ready"]:
            rag_res, plain_res = [], []
            total_calls = len(qs) * 2
            done = 0
            for q in qs:
                if done > 0 and args.delay > 0:
                    time.sleep(args.delay)
                r = assistant.answer(q["question"], tools, kb)
                done += 1
                print(f"{q['id']} with-RAG done ({done}/{total_calls})", flush=True)
                rag_res.append(dict(id=q["id"], answerable=q["answerable"], mode=r["mode"], note=r["note"],
                                    **r["checks"], declined=any(w in r["answer"].lower() for w in DECLINE_WORDS)))

                if args.delay > 0:
                    time.sleep(args.delay)
                p = assistant.answer_without_retrieval(q["question"])
                done += 1
                print(f"{q['id']} without-RAG done ({done}/{total_calls})", flush=True)
                ev = assistant.Evidence()
                for h in kb.search(q["question"], k=3):
                    ev.add("D", h["text"])
                chk = assistant.check_answer(p["answer"], ev)
                plain_res.append(dict(id=q["id"], answerable=q["answerable"], unsupported_numbers=chk["unsupported_numbers"],
                                      declined=any(w in p["answer"].lower() for w in DECLINE_WORDS)))

                llm_part = dict(
                    run=True,
                    model=cfg,
                    with_rag=_agg(rag_res),
                    without_rag=_agg(plain_res),
                    invalid_citations_with_rag=sum(len(x["invalid_citations"]) for x in rag_res),
                    detail=dict(with_rag=rag_res, without_rag=plain_res),
                )
                save(llm_part)
    except Exception as e:  # database not reachable, rate limit, etc.
        if args.only_llm:
            llm_part = dict(llm_part, error=f"{type(e).__name__}: {e}")
        else:
            offline["error"] = f"{type(e).__name__}: {e}"

    save(llm_part)
    print("Retrieval:", retrieval)
    print("Abstention:", abstention)
    print("Offline answers:", offline)
    print("LLM ablation:", "run" if llm_part.get("run") else llm_part.get("reason") or llm_part.get("error"))


if __name__ == "__main__":
    main()
