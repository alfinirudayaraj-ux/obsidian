"""Structure-level reverse engineering.

Turns public performance signals into a format blueprint and an original
"remix brief". It analyses patterns, pacing bands and title mechanics only.
It never reproduces the source script, footage, audio, voice or thumbnail.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .util import (
    clamp,
    core_query,
    format_age,
    format_count,
    format_duration,
    median,
    tokenize,
)


ARCHETYPES: list[dict[str, Any]] = [
    {
        "key": "recreate",
        "name": "Experiment / Recreate",
        "regex": (
            r"\b(recreat\w*|real[\s-]?life|irl|in (minecraft|roblox|fortnite|lego)|"
            r"experiment\w*|tested|testing|rebuil\w*|rebuilt|make .* real)\b"
        ),
        "logic": "A familiar thing is rebuilt or tested outside its normal context; the gap between expectation and result drives curiosity.",
    },
    {
        "key": "stunt",
        "name": "Stunt / Challenge",
        "regex": (
            r"\b(i|we)\b.{0,34}\b(survived|spent|tried|lasted|ran|walked|drove|swam|climbed|ate|gave|bought|built|broke|fought|sold|kept|lived|went)\b|"
            r"\b(\d+|twenty|thirty|fifty|hundred)\s*(hours?|days?|minutes?|seconds?)\b|"
            r"\bchallenge\b|\blast to leave\b|\bworld'?s (largest|smallest|biggest|longest|fastest|heaviest|tallest)\b"
        ),
        "logic": "A visible feat, constraint or timer creates stakes; progress and setbacks keep the viewer watching for the outcome.",
    },
    {
        "key": "money",
        "name": "Money / Prize",
        "regex": (
            r"\$\s?\d|\b\d[\d,.]*\s*(million|billion|k|dollars?)\b|"
            r"\b(prize|giveaway|jackpot|rich|free money|keep it|win|wins)\b|\bgave away\b"
        ),
        "logic": "A quantifiable reward or cost raises stakes instantly; the viewer stays to see who gets it or whether it is worth it.",
    },
    {
        "key": "interactive",
        "name": "Interactive / Quiz",
        "regex": (
            r"\b(guess|quiz|would you rather|this or that|which one|spot the|find the|"
            r"can you|only \d+%|99%|100 people|rank|choose)\b"
        ),
        "logic": "An implied challenge ('can you get it?') turns passive viewing into participation and drives comments.",
    },
    {
        "key": "curiosity",
        "name": "Curiosity Gap",
        "regex": (
            r"\b(why|what happens|how|secret|truth|hidden|nobody|no one|never|actually|"
            r"really|caught|found|inside|explained|reason|mystery)\b"
        ),
        "logic": "An open question is created in the title and only closed at the end, pulling the viewer through the middle.",
    },
    {
        "key": "list",
        "name": "Count / List",
        "regex": (
            r"^\s*\d+\s+|\b\d+\s+(ways|things|facts|places|games|ideas|secrets|tips|rules|"
            r"levels|habits|mistakes|inventions|animals|countries|people|questions)\b|\btop\s+\d+\b"
        ),
        "logic": "A numbered promise sets a clear finish line and lets each item act as a fresh mini-hook.",
    },
    {
        "key": "transformation",
        "name": "Transformation",
        "regex": (
            r"\b(turn(ed|ing)?|transform\w*|upgrade\w*|redesign\w*|renovat\w*|fix(ed|ing)?|"
            r"restor\w*|makeover|glow.?up|before and after)\b"
        ),
        "logic": "A visible before/after gives the viewer a payoff to wait for; each step of progress is a small open loop.",
    },
    {
        "key": "warning",
        "name": "Warning / Mistake",
        "regex": r"\b(stop|don'?t|never|avoid|worst|mistake|danger\w*|banned|illegal|warning|scam\w*)\b",
        "logic": "Loss aversion makes the viewer check whether the warning applies to them; a quick fix provides the payoff.",
    },
    {
        "key": "versus",
        "name": "Comparison / Versus",
        "regex": r"\b(vs\.?|versus|cheap vs|expensive vs|better than|compared)\b",
        "logic": "A two-sided comparison creates a natural scoreboard; the viewer waits to see which side wins.",
    },
    {
        "key": "howto",
        "name": "How-To / Practical",
        "regex": r"^\s*how to\b|\b(tutorial|guide|step by step|in \d+ (minutes|steps)|learn)\b",
        "logic": "A concrete promised outcome makes the viewer stay for the steps, provided the method is fast and specific.",
    },
]

_ARCH_BY_KEY = {a["key"]: a for a in ARCHETYPES}


CONCEPT_LIBRARY: dict[str, list[dict[str, str]]] = {
    "recreate": [
        {
            "title": "Rebuild the familiar — with one visible constraint",
            "angle": "Take an ordinary object or ritual from your niche and rebuild it from scratch using a constraint the viewer can see (limited materials, time, budget or tools). Show the first attempt, the failure, then the fix.",
            "why_it_can_work": "Keeps the 'can this work?' promise while the constraint creates built-in conflict and a clear finish line.",
            "production_path": "One location, overhead camera or screen capture, practical build. No third-party footage needed.",
        },
        {
            "title": "The real-life version nobody asked for",
            "angle": "Translate a digital or fictional idea from your niche into a physical, low-budget demonstration. Open on the finished result for 1 second, then rewind to how it was made.",
            "why_it_can_work": "Novelty plus a visible transformation; the cold-open result acts as proof the payoff is worth waiting for.",
            "production_path": "Props or craft build; generate only the thumbnail hero visual if a camera shoot is not possible.",
        },
        {
            "title": "Swap the medium, keep the tension",
            "angle": "Recreate the same kind of curiosity gap inside a medium you can legally record yourself — code, paper, food, cardboard or your own captured gameplay — with a completely new script and goal.",
            "why_it_can_work": "The familiar archetype lowers the learning curve for viewers while the new medium makes the video feel fresh.",
            "production_path": "Screen capture or tabletop recording; word-timed captions; original narration.",
        },
    ],
    "stunt": [
        {
            "title": "One rule, one timer, one visible stake",
            "angle": "Design a challenge around a skill people in your niche already recognise. Make the rule explainable in one sentence and show the timer on screen from the first second.",
            "why_it_can_work": "The premise is understood instantly and every second of progress is visible.",
            "production_path": "Phone camera plus a screen timer; the constraint matters more than the budget.",
        },
        {
            "title": "The smallest version that still creates suspense",
            "angle": "Shrink the scale of a big-budget challenge to something you can film alone in an afternoon. Replace the prize with a consequence or a public commitment.",
            "why_it_can_work": "Retains stakes without needing a large prize; relatability can widen the audience beyond the original format.",
            "production_path": "No crew, no giveaway budget, one location.",
        },
        {
            "title": "Skill ceiling test",
            "angle": "Test whether an expert, a beginner or a tool can complete one narrow task under time pressure. Reveal the difficulty ladder before the first attempt.",
            "why_it_can_work": "Creates a natural escalation structure and a clear question: where does it break?",
            "production_path": "Split-screen or side-by-side edit; original screen recordings.",
        },
    ],
    "money": [
        {
            "title": "Small-stakes trade-up",
            "angle": "Start with a trivial item or budget and show each trade or decision that increases its value. Make the final result visible at the start as a 1-second cold open.",
            "why_it_can_work": "The scoreboard is easy to follow and each step resets curiosity.",
            "production_path": "Low budget; real receipts and honest labelling; no copied prize format.",
        },
        {
            "title": "The budget-cap build-off",
            "angle": "Give yourself a tight budget to solve a relatable problem in your niche, then show what the cheap option misses and what the final upgrade changes.",
            "why_it_can_work": "Price is a universal scoreboard; the viewer compares options mentally as they watch.",
            "production_path": "Tabletop or screen-capture build; price overlays as motion graphics.",
        },
        {
            "title": "Worth it or not?",
            "angle": "Test one hyped purchase or service against a free alternative under identical conditions. Show the test, not opinions, and give a clear verdict.",
            "why_it_can_work": "Utility-driven curiosity; viewers share verdicts and argue in comments.",
            "production_path": "Two-condition test; no large capital required.",
        },
    ],
    "interactive": [
        {
            "title": "Five-round escalation quiz",
            "angle": "One clue per round, five rounds, each one harder than the last. Put a 3-second answer window on screen and reveal the answer with a visual snap.",
            "why_it_can_work": "Viewers pause and replay to prove they knew the answer; that participation lifts retention and comments.",
            "production_path": "Static graphics plus timed reveals; very low production cost.",
        },
        {
            "title": "Can you spot the odd one out?",
            "angle": "Build a grid or sequence in your niche where one item breaks the pattern. Increase the difficulty and reduce the clues each round.",
            "why_it_can_work": "A simple rule makes the first round accessible; escalating difficulty creates a 'just one more' loop.",
            "production_path": "Design in HTML/SVG or generated stills; animate with timed captions.",
        },
        {
            "title": "Majority vs. truth",
            "angle": "Ask viewers to pick between two options most people get wrong, then reveal the answer with a one-line proof.",
            "why_it_can_work": "Curiosity plus identity: viewers want to know whether they are in the majority.",
            "production_path": "Two-option motion graphic with a reveal; original topic research required.",
        },
    ],
    "curiosity": [
        {
            "title": "The overlooked cause",
            "angle": "Start with a familiar result in your niche, ask why it happens, and prove the hidden cause with one simple demonstration rather than a lecture.",
            "why_it_can_work": "The question is opened in the first two seconds and the demonstration closes it with visible proof.",
            "production_path": "One demonstration and two motion-graphic explainers.",
        },
        {
            "title": "Myth, tested in 30 seconds",
            "angle": "State a common belief your audience holds, show the surprising counter-example, then explain the mechanism in one sentence.",
            "why_it_can_work": "Challenges an existing belief, which creates tension and comment debate.",
            "production_path": "Demonstration or sourced data visualisation; cite independent sources.",
        },
        {
            "title": "Object autopsy",
            "angle": "Take one everyday object or habit in your niche apart — literally or visually — and reveal the one design decision most people never notice.",
            "why_it_can_work": "Concrete subject plus hidden detail; the viewer sees the object differently afterwards.",
            "production_path": "Macro b-roll or animated cutaway; no source footage needed.",
        },
    ],
    "list": [
        {
            "title": "Three fast tests, one theme",
            "angle": "Pick one narrow theme and deliver three quick tests or surprises. Reveal the number in the hook and keep each item under 12 seconds in a Short.",
            "why_it_can_work": "Clear progress through the list; each item is a fresh mini-hook.",
            "production_path": "Three reusable scene templates; batch-record narration.",
        },
        {
            "title": "The mistake ladder",
            "angle": "Rank common mistakes from harmless to expensive. Show the cost of each with a quick visual, ending with the one most viewers make.",
            "why_it_can_work": "Ranking creates anticipation; personal relevance keeps viewers to the end.",
            "production_path": "Motion graphics plus one example clip per mistake.",
        },
        {
            "title": "Ranked from overrated to essential",
            "angle": "Rank five tools or habits in your niche. Put the most controversial take at number one to invite debate.",
            "why_it_can_work": "Viewers compare their own ranking with yours and comment to disagree.",
            "production_path": "Tier-list animation; low render cost.",
        },
    ],
    "transformation": [
        {
            "title": "One-constraint makeover",
            "angle": "Show the worst version, state one constraint, and fix it step by step. Freeze on the midpoint so the viewer can register the change.",
            "why_it_can_work": "Visible before/after is a built-in payoff; every step is a small open loop.",
            "production_path": "Before/after stills, screen capture or timelapse; no crew required.",
        },
        {
            "title": "Rescue the forgotten object",
            "angle": "Take something abandoned or considered useless in your niche and make it genuinely useful again. Show the cost and the final test.",
            "why_it_can_work": "Underdog story plus a tangible result; high satisfaction at the reveal.",
            "production_path": "Practical restoration, time-lapsed; low-cost materials.",
        },
        {
            "title": "Ten-minute upgrade",
            "angle": "Make one small change that visibly improves a result in under ten minutes. Put the final result on screen before the first step.",
            "why_it_can_work": "Low time commitment for both creator and viewer; practical value drives saves.",
            "production_path": "Single setup plus captions; ideal for a 35–50 second Short.",
        },
    ],
    "warning": [
        {
            "title": "The expensive mistake, demonstrated",
            "angle": "Open on the consequence, rewind one step, and show the exact decision that caused it. Give the fix in the last five seconds.",
            "why_it_can_work": "Loss aversion plus a fast resolution; viewers stay to check whether they make the same mistake.",
            "production_path": "Screen capture or simple demonstration; strong warning hook graphic.",
        },
        {
            "title": "Three red flags before you commit",
            "angle": "Show three visible clues in your niche that signal a bad option, using examples rather than vague advice.",
            "why_it_can_work": "Actionable checklist format; viewers save and share with friends who need it.",
            "production_path": "Three annotated examples; text overlays.",
        },
        {
            "title": "The fix nobody mentions",
            "angle": "Name a common mistake, show why the obvious fix fails, then reveal the less obvious fix with proof.",
            "why_it_can_work": "Double open loop: the mistake and the failed fix both demand resolution.",
            "production_path": "Demonstration or explainer with original graphics.",
        },
    ],
    "versus": [
        {
            "title": "Cheap vs. expensive, same test",
            "angle": "Run the same controlled test on a budget option and a premium option. Hide the price until the result is revealed.",
            "why_it_can_work": "Built-in scoreboard and a satisfying reveal; viewers form a prediction before the answer.",
            "production_path": "One setup, two subjects; captions and split-screen.",
        },
        {
            "title": "Old method vs. new method",
            "angle": "Race a traditional approach against a faster modern one on the same real task. Show the timer and the final quality side by side.",
            "why_it_can_work": "Progress + competition; clear outcome in under a minute.",
            "production_path": "Screen recording or tabletop; no expensive gear needed.",
        },
        {
            "title": "Expectation vs. reality",
            "angle": "Show what a popular method promises, then what it actually produces when you try it yourself, and where it still wins.",
            "why_it_can_work": "Balanced verdicts feel credible and invite disagreement in the comments.",
            "production_path": "Original test footage; clear on-screen scorecard.",
        },
    ],
    "howto": [
        {
            "title": "One skill, three difficulty levels",
            "angle": "Teach one narrow skill in your niche at beginner, intermediate and pro levels. Show the result first, then the single difference that levels it up.",
            "why_it_can_work": "Immediate proof plus a clear ladder; viewers stay to see the tip that applies to them.",
            "production_path": "Screen capture or overhead camera; motion-graphic callouts.",
        },
        {
            "title": "The 60-second method",
            "angle": "Solve one specific problem in three steps with visible proof at the end. Name the exact time or number of steps in the title.",
            "why_it_can_work": "Specific outcome and bounded time lower the cost of watching; saves and shares rise.",
            "production_path": "Three captioned steps; lightweight edit.",
        },
        {
            "title": "Copy my checklist (steal the system, not the content)",
            "angle": "Share a reusable checklist or decision tree for one task, then walk through it once with a concrete example.",
            "why_it_can_work": "Utility drives saves; the example keeps it from feeling like a dry list.",
            "production_path": "Motion-graphic checklist plus one example.",
        },
    ],
    "default": [
        {
            "title": "One narrow question, one concrete proof",
            "angle": "Pick a single question your audience already asks and answer it with a visible demonstration in the first 30 seconds, then explain the surprising part.",
            "why_it_can_work": "Specificity plus proof; no reliance on a borrowed format.",
            "production_path": "One demonstration; motion graphics for context.",
        },
        {
            "title": "The before/after bet",
            "angle": "Make a prediction, show the process, and reveal whether it worked. Label the video honestly if it fails — the attempt is the story.",
            "why_it_can_work": "An explicit promise gives the viewer a reason to reach the end.",
            "production_path": "Original footage or screen capture; simple captions.",
        },
        {
            "title": "The comparison nobody made",
            "angle": "Put two familiar things from your niche head to head under the same test conditions and deliver a clear verdict.",
            "why_it_can_work": "Comparison is easy to understand and naturally invites comments.",
            "production_path": "Single setup, two trials.",
        },
    ],
}


def detect_patterns(title: str) -> list[dict[str, str]]:
    text = (title or "").lower()
    hits = []
    for arch in ARCHETYPES:
        if re.search(arch["regex"], text, re.I):
            hits.append({"key": arch["key"], "name": arch["name"]})
    return hits


def _pattern_counts(videos: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for v in videos:
        for hit in detect_patterns(v.get("title", "")):
            counts[hit["key"]] = counts.get(hit["key"], 0) + 1
    return counts


def _dominant_archetype(videos: list[dict[str, Any]], focal: dict[str, Any]) -> dict[str, Any]:
    focal_keys = [h["key"] for h in detect_patterns(focal.get("title", ""))]
    counts = _pattern_counts(videos)
    if focal_keys:
        # The focal video defines the format; other archetypes in its title are secondary.
        arch = dict(_ARCH_BY_KEY[focal_keys[0]])
        arch["focal_keys"] = focal_keys
        arch["counts"] = counts
        return arch
    if not counts:
        default = {"key": "default", "name": "Topic-Forward", "logic": "The title leads with the subject itself rather than a named format."}
        return {**default, "focal_keys": focal_keys, "counts": counts}
    best = sorted(counts.items(), key=lambda kv: (-kv[1], [a["key"] for a in ARCHETYPES].index(kv[0]) if kv[0] in _ARCH_BY_KEY else 99))[0][0]
    arch = dict(_ARCH_BY_KEY.get(best, {"key": "default", "name": "Topic-Forward", "logic": "The title leads with the subject itself rather than a named format."}))
    arch["focal_keys"] = focal_keys
    arch["counts"] = counts
    return arch


def _cadence(videos: list[dict[str, Any]]) -> dict[str, Any]:
    ages = [v["age_days"] for v in videos if v.get("age_days") is not None]
    if len(ages) < 2:
        return {"median_gap_days": None, "uploads_per_week": None, "label": "Cadence needs more dated uploads"}
    gaps = [round(ages[i] - ages[i + 1], 2) for i in range(len(ages) - 1) if ages[i] - ages[i + 1] > 0.01]
    if not gaps:
        return {"median_gap_days": None, "uploads_per_week": None, "label": "Cadence needs more dated uploads"}
    gap = median(gaps[:14])
    if gap is None or gap <= 0:
        return {"median_gap_days": None, "uploads_per_week": None, "label": "Cadence needs more dated uploads"}
    per_week = 7.0 / gap
    if gap < 1:
        label = f"Roughly {max(1, round(per_week))} uploads per week (high cadence)"
    elif gap < 2.5:
        label = f"Roughly {per_week:.1f} uploads per week"
    elif gap < 10:
        label = f"About one upload every {gap:.0f} days"
    else:
        label = f"Roughly one upload every {gap / 7:.1f} weeks"
    return {"median_gap_days": round(gap, 2), "uploads_per_week": round(per_week, 2), "label": label}


def _short_beats(arch_name: str) -> list[dict[str, str]]:
    return [
        {
            "range": "0–2s",
            "name": "Pattern interrupt",
            "job": "Show the most surprising visual or state the promise in 3–5 spoken words.",
            "original_execution": "Use your own strongest result frame or a bold motion-graphic claim. Never reuse the source opening frame.",
        },
        {
            "range": "2–6s",
            "name": "Stakes + open loop",
            "job": "Make the viewer need the answer: what is being tested, risked or revealed?",
            "original_execution": "Write a fresh one-sentence premise in your niche. Put the key noun on screen as a silver caption chip.",
        },
        {
            "range": "6–22s",
            "name": "Escalation 1",
            "job": "Deliver the first proof or surprise quickly; cut every time the information stops changing.",
            "original_execution": "Original b-roll, screen capture or generated still + kinetic caption. Add a new visual or idea every 1.5–3s.",
        },
        {
            "range": "22–38s",
            "name": "Escalation 2 + twist",
            "job": f"Raise the difficulty using the {arch_name} logic, then break the pattern with a reversal or unexpected detail.",
            "original_execution": "Change location, scale or visual treatment at the twist; use a sound accent and a 3–5 word caption.",
        },
        {
            "range": "38–50s",
            "name": "Payoff + loop",
            "job": "Answer the opening question visibly, then point back to the opening frame or ask one sharp question.",
            "original_execution": "End on the result, not a long outro. A short original CTA ('Follow for part two') is optional.",
        },
    ]


def _long_beats(arch_name: str) -> list[dict[str, str]]:
    return [
        {
            "range": "0:00–0:15",
            "name": "Cold open",
            "job": "Open on the most extreme result or conflict. No logo, no slow intro.",
            "original_execution": "Use the payoff frame from your own footage; add one line of narration and a location/title chip.",
        },
        {
            "range": "0:15–0:45",
            "name": "Stakes + promise",
            "job": "Explain the rules, the cost of failure and the exact question the video answers.",
            "original_execution": "Write an original premise; avoid the source's phrasing and structure at sentence level. Use 2–3 quick proof shots.",
        },
        {
            "range": "0:45–3:00",
            "name": "Act 1 — setup",
            "job": f"Establish the normal world, then introduce the {arch_name} premise and the first obstacle.",
            "original_execution": "Introduce a character or object the audience can root for; use a sourced fact or your own demonstration.",
        },
        {
            "range": "3:00–midpoint",
            "name": "Act 2 — escalation",
            "job": "Raise difficulty every 60–90 seconds; add a countdown, scoreboard or visible constraint.",
            "original_execution": "Every escalation needs a new visual or idea. Recap progress in one caption line, not a long narration block.",
        },
        {
            "range": "Midpoint",
            "name": "Midpoint reversal",
            "job": "The plan fails, the cost rises or a new information changes the goal. Reset the viewer's expectation.",
            "original_execution": "Original twist you can honestly deliver; do not stage a fake failure or copy a source beat.",
        },
        {
            "range": "Midpoint–80%",
            "name": "Act 3 — struggle",
            "job": "Lowest point, hardest obstacle, highest tension. Cut faster here than anywhere else.",
            "original_execution": "Use silent beat + sound rise; let the outcome stay genuinely uncertain.",
        },
        {
            "range": "80–95%",
            "name": "Payoff",
            "job": "Resolve the opening question with visible proof and emotional release.",
            "original_execution": "Pay off the exact promise from the cold open. Show the result without cutting away too early.",
        },
        {
            "range": "Last 20–30s",
            "name": "Close + next loop",
            "job": "One insight from the experience, then a reason to watch the next video.",
            "original_execution": "Short, specific end screen. No copied catchphrase or source branding.",
        },
    ]


def build_blueprint(
    channel: dict[str, Any],
    focal: dict[str, Any],
    videos: list[dict[str, Any]],
    competitor_result: dict[str, Any],
) -> dict[str, Any]:
    """Create the structural DNA, beat template and original remix brief."""
    dominant = _dominant_archetype(videos, focal)
    arch_key = dominant["key"]
    arch_name = dominant["name"]
    is_short = focal.get("is_short") or (focal.get("duration_sec") is not None and focal["duration_sec"] <= 180)
    format_label = "Short-form vertical (≤180s)" if is_short else "Long-form horizontal"

    durations = [v["duration_sec"] for v in videos if not v.get("is_short") and v.get("duration_sec")]
    channel_median_sec = median(durations)
    focal_sec = focal.get("duration_sec")
    if is_short:
        suggested_sec = 45
        suggested_label = "35–55 seconds"
    elif focal_sec and focal_sec <= 420:
        suggested_sec = int(round(focal_sec * 0.9 / 15.0) * 15)
        suggested_label = f"about {format_duration(suggested_sec)}"
    elif focal_sec and focal_sec <= 900:
        suggested_sec = 480
        suggested_label = "7–9 minutes"
    elif focal_sec and focal_sec <= 1500:
        suggested_sec = 540
        suggested_label = "8–10 minutes"
    else:
        suggested_sec = 600
        suggested_label = "9–12 minutes"

    title_words = [len(tokenize(v.get("title", ""), drop_stopwords=False)) for v in videos if v.get("title")]
    avg_words = round(sum(title_words) / len(title_words), 1) if title_words else None
    word_counts: dict[str, int] = {}
    for v in videos:
        for tok in set(tokenize(v.get("title", ""))):
            word_counts[tok] = word_counts.get(tok, 0) + 1
    top_words = [{"word": w, "count": c} for w, c in sorted(word_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]]

    question_share = round(sum(1 for v in videos if "?" in v.get("title", "")) / max(1, len(videos)) * 100)
    number_share = round(sum(1 for v in videos if re.search(r"\d", v.get("title", ""))) / max(1, len(videos)) * 100)
    first_person_share = round(sum(1 for v in videos if re.search(r"\b(i|we|my|our)\b", v.get("title", ""), re.I)) / max(1, len(videos)) * 100)

    detected_counts = dominant.get("counts", {})
    detected = []
    for arch in ARCHETYPES:
        c = detected_counts.get(arch["key"], 0)
        if c:
            detected.append({"key": arch["key"], "name": arch["name"], "hits": c, "share": round(100 * c / max(1, len(videos)))})

    focal_patterns = detect_patterns(focal.get("title", ""))
    if not focal_patterns:
        focal_patterns = [{"key": "default", "name": "Topic-Forward"}]

    ranked = sorted(
        [v for v in videos if v.get("views") is not None],
        key=lambda v: (-(v.get("outlier_multiple") or 0), -(v.get("views") or 0)),
    )
    top_titles = [
        {
            "title": v["title"],
            "views": v.get("views"),
            "outlier_multiple": v.get("outlier_multiple"),
            "patterns": [p["name"] for p in detect_patterns(v.get("title", ""))],
        }
        for v in ranked[:5]
    ]

    concepts = []
    for c in CONCEPT_LIBRARY.get(arch_key, CONCEPT_LIBRARY["default"]):
        concepts.append({
            **c,
            "archetype": arch_name,
            "originality_note": "Same psychological mechanic only — new topic, new script, new visuals, new title, new voice, new thumbnail.",
        })

    freshness = competitor_result.get("freshness_label") or "unknown freshness"
    signature_bits = []
    if avg_words:
        signature_bits.append(f"~{avg_words:.0f}-word titles")
    if number_share >= 30:
        signature_bits.append("numbers used often")
    if first_person_share >= 30:
        signature_bits.append("first-person framing common")
    if question_share >= 25:
        signature_bits.append("question-led hooks common")
    signature = ", ".join(signature_bits) if signature_bits else "topic-forward titles"

    beats = _short_beats(arch_name) if is_short else _long_beats(arch_name)
    visual_language = (
        [
            "Inferred format rule: vertical 9:16, 30–60 fps, keep critical text inside the centre-safe zone.",
            "Word-timed captions in a bold sans; highlight 1–2 keywords per line rather than colouring every word.",
            "One new visual, camera angle, graphic or piece of information every 1.5–3 seconds; no static shot longer than 3 seconds.",
            "Sound-led transitions (whoosh/impact) on reveals only; one consistent music bed with ducked voice.",
            f"Opening and closing frames should visually echo each other to support looping ({arch_name} logic).",
        ]
        if is_short
        else [
            "Inferred format rule: 16:9, cold open before any branding, chaptered acts.",
            "Cut on new information: change angle, insert a visual, or add on-screen proof at least every 4–6 seconds.",
            "Use one visual motif (colour accent, counter, timer or scoreboard) so the viewer always knows the stakes.",
            "Music rises only at escalations and drops out on the twist; narration stays at the centre of the mix.",
            f"Every act ends on an open loop consistent with the {arch_name} logic.",
        ]
    )

    return {
        "version": "structure-v1",
        "format": {"is_short": is_short, "label": format_label, "aspect_ratio": "9:16" if is_short else "16:9"},
        "duration": {
            "focal_sec": focal_sec,
            "focal_label": format_duration(focal_sec),
            "channel_median_sec": round(channel_median_sec, 1) if channel_median_sec else None,
            "channel_median_label": format_duration(channel_median_sec) if channel_median_sec else "—",
            "suggested_sec": suggested_sec,
            "suggested_label": suggested_label,
            "note": "Suggested runtime for an original remake in the same structural class; shorter is usually safer for a first upload.",
        },
        "hook": {
            "primary": arch_name,
            "primary_key": arch_key,
            "logic": dominant.get("logic", ""),
            "focal_patterns": [p["name"] for p in focal_patterns],
            "archetypes": detected,
            "title_signature": signature,
            "title_stats": {
                "sample": len(videos),
                "avg_words": avg_words,
                "question_share": question_share,
                "number_share": number_share,
                "first_person_share": first_person_share,
                "top_words": top_words,
            },
            "top_outlier_titles": top_titles,
            "core_query": core_query(focal.get("title", ""), channel.get("title", "")),
        },
        "cadence": _cadence(videos),
        "beats": beats,
        "visual_language": visual_language,
        "visual_language_note": "Inferred from format and archetype, not measured from the source footage. Cut-rate measurement requires frame-level video analysis, which is not part of this metadata-only scan.",
        "concepts": concepts,
        "competitor_context": {
            "freshness": freshness,
            "near_identical_fresh": competitor_result.get("near_identical_fresh_traction", competitor_result.get("near_identical_fresh", 0)),
            "note": "Use the concept library below to differentiate. The more near-identical copies already circulating with real traction, the more your angle must change.",
        },
        "rights_guardrails": [
            "Do not download, re-upload, re-edit, translate or re-voice the source video, its audio or its thumbnail.",
            "Do not reuse the source script sentence-by-sentence or paraphrase it line-by-line. Write from this structural brief, not from the transcript.",
            "Do not use another creator's name, face, logo or catchphrase to imply endorsement or association.",
            "Use only owned, licensed, public-domain or newly generated assets; keep a licence record for every file.",
            "Verify every factual claim independently and cite sources in the description.",
            "Disclose realistic synthetic media where the platform requires it.",
            "The system permits structure transfer only. Copying footage, audio or script is outside its design and is not supported.",
        ],
    }
