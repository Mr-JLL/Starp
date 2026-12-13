"""读取 UTF-8 编码的 Markdown 文本。"""
from pathlib import Path


def read_markdown(path: str | Path) -> str:
    """读取文件；相对路径以当前工作目录为准。失败时抛出带提示的异常。"""
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8", newline="") as file:
            content = file.read()
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"找不到文件：{file_path}。请检查路径和当前工作目录。") from exc
    except IsADirectoryError as exc:
        raise IsADirectoryError(f"路径是目录：{file_path}。请提供文件路径。") from exc
    except PermissionError as exc:
        raise PermissionError(f"没有权限读取：{file_path}。请检查文件和目录的读取权限。") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"文件无法按 UTF-8 解码：{file_path}。请将文件另存为 UTF-8 后重试。") from exc

    if not content.strip():
        raise ValueError(f"文件为空或只有空白：{file_path}。请添加内容后重试。")
    return content
