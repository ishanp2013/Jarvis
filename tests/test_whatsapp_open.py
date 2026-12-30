import unittest
from types import SimpleNamespace as NS
from unittest import mock

from jarvis.tools import whatsapp


class Nothing:
    """What UI Automation returns for "not found": false, not None, and unusable."""
    def __bool__(self):
        return False


class Found(list):
    Length = property(len)
    GetElement = list.__getitem__


def element(name, kind="text", left=0, top=0, right=None):
    return NS(CurrentName=name, kind=kind, CurrentBoundingRectangle=NS(left=left, top=top, right=right or left + 100, bottom=top + 30))


class Window:
    """A pretend WhatsApp window: the chat list on the left (up to x=400), the open chat on the right."""
    CurrentBoundingRectangle = NS(left=0, top=0, right=1200, bottom=1000)

    def __init__(self, *elements):
        self.elements = [element("Chat list", "grid", 0, 150, 400), element("Search or start a new chat", "edit", 20, 100), *elements]

    def FindAll(self, _scope, want):
        return Found(e for e in self.elements if want in (e.kind, e.CurrentName))

    def FindFirst(self, scope, want):
        return next(iter(self.FindAll(scope, want)), Nothing())


client = mock.Mock()
client.CreatePropertyCondition.side_effect = lambda _id, value: value
U = mock.Mock(UIA_ControlTypePropertyId=1, UIA_NamePropertyId=2)


def kinds():
    """The code asks for edit boxes by number (50004)."""
    return mock.patch.object(client, "CreatePropertyCondition", side_effect=lambda _id, value: "edit" if value == 50004 else value)


class OpenChatTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(kinds())
        self.enterContext(mock.patch.object(whatsapp.time, "sleep"))
        self.row = mock.Mock()
        self.row.FindAll.return_value.Length = 1

    def test_a_chat_that_has_not_opened_yet_is_waited_for(self):
        box, window, looks = element("Type a message to group Group", "edit", 500, 900), Window(), []
        find = window.FindAll

        def later(scope, want):                 # the message box only appears after a few looks
            looks.append(want)
            if looks.count("edit") == 3 and box not in window.elements:
                window.elements.append(box)
            return find(scope, want)
        window.FindAll = later
        self.assertIs(whatsapp._open(client, U, window, self.row, "Group"), box)

    def test_a_chat_that_never_opens_gives_none(self):
        self.assertIsNone(whatsapp._open(client, U, Window(), self.row, "Group", wait=0.05))

    def test_a_group_is_found_by_its_own_label(self):
        box = element("Type a message to group Study", "edit", 500, 900)
        self.assertIs(whatsapp._compose(client, U, Window(box), "Study"), box)
        self.assertIsNone(whatsapp._compose(client, U, Window(box), "Someone else"))

    def test_a_group_where_only_admins_post_is_known_by_its_title(self):
        title = element("School news", left=500, top=60)
        self.assertIs(whatsapp._showing(client, U, Window(title), "School news"), title)

    def test_a_name_in_the_list_or_in_a_message_is_not_an_open_chat(self):
        in_list, in_message = element("School news", left=80, top=60), element("School news", left=500, top=600)
        self.assertIsNone(whatsapp._showing(client, U, Window(in_list, in_message), "School news"))

    def test_the_search_box_is_never_the_message_box(self):
        message = element("Type a message to Sam", "edit", 500, 900)
        self.assertEqual(whatsapp._search_box(client, U, Window(message)).CurrentName, "Search or start a new chat")
        window = Window(message)
        window.elements = [e for e in window.elements if not e.CurrentName.startswith("Search")]
        self.assertIsNone(whatsapp._search_box(client, U, window, typed="Sam"))


if __name__ == "__main__":
    unittest.main()
