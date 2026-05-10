"""本地配置读取。

上传 git 时不要提交 config_local.json；仓库里只保留 config_local.example.json。
"""

import json
import os
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
LOCAL_CONFIG_PATH = PROJECT_DIR / "config_local.json"


def load_config():
    config = {}
    if LOCAL_CONFIG_PATH.exists():
        try:
            config = json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"本地配置文件格式错误：{LOCAL_CONFIG_PATH}，{exc}") from exc

    env_api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    file_api_key = str(config.get("deepseek_api_key", "")).strip()

    return {
        "deepseek_api_key": env_api_key or file_api_key,
        "tesseract_cmd": os.getenv("TESSERACT_CMD", "").strip() or str(config.get("tesseract_cmd", "")).strip(),
    }
