import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from resume_builder import EXAMPLE, TEMPLATES, build_latex, link, tex


def test_special_characters_are_escaped():
    assert tex("R&D 100% #1 a_b {x} $5") == r"R\&D 100\% \#1 a\_b \{x\} \$5"
    assert tex("back\\slash ~ ^") == r"back\textbackslash{}slash \textasciitilde{} \textasciicircum{}"


def test_untypesettable_characters_are_dropped_or_replaced():
    assert tex("2023 \u2013 2027") == "2023 -- 2027"
    assert tex("\u20b950,000") == "Rs. 50,000"
    assert tex("Shipped \U0001F680 fast") == "Shipped  fast"


def test_links_get_a_scheme_and_a_short_label():
    assert link("github.com/riya") == r"\href{https://github.com/riya}{github.com/riya}"
    assert link("https://www.example.com/a_b/") == r"\href{https://www.example.com/a_b/}{example.com/a\_b}"
    assert link("") == ""


def test_every_template_builds_a_complete_document():
    for template_id in TEMPLATES:
        latex = build_latex(EXAMPLE, template_id)
        assert latex.count(r"\begin{document}") == 1 and latex.rstrip().endswith(r"\end{document}")
        assert "Riya Sharma" in latex
        assert latex.count(r"\begin{itemize}") == latex.count(r"\end{itemize}")
        assert "__" not in latex, "a template placeholder was left unfilled"
        for section in ("Education", "Experience", "Projects", "Skills"):
            assert rf"\section{{{section}}}" in latex


def test_empty_sections_are_left_out():
    latex = build_latex({"name": "A B", "skills": "Languages: Python"}, "classic")
    assert r"\section{Skills}" in latex
    assert r"\section{Experience}" not in latex
    assert r"\textbf{Languages:} Python" in latex


def test_unknown_template_falls_back_to_classic():
    assert build_latex(EXAMPLE, "nope").startswith("% Classic")


def test_links_cannot_inject_latex():
    from resume_builder import link, mail_link
    assert link("https://github.com/riya").startswith(r"\href{https://github.com/riya}")
    assert link("javascript:alert(1)").startswith(r"\href{https://")  # never a script link
    for bad in (r"x}\input{/etc/passwd}{", "https://a.b/}{\\write18{rm}"):
        out = link(bad)
        assert "\\href" not in out and "\\input" not in out and "\\write18" not in out
    assert "\\href" not in mail_link("a}\\input{x}@b.co")
    assert mail_link("riya@example.com") == r"\href{mailto:riya@example.com}{riya@example.com}"
