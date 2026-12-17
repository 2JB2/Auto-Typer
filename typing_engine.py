"""Keystrokes shared by the preview and the active document."""

import random
import re
from collections import deque
from typing import NamedTuple


class Step(NamedTuple):
    key: str = ""     # An empty key means wait without typing anything.
    delay: float = 0  # Seconds to wait after this key.


def typing_steps(text, delay, typo_chance, delete_chance, pause_chance):
    """Emit the original text, including whitespace, with optional corrections."""
    recent = deque(maxlen=10)
    first_word = True
    for match in re.finditer(r"\s+|\S+", text):
        word = match.group()
        if word.isspace():
            # Never backspace through a line break or a tab into another field.
            if "\n" in word or "\t" in word:
                recent.clear()
            yield from map(Step, word)
            continue

        if not first_word:
            if delay:
                yield Step(delay=delay)
            if random.random() < pause_chance:
                yield Step(delay=random.uniform(2, 5))

        first_word = False
        recent.append(match.start())
        if random.random() < typo_chance:
            yield from map(Step, word[:-1])
            yield Step(random.choice("abcdefghijklmnopqrstuvwxyz"), 0.5)
            yield Step("\b", 0.7)
            yield Step(word[-1])
        else:
            yield from map(Step, word)

        if len(recent) == recent.maxlen and random.random() < delete_chance:
            # Use the exact span we typed. Ctrl+Backspace depends on the
            # destination's word boundaries and can delete unrelated text.
            span = text[recent[0]:match.end()]
            for _ in span:
                yield Step("\b")
            yield Step(delay=1.5)
            for part in re.findall(r"\s+|\S+", span):
                yield from map(Step, part)
                if part.isspace() and delay:
                    yield Step(delay=delay)
