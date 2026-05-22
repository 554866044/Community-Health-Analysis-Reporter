from __future__ import annotations

from datetime import datetime

import pandas as pd
import pymysql
from pymysql.cursors import DictCursor

from app.core.config import (
    MYSQL_DATABASE,
    MYSQL_HOST,
    MYSQL_PASSWORD,
    MYSQL_PORT,
    MYSQL_TABLE_ANALYSIS_POST_DATA,
    MYSQL_USER,
)

_COLUMN_RENAME_MAP = {
    "post_title": "title",
    "post_url": "link",
    "post_id": "post_id",
    "author_name": "author",
    "author_url": "author_link",
    "post_content": "content",
    "publish_time": "created_at",
    "view_count": "views",
    "sentiment": "sentiment",
}


class DatabaseQueryError(Exception):
    pass


def _validate_database_config() -> None:
    missing = [
        name
        for name, value in (
            ("MYSQL_HOST", MYSQL_HOST),
            ("MYSQL_DATABASE", MYSQL_DATABASE),
            ("MYSQL_USER", MYSQL_USER),
            ("MYSQL_PASSWORD", MYSQL_PASSWORD),
        )
        if not value
    ]
    if missing:
        raise DatabaseQueryError(
            f"数据库配置缺失: {', '.join(missing)}。请在 backend/.env 中填写后重试。"
        )


def fetch_posts_by_timerange(start_time: datetime, end_time: datetime) -> pd.DataFrame:
    if start_time >= end_time:
        raise ValueError("开始时间必须早于结束时间。")

    _validate_database_config()

    try:
        connection = pymysql.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            charset="utf8mb4",
            cursorclass=DictCursor,
            connect_timeout=10,
            read_timeout=60,
            write_timeout=60,
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        post_title,
                        post_url,
                        post_id,
                        author_name,
                        author_url,
                        post_content,
                        publish_time,
                        view_count,
                        sentiment
                    FROM {MYSQL_TABLE_ANALYSIS_POST_DATA}
                    WHERE publish_time >= %s AND publish_time <= %s
                    ORDER BY publish_time ASC
                    """,
                    (start_time, end_time),
                )
                rows = cursor.fetchall()
        finally:
            connection.close()
    except pymysql.MySQLError as exc:
        raise DatabaseQueryError(
            f"数据库查询失败，请确认库表 {MYSQL_DATABASE}.{MYSQL_TABLE_ANALYSIS_POST_DATA} 存在且账号具备访问权限。"
        ) from exc

    if not rows:
        raise ValueError("所选时间段内没有可用帖子数据。")

    return pd.DataFrame(rows).rename(columns=_COLUMN_RENAME_MAP)