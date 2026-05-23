"""基于 loguru 的统一日志入口。"""

from __future__ import annotations

import sys
from typing import Any

from loguru import logger

from apps.config import get_settings

_CONFIGURED = False

_CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{extra[component]}</cyan> | "
    "<yellow>{name}:{function}:{line}</yellow> | "
    "<level>{message}</level>"
)

_FILE_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
    "{level: <8} | "
    "{extra[component]} | "
    "{name}:{function}:{line} | "
    "{message}"
)


def setup_logging() -> None:
    """初始化 loguru sink，支持控制台输出和文件轮转。"""
    global _CONFIGURED
    if _CONFIGURED:
        return

    settings = get_settings()
    log_dir = settings.log_dir_path()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "smart_report.log"

    logger.remove()
    logger.configure(extra={"component": "app"})
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        format=_CONSOLE_FORMAT,
        enqueue=settings.log_enqueue,
        backtrace=True,
        diagnose=settings.log_diagnose,
    )
    logger.add(
        log_file,
        level=settings.log_level.upper(),
        format=_FILE_FORMAT,
        rotation=settings.log_rotation,
        retention=settings.log_retention,
        compression="zip",
        serialize=settings.log_json,
        enqueue=settings.log_enqueue,
        backtrace=True,
        diagnose=settings.log_diagnose,
        encoding="utf-8",
    )

    _CONFIGURED = True
    logger.bind(component="logging").info(
        "日志系统初始化完成: level={} log_file={} json={}",
        settings.log_level.upper(),
        log_file,
        settings.log_json,
    )


def get_logger(component: str, **context: Any):
    """获取绑定业务组件和上下文字段的 logger。"""
    setup_logging()
    return logger.bind(component=component, **context)
