"""Load the FreeAir package without Home Assistant."""

import importlib.util
from pathlib import Path
import sys

PACKAGE = Path(__file__).parents[2] / "custom_components/freeair_connect/FreeAir"

# A normal import would run the __init__.py of the integration, which needs Home
# Assistant.
_spec = importlib.util.spec_from_file_location("FreeAir", PACKAGE / "__init__.py")
_module = importlib.util.module_from_spec(_spec)
sys.modules["FreeAir"] = _module
_spec.loader.exec_module(_module)
