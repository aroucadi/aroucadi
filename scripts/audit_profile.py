#!/usr/bin/env python3
"""
audit_profile_readme.py — Zero-Dependency GitHub Profile Digital Badge Auditor & Scorer.

Audits a GitHub profile homepage (`<username>/<username>/README.md`) across 5 personal
branding and visual-restraint dimensions (100 points total):
  1. IDENTITY_HOOK      — Crisp above-the-fold name/role/positioning + reachable contact links.
  2. PORTFOLIO_PROOF    — Concrete linked repositories/projects with explanatory context (not bare URLs).
  3. VISUAL_RESTRAINT   — Bans widget carnivals (>2 flaky stat cards), icon walls (>15 shields),
                          bloated resumes (>240 lines), and warns on unadapted dark/light SVGs.
  4. LINK_INTEGRITY     — Verifies all local assets/links exist on disk and zero placeholders remain.
  5. AUTHENTIC_TONE     — Bans cliché developer filler ("ninja", "rockstar", "coffee into code",
                          "passionate enthusiast", "10x"), star-begging, and unbroken walls of text.

Exit Codes:
  0 — Clean digital badge (score >= min-score and zero CRITICAL/HIGH findings)
  1 — One or more personal branding, clutter, link, or tone smells detected
  2 — CLI argument or file I/O error
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Pattern, Sequence, Tuple

SEVERITY_ORDER: Dict[str, int] = {"CRITICAL": 3, "HIGH": 2, "MEDIUM": 1}

CRINGE_OR_HYPE_RE: Pattern[str] = re.compile(
    r"\b(passionate\s+(?:full[\s-]?stack|software|web|tech)?\s*(?:developer|engineer|coder|enthusiast)|"
    r"coding\s+ninja|code\s+ninja|rockstar\s+(?:dev|developer|engineer)|10x\s+(?:dev|developer|engineer)|"
    r"turning\s+coffee\s+into\s+code|tech\s+enthusiast|wizard\s+of\s+code|"
    r"revolutionary|game[\s-]?changer|supercharge[ds]?|mind[\s-]?blowing|visionary\s+disruptor|"
    r"always\s+learning\s+new\s+things)\b",
    re.IGNORECASE,
)

STAR_BEGGING_RE: Pattern[str] = re.compile(
    r"\b(please\s+star|drop\s+a\s+star|smash\s+that\s+star|don'?t\s+forget\s+to\s+follow|"
    r"follow\s+me\s+for\s+more)\b",
    re.IGNORECASE,
)

PLACEHOLDER_RE: Pattern[str] = re.compile(
    r"(?:github\.com/username/|linkedin\.com/in/handle\b|hello@example\.com|https://example\.com\b|"
    r"<username>|<your-name>|YOUR_NAME|\[insert\s+[^\]]+\]|\bTODO:\s|\bTBD\b)",
    re.IGNORECASE,
)

FLAKY_WIDGET_RE: Pattern[str] = re.compile(
    r"(github-readme-stats\.vercel\.app|github-readme-streak-stats|github-profile-trophy|"
    r"komarev\.com/ghpvc|readme-typing-svg|github-profile-summary-cards|"
    r"activity-graph\.vercel\.app|spotify-github-profile)",
    re.IGNORECASE,
)

BADGE_ICON_RE: Pattern[str] = re.compile(
    r"(img\.shields\.io|badgen\.net|skillicons\.dev|devicons/devicon|simpleicons\.org)",
    re.IGNORECASE,
)

CONTACT_RE: Pattern[str] = re.compile(
    r"(mailto:|linkedin\.com|x\.com/|twitter\.com/|bsky\.app|cal\.com|calendly\.com|"
    r"\bcontact\b|\bwebsite\b|\bportfolio\b|\bemail\b)",
    re.IGNORECASE,
)

GITHUB_REPO_LINK_RE: Pattern[str] = re.compile(
    r"https?://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",
    re.IGNORECASE,
)


def make_finding(
    category: str,
    rule_id: str,
    severity: str,
    title: str,
    file_path: str,
    line_no: int,
    snippet: str,
    remediation: str,
    penalty: int,
) -> Dict[str, Any]:
    clean = " ".join(snippet.strip().split())
    if len(clean) > 120:
        clean = clean[:117] + "..."
    return {
        "category": category,
        "rule_id": rule_id,
        "severity": severity,
        "title": title,
        "file": file_path,
        "line": line_no,
        "snippet": clean,
        "remediation": remediation,
        "penalty": penalty,
    }


def is_external_or_anchor(target: str) -> bool:
    t = target.strip()
    return not t or t.startswith("#") or t.startswith(("http://", "https://", "mailto:", "tel:", "data:"))


def resolve_local_ref(raw_target: str, base_dir: Path) -> Tuple[bool, str]:
    cleaned = raw_target.strip().strip("<>").split()[0]
    parsed = urllib.parse.urlsplit(cleaned)
    rel = urllib.parse.unquote(parsed.path)
    if not rel:
        return True, cleaned
    candidate = (base_dir / rel.lstrip("/")).resolve() if rel.startswith("/") else (base_dir / rel).resolve()
    return candidate.exists(), rel


def audit_profile_readme(readme_path: Path) -> Dict[str, Any]:
    content = readme_path.read_text(encoding="utf-8-sig", errors="replace")
    lines = content.splitlines()
    line_count = len(lines)
    base_dir = readme_path.parent
    rel_name = readme_path.name

    scores: Dict[str, int] = {
        "IDENTITY_HOOK": 20,
        "PORTFOLIO_PROOF": 20,
        "VISUAL_RESTRAINT": 20,
        "LINK_INTEGRITY": 20,
        "AUTHENTIC_TONE": 20,
    }
    findings: List[Dict[str, Any]] = []

    def record(
        category: str,
        rule_id: str,
        severity: str,
        title: str,
        line_no: int,
        snippet: str,
        remediation: str,
        penalty: int,
    ) -> None:
        scores[category] = max(0, scores[category] - penalty)
        findings.append(
            make_finding(category, rule_id, severity, title, rel_name, line_no, snippet, remediation, penalty)
        )

    # 1. IDENTITY HOOK (20 pts)
    if line_count < 15 or len(content.split()) < 45:
        record(
            "IDENTITY_HOOK",
            "IH-001",
            "CRITICAL",
            f"Sparse Profile README ({line_count} lines, {len(content.split())} words)",
            1,
            "Profile README is too empty to establish identity or portfolio proof.",
            "Build a 75-150 line digital badge with positioning headline, focus pillars, 3-5 featured repos, and contact CTA.",
            12,
        )

    top_block = "\n".join(lines[:25])
    has_identity_header = bool(re.search(r"(^#{1,4}\s+\S|<h[1-4]\b|<img\b[^>]+alt=|<picture\b)", top_block, re.IGNORECASE | re.MULTILINE))
    if not has_identity_header:
        record(
            "IDENTITY_HOOK",
            "IH-002",
            "HIGH",
            "Missing Above-the-Fold Name / Identity Header",
            1,
            "No Markdown heading or hero badge detected in first 25 lines.",
            "Start with a crisp identity header (Name + Role/Domain) or adaptive dark/light SVG badge.",
            8,
        )

    if not CONTACT_RE.search(content):
        record(
            "IDENTITY_HOOK",
            "IH-003",
            "HIGH",
            "Missing Reachable Contact or Social Links",
            line_count,
            "No LinkedIn, website, email, or social contact link found.",
            "Add a compact 3-5 link contact bar (Website, LinkedIn, X, Email) so readers can act immediately.",
            6,
        )

    # 2. PORTFOLIO PROOF (20 pts)
    unique_repos = sorted({m.group(0).rstrip(").,/") for m in GITHUB_REPO_LINK_RE.finditer(content)})
    if len(unique_repos) == 0:
        record(
            "PORTFOLIO_PROOF",
            "PP-001",
            "CRITICAL",
            "Zero Flagship GitHub Repositories Linked",
            1,
            "Profile README links zero concrete GitHub repositories.",
            "Feature 3-5 curated original repositories with 1-line outcomes synthesized from their real READMEs.",
            14,
        )
    elif len(unique_repos) < 3:
        record(
            "PORTFOLIO_PROOF",
            "PP-002",
            "MEDIUM",
            f"Thin Portfolio Proof (Only {len(unique_repos)} Repository Linked)",
            1,
            f"Linked repos: {', '.join(unique_repos)}",
            "Showcase 3-5 flagship projects demonstrating depth across your 2-3 signature pillars.",
            6,
        )

    has_structure = bool(re.search(r"^\|.+\|\s*$", content, re.MULTILINE)) or len(re.findall(r"^\s*[-*]\s+\*\*", content, re.MULTILINE)) >= 3
    if not has_structure:
        record(
            "PORTFOLIO_PROOF",
            "PP-003",
            "MEDIUM",
            "Missing Scannable Project Table or Structured Pillars",
            1,
            "No Markdown showcase table or bold-lead pillar bullets found.",
            "Present featured repositories in a clean Markdown table or 2-column card grid.",
            5,
        )

    # 3. VISUAL RESTRAINT & THEME SAFETY (20 pts)
    flaky_widgets = FLAKY_WIDGET_RE.findall(content)
    if len(flaky_widgets) > 2:
        record(
            "VISUAL_RESTRAINT",
            "VR-001",
            "HIGH",
            f"Widget Carnival Detected ({len(flaky_widgets)} Flaky Third-Party Stat Cards)",
            1,
            f"Detected external widgets: {', '.join(flaky_widgets[:4])}",
            "Remove noisy/timeout-prone stat cards; rely on curated flagship repo tables and clean local SVGs.",
            9,
        )
    elif len(flaky_widgets) >= 1:
        record(
            "VISUAL_RESTRAINT",
            "VR-002",
            "MEDIUM",
            f"External Third-Party Stat Widget Present ({len(flaky_widgets)} found)",
            1,
            f"Widget host: {flaky_widgets[0]}",
            "Consider replacing brittle third-party stat cards with durable native Markdown or self-hosted SVGs.",
            3,
        )

    badge_icons = BADGE_ICON_RE.findall(content)
    if len(badge_icons) > 15:
        record(
            "VISUAL_RESTRAINT",
            "VR-003",
            "HIGH",
            f"Icon / Badge Soup Detected ({len(badge_icons)} Shields/Icons > 15 Max)",
            1,
            f"{len(badge_icons)} external icon/badge images clutter the profile.",
            "Limit badges to 4-6 contact pills and present your tech stack as a clean grouped Markdown table.",
            8,
        )

    if line_count > 240:
        record(
            "VISUAL_RESTRAINT",
            "VR-004",
            "MEDIUM",
            f"Overlong Profile README ({line_count} lines > 240 Digital Badge Ceiling)",
            240,
            "Profile reads like a full resume instead of a 10-second digital badge.",
            "Trim to 75-160 lines and fold secondary history/talks into a collapsible <details> block.",
            5,
        )

    has_svg_img = bool(re.search(r"\.svg(?:\)|\"|')", content, re.IGNORECASE))
    has_theme_adapt = bool(re.search(r"prefers-color-scheme|#gh-dark-mode-only|#gh-light-mode-only", content, re.IGNORECASE))
    if has_svg_img and not has_theme_adapt and not BADGE_ICON_RE.search(content):
        record(
            "VISUAL_RESTRAINT",
            "VR-005",
            "MEDIUM",
            "Local SVG Asset Lacks Dark/Light Theme Adaptation",
            1,
            "Custom SVG image detected without <picture> prefers-color-scheme or #gh-*-mode-only.",
            "Provide matching dark and light SVGs inside a <picture> block so text stays readable in both GitHub themes.",
            3,
        )

    # 4. LINK, ASSET & PLACEHOLDER INTEGRITY (20 pts)
    broken_count = 0
    for idx, line in enumerate(lines, start=1):
        for m in re.finditer(r"!?\[[^\]]*\]\(([^)\n]+)\)", line):
            raw_t = m.group(1).strip()
            if is_external_or_anchor(raw_t):
                continue
            ok, rel = resolve_local_ref(raw_t, base_dir)
            if not ok and broken_count < 4:
                broken_count += 1
                record(
                    "LINK_INTEGRITY",
                    "LI-001",
                    "CRITICAL",
                    f"Missing Local Asset or Broken Relative Link: '{rel}'",
                    idx,
                    line,
                    f"Commit '{rel}' inside the profile repo or remove the broken path.",
                    8,
                )
        for hm in re.finditer(r'(?:src|srcset|href)\s*=\s*["\']([^"\']+)["\']', line, re.IGNORECASE):
            raw_t = hm.group(1).strip()
            if is_external_or_anchor(raw_t):
                continue
            ok, rel = resolve_local_ref(raw_t, base_dir)
            if not ok and broken_count < 4:
                broken_count += 1
                record(
                    "LINK_INTEGRITY",
                    "LI-002",
                    "CRITICAL",
                    f"Missing Local HTML Asset: '{rel}'",
                    idx,
                    line,
                    f"Create '{rel}' on disk or switch to a text/Markdown hero.",
                    8,
                )

    ph_count = 0
    for idx, line in enumerate(lines, start=1):
        if ph_count >= 3:
            break
        if PLACEHOLDER_RE.search(line):
            ph_count += 1
            record(
                "LINK_INTEGRITY",
                "LI-003",
                "CRITICAL",
                "Leftover Template Placeholder Detected",
                idx,
                line,
                "Replace placeholder handles, URLs, or TODO markers with verified personal links.",
                8,
            )

    # 5. AUTHENTIC, ZERO-CRINGE TONE (20 pts)
    cringe_hits = 0
    for idx, line in enumerate(lines, start=1):
        if re.search(r"\b(avoid|never|ban|anti-pattern)\b", line, re.IGNORECASE):
            continue
        if cringe_hits < 3 and CRINGE_OR_HYPE_RE.search(line):
            cringe_hits += 1
            record(
                "AUTHENTIC_TONE",
                "AT-001",
                "HIGH",
                "Generic Cliché or Hype Buzzword Detected",
                idx,
                line,
                "Replace vague clichés ('passionate ninja', 'coffee into code') with concrete domains and shipped work.",
                6,
            )
        if STAR_BEGGING_RE.search(line):
            record(
                "AUTHENTIC_TONE",
                "AT-002",
                "HIGH",
                "Star/Follow-Begging Phrase Detected",
                idx,
                line,
                "Remove star/follow-begging language; let curated flagship repos earn organic follows.",
                6,
            )

    para_buf: List[Tuple[int, str]] = []
    wall_hit = False
    for idx, line in enumerate(lines, start=1):
        s = line.strip()
        is_prose = bool(s and not s.startswith(("#", "-", "*", ">", "|", "<", "```", "![", "[![")))
        if is_prose:
            para_buf.append((idx, s))
        else:
            if not wall_hit and para_buf:
                words = sum(len(t.split()) for _, t in para_buf)
                if len(para_buf) > 5 or words > 90:
                    wall_hit = True
                    record(
                        "AUTHENTIC_TONE",
                        "AT-003",
                        "MEDIUM",
                        f"Dense Wall-of-Text Paragraph ({words} words)",
                        para_buf[0][0],
                        para_buf[0][1],
                        "Tighten bio prose into 2-3 scannable lines or concise domain bullets.",
                        4,
                    )
            para_buf = []

    total = sum(scores.values())
    sorted_findings = sorted(findings, key=lambda f: (-SEVERITY_ORDER.get(f["severity"], 0), f["category"], f["line"]))
    by_sev = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0}
    for f in sorted_findings:
        by_sev[f["severity"]] += 1

    tier = (
        "EXECUTIVE DIGITAL BADGE"
        if total >= 90
        else "STRONG BRAND"
        if total >= 75
        else "CLUTTERED / GENERIC"
        if total >= 50
        else "REBUILD REQUIRED"
    )

    return {
        "file": str(readme_path),
        "line_count": line_count,
        "linked_repos_count": len(unique_repos),
        "score": total,
        "tier": tier,
        "dimension_scores": scores,
        "total_findings": len(sorted_findings),
        "by_severity": by_sev,
        "findings": sorted_findings,
    }


def render_table(report: Dict[str, Any], min_score: int) -> str:
    passed = report["score"] >= min_score and report["by_severity"]["CRITICAL"] == 0 and report["by_severity"]["HIGH"] == 0
    lines: List[str] = [
        "=" * 100,
        "GITHUB PROFILE BRAND — DIGITAL BADGE AUDIT & SCORE",
        "=" * 100,
        f"File: {Path(report['file']).name} ({report['line_count']} lines | {report['linked_repos_count']} repos linked) | "
        f"Score: {report['score']}/100 ({report['tier']}) | Gate: {'CLEAN' if passed else 'SMELLS_FOUND'}",
    ]
    ds = report["dimension_scores"]
    lines.append(
        f"Dimensions -> Identity: {ds['IDENTITY_HOOK']}/20  Proof: {ds['PORTFOLIO_PROOF']}/20  "
        f"Restraint: {ds['VISUAL_RESTRAINT']}/20  Links: {ds['LINK_INTEGRITY']}/20  Tone: {ds['AUTHENTIC_TONE']}/20"
    )
    lines.append("-" * 100)

    if not report["findings"]:
        lines.append("PASS: Profile README meets Executive Digital Badge standards (clean, credible, zero clutter).")
        lines.append("=" * 100)
        return "\n".join(lines)

    headers = ["SEV", "RULE", "CATEGORY", "LINE", "FINDING"]
    rows = [
        [f["severity"], f["rule_id"], f["category"], str(f["line"]), f["title"][:44] + ("..." if len(f["title"]) > 44 else "")]
        for f in report["findings"]
    ]
    widths = [max(len(headers[i]), max((len(r[i]) for r in rows), default=0)) for i in range(len(headers))]

    def fmt(cols: Sequence[str]) -> str:
        return " | ".join(col.ljust(widths[i]) for i, col in enumerate(cols))

    lines.append(fmt(headers))
    lines.append("-+-".join("-" * w for w in widths))
    for r in rows:
        lines.append(fmt(r))

    lines.append("-" * 100)
    lines.append("REMEDIATION DETAILS:")
    for idx, f in enumerate(report["findings"], start=1):
        lines.append(f"  [{idx}] ({f['severity']} / {f['rule_id']}, -{f['penalty']} pts) Line {f['line']} -- {f['title']}")
        lines.append(f"      Evidence : {f['snippet']}")
        lines.append(f"      Fix      : {f['remediation']}")
    lines.append("=" * 100)
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="audit_profile_readme.py",
        description="Audit a GitHub Profile README (<username>/<username>/README.md) for digital-badge quality.",
    )
    parser.add_argument("target", nargs="?", default="README.md", help="Path to profile README.md or directory containing it.")
    parser.add_argument("--format", choices=["table", "json"], default="table", help="Output format (default: table).")
    parser.add_argument("--min-score", type=int, default=85, help="Minimum passing score out of 100 (default: 85).")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    target = Path(args.target).resolve()
    if target.is_dir():
        target = target / "README.md"
    if not target.is_file():
        print(f"ERROR: Profile README not found: {args.target}", file=sys.stderr)
        return 2

    report = audit_profile_readme(target)
    passed = report["score"] >= args.min_score and report["by_severity"]["CRITICAL"] == 0 and report["by_severity"]["HIGH"] == 0
    report["status"] = "CLEAN" if passed else "SMELLS_FOUND"

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(render_table(report, args.min_score))

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
