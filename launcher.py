from pathlib import Path
import sys

app_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(app_dir))

from streamlit.web.cli import main

sys.argv = [
    "streamlit", "run", str(app_dir / "app.py"),
    "--server.address", "127.0.0.1",
    "--server.port", "8501",
    "--server.headless=true",
    "--server.showEmailPrompt=false",
    "--client.toolbarMode=minimal",
    "--browser.gatherUsageStats=false",
]
main()
