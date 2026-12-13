"""一次 OpenAI 兼容接口调用：从终端读问题，打印模型回答。"""
import json
import os
import sys
import urllib.error
import urllib.request


def ask_model(question: str) -> str:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    if not api_key or not model:
        raise ValueError("请先设置环境变量 LLM_API_KEY 和 LLM_MODEL。")

    body = json.dumps({"model": model, "messages": [{"role": "user", "content": question}]}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"模型接口返回 HTTP {exc.code}，请检查密钥、模型名和接口地址。") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("连接模型接口失败或超时，请检查网络和接口地址。") from exc

    try:
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise RuntimeError("模型接口没有返回有效的文本回答。") from exc
    return answer.strip()


def main() -> int:
    try:
        question = input("请输入问题：").strip()
        if not question:
            raise ValueError("问题不能为空。")
        print("\n回答：", ask_model(question), sep="\n")
        return 0
    except (ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        print(f"\n调用未完成：{exc or '输入已取消。'}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
