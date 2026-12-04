"""Technical Accuracy Checker: checks a reel script against sources it really retrieved.

It never claims a statement is verified unless web sources were retrieved, never shows a
link that the search did not return, and never changes the script by itself.
The model calls are passed in (`llm`, `search`), so this works for any topic.
"""
import hashlib
import json
import re

STATUSES = ("Verified", "Needs Review", "Incorrect", "Unable to Verify")
KINDS = ("incorrect", "incomplete", "misleading", "terminology", "missing")
TRUSTED = ("developers.google.com", "cloud.google.com", "google.com", "learn.microsoft.com",
           "microsoft.com", "ibm.com", "scikit-learn.org", "tensorflow.org", "pytorch.org",
           "deeplearning.ai", "arxiv.org", "huggingface.co", "docs.python.org", "numpy.org",
           "pandas.pydata.org", "nature.com", "acm.org", "ieee.org", "stanford.edu", "mit.edu")

VERIFY_PROMPT = """Use Google Search to check the technical accuracy of this short educational
script about "{topic}". Prefer official sources: Google Machine Learning Glossary, Google
Developers, Microsoft Learn, IBM Think, scikit-learn, TensorFlow, PyTorch and DeepLearning.AI
documentation, then academic sources. Ignore random blogs.

For every technical statement (definition, concept, example, term) say whether it is correct,
incorrect, incomplete or misleading, and what the sources say. Note where sources disagree or
the answer depends on context.

SCRIPT:
{script}
"""

REPORT_PROMPT = """You are a strict technical reviewer for a short educational video about
"{topic}". Audience: beginners. The script is a conversation between SHARO (asks) and Lina
(creator, answers); the technical definition line is in English.

SCRIPT (numbered lines):
{script}

SEARCH FINDINGS (may be empty):
{findings}

SOURCES RETRIEVED (the only links you may cite):
{sources}

Return only JSON:
{{
 "status": "Verified | Needs Review | Incorrect | Unable to Verify",
 "score": null or an integer 0-100 (only if the findings give a meaningful basis),
 "summary": "2 sentences in simple English",
 "correct": ["short quotes of statements that are correct"],
 "issues": [{{"line": 3, "kind": "incorrect | incomplete | misleading | terminology | missing",
              "problem": "what is wrong or missing",
              "why": "why it matters for a learner",
              "fix": "corrected sentence, same speaker voice, short enough to speak",
              "source": "one URL from SOURCES RETRIEVED or null"}}],
 "missing_keywords": ["important technical keywords the definition should have"],
 "simple_explanation": "beginner explanation with a real-life example, 2-3 spoken sentences",
 "technical_definition": "one accurate English sentence with the essential terminology"
}}

Rules:
- Technical correctness comes first. Never invent facts, sources or verification.
- Do not flag a statement only because it uses simple language. A correct simplification is fine.
- Check: definition, concept, example, terminology, and whether Lina's answer really answers
  SHARO's question and agrees with the technical definition.
- If the example would create a misunderstanding, report it as "misleading".
- Cite only URLs listed above. If none supports an issue, use null.
- missing_keywords: only terms that appear in NO line of the script. Re-read the whole script
  before listing one; if the definition already uses it, do not list it.
- Keep a line's original meaning when it is already correct. Do not rewrite correct lines.
- If SOURCES RETRIEVED is empty, say in the summary that this is the model's own judgement and
  not verified.
"""


def lines_of(story):
    return [item for scene in story["scenes"] for item in scene["lines"]]


def numbered(story):
    return "\n".join(f"{n + 1}. {item['speaker']}: {item['text']}"
                     for n, item in enumerate(lines_of(story)))


def script_hash(story):
    return hashlib.md5(numbered(story).encode()).hexdigest()


def is_trusted(source):
    text = f"{source.get('title', '')} {source.get('url', '')}".lower()
    return any(domain in text for domain in TRUSTED)


def clean_sources(raw):
    """Keep only real http(s) links, without duplicates."""
    seen, out = set(), []
    for source in raw or []:
        url = str(source.get("url", "")).strip()
        if url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            item = {"title": str(source.get("title") or url), "url": url}
            item["trusted"] = is_trusted(item)
            out.append(item)
    return out


def load(reply):
    return json.loads(re.sub(r"^```(?:json)?|```$", "", reply.strip()).strip())


def absent(keywords, lines):
    """Keywords the script really lacks. A keyword already said in any line is never reported."""
    flat = lambda s: re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()
    script = " " + " ".join(flat(item["text"]) for item in lines) + " "
    out = []
    for word in keywords or []:
        key = flat(word)
        if key and f" {key} " not in script and str(word) not in out:
            out.append(str(word))
    return out


def parse_report(reply, story, sources):
    """Turn the model's JSON into a safe report. Raises ValueError if it is unusable."""
    try:
        data = load(reply)
        lines = lines_of(story)
        status = data["status"] if data["status"] in STATUSES else "Needs Review"
        issues = []
        for issue in data.get("issues") or []:
            number = int(issue["line"])
            if not 1 <= number <= len(lines):
                continue
            link = issue.get("source")
            issues.append({
                "line": number - 1,
                "original": lines[number - 1]["text"],      # always the real sentence
                "kind": issue.get("kind") if issue.get("kind") in KINDS else "incorrect",
                "problem": str(issue["problem"]), "why": str(issue.get("why", "")),
                "fix": str(issue.get("fix", "")).strip(),
                "source": link if link in {s["url"] for s in sources} else None})
        report = {
            "status": status, "score": data.get("score"), "summary": str(data.get("summary", "")),
            "correct": [str(x) for x in data.get("correct") or []],
            "issues": issues,
            "missing_keywords": absent(data.get("missing_keywords"), lines),
            "simple_explanation": str(data.get("simple_explanation", "")),
            "technical_definition": str(data.get("technical_definition", ""))}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"report unusable: {error}") from error
    return report


def settle(report, sources):
    """Rules the model cannot override: no sources means not verified."""
    score = report["score"]
    report["score"] = score if isinstance(score, int) and 0 <= score <= 100 else None
    if not sources:
        report["status"], report["score"] = "Unable to Verify", None
        report["summary"] = ("Sources kedaikkala, so idhu verify aagala. Keezha irukkurathu "
                             "AI-oda own judgement dhaan. " + report["summary"]).strip()
    elif report["status"] == "Verified" and report["issues"]:
        report["status"] = "Needs Review"
    elif report["status"] in ("Needs Review", "Incorrect") and not report["issues"] \
            and not report["missing_keywords"]:
        report["status"] = "Verified"
    return report


def check(topic, story, llm, search, log=print):
    """Run the checker. `search(prompt)` returns (text, [{"title", "url"}])."""
    script = numbered(story)
    findings, raw_sources, search_error = "", [], ""
    log("Sources thedudhu...")
    try:
        findings, raw_sources = search(VERIFY_PROMPT.format(topic=topic, script=script))
    except Exception as error:  # search may not be available on this key
        search_error = str(error)[:200]
    sources = clean_sources(raw_sources)
    listing = "\n".join(f"- {s['title']}: {s['url']}" for s in sources) or "(none)"

    log("Report ready aagudhu...")
    prompt = REPORT_PROMPT.format(topic=topic, script=script, findings=findings or "(none)",
                                  sources=listing)
    feedback, report = "", None
    for attempt in range(2):
        try:
            report = parse_report(llm(prompt + feedback), story, sources)
            break
        except ValueError as error:
            feedback = f"\nYour last answer was unusable ({error}). Return valid JSON only."
    if report is None:
        raise RuntimeError("Accuracy report sariya varala. Thirumba check pannu.")
    report = settle(report, sources)
    report.update(sources=sources, searched=bool(sources), search_error=search_error,
                  hash=script_hash(story))
    return report
