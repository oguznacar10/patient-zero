from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", encoding="utf-8-sig")  # Notepad may add a BOM
except ImportError:
    pass
