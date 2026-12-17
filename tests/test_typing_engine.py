import unittest

from typing_engine import typing_steps


class TypingTests(unittest.TestCase):
    def replay(self, steps):
        result = []
        for key, delay in steps:
            if key == "\b":
                self.assertTrue(result, "Deleted text before the start of the session")
                self.assertNotIn(result.pop(), "\n\t")
            elif key:
                result.append(key)
        return "".join(result)

    def test_plain_typing_keeps_whitespace_and_punctuation(self):
        text = "  Hi,  there!\n\n\tIndented. \n"
        steps = list(typing_steps(text, 0.25, 0, 0, 0))
        self.assertEqual(self.replay(steps), text)
        self.assertEqual([step.delay for step in steps if step.delay], [0.25, 0.25])

    def test_corrections_restore_exact_deleted_words(self):
        text = "  1   2! 3, foo-bar \"five\" X  7 eight 9 ten eleven  twelve  "
        # Force every optional behavior so this test never depends on luck.
        steps = list(typing_steps(text, 0.1, 1, 1, 1))
        self.assertGreater(sum(step.key == "\b" for step in steps), len(text.split()))
        self.assertTrue(any(step.delay >= 2 for step in steps))
        self.assertEqual(self.replay(steps), text)

    def test_revision_does_not_cross_tab_or_newline(self):
        text = "1 2 3 4 5 6\t7 8 9 ten\n11 12 13 14 15 16"
        steps = list(typing_steps(text, 0, 0, 1, 0))
        self.assertFalse(any(step.key == "\b" for step in steps))
        self.assertEqual(self.replay(steps), text)
