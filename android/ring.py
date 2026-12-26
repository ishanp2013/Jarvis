"""Rings the Jarvis app on your phone, over the internet, through your own free Firebase project.

    python ring.py pair     once, with the phone plugged in on File transfer: links the phone and the laptop
    python ring.py          ring it
    python ring.py "Your homework is due at six."

The secret key and the phone's address stay in C:\\JarvisKeys, never in this folder."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jarvis import phonelink


def main():
    try:
        if sys.argv[1:] == ["pair"]:
            phonelink.pair()
            print("Paired. Restart Jarvis, then press Call Jarvis on the phone.")
        else:
            phonelink.ring(" ".join(sys.argv[1:]) or "Hello, this is Jarvis.")
            print("Ringing your phone.")
    except RuntimeError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
