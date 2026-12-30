"""shopify-playbook toolkit. Standard library only (Python 3.11+), so it runs on a phone or a small ARM board."""

import sys
from pathlib import Path

if sys.version_info < (3, 11):      # macOS brings 3.9: say it here, before a module that 3.9 does not have
    raise SystemExit("Python %d.%d is too old, this needs 3.11 or newer. macOS: `brew install python@3.13` or the installer of python.org, then `python3.13 -m playbook ...`. "
                     "Windows: `winget install Python.Python.3.13`, then `py -m playbook ...`" % sys.version_info[:2])

ROOT = Path(__file__).resolve().parent.parent
__version__ = "0.1.0"
