"""统一环境变量配置 - 从 backend/.env 加载"""

import os

_config = {}
_loaded = False


def _load():
    global _config, _loaded
    if _loaded:
        return
    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    env_path = os.path.abspath(env_path)
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    _config[k.strip()] = v.strip()
    _loaded = True


def get(key: str, default: str = "") -> str:
    """获取配置项"""
    _load()
    return _config.get(key, default)
