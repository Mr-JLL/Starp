"""模型配置和 OpenAI 兼容接口调用。"""
import json
import os
import socket
import ssl
import urllib.error
import urllib.request
from pathlib import Path


class ModelError(RuntimeError):
    """模型服务调用失败。"""


class ModelTimeout(ModelError):
    """等待模型服务超时。"""


def load_config(path: Path) -> dict[str, str]:
    """读取简单的 KEY=VALUE 配置；当前进程的环境变量优先。"""
    config = {}
    allowed_keys = ("REWRITE_MODEL", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL",
                    "EMBEDDING_API_KEY", "EMBEDDING_MODEL", "EMBEDDING_BASE_URL")
    if path.exists():
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(f"配置文件第 {number} 行格式错误，请使用 KEY=VALUE。")
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if key not in allowed_keys:
                raise ValueError(f"配置文件第 {number} 行的配置名不受支持。")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
                value = value[1:-1]
            config[key] = value
    for key in allowed_keys:
        if key in os.environ:
            config[key] = os.environ[key]
    return config


def _request(question, stream=False, *, rewrite=False):
    config = load_config(Path(__file__).with_name(".env"))
    api_key = config.get("LLM_API_KEY", "").strip()
    model = config.get("LLM_MODEL", "").strip()
    if rewrite:
        model = config.get("REWRITE_MODEL", "").strip() or model
    base_url = config.get("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    if not api_key or not model:
        raise ValueError("请在 .env 或环境变量中设置 LLM_API_KEY 和 LLM_MODEL。")

    payload = {"model": model, "messages": [{"role": "user", "content": question}]}
    if stream:
        payload["stream"] = True
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    return request


def ask_model(question: str) -> str:
    return _complete(_request(question), timeout=30)


def rewrite_model(prompt: str) -> str:
    return _complete(_request(prompt, rewrite=True), timeout=5)


def _complete(request, timeout):
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result = json.load(response)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ModelError("模型接口返回了无效的响应。") from exc
    except urllib.error.HTTPError as exc:
        raise ModelError(f"模型接口返回 HTTP {exc.code}，请检查密钥、模型名和接口地址。") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise ModelTimeout(f"连接或等待响应超时（{timeout} 秒）。") from exc
        elif isinstance(reason, ssl.SSLError):
            detail = "TLS 证书或安全连接验证失败。"
        elif isinstance(reason, socket.gaierror):
            detail = "域名解析失败，请检查地址和 DNS。"
        elif isinstance(reason, ConnectionRefusedError):
            detail = "连接被拒绝，请检查服务、端口和代理。"
        else:
            detail = f"网络错误类型：{type(reason).__name__}，请检查网络、地址和代理。"
        raise ModelError(f"连接模型接口失败：{detail}") from exc

    try:
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ModelError("模型接口没有返回有效的文本回答。") from exc
    return answer.strip()



def stream_model(question):
    """读取 OpenAI 兼容 SSE，只转发正文；连接中断不视为完整回答。"""
    request = _request(question, stream=True)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.headers.get_content_type() == 'application/json':
                yield json.load(response)['choices'][0]['message']['content']
                return
            for line in response:
                if not line.startswith(b'data:'):
                    continue
                data = line[5:].strip()
                if data == b'[DONE]':
                    return
                event = json.loads(data)
                if 'error' in event:
                    raise ModelError('模型流出错。')
                if not event.get('choices'):
                    continue
                choice = event['choices'][0]
                if choice.get('finish_reason') not in (None, 'stop'):
                    raise ModelError('回答未完成。')
                text = choice.get('delta', {}).get('content')
                if text:
                    yield text
    except TimeoutError as exc:
        raise ModelTimeout('读取超时。') from exc
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise ModelError('流式响应异常。') from exc
    raise ModelError('模型流提前中断。')
