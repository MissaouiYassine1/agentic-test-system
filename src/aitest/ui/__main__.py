"""Lance l'interface :  python -m aitest.ui

Streamlit est lié à 127.0.0.1 : l'interface peut démarrer des scans et des
attaques, elle ne doit JAMAIS être joignable depuis le réseau local.
"""

import importlib.util
import subprocess
import sys
from pathlib import Path


def main() -> int:
    if importlib.util.find_spec("streamlit") is None:
        print('Streamlit n\'est pas installé. Lancer : pip install -e ".[ui]"')
        return 1
    app = Path(__file__).with_name("app.py")
    return subprocess.call([
        sys.executable, "-m", "streamlit", "run", str(app),
        "--server.address", "127.0.0.1",
        "--browser.gatherUsageStats", "false",
    ])


if __name__ == "__main__":
    sys.exit(main())
