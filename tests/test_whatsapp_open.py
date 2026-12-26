import unittest
from unittest import mock

from jarvis.tools import whatsapp


class Nothing:
    """What UI Automation returns for "not found": false, not None, and unusable."""
    def __bool__(self):
        return False


class OpenChatTests(unittest.TestCase):
    def test_a_chat_that_has_not_opened_yet_is_waited_for(self):
        box = object()
        root, client, U, row = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        root.FindFirst.side_effect = [Nothing(), Nothing(), box]
        row.FindAll.return_value.Length = 1
        with mock.patch.object(whatsapp.time, "sleep"):
            self.assertIs(whatsapp._open(client, U, root, row, "Group"), box)

    def test_a_chat_that_never_opens_gives_none(self):
        root, client, U, row = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        root.FindFirst.return_value = Nothing()
        row.FindAll.return_value.Length = 1
        with mock.patch.object(whatsapp.time, "sleep"):
            self.assertIsNone(whatsapp._open(client, U, root, row, "Group", wait=0.05))

    def test_a_group_is_found_by_its_own_label(self):
        box, root, client, U = object(), mock.Mock(), mock.Mock(), mock.Mock()
        client.CreatePropertyCondition.side_effect = lambda _id, value: value
        client.CreateAndCondition.side_effect = lambda _type, label: label
        root.FindFirst.side_effect = lambda _scope, label: box if label == "Type a message to group Study" else Nothing()
        self.assertIs(whatsapp._compose(client, U, root, "Study"), box)
        self.assertIsNone(whatsapp._compose(client, U, root, "Someone else"))


if __name__ == "__main__":
    unittest.main()
