# -*- coding: utf-8 -*-
"""In-house similarity screening -- an honest substitute for institutional iThenticate.

WHAT THIS IS
  (A) exact n-gram containment of the TCE manuscript body against *self* corpora
      (accepted JoI paper, ICLT short version);
  (B) the same against an *external* corpus built on the spot: abstracts of every
      DOI-bearing reference + an OpenAlex keyword pool;
  (C) maximal verbatim token runs (a copied sentence shows up as a long run);
  (D) two controls that decide how much (B) is worth:
        P  positive control - plant a 25-token slice of a real abstract into the
           manuscript token stream and check it is detected;
        N  null baseline   - run the *published* JoI paper through the same
           external corpus. If JoI also matches nothing, the corpus has no power
           and "0%" must not be read as "clean".

WHAT THIS IS NOT
  Not a similarity percentage. It cannot see the web, theses, or paper mills.
Normalisation is the same as audit/_overlap2.py so numbers stay comparable to the
values already published in chatgpt/CHATGPT-FEEDBACK-13, plus one documented fix:
MDPI line-number tokens are stripped from the JoI dump.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(r"D:\Deepseek Harness\yolo\yolo26-detection\yolo26-detection扩展")
OUT = ROOT / "results" / "similarity_audit.json"
CACHE = ROOT / "audit" / "_simcache.json"
UA = "Mozilla/5.0 (compatible; dsh-similarity-audit/1.0; mailto:zzm1983@szpu.edu.cn)"

MARKUP = re.compile(
    r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?|"
    r"\$[^$]*\$|"
    r"[`*_#>|\[\]{}()]+|"
    r"\b(?:table|figure|fig|section|appendix|eq)\.?\s*\d+(?:\.\d+)*",
    re.IGNORECASE,
)
WORD = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")
LINENO = re.compile(r"\s{2,}\d{1,4}\s*$")
N_LIST = (4, 5, 8, 12, 20)


def words_from_text(text):
    text = text.lower()
    for ch in "\u2018\u2019\u201c\u201d":
        text = text.replace(ch, " ")
    return WORD.findall(MARKUP.sub(" ", text))


def grams(tokens, n):
    return {" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


# ------------------------------------------------------------------ manuscript
raw = (ROOT / "paper" / "MANUSCRIPT.md").read_text(encoding="utf-8")
cut = raw.find("\n# References")
if cut < 0:
    cut = raw.find("\n## References")
if cut < 0:
    cut = raw.rfind("References")
ms_tok = words_from_text(raw[:cut])
ms_sh = {n: grams(ms_tok, n) for n in N_LIST}
print(f"manuscript body: {len(ms_tok)} tokens; " + ", ".join(f"{n}-gram={len(ms_sh[n])}" for n in N_LIST))

# ---------------------------------------------------------------- self corpora
def joi_text():
    p = ROOT / "results" / "joi_accepted_text.txt"
    t = p.read_text(encoding="utf-8", errors="replace")
    return "\n".join(LINENO.sub("", ln) for ln in t.splitlines())


self_sources = {"JoI accepted (J. Imaging), MDPI line numbers stripped": joi_text()}
conf = ROOT / "paper" / "CONFERENCE.md"
if conf.exists():
    self_sources["ICLT short version (paper/CONFERENCE.md)"] = conf.read_text(encoding="utf-8", errors="replace")

# ------------------------------------------------------------ external corpus
def http_json(url, tries=3):
    last = "unreachable"
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (k + 1))
    return {"__error__": last}


cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {"crossref": {}, "openalex": {}}


def reconstruct_abs(inv):
    if not inv:
        return ""
    pos = {}
    for w, idxs in inv.items():
        for i in idxs:
            pos[i] = w
    return " ".join(pos[i] for i in sorted(pos))


def get_crossref(doi):
    if doi in cache["crossref"]:
        return cache["crossref"][doi]
    d = http_json("https://api.crossref.org/works/" + urllib.parse.quote(doi))
    msg = d.get("message", {}) if isinstance(d, dict) else {}
    out = {"title": (msg.get("title") or [""])[0], "abstract": msg.get("abstract") or "", "err": d.get("__error__")}
    cache["crossref"][doi] = out
    time.sleep(0.2)
    return out


def get_openalex_doi(doi):
    key = "doi:" + doi
    if key in cache["openalex"]:
        return cache["openalex"][key]
    d = http_json("https://api.openalex.org/works/https://doi.org/" + urllib.parse.quote(doi))
    out = {"title": d.get("title") or "", "abstract": reconstruct_abs(d.get("abstract_inverted_index")),
           "err": d.get("__error__")}
    cache["openalex"][key] = out
    time.sleep(0.2)
    return out


refblock = raw[raw.rfind("References"):]
dois = []
for m in re.finditer(r"doi:\s*(10\.[^\s;]+)", refblock):
    dois.append(m.group(1).rstrip(".,;)"))
dois = list(dict.fromkeys(dois))
print(f"reference DOIs: {len(dois)}")

external = {}
ref_cover = 0
for doi in dois:
    cr = get_crossref(doi)
    oa = get_openalex_doi(doi)
    txt = re.sub(r"<[^>]+>", " ", (cr.get("abstract") or oa.get("abstract") or ""))
    if len(words_from_text(txt)) >= 20:
        ref_cover += 1
    external["REF " + (cr.get("title") or oa.get("title") or doi)[:80]] = txt
    print(f"  {doi:42s} abs_chars={len(txt):5d}")

KEYWORDS = [
    "network calculus service curve measurement edge video analytics",
    "multi-camera video analytics object list bandwidth capacity",
    "camera frame rate capacity planning automotive Ethernet",
    "object detection edge device latency budget real-time",
    "collective perception message bandwidth connected automated driving",
    "sensor interface data rate automotive camera middleware",
]
pool_records = 0
for q in KEYWORDS:
    key = "search:" + q
    if key in cache["openalex"]:
        d = cache["openalex"][key]
    else:
        r = http_json("https://api.openalex.org/works?search=" + urllib.parse.quote(q)
                      + "&per-page=50&mailto=zzm1983@szpu.edu.cn")
        d = {"results": r.get("results", []), "err": r.get("__error__")}
        cache["openalex"][key] = d
        time.sleep(0.3)
    for w in d.get("results", []):
        pool_records += 1
        a = reconstruct_abs(w.get("abstract_inverted_index"))
        if a:
            external["OA " + (w.get("title") or "")[:80]] = a

ext_tok = {}
for label, text in external.items():
    t = words_from_text(text)
    if len(t) >= 30:
        ext_tok[label] = t
print(f"external corpus: {len(external)} keys, {len(ext_tok)} with >=30 tokens, "
      f"{ref_cover}/{len(dois)} references had a recoverable abstract, pool records {pool_records}")


def coverage(tok, sh_ms, ns=(4, 5, 8, 12, 20)):
    """union coverage of a token stream's n-grams against the external corpus"""
    out = {}
    union = {n: set() for n in ns}
    for t in ext_tok.values():
        for n in ns:
            union[n] |= set(grams(t, n))
    for n in ns:
        inter = sh_ms[n] & union[n]
        out[n] = {"shared": len(inter), "pct": round(100.0 * len(inter) / max(1, len(sh_ms[n])), 4)}
    return out


# ---------------------------------------------------------------- (A) self
self_rows = []
for label, text in self_sources.items():
    tok = words_from_text(text)
    sh = {n: grams(tok, n) for n in N_LIST}
    shared = ms_sh[8] & sh[8]
    self_rows.append({
        "source": label, "tokens": len(tok), "shared8": len(shared),
        "pct_of_manuscript": round(100.0 * len(shared) / len(ms_sh[8]), 4),
        "shared12": len(ms_sh[12] & sh[12]), "shared20": len(ms_sh[20] & sh[20]),
        "examples": sorted(shared)[:8],
    })
    print(f"self  {label[:50]:52s} shared8={len(shared):5d} ({self_rows[-1]['pct_of_manuscript']:.3f}%)"
          f"  shared20={self_rows[-1]['shared20']}")

# --------------------------------------------------- (B) external coverage
ms_cov = coverage(ms_tok, ms_sh)
print("external coverage of manuscript: " + ", ".join(f"{n}-gram {v['shared']}/{v['pct']}%" for n, v in ms_cov.items()))

joi_tok = words_from_text(self_sources["JoI accepted (J. Imaging), MDPI line numbers stripped"])
joi_sh = {n: grams(joi_tok, n) for n in (4, 5, 8, 12, 20)}
joi_cov = coverage(joi_tok, joi_sh)
print("external coverage of PUBLISHED JoI (null baseline): "
      + ", ".join(f"{n}-gram {v['shared']}/{v['pct']}%" for n, v in joi_cov.items()))

# --------------------------------------------- (C) longest verbatim runs
runs = {}
for label, tok in ext_tok.items():
    pos = {}
    for j in range(len(tok) - 7):
        pos.setdefault(" ".join(tok[j:j + 8]), []).append(j)
    for i in range(len(ms_tok) - 7):
        js = pos.get(" ".join(ms_tok[i:i + 8]))
        if not js:
            continue
        for j in js:
            a, b = i, j
            while a > 0 and b > 0 and ms_tok[a - 1] == tok[b - 1]:
                a -= 1
                b -= 1
            r = 8
            while a + r < len(ms_tok) and b + r < len(tok) and ms_tok[a + r] == tok[b + r]:
                r += 1
            snip = " ".join(ms_tok[a:a + r])
            if r > runs.get(snip, {"run": 0})["run"]:
                runs[snip] = {"run": r, "source": label}
longest = sorted(({"run": v["run"], "snippet": k, "source": v["source"]} for k, v in runs.items()),
                 key=lambda x: -x["run"])[:12]
print(f"maximal verbatim runs >=8 tokens: {len(runs)}; longest = {longest[0]['run'] if longest else 0}")

# ------------------------------------------------ (P) positive control
ctrl_src = max(ext_tok.items(), key=lambda kv: len(kv[1]))
plant = ctrl_src[1][:25]
planted_tok = ms_tok + plant
planted_sh = grams(planted_tok, 8)
hit = len(planted_sh & grams(ctrl_src[1], 8)) - len(ms_sh[8] & grams(ctrl_src[1], 8))
print(f"positive control: planted 25 tokens from '{ctrl_src[0][:50]}' -> {hit} extra 8-gram matches "
      f"({'PASS' if hit >= 18 else 'FAIL'})")

# ------------------------------------------------------ (D) quotation hygiene
ext8_union = set()
for t in ext_tok.values():
    ext8_union |= grams(t, 8)
quotes = []
for q in re.findall(r'"([^"]{60,400})"', raw[:cut]):
    qt = words_from_text(q)
    if len(qt) < 10:
        continue
    qsh = grams(qt, 8)
    quotes.append({"tokens": len(qt), "quote": " ".join(qt)[:110],
                   "sourced_in_external_corpus": round(len(qsh & ext8_union) / max(1, len(qsh)), 4)})
print(f"quoted spans >=10 tokens in the manuscript: {len(quotes)}")

payload = {
    "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "method": "exact contiguous n-gram containment; normalisation identical to audit/_overlap2.py",
    "fix_vs_published": "MDPI line-number tokens stripped from results/joi_accepted_text.txt",
    "inputs": {
        "manuscript_tokens": len(ms_tok),
        "manuscript_ngrams": {str(n): len(ms_sh[n]) for n in N_LIST},
        "self_sources": {k: len(words_from_text(v)) for k, v in self_sources.items()},
        "external_documents_total": len(external),
        "external_documents_used": len(ext_tok),
        "references_with_abstract": f"{ref_cover}/{len(dois)}",
        "openalex_pool_records": pool_records,
    },
    "self": self_rows,
    "external_coverage_manuscript": ms_cov,
    "external_coverage_joi_baseline": joi_cov,
    "longest_runs": longest,
    "positive_control": {"source": ctrl_src[0], "planted_tokens": 25, "extra_8gram_matches": hit,
                         "pass": hit >= 18},
    "quotes": quotes,
}
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
print("wrote", OUT)
