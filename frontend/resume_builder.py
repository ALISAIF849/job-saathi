"""Turn resume details into LaTeX that compiles on Overleaf with pdfLaTeX."""

import re

# ---------- Escaping ----------
_SPECIAL = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
    "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
}
_UNICODE = {
    "\u2013": "--", "\u2014": "---", "\u2018": "`", "\u2019": "'", "\u201c": "``", "\u201d": "''",
    "\u2011": "-", "\u2010": "-", "\u00a0": " ", "\u20b9": "Rs. ", "\u2022": "", "\u25cf": "", "\u2026": "...",
}


def tex(value) -> str:
    """Escape plain text for LaTeX and drop characters pdfLaTeX cannot typeset."""
    text = str(value or "").strip()
    out = []
    for ch in text:
        if ch in _SPECIAL:
            out.append(_SPECIAL[ch])
        elif ch in _UNICODE:
            out.append(_UNICODE[ch])
        elif ord(ch) <= 0x024F:
            out.append(ch)
    return "".join(out)


# Characters that mean something to LaTeX (\ { } ^ ~ and spaces) are not allowed in a link target.
SAFE_URL = re.compile(r"^https?://[A-Za-z0-9._:/?#@!$&'()*+,;=%-]{3,300}$")
SAFE_EMAIL = re.compile(r"^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,180}\.[A-Za-z]{2,24}$")


def link(url: str) -> str:
    """A clickable link that shows the address without its scheme."""
    url = (url or "").strip()
    if not url:
        return ""
    shown = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    target = url if re.match(r"^https?://", url) else "https://" + url
    if not SAFE_URL.match(target):
        return tex(shown)  # anything unusual is printed as plain text, never passed to \href
    target = target.replace("%", r"\%").replace("#", r"\#").replace("&", r"\&")
    return rf"\href{{{target}}}{{{tex(shown)}}}"


def mail_link(email: str) -> str:
    email = (email or "").strip()
    if not SAFE_EMAIL.match(email):
        return tex(email)
    return rf"\href{{mailto:{email}}}{{{tex(email)}}}"


# ---------- Shared pieces ----------
BASE = r"""\documentclass[__SIZE__,a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage[margin=__MARGIN__]{geometry}
\usepackage{enumitem}
\usepackage{titlesec}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}
__FONT__
% Keeps the PDF text selectable and readable by ATS parsers
\input{glyphtounicode}
\pdfgentounicode=1

\pagestyle{empty}
\setlength{\parindent}{0pt}
\setlength{\tabcolsep}{0pt}
\definecolor{accent}{HTML}{__ACCENT__}
\setlist[itemize]{leftmargin=1.3em, itemsep=__ITEMSEP__, topsep=3pt, parsep=0pt, partopsep=0pt}

__SECTION__

% \entry{bold left}{right}{italic left}{italic right}
\newcommand{\entry}[4]{\textbf{#1}\hfill #2\par\textit{#3}\hfill\textit{#4}\par}
% \entryline{bold left}{right}
\newcommand{\entryline}[2]{\textbf{#1}\hfill #2\par}
\newcommand{\gap}{\vspace{__GAP__}}
"""

TEMPLATES = {
    "classic": {
        "name": "Classic",
        "blurb": "Serif, centred name, ruled headings. The safest choice for ATS and for conservative employers.",
        "best_for": "Any role",
        "size": "11pt", "margin": "0.75in", "accent": "000000", "itemsep": "2pt", "gap": "6pt",
        "font": r"\usepackage{charter}",
        "section": r"\titleformat{\section}{\large\bfseries\scshape}{}{0em}{}[\titlerule]" "\n"
                   r"\titlespacing*{\section}{0pt}{10pt}{6pt}",
        "header": "center",
        "order": ["summary", "education", "experience", "projects", "skills", "achievements"],
        "thumb": "classic",
    },
    "modern": {
        "name": "Modern",
        "blurb": "Sans-serif with a blue accent on headings and links, name on the left and contact details on the right.",
        "best_for": "Software and product roles",
        "size": "10pt", "margin": "0.7in", "accent": "1D4ED8", "itemsep": "2pt", "gap": "6pt",
        "font": r"\usepackage[scaled=0.95]{helvet}" "\n" r"\renewcommand{\familydefault}{\sfdefault}",
        "section": r"\titleformat{\section}{\color{accent}\large\bfseries}{}{0em}{}[{\color{accent}\titlerule[0.8pt]}]" "\n"
                   r"\titlespacing*{\section}{0pt}{11pt}{6pt}",
        "header": "split",
        "order": ["summary", "experience", "projects", "education", "skills", "achievements"],
        "thumb": "modern",
    },
    "compact": {
        "name": "Compact",
        "blurb": "Tight margins and spacing with skills up top. Fits a lot onto one page.",
        "best_for": "Freshers with many projects",
        "size": "10pt", "margin": "0.5in", "accent": "000000", "itemsep": "0pt", "gap": "3pt",
        "font": r"\usepackage{lmodern}",
        "section": r"\titleformat{\section}{\normalsize\bfseries\uppercase}{}{0em}{}[\vspace{1pt}\titlerule]" "\n"
                   r"\titlespacing*{\section}{0pt}{7pt}{4pt}",
        "header": "center",
        "order": ["summary", "skills", "experience", "projects", "education", "achievements"],
        "thumb": "compact",
    },
    "academic": {
        "name": "Academic",
        "blurb": "Palatino type with education first, suited to research internships and higher-study applications.",
        "best_for": "Research and ML roles",
        "size": "11pt", "margin": "0.8in", "accent": "7A1F1F", "itemsep": "2pt", "gap": "7pt",
        "font": r"\usepackage{mathpazo}",
        "section": r"\titleformat{\section}{\color{accent}\large\scshape}{}{0em}{}[{\color{accent}\titlerule}]" "\n"
                   r"\titlespacing*{\section}{0pt}{12pt}{6pt}",
        "header": "left",
        "order": ["education", "summary", "projects", "experience", "achievements", "skills"],
        "thumb": "academic",
    },
    "minimal": {
        "name": "Minimal",
        "blurb": "No rules or colour, just clean sans-serif type and generous white space.",
        "best_for": "Design-minded and startup roles",
        "size": "10pt", "margin": "0.9in", "accent": "555555", "itemsep": "3pt", "gap": "8pt",
        "font": r"\usepackage{lmodern}" "\n" r"\renewcommand{\familydefault}{\sfdefault}",
        "section": r"\titleformat{\section}{\color{accent}\small\bfseries\uppercase}{}{0em}{}" "\n"
                   r"\titlespacing*{\section}{0pt}{16pt}{6pt}",
        "header": "left",
        "order": ["summary", "experience", "projects", "education", "skills", "achievements"],
        "thumb": "minimal",
    },
}

SECTION_TITLES = {
    "summary": "Summary", "education": "Education", "experience": "Experience",
    "projects": "Projects", "skills": "Skills", "achievements": "Achievements",
}


def _lines(text) -> list:
    """Split a text box into non-empty lines, dropping any leading bullet marks."""
    if isinstance(text, list):
        raw = text
    else:
        raw = str(text or "").splitlines()
    return [re.sub(r"^[\s\-\*\u2022\u2013]+", "", line).strip() for line in raw if str(line).strip(" -*\u2022\u2013\t")]


def _bullets(items) -> str:
    items = _lines(items)
    if not items:
        return ""
    body = "\n".join(rf"  \item {tex(item)}" for item in items)
    return "\\begin{itemize}\n" + body + "\n\\end{itemize}\n"


def _header(data: dict, style: str) -> str:
    name = tex(data.get("name")) or "Your Name"
    contact = [tex(data.get("phone")), tex(data.get("location"))]
    email = (data.get("email") or "").strip()
    if email:
        contact.insert(0, mail_link(email))
    contact += [link(data.get("linkedin")), link(data.get("github")), link(data.get("website"))]
    contact = [c for c in contact if c]

    if style == "center":
        return ("\\begin{center}\n"
                rf"  {{\Huge\bfseries {name}}}\\[5pt]" "\n"
                "  " + r" \;\textbar\; ".join(contact) + "\n"
                "\\end{center}\n")
    if style == "split":
        half = (len(contact) + 1) // 2
        right = r" \\ ".join(contact[:half]) or "~"
        right2 = r" \\ ".join(contact[half:])
        cols = rf"\begin{{tabular}}[b]{{@{{}}r@{{}}}}{right}\end{{tabular}}"
        if right2:
            cols = rf"\begin{{tabular}}[b]{{@{{}}r@{{}}}}{right2}\end{{tabular}}\hspace{{1.5em}}" + cols
        return rf"{{\Huge\bfseries\color{{accent}} {name}}}\hfill{{\small {cols}}}\par\vspace{{4pt}}" "\n"
    return (rf"{{\Huge\bfseries {name}}}\par\vspace{{5pt}}" "\n"
            "{\\small " + r" \quad ".join(contact) + "}\\par\n")


def _section(key: str, data: dict) -> str:
    out = ""
    if key == "summary":
        if (data.get("summary") or "").strip():
            out = tex(data["summary"]) + "\\par\n"
    elif key == "education":
        for item in data.get("education", []):
            if not (item.get("degree") or item.get("school")):
                continue
            out += rf"\entry{{{tex(item.get('school'))}}}{{{tex(item.get('dates'))}}}{{{tex(item.get('degree'))}}}{{{tex(item.get('grade'))}}}" "\n"
            out += _bullets(item.get("details")) + "\\gap\n"
    elif key == "experience":
        for item in data.get("experience", []):
            if not (item.get("role") or item.get("company")):
                continue
            out += rf"\entry{{{tex(item.get('role'))}}}{{{tex(item.get('dates'))}}}{{{tex(item.get('company'))}}}{{{tex(item.get('location'))}}}" "\n"
            out += _bullets(item.get("bullets")) + "\\gap\n"
    elif key == "projects":
        for item in data.get("projects", []):
            if not item.get("name"):
                continue
            title = tex(item.get("name"))
            if (item.get("tech") or "").strip():
                title += rf" \textnormal{{\textit{{\textbar\ {tex(item['tech'])}}}}}"
            out += rf"\entryline{{{title}}}{{{link(item.get('link'))}}}" "\n"
            out += _bullets(item.get("bullets")) + "\\gap\n"
    elif key == "skills":
        rows = []
        for line in _lines(data.get("skills")):
            if ":" in line:
                label, items = line.split(":", 1)
                rows.append(rf"\textbf{{{tex(label)}:}} {tex(items)}")
            else:
                rows.append(tex(line))
        if rows:
            out = " \\\\\n".join(rows) + "\\par\n"
    elif key == "achievements":
        out = _bullets(data.get("achievements"))
    if not out:
        return ""
    return rf"\section{{{SECTION_TITLES[key]}}}" "\n" + out + "\n"


def build_latex(data: dict, template_id: str = "classic") -> str:
    """Return a complete .tex document for the given details and template."""
    template = TEMPLATES.get(template_id, TEMPLATES["classic"])
    preamble = BASE
    for token, key in [("__SIZE__", "size"), ("__MARGIN__", "margin"), ("__FONT__", "font"), ("__ACCENT__", "accent"),
                       ("__ITEMSEP__", "itemsep"), ("__SECTION__", "section"), ("__GAP__", "gap")]:
        preamble = preamble.replace(token, template[key])

    body = _header(data, template["header"]) + "\n"
    for key in template["order"]:
        body += _section(key, data)

    return (f"% {template['name']} resume template, generated by Job Saathi\n"
            "% Compile with pdfLaTeX (the Overleaf default)\n"
            + preamble + "\n\\begin{document}\n\n" + body + "\\end{document}\n")


EXAMPLE = {
    "name": "Riya Sharma", "email": "riya.sharma@example.com", "phone": "+91 98765 43210", "location": "Pune, India",
    "linkedin": "linkedin.com/in/riya-sharma", "github": "github.com/riyasharma", "website": "",
    "summary": "Third-year Computer Science student with one backend internship and two shipped ML projects, looking for a backend or machine learning internship for summer 2027.",
    "education": [{"school": "ABC Institute of Technology", "degree": "B.Tech in Computer Science", "dates": "Aug 2023 - May 2027",
                   "grade": "CGPA 8.6/10", "details": "Coursework: Data Structures, DBMS, Operating Systems, Machine Learning"}],
    "experience": [{"role": "Software Intern", "company": "Example Labs", "dates": "Jun 2025 - Aug 2025", "location": "Bengaluru",
                    "bullets": "Built a FastAPI service handling 12k requests a day with PostgreSQL and Redis\nReduced API response time by 35% by adding caching and query indexes\nWrote 40+ unit tests with pytest, raising coverage from 52% to 81%"}],
    "projects": [{"name": "Resume Ranker", "tech": "Python, Scikit-learn, Streamlit", "link": "github.com/riyasharma/resume-ranker",
                  "bullets": "Developed a TF-IDF model that ranks resumes against job descriptions\nDeployed with Docker on AWS; used by 200+ students"},
                 {"name": "Course Notes Assistant", "tech": "PyTorch, LangChain", "link": "",
                  "bullets": "Trained an intent classifier reaching 91% accuracy on 5 classes\nAdded retrieval over 300 pages of course notes"}],
    "skills": "Languages: Python, Java, SQL, JavaScript\nFrameworks: FastAPI, React, PyTorch, Scikit-learn\nTools: Docker, AWS, Git, Linux, PostgreSQL",
    "achievements": "Finalist, Smart India Hackathon 2025\nSolved 400+ problems on LeetCode",
}
