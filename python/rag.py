"""
Retrieval for the assistant (the "R" in RAG).

* Approved documents live in knowledge/approved/*.md (written by the project team).
* Result cards are GENERATED from the real model outputs into knowledge/generated/
  by build_cards(), so every number the assistant can cite comes from a file the
  pipeline produced - never typed by hand.
* Documents are split at "## " headings into small sections ("chunks").
* Search uses TF-IDF (scikit-learn) + cosine similarity. No vector database is
  needed for ~100 chunks, and structured facts (order details, scores) are NOT put
  here at all - they are read live from the database / API.

Run:  python python/rag.py          (rebuild the generated result cards)
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KNOWLEDGE_DIR, OUTPUTS  # noqa: E402

APPROVED = KNOWLEDGE_DIR / "approved"
GENERATED = KNOWLEDGE_DIR / "generated"
METHOD_DOCS = {"KB-04", "KB-05", "KB-06", "KB-07", "KB-08", "KB-09"}
MIN_SCORE = 0.08


@dataclass
class Chunk:
    doc_id: str
    title: str
    section: str
    text: str
    doc_type: str
    path: str

    @property
    def cite_id(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.section.lower()).strip("-")
        return f"{self.doc_id}#{slug}"


def _front_matter(text: str) -> tuple[dict, str]:
    meta = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        for line in text[3:end].strip().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        text = text[end + 4:]
    return meta, text


def load_chunks(include_generated: bool = True, doc_ids: set[str] | None = None) -> list[Chunk]:
    chunks: list[Chunk] = []
    folders = (APPROVED, GENERATED) if include_generated else (APPROVED,)
    for folder in folders:
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.md")):
            meta, body = _front_matter(path.read_text(encoding="utf-8"))
            doc_id = meta.get("id", path.stem)
            if doc_ids is not None and doc_id not in doc_ids:
                continue
            title = meta.get("title", path.stem)
            parts = re.split(r"^## ", body, flags=re.M)
            for part in parts:
                part = part.strip()
                if not part or "\n" not in part:
                    continue
                head, txt = part.split("\n", 1)
                txt = " ".join(txt.split())
                if txt:
                    chunks.append(Chunk(doc_id, title, head.strip(), txt, meta.get("type", "document"),
                                        path.relative_to(KNOWLEDGE_DIR.parent).as_posix()))
    return chunks


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk] | None = None):
        self.reload(chunks)

    def reload(self, chunks: list[Chunk] | None = None) -> None:
        self.chunks = chunks if chunks is not None else load_chunks()
        corpus = [f"{c.title} {c.section} {c.section} {c.text}" for c in self.chunks] or ["empty"]
        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english", min_df=1)
        self.matrix = self.vec.fit_transform(corpus)
        an = self.vec.build_analyzer()
        self._terms = [set(t for t in an(c) if " " not in t) for c in corpus]
        self._an = an

    @classmethod
    def for_upload(cls, cards: list[dict]) -> "KnowledgeBase":
        """General method guides plus only the active uploaded dataset's generated cards."""
        chunks = load_chunks(include_generated=False, doc_ids=METHOD_DOCS)
        for card in cards:
            doc_id = card["doc_id"]
            title = card["title"]
            path = card.get("path", "uploaded dataset")
            for heading, txt in card.get("sections", []):
                clean_txt = " ".join(str(txt).split())
                if clean_txt:
                    chunks.append(Chunk(doc_id, title, heading, clean_txt, "uploaded dataset card", path))
        return cls(chunks)

    def search(self, query: str, k: int = 4, min_score: float = MIN_SCORE) -> list[dict]:
        if not self.chunks or not query.strip():
            return []
        q = self.vec.transform([query])
        sims = (self.matrix @ q.T).toarray().ravel()
        order = np.argsort(-sims)[:k]
        q_terms = set(t for t in self._an(query) if " " not in t)
        out = []
        for i in order:
            overlap = len(q_terms & self._terms[i])
            # need real topical overlap: 2+ shared words, or 1 shared word with a strong score
            if sims[i] < min_score or (overlap < 2 and sims[i] < 0.25):
                continue
            c = self.chunks[i]
            out.append(dict(id=c.cite_id, doc_id=c.doc_id, title=c.title, section=c.section, text=c.text,
                            doc_type=c.doc_type, path=c.path, score=round(float(sims[i]), 4)))
        return out

    def documents(self) -> list[dict]:
        seen = {}
        for c in self.chunks:
            d = seen.setdefault(c.doc_id, dict(doc_id=c.doc_id, title=c.title, type=c.doc_type, path=c.path, sections=[]))
            d["sections"].append(c.section)
        return list(seen.values())


# ------------------------------------------------------------- generated cards
def _card(doc_id: str, title: str, sections: list[tuple[str, str]]) -> str:
    body = "\n\n".join(f"## {h}\n{t}" for h, t in sections)
    return f"---\nid: {doc_id}\ntitle: {title}\ntype: generated result card\nauthor: generated by python/rag.py from pipeline outputs\n---\n{body}\n"


def build_cards() -> list[str]:
    GENERATED.mkdir(parents=True, exist_ok=True)
    for old in GENERATED.glob("*.md"):
        old.unlink()
    made = []
    mpath = OUTPUTS / "model_metrics.json"
    if mpath.exists():
        m = json.loads(mpath.read_text(encoding="utf-8"))
        ch = m["chosen_model"]
        t = m["test_results"]
        rule = t["Business rule (shipping mode)"]
        cm = m["chosen_model_test"]["calibrated_at_chosen_threshold"]
        boot = m["ml_vs_rule"]["bootstrap_auc_difference_vs_rule"]
        bands = m["risk_bands"]["test_summary"]
        conf = m["conformal"]
        sections = [
            ("Chosen shipment model",
             f"The shipment-delay model is {ch}, chosen on validation data by the highest ROC-AUC. Model version: {m['model_version']}. "
             f"It was trained on {m['rows']['train']} orders and tested once on the newest {m['rows']['test']} orders "
             f"({m['date_ranges']['test'][0][:10]} to {m['date_ranges']['test'][1][:10]})."),
            ("Test performance compared with baselines",
             "; ".join(f"{k}: ROC-AUC {v['roc_auc']}, PR-AUC {v['pr_auc']}, Brier {v['brier']}" for k, v in t.items()
                       if k in m["models_compared"]) + "."),
            ("Does machine learning add value over the business rule",
             f"On the test orders the chosen model's ROC-AUC is {t[ch]['roc_auc']} against {rule['roc_auc']} for the shipping-mode rule. "
             f"A paired bootstrap gives an average difference of {boot['mean_difference']} with a 95 percent interval from "
             f"{boot['ci95'][0]} to {boot['ci95'][1]}. The gain is small because shipping mode carries most of the signal."),
            ("Calibration and alert threshold",
             f"Calibration method: {m['calibration']['method']}. Test Brier score {m['calibration']['brier_raw']} before and "
             f"{m['calibration']['brier_calibrated']} after calibration; expected calibration error {m['calibration']['ece_raw']} before "
             f"and {m['calibration']['ece_calibrated']} after. The alert threshold is {m['decision']['threshold']}; at this threshold "
             f"the test period has recall {cm['recall']}, precision {cm['precision']}, {cm['false_alarms']} false alarms and "
             f"{cm['missed_delays']} missed delays."),
            ("Risk bands on the test period",
             " ".join(f"{b} band: {v['orders']} orders, real late rate {v['actual_late_rate']}." for b, v in bands.items())),
            ("Prediction sets on the test period",
             f"Target coverage {conf['target_coverage']}, observed coverage {conf['observed_coverage']}. Share of orders whose set is "
             f"late only: {conf['set_share']['late']}, on time only: {conf['set_share']['on_time']}, uncertain: {conf['set_share']['uncertain']}."),
        ]
        nr = m.get("experiments", {}).get("rule_with_noon_cutoff")
        if nr:
            b = nr["bootstrap_model_minus_rule"]
            sections.append(("Noon cut-off rule compared with the model",
                             f"In the training data, Same Day orders placed before 12:00 had a late rate of {nr['same_day_train_late_rate_before_noon']} "
                             f"and those placed from 12:00 had {nr['same_day_train_late_rate_after_noon']}. A rule using shipping mode plus this noon "
                             f"cut-off reaches test ROC-AUC {nr['rule_test_roc_auc']} against {nr['model_test_roc_auc']} for the model "
                             f"(model minus rule {b['mean_difference']}, 95 percent interval {b['ci95'][0]} to {b['ci95'][1]}). "
                             "This finding came from investigating the order-hour SHAP signal."))
        sp = OUTPUTS / "shap_global.json"
        if sp.exists():
            s = json.loads(sp.read_text(encoding="utf-8"))
            top = ", ".join(f"{g['label']} ({g['mean_abs_shap']})" for g in s["global_importance"][:5])
            st = s["stability"]
            sections.append(("Most influential inputs (SHAP)",
                             f"Average absolute SHAP contribution on {s['rows_explained']} test orders: {top}. With a different background sample "
                             f"the ranking correlation was {st['background_swap_rank_spearman']} and the top factor agreed for "
                             f"{st['background_swap_top_feature_agreement']} of orders."))
        (GENERATED / "KB-G1_shipment_model_results.md").write_text(_card("KB-G1", "Shipment model results (generated)", sections), encoding="utf-8")
        made.append("KB-G1")
    m5 = OUTPUTS / "m5" / "summary.json"
    if m5.exists():
        s = json.loads(m5.read_text(encoding="utf-8"))
        if s.get("available"):
            ms = s["mean_scores"]
            wq = s["warning_quality"]["model"]
            a = s["assumptions"]
            sections = [
                ("Forecast accuracy",
                 f"Store {s['data']['store']}, {s['data']['items']} items, rolling backtest of {len(s['folds'])} windows of {s['horizon_days']} days. "
                 + "; ".join(f"{k}: WAPE {v['wape']}, RMSSE {v['rmsse']}, MAE {v['mae']}" for k, v in ms.items()) + "."),
                ("Shortage warnings under the stock assumption",
                 f"Assumptions: {a['stock_cover_days']} days of stock cover, {a['lead_time_days']}-day lead time, service level {a['service_level']}. "
                 f"Status counts: {s['status_counts']}. Warnings {wq['warnings']}, of which {wq['true_warnings']} were followed by real sales "
                 f"exceeding the assumed stock within the lead time; {wq['missed_shortages']} such cases were missed."),
            ]
            (GENERATED / "KB-G2_inventory_results.md").write_text(_card("KB-G2", "Inventory (M5) results (generated)", sections), encoding="utf-8")
            made.append("KB-G2")
    sc = OUTPUTS / "suppliers" / "summary.json"
    if sc.exists():
        s = json.loads(sc.read_text(encoding="utf-8"))
        if s.get("available"):
            k = s["kpis"]
            sections = [("Supplier shipping performance",
                         f"Olist marketplace: {k['lines']} seller shipments from {k['vendors_total']} sellers; {k['late_rate_pct']} percent were handed "
                         f"to the carrier after the seller's shipping deadline. {k['vendors_ranked']} sellers ranked, {k['high_risk_vendors']} in the "
                         f"High band. Median days late when late: {k['median_days_late_when_late']}.")]
            if k.get("customer_late_rate_when_seller_late_pct") is not None:
                sections.append(("Effect of late sellers on customers",
                                 f"Customers received the order after the promised date in {k['customer_late_rate_when_seller_late_pct']} percent of "
                                 f"shipments where the seller was late, against {k['customer_late_rate_when_seller_on_time_pct']} percent when the seller "
                                 "was on time. This is an association, not proof of cause."))
            dm = s.get("delay_model", {})
            if dm.get("available"):
                ch = dm["chosen_model"]
                rule = "Business rule (seller's past late rate)"
                sections.append(("Seller delay model",
                                 f"Chosen model {ch}: test ROC-AUC {dm['test_results'][ch]['roc_auc']}; seller-history rule "
                                 f"{dm['test_results'][rule]['roc_auc']}; dummy {dm['test_results']['Dummy baseline']['roc_auc']}."))
            (GENERATED / "KB-G3_supplier_results.md").write_text(_card("KB-G3", "Supplier (Olist) results (generated)", sections), encoding="utf-8")
            made.append("KB-G3")
    return made


if __name__ == "__main__":
    made = build_cards()
    kb = KnowledgeBase()
    print(f"Generated cards: {made or 'none (run the pipeline first)'}; knowledge base has {len(kb.chunks)} sections "
          f"from {len(kb.documents())} documents.")
