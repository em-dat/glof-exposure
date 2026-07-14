import os
from pathlib import Path
import yaml

# The config.yaml is in the project root. We find it relative to this file.
_ROOT = Path(__file__).resolve().parent.parent

def load_config(path: Path = None):
    if path is None:
        path = _ROOT / "config.yaml"
    
    if not path.exists():
        return {}
        
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

# Global configuration dictionary
CFG = load_config()

def get_path(key: str) -> Path:
    """Return a Path object for a key in the 'paths' section, resolved relative to project root."""
    path_str = CFG.get("paths", {}).get(key)
    if path_str is None:
        raise KeyError(f"Path key {key!r} not found in config.yaml")
    return _ROOT / path_str
