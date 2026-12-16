from pathlib import Path

# Project directories to scaffold relative to the current working directory
DIRECTORIES = [
    "src",
    "src/agents",
    "src/services",
    "src/static",
    "src/templates",
    "data",
    "docs",
    "rails",
]

# Initial empty files to create within the project directories
FILES = [
    ".env",
    "src/agents/workflow.py",
    "src/agents/__init__.py",
    "src/config.py",
    "src/db.py",
    "src/main.py",
    "src/services/aws_client.py",
    "src/services/__init__.py",
    "src/services/facts.py",
    "src/services/guardrails.py",
    "src/services/llm.py",
    "src/services/memory.py",
    "src/static/app.js",
    "src/static/styles.css",
    "src/templates/index.html",
    "src/__init__.py",
    "data/orders.json",
    "data/policies.json",
    "rails/config.yml",
    "rails/rails.co",
]


def create_structure() -> None:
    """Create the project directory tree and empty placeholder files."""
    # Create directories first so every parent folder exists before touching files
    for dir_name in DIRECTORIES:
        Path(dir_name).mkdir(parents=True, exist_ok=True)

    # Create placeholder files without overwriting any existing content
    for file_name in FILES:
        Path(file_name).touch(exist_ok=True)


if __name__ == "__main__":
    create_structure()
