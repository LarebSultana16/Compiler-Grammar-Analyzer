
import sys
from pathlib import Path

# Find the project root and add its src folder to Python's path
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_PATH = PROJECT_ROOT / "src"

sys.path.insert(0, str(SRC_PATH))

from grammar_analyzer.gui.interface import launch

launch()
