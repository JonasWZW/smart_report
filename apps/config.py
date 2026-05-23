"""从 .env 加载应用运行配置。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_EXPORT_DIR = PROJECT_ROOT / "plan_graph_exports"
DEFAULT_PLAN_THREAD_ID = "plan-graph-main"
DEFAULT_RENDER_THREAD_ID = "render-graph-cli"
DEFAULT_PLAN_AND_RENDER_THREAD_ID = "plan-and-render-main"

load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    """Smart Report MVP 的运行配置。"""

    model: str | None = Field(default=None, alias="SMART_REPORT_MODEL")
    base_url: str | None = Field(default=None, alias="SMART_REPORT_BASE_URL")
    api_key: str | None = Field(default=None, alias="SMART_REPORT_API_KEY")

    intent_model: str | None = Field(default=None, alias="SMART_REPORT_INTENT_MODEL")
    domain_agent_model: str | None = Field(default=None, alias="SMART_REPORT_DOMAIN_AGENT_MODEL")
    disable_thinking: bool = Field(default=False, alias="SMART_REPORT_DISABLE_THINKING")

    log_level: str = Field(default="INFO", alias="SMART_REPORT_LOG_LEVEL")
    log_dir: str = Field(default="logs", alias="SMART_REPORT_LOG_DIR")
    log_rotation: str = Field(default="20 MB", alias="SMART_REPORT_LOG_ROTATION")
    log_retention: str = Field(default="14 days", alias="SMART_REPORT_LOG_RETENTION")
    log_json: bool = Field(default=False, alias="SMART_REPORT_LOG_JSON")
    log_enqueue: bool = Field(default=True, alias="SMART_REPORT_LOG_ENQUEUE")
    log_diagnose: bool = Field(default=False, alias="SMART_REPORT_LOG_DIAGNOSE")

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def model_for_intent(self) -> str | None:
        """获取意图识别使用的模型名称。"""
        return self.intent_model or self.model

    def model_for_domain_agent(self) -> str | None:
        """获取能力域 Agent 使用的模型名称。"""
        return self.domain_agent_model or self.model

    def init_chat_model_kwargs(self) -> dict[str, Any]:
        """生成 LangChain init_chat_model 的通用参数。"""
        kwargs: dict[str, Any] = {}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        if self.api_key:
            kwargs["api_key"] = self.api_key
        if self.disable_thinking:
            # kwargs["model_kwargs"] = {"extra_body": {"thinking": {"type": "disabled"}}}
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        return kwargs

    def log_dir_path(self) -> Path:
        """返回日志目录的绝对路径。"""
        path = Path(self.log_dir)
        if path.is_absolute():
            return path
        return PROJECT_ROOT / path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """读取并缓存应用配置。"""
    return Settings()
