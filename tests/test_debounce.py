# Copyright (C) 2026 Bob Rosbag <mail@bobrosbag.nl>
# SPDX-License-Identifier: GPL-3.0-or-later

"""The filter for the bounces of the buttons (times in ms)."""

import pytest

from psychopy_radboudbox.debounce import Debouncer, is_debounce_time


def changes(*characters, until=1000):
    """What the filter lets through, asked after each character."""
    debouncer = Debouncer(10)
    result = []
    for character, t in characters:
        debouncer.add(character, t)
        result += debouncer.take(t)
    return result + debouncer.take(until)


@pytest.mark.parametrize('arrived, kept', [
    # A bounce while pressing, and one while releasing
    ([('A', 0), ('a', 2), ('A', 5), ('a', 80)], [('A', 0), ('a', 80)]),
    ([('A', 0), ('a', 80), ('A', 82), ('a', 85)], [('A', 0), ('a', 80)]),
    # Two bounces after each other
    ([('A', 0), ('a', 2), ('A', 5), ('a', 7), ('A', 9)], [('A', 0)]),
    # Everything read at once
    ([('A', 0), ('a', 0), ('A', 0)], [('A', 0)]),
    # A real release soon after the press, and soon after a bounce
    ([('A', 0), ('a', 6)], [('A', 0), ('a', 6)]),
    ([('A', 0), ('a', 6), ('A', 30)], [('A', 0), ('a', 6), ('A', 30)]),
    ([('A', 0), ('a', 2), ('A', 5), ('a', 12)], [('A', 0), ('a', 12)]),
    # Slower than the debounce time
    ([('A', 0), ('a', 10), ('A', 20)], [('A', 0), ('a', 10), ('A', 20)]),
    # Other buttons don't bounce, and stay in order
    ([('A', 0), ('B', 1), ('b', 90)], [('A', 0), ('B', 1), ('b', 90)]),
    ([('A', 0), ('a', 4), ('B', 6)], [('A', 0), ('a', 4), ('B', 6)]),
    ([('A', 0), ('a', 4), ('B', 6), ('A', 7)], [('A', 0), ('B', 6)]),
    # Read together: the same time, in the order of arrival
    ([('A', 0), ('a', 0), ('B', 0), ('b', 0), ('C', 0)],
     [('A', 0), ('a', 0), ('B', 0), ('b', 0), ('C', 0)]),
    # The sound and voice key are no buttons
    ([('S', 0), ('V', 1), ('S', 2)], [('S', 0), ('V', 1), ('S', 2)])])
def test_bounces_are_dropped(arrived, kept):
    assert changes(*arrived) == kept


def test_first_press_is_there_at_once():
    debouncer = Debouncer(10)
    assert not debouncer.add('A', 0)
    assert debouncer.take(0) == [('A', 0)]
    assert not debouncer.add('a', 2)
    assert debouncer.take(2) == []
    assert debouncer.next_time() == 12
    assert debouncer.add('A', 5)
    assert debouncer.next_time() is None
    assert debouncer.take(100) == []


@pytest.mark.parametrize('before, after', [
    ([('A', 0)], [('a', 2), ('A', 5)]),
    ([('A', 0), ('a', 2)], [('A', 5)]),
    ([('A', 0), ('a', 2)], [])])
def test_bounce_after_discard(before, after):
    """The bounce of a press that was dropped is not a new press."""
    debouncer = Debouncer(10)
    for character, t in before:
        debouncer.add(character, t)
    debouncer.discard()
    for character, t in after:
        debouncer.add(character, t)
    assert debouncer.take(1000) == []


@pytest.mark.parametrize('value, good', [
    (0, True), (10, True), (2.5, True), (100, True), (-1, False),
    (101, False), (True, False), ('10', False), (None, False),
    (float('nan'), False)])
def test_debounce_time(value, good):
    assert is_debounce_time(value) is good
