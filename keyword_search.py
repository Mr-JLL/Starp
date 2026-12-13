"""在文档片段的正文中查找一个关键词。"""
from markdown_splitter import Chunk


def search_chunks(keyword: str, chunks: list[Chunk]) -> list[Chunk]:
    """返回正文包含关键词的片段，顺序与输入一致。"""
    keyword = keyword.strip()
    if not keyword:
        raise ValueError("请输入有效关键词，不能只输入空白。")

    matches = []
    for chunk in chunks:
        if keyword in chunk.text:
            matches.append(chunk)
    return matches
