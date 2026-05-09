from pathlib import Path
import yaml


def load_config(path: str) -> dict:
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"設定檔不存在：{path}")
    with config_path.open(encoding='utf-8') as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"設定檔格式錯誤，應為 YAML mapping：{path}")
    return data
