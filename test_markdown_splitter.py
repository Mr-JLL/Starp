import unittest
from pathlib import Path
from markdown_reader import read_markdown
from markdown_splitter import split_markdown


class SplitTests(unittest.TestCase):
    def test_sample_structure_and_sources(self):
        path = Path(__file__).with_name('sample_handbook.md')
        source = read_markdown(path)
        chunks = split_markdown(source, 100)
        self.assertEqual(chunks[0].heading_path, ())
        self.assertEqual(chunks[0].start_line, 1)
        self.assertTrue(any(c.heading_path == ('星页知识库手册', '文件管理', '常见问题') for c in chunks))
        self.assertTrue(any(c.heading_path == ('星页知识库手册', '搜索与回答', '常见问题') for c in chunks))
        code = next(c for c in chunks if '```python' in c.text)
        self.assertIn('# 这行是 Python 注释', code.text)
        self.assertIn('```\n', code.text)
        self.assertEqual(code.heading_path[-1], '代码示例')
        table = next(c for c in chunks if '| 参数 | 示例值 |' in c.text)
        self.assertIn('| 来源展示 |', table.text)
        self.assertEqual(table.heading_path[-1], '检索参数')
        lines = source.splitlines(keepends=True)
        for c in chunks:
            self.assertIn(c.text, ''.join(lines[c.start_line - 1:c.end_line]))
            self.assertEqual(c.oversized, len(c.text) > 100)

    def test_paragraph_sentence_and_forced_split(self):
        source = '# 标题\n\n第一句。第二句。第三句。\n\nabcdefghijk\n'
        chunks = split_markdown(source, 6)
        self.assertTrue(all(len(c.text) <= 6 for c in chunks))
        self.assertIn('第一句。', chunks[0].text)
        self.assertEqual(''.join(c.text for c in chunks).replace('\n', ''), '第一句。第二句。第三句。abcdefghijk')
        self.assertTrue(all(c.heading_path == ('标题',) for c in chunks))
        self.assertTrue(any(c.start_line == c.end_line == 5 for c in chunks))

    def test_oversized_blocks_intact(self):
        source = '# H\n```python\n# comment\n0123456789\n```\n\n| A | B |\n| --- | --- |\n| x | y |\n'
        chunks = split_markdown(source, 8)
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(c.oversized for c in chunks))
        self.assertEqual((chunks[0].start_line, chunks[0].end_line), (2, 5))
        self.assertEqual((chunks[1].start_line, chunks[1].end_line), (7, 9))
        self.assertTrue(chunks[0].text.endswith('```\n'))

    def test_newlines_and_heading_levels(self):
        source = '前言\r\n# 一级\r\n## 二级\r\n正文\r\n# 新章\r\n内容\r\n'
        chunks = split_markdown(source, 100)
        self.assertEqual([c.heading_path for c in chunks], [(), ('一级', '二级'), ('新章',)])
        self.assertEqual((chunks[1].start_line, chunks[1].end_line), (4, 4))
        self.assertEqual(chunks[1].text, '正文\r\n')

    def test_invalid_limit_and_empty(self):
        for value in (0, -1, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                split_markdown('正文', value)
        self.assertEqual(split_markdown('', 5), [])
        self.assertEqual(split_markdown('# 只有标题\n', 5), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
