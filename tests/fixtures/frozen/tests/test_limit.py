import unittest, app
class T(unittest.TestCase):
    def test_limit(self):
        for _ in range(3):
            self.assertTrue(app.allow('a'))
        self.assertFalse(app.allow('a'))
