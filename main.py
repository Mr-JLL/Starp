"""命令行文档问答入口。"""
import sys
from pathlib import Path

from document_qa import answer_document
from model_client import ask_model


def main() -> int:
    try:
        question = input("请输入问题：").strip()
        if not question:
            raise ValueError("问题不能为空。")
        keyword = input("请输入检索关键词：")
        document_path = Path(__file__).with_name("sample_handbook.md")
        result = answer_document(question, keyword, document_path, ask_model)
        print("\n回答：", result["answer"], sep="\n")
        if result["sources"]:
            print("\n本次使用的参考片段：")
            for source in result["sources"]:
                heading = " > ".join(source["heading_path"]) or "（无标题）"
                print(f"- {source['file']} | {heading} | 第 {source['start_line']}–{source['end_line']} 行")
                print(source["text"])
        if result["truncated"]:
            print("提示：有匹配片段未传给模型，回答可能不完整。")
        return 0
    except (ValueError, RuntimeError, OSError, EOFError, KeyboardInterrupt) as exc:
        print(f"\n调用未完成：{exc or '输入已取消。'}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
