"""单个 Markdown 文档的校验、命名和保存。"""
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024


class UploadError(ValueError):
    pass


class NameConflict(UploadError):
    def __init__(self, suggestion):
        self.suggestion = suggestion
        super().__init__("文件名已存在。")


def validate_filename(name):
    if (not name or name in {'.', '..'} or name != name.strip()
        or any(c in name for c in '/\\<>:"|?*')
        or any(ord(c) < 32 for c in name)
        or name.endswith('.') or Path(name).suffix.lower() != '.md'):
        raise UploadError('请输入不包含路径或特殊字符的 .md 文件名。')
    stem = Path(name).stem.split('.')[0].upper()
    if stem in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        raise UploadError('这个文件名是系统保留名称，请换一个。')
    if len(name.encode('utf-8')) > 240:
        raise UploadError('文件名过长。')
    return name


def suggested_name(filename, existing_names):
    path = Path(filename)
    number = 1
    while True:
        candidate = f'{path.stem}({number}){path.suffix}'
        if candidate.casefold() not in existing_names:
            return candidate
        number += 1


def save_upload(directory, filename, content):
    validate_filename(filename)
    if not content:
        raise UploadError('文件不能为空。')
    if len(content) > MAX_BYTES:
        raise UploadError('文件不能超过 10 MiB。')
    try:
        content.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise UploadError('文件必须使用 UTF-8 编码。') from None
    directory.mkdir(parents=True, exist_ok=True)
    names = {p.name.casefold() for p in directory.iterdir()}
    if filename.casefold() in names:
        raise NameConflict(suggested_name(filename, names))
    path = directory / filename
    try:
        with path.open('xb') as file:
            try:
                file.write(content)
            except OSError:
                file.close()
                path.unlink(missing_ok=True)
                raise
    except FileExistsError:
        names = {p.name.casefold() for p in directory.iterdir()}
        raise NameConflict(suggested_name(filename, names)) from None
    return filename
