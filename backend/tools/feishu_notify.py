"""飞书群机器人通知模块"""

import json
import ssl
import urllib.request
from datetime import datetime
from tools.env_config import get as env_get

# 跳过 SSL 验证（适配代理/自签名证书环境）
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE


def _send_webhook(content: dict):
    """发送飞书 Webhook 消息"""
    webhook_url = env_get("FEISHU_WEBHOOK_URL")
    if not webhook_url:
        print("[飞书通知] 未配置 FEISHU_WEBHOOK_URL，跳过通知")
        return
    try:
        payload = json.dumps(content).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10, context=_ssl_ctx) as resp:
            resp.read()
    except Exception as e:
        print(f"[飞书通知] 发送失败: {e}")


def _send_text(text: str):
    """发送简单文本消息"""
    _send_webhook({"msg_type": "text", "content": {"text": text}})


def notify_l10n_compare(result: dict, platform: str, record_id: str):
    """多语言校对完成通知"""
    if "error" in result:
        return

    platform_label = "Android 多语言校对" if platform == "android" else "iOS 多语言校对"
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    base = env_get("PLATFORM_BASE_URL", "http://localhost:3000")
    link = f"{base}/l10n-compare?record={record_id}"

    _send_text(f"✅ {platform_label}已完成\n⏰ {now}\n🔗 {link}")


def notify_oss_check(result: dict, source: str, record_id: str):
    """OSS 资源检查完成通知"""
    if "error" in result:
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    base = env_get("PLATFORM_BASE_URL", "http://localhost:3000")
    link = f"{base}/oss-checker?record={record_id}"

    _send_text(f"✅ OSS 资源检查已完成（{source}）\n⏰ {now}\n🔗 {link}")


def notify_testcase_gen(result, record_id: str):
    """用例生成完成通知"""
    if isinstance(result, dict) and "error" in result:
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    base = env_get("PLATFORM_BASE_URL", "http://localhost:3000")
    link = f"{base}/testcase-gen?record={record_id}"

    _send_text(f"✅ AI 用例生成已完成\n⏰ {now}\n🔗 {link}")
