"""Lets your Telegram and Slack bots answer "who are you" by themselves. (The Discord assistant does this itself.)"""
import logging
import time

from .tools import slack, telegram

log = logging.getLogger("botintro")


def check(service, action):
    try:
        if service.connected():
            action()
    except Exception as e:      # offline, a bad token and so on: try again next time
        log.debug("%s: %s", service.__name__, type(e).__name__)


def watch():
    turn = 0
    while True:
        check(telegram, telegram.updates)
        if turn % 6 == 0:       # Slack allows fewer requests: every half minute
            check(slack, slack.answer_who)
        turn += 1
        time.sleep(5)
