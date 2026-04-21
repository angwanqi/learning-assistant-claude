from pathlib import Path
from typing import Optional


def load_document(file_path: str) -> str:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    return path.read_text(encoding="utf-8").strip()


def load_or_input(prompt: str, file_path: Optional[str] = None) -> str:
    if file_path:
        return load_document(file_path)
    lines = []
    print(f"{prompt} (paste text, then enter a line with just '---' to finish):")
    while True:
        line = input()
        if line.strip() == "---":
            break
        lines.append(line)
    return "\n".join(lines).strip()
