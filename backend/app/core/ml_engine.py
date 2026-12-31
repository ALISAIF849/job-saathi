"""
ML Engine for skill extraction from resumes
"""

import re

# Display name -> extra spellings that should also count
SKILLS = {
    # Programming languages
    "Python": [], "Java": [], "JavaScript": ["js"], "TypeScript": ["ts"], "C++": ["cpp"], "C#": [],
    "Rust": [], "Swift": [], "Kotlin": [], "Ruby": [], "PHP": [], "Scala": [], "MATLAB": [],
    "SQL": [], "Bash": [], "PowerShell": [], "Dart": [],

    # Web
    "HTML": ["html5"], "CSS": ["css3"], "React": ["react.js", "reactjs"], "Angular": [], "Vue": ["vue.js"],
    "Node.js": ["nodejs", "node js"], "Express": ["express.js"], "Django": [], "Flask": [], "FastAPI": [],
    "Spring Boot": ["spring"], "ASP.NET": [], "Next.js": ["nextjs"], "Tailwind CSS": ["tailwind"],
    "Bootstrap": [], "Redux": [], "Streamlit": [],

    # Databases
    "MySQL": [], "PostgreSQL": ["postgres"], "MongoDB": [], "Redis": [], "Cassandra": [],
    "Elasticsearch": [], "DynamoDB": [], "Oracle": [], "SQLite": [], "Firebase": [], "Supabase": [],

    # Cloud and DevOps
    "AWS": ["amazon web services"], "Azure": [], "GCP": ["google cloud"], "Docker": [], "Kubernetes": ["k8s"],
    "Jenkins": [], "Terraform": [], "Ansible": [], "CI/CD": ["github actions"], "Git": [], "GitHub": [],
    "GitLab": [], "Linux": [], "Nginx": [],

    # Data science and ML
    "Machine Learning": [], "Deep Learning": [], "TensorFlow": [], "PyTorch": [], "Keras": [],
    "Scikit-learn": ["sklearn"], "Pandas": [], "NumPy": [], "Matplotlib": [], "Seaborn": [], "OpenCV": [],
    "NLP": ["natural language processing"], "Computer Vision": [], "Data Analysis": [], "Data Science": [],
    "Neural Networks": [], "LLM": ["llms", "large language models"], "LangChain": [], "RAG": [],
    "Hugging Face": ["huggingface", "transformers"], "Generative AI": ["genai", "gen ai"],
    "Prompt Engineering": [], "Power BI": [], "Tableau": [], "Excel": [],

    # Mobile
    "Android": [], "iOS": [], "React Native": [], "Flutter": [],

    # Other
    "REST API": ["rest apis", "restful"], "GraphQL": [], "Microservices": [], "WebSockets": ["websocket"],
    "OAuth": [], "JWT": [], "Agile": [], "Scrum": [], "Jira": [], "Unit Testing": ["pytest", "junit", "jest"],
    "Data Structures": ["dsa"], "Algorithms": [], "OOP": ["object oriented", "object-oriented"],
    "Figma": [], "Selenium": [],
}

# Short names that are also ordinary words: only count them when written exactly like this.
CASE_SENSITIVE = {"R": r"(?<![\w+#])R(?![\w+#])", "Go": r"(?<![\w+#])(Golang|Go(?=\s*[,/|)]))"}


def _pattern(term: str) -> str:
    return rf"(?<![a-z0-9+#]){re.escape(term.lower())}(?![a-z0-9+#])"


def extract_skills_from_text(text: str):
    """
    Extract technical skills from resume text
    Returns list of detected skills
    """
    text = text or ""
    text_lower = text.lower()

    detected = []
    for name, aliases in SKILLS.items():
        if any(re.search(_pattern(term), text_lower) for term in [name] + aliases):
            detected.append(name)

    for name, pattern in CASE_SENSITIVE.items():
        if re.search(pattern, text):
            detected.append(name)

    return detected
