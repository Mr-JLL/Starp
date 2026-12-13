"""按 Markdown 标题和正文边界切分，保留来源信息。"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Chunk:
    text: str
    heading_path: tuple[str, ...]
    start_line: int
    end_line: int
    oversized: bool


# 第一版识别常见的 ATX 标题、围栏代码块和管道表格。
_HEADING = re.compile(r'^ {0,3}(#{1,6})(?:[ \t]+(.*?)[ \t]*|[ \t]*)$')
_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
_TABLE_SEPARATOR = re.compile(r'^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$')
_SENTENCE = re.compile(r'(?<=[。！？!?；;])|(?<=\.)(?=\s|$)')


def split_markdown(content: str, max_chars: int = 500) -> list[Chunk]:
    """切分正文；行号从 1 开始且包含两端，标题行不计入正文。

    max_chars 按 Python 字符数计算。代码围栏和表格保持整体，允许超长。
    这是常用 Markdown 语法的简化实现，不是完整 Markdown 解析器。
    """
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars <= 0:
        raise ValueError("max_chars 必须是大于零的整数。")
    lines = content.splitlines(keepends=True)
    # 每个单元是 (正文, 起始行, 结束行, 是否保持完整)。
    chunks: list[Chunk] = []
    headings: list[tuple[int, str]] = []
    pending: list[tuple[str, int, int, bool]] = []
    paragraph: list[tuple[str, int]] = []

    def add_paragraph() -> None:
        if not paragraph:
            return
        raw = ''.join(line for line, _ in paragraph)
        start = paragraph[0][1]
        paragraph.clear()
        # 根据字符偏移查找原文行号，即使同一行被强制分成多个片段。
        def line_at(offset: int) -> int:
            return start + sum(1 for match in re.finditer(r'\r\n|\r|\n', raw) if match.end() <= offset)
        if len(raw) <= max_chars:
            pending.append((raw, start, line_at(len(raw) - 1), False))
            return
        boundaries = [0] + [m.end() for m in _SENTENCE.finditer(raw)]
        if boundaries[-1] != len(raw):
            boundaries.append(len(raw))
        for a, b in zip(boundaries, boundaries[1:]):
            while a < b:
                end = min(a + max_chars, b)
                pending.append((raw[a:end], line_at(a), line_at(end - 1), False))
                a = end

    def flush() -> None:
        add_paragraph()
        current = ''
        start = end = 0
        path = tuple(title for _, title in headings)
        for text, first, last, _ in pending:
            if current and len(current) + len(text) > max_chars:
                chunks.append(Chunk(current, path, start, end, len(current) > max_chars))
                current = ''
            if not current:
                start = first
            current += text
            end = last
        if current:
            chunks.append(Chunk(current, path, start, end, len(current) > max_chars))
        pending.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        bare = line.rstrip('\r\n')
        fence = _FENCE.match(bare)
        if fence and not (fence.group(1)[0] == '`' and '`' in fence.group(2)):
            add_paragraph()
            first = i + 1
            marker = fence.group(1)
            i += 1
            while i < len(lines):
                candidate = lines[i].rstrip('\r\n')
                i += 1
                if re.fullmatch(r' {0,3}' + re.escape(marker[0]) + r'{' + str(len(marker)) + r',}[ \t]*', candidate):
                    break
            pending.append((''.join(lines[first - 1:i]), first, i, True))
            continue
        heading = _HEADING.match(bare)
        if heading:
            flush()
            level = len(heading.group(1))
            title = re.sub(r'[ \t]+#+[ \t]*$', '', heading.group(2) or '').strip()
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, title))
            i += 1
            continue
        if i + 1 < len(lines) and '|' in bare and _TABLE_SEPARATOR.fullmatch(lines[i + 1].rstrip('\r\n')):
            add_paragraph()
            first = i + 1
            i += 2
            while i < len(lines) and '|' in lines[i] and lines[i].strip():
                i += 1
            pending.append((''.join(lines[first - 1:i]), first, i, True))
            continue
        if not bare.strip():
            add_paragraph()
            # 保留正文中间的空行，但不单独产出空白片段。
            if pending:
                text, first, _, protected = pending[-1]
                if len(text) + len(line) <= max_chars:
                    pending[-1] = (text + line, first, i + 1, protected)
        else:
            paragraph.append((line, i + 1))
        i += 1
    flush()
    return chunks
