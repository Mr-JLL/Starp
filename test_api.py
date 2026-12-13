import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from api import app
from model_client import ModelError, ModelTimeout


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_answer_and_sources(self):
        with patch('api.ask_model', return_value='模拟回答') as model:
            response = self.client.post('/ask', json={'question': '支持什么文件？', 'keyword': '导入'})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['answer'], '模拟回答')
        self.assertTrue(data['sources'])
        self.assertEqual(data['sources'][0]['file'], 'sample_handbook.md')
        self.assertIsInstance(data['sources'][0]['heading_path'], list)
        self.assertFalse(data['truncated'])
        self.assertIn('支持什么文件？', model.call_args.args[0])

    def test_no_match_does_not_call_model(self):
        with patch('api.ask_model') as model:
            response = self.client.post('/ask', json={'question': '问题', 'keyword': '不存在的关键词xyz'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['sources'], [])
        self.assertIn('没有匹配', response.json()['answer'])
        model.assert_not_called()

    def test_bad_input(self):
        self.assertEqual(self.client.post('/ask', json={'question': ' ', 'keyword': '导入'}).status_code, 400)
        self.assertEqual(self.client.post('/ask', json={'question': '问题', 'keyword': '  '}).status_code, 400)
        self.assertEqual(self.client.post('/ask', json={'question': '问题'}).status_code, 422)
        self.assertEqual(self.client.post('/ask', json={'question': 123, 'keyword': '导入'}).status_code, 422)

    def test_errors_are_safe(self):
        for error, status in [(ModelError('secret'), 502), (ModelTimeout('secret'), 504), (ValueError('secret'), 500), (FileNotFoundError('secret'), 500)]:
            with self.subTest(status=status), patch('api.answer_document', side_effect=error):
                response = self.client.post('/ask', json={'question': '问题', 'keyword': '导入'})
                self.assertEqual(response.status_code, status)
                self.assertNotIn('secret', response.text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
