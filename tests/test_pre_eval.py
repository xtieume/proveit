import unittest
from pre_eval import updates


class Updates(unittest.TestCase):
    def test_protected(self):
        with self.assertRaises(ValueError):
            list(updates(['refs/heads/x new refs/heads/main old']))

    def test_range(self):
        self.assertEqual(list(updates(['refs/heads/x new refs/heads/x old'])), [('old','new')])

    def test_delete_tag(self):
        self.assertEqual(list(updates(['delete ' + '0'*40 + ' refs/heads/x old',
                                       'refs/tags/t new refs/tags/t old'])), [])


if __name__ == '__main__':
    unittest.main()
