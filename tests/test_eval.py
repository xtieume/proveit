import unittest
from eval_skills import compare


class Comparison(unittest.TestCase):
    def test_no_offset(self):
        self.assertEqual(compare({'a': False, 'b': True}, {'a': True, 'b': False})['verdict'], 'regression')

    def test_missing(self):
        self.assertEqual(compare({'a': True}, {})['verdict'], 'regression')

    def test_added(self):
        self.assertEqual(compare({'a': True}, {'a': True, 'b': True})['verdict'], 'extended')

    def test_equal(self):
        self.assertEqual(compare({'a': True}, {'a': True})['verdict'], 'unchanged')

    def test_improved(self):
        self.assertEqual(compare({'a': False}, {'a': True})['verdict'], 'improved')

    def test_empty(self):
        with self.assertRaises(ValueError):
            compare({}, {})


if __name__ == '__main__':
    unittest.main()
