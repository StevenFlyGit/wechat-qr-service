import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_PREFIX = "/qrcode"


@dataclass(frozen=True)
class Settings:
    api_key: str
    public_base_url: str
    data_dir: Path

    @classmethod
    def from_env(cls):
        load_dotenv(ROOT / ".env")
        key = os.environ.get("MANAGEMENT_API_KEY", "").strip()
        if not key or not key.isascii() or not key.isprintable():
            raise RuntimeError("请在环境变量或 .env 中设置管理密钥 MANAGEMENT_API_KEY（可打印 ASCII）")
        base_url = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000").strip().rstrip("/")
        try:
            url = urlsplit(base_url)
            valid = url.scheme in {"http", "https"} and url.hostname and not (
                url.username or url.password or url.query or url.fragment or
                "?" in base_url or "#" in base_url or any(c.isspace() for c in base_url)
            )
            url.port
        except ValueError:
            valid = False
        if not valid:
            raise RuntimeError("PUBLIC_BASE_URL 必须是有效的 HTTP(S) 地址")
        return cls(key, base_url, (ROOT / os.environ.get("DATA_DIR", "data")).resolve())
