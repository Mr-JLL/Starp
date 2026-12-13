import os
from pathlib import Path
import tempfile
import unittest

from markdown_reader import read_markdown


class ReadMarkdownTests(unittest.TestCase):
    def test_valid_relative_and_absolute_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "笔记.md"
            expected = "# 标题\r\n\r\n中文内容。\r\n"
            path.write_bytes(expected.encode("utf-8"))
            self.assertEqual(read_markdown(path), expected)
            relative = os.path.relpath(path, Path.cwd())
            self.assertEqual(read_markdown(relative), expected)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(FileNotFoundError, "检查路径和当前工作目录"):
                read_markdown(Path(directory) / "不存在.md")

    def test_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(IsADirectoryError, "请提供文件路径"):
                read_markdown(directory)

    def test_non_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "错误编码.md"
            path.write_bytes("中文".encode("gbk"))
            with self.assertRaisesRegex(ValueError, "另存为 UTF-8"):
                read_markdown(path)

    def test_empty_and_whitespace(self):
        with tempfile.TemporaryDirectory() as directory:
            for content in ("", " \n\t"):
                with self.subTest(content=repr(content)):
                    path = Path(directory) / "空.md"
                    path.write_text(content, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "请添加内容"):
                        read_markdown(path)

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "此权限测试需要非 root 的类 Unix 用户")
    def test_permission_denied(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "无权限.md"
            path.write_text("不能读取", encoding="utf-8")
            path.chmod(0)
            try:
                with self.assertRaisesRegex(PermissionError, "检查文件和目录的读取权限"):
                    read_markdown(path)
            finally:
                path.chmod(0o600)


if __name__ == "__main__":
    unittest.main(verbosity=2)
