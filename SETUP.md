# Jarvis: setup and connection guide

## 1. Start it

1. Run **`setup.bat`** once. It does three things:
   - creates the Python 3.11 environment in `%LOCALAPPDATA%\JarvisAssistant\venv`;
   - downloads the wake-word and speech models (about 160 MB);
   - optionally makes a desktop shortcut.
2. Run **`Jarvis.bat`**, or use the shortcut.
3. Say **"Hey Jarvis"**. You'll hear a short chime; then give your command. You can also press **Talk** (Ctrl+Space) or type in the box.
   - **Prefer a key to a wake word?** Settings → Listening → *How do you want to talk to Jarvis?* → **Press and talk**. Hold the key, speak, let go. The default key is the right Ctrl; press **Change key** to pick another key or combination (for example F8 or Ctrl + Space). It works in any window. Pick a key you don't use for anything else, since other programs still see it.
4. To interrupt, say "Hey Jarvis" again, press **Stop**, or press **Esc**. **Mic** closes the microphone completely.

Your data is kept in `%LOCALAPPDATA%\JarvisAssistant`:
- settings, conversation history, memory and the activity log;
- `jarvis.log`, which has tokens redacted;
- the Microsoft token, encrypted with Windows DPAPI.

API keys are stored in **Windows Credential Manager**, not in files.

> **Disk space:** Jarvis needs about 1.5 GB (Python environment plus models). A local Ollama model needs another 1–2 GB.

## 2. What works where

| Feature | Needs internet | Account/key needed |
|---|---|---|
| Wake word, speech recognition | No (runs locally) | No |
| Open/close/switch apps, YouTube, websites, system info, media keys, lock | No | No |
| Voice: Microsoft neural (default) | Yes | No |
| Voice: Windows offline | No | No |
| Voice: ElevenLabs | Yes | Free ElevenLabs key |
| General questions, research summaries, drafting | Yes (Gemini), or no (Ollama) | Gemini key, or Ollama installed |
| Web search with links | Yes | No (DuckDuckGo) |
| Outlook.com mail, calendar, To Do | Yes | Free Microsoft app registration (below) |
| Classic Outlook mail and calendar (incl. Gmail over IMAP) | Yes | Already set up in classic Outlook |
| Discord channels | Yes | Your own Discord bot (below) |
| WhatsApp | No | Drafts only (see below) |

These commands work with no AI model at all:
- "open Opera GX", "launch Discord", "open YouTube and search for lofi"
- "switch to Spotify", "close Discord" (asks first)
- "what's running on my computer", "system status", "volume up", "lock my PC"
- "remember that…", "what do you remember"
- "read my emails", "what's on my calendar", "my tasks", "add a task…", "check discord"

## 3. AI model and costs (checked against official docs, 3 Nov 2026)

**A Claude Pro subscription can't be used.**
- Pro doesn't include API access.
- Anthropic's terms forbid sharing an account login.
- Using a Claude.ai subscription login to power other apps is not permitted; apps are meant to use API keys.

**A Google AI Pro subscription doesn't help.**
- AI Pro benefits apply only in the Gemini apps and the AI Studio web interface. They include no Gemini API quota.
- AI Pro can be shared with up to 5 people through a Google One family group, but that still gives no API access.

**Gemini API free tier: the practical free option, with conditions you must check yourself.**
- You get a free key at <https://aistudio.google.com/apikey>. It needs no billing. Jarvis never creates keys or enables billing.
- The free-tier terms require users to be **18 or over**.
- Apps used in the **UK, EEA or Switzerland** must use the *paid* tier.
- Google may use free-tier content to improve its products, and human reviewers may read it.
- Free-tier limits are shown per project in AI Studio.
- That data use is why **Private mode** is on by default: email, calendar, tasks and Discord content are handled locally and never sent to Gemini.
- If you're under 18 or in the UK/EEA, set the provider to **Ollama** or **Off** instead.

**Other providers (Settings → AI model).** Pick one, paste its key and press Save. Each key is stored in Windows Credential Manager. Model names can be edited.
- **Anthropic Claude:** key from console.anthropic.com (paid per use). The default model is Claude Opus 5.5; Claude Haiku 5.5 is the cheapest. "Thinking effort" set to Low gives the quickest replies. If Claude's safety checks decline a request, the API retries it on a suitable fallback model automatically.
- **OpenAI ChatGPT:** key from platform.openai.com (paid per use). A ChatGPT Plus subscription doesn't include API use.
- **OpenRouter:** one key for many models (Claude, GPT, Gemini, Llama…); models ending in `:free` cost nothing.
- **Groq, Mistral:** both have free tiers. **DeepSeek, xAI Grok:** paid, per use.
- **Other OpenAI-compatible:** any server that speaks the OpenAI format, such as LM Studio on this PC (`http://127.0.0.1:1234/v1`, no key needed).
- Private mode treats every provider except Ollama and local servers as cloud AI.

Greetings and small talk ("hi", "who are you", "what can you do", "thanks", "tell me a joke") always get an instant answer, even with no AI model.

**Ollama (local, free, private).**
- Install it from <https://ollama.com>, then run `ollama pull qwen2.5:1.5b` (about 1 GB) or `qwen2.5:3b` (about 2 GB).
- Choose "Ollama" in Settings.
- On a Ryzen 5 3500U, expect a few seconds per reply. That's slower than Gemini but fully offline.

## 4. Voice

**Default: Microsoft neural voices (free).**
- `en-GB-RyanNeural` (deep, calm, British) or `en-GB-ThomasNeural`.
- This uses an unofficial Edge read-aloud endpoint, which occasionally fails. If it does, Jarvis falls back to the offline Windows voice.

**ElevenLabs (optional).**
- The free plan gives 10,000 credits a month. Flash v2.5 costs 0.5–1 credit per character, so that's about 10–20 minutes of speech a month.
- Free-plan output is for non-commercial use with attribution.
- Using a VPN can get free usage blocked.
- That's too little for all-day conversation, so use it as a premium voice, not the default. Don't buy anything.

To set up ElevenLabs:
1. Create a free account, then create an API key (Profile → API keys).
2. In Settings → Voice:
   - paste the key and save it;
   - press **Load my voices and usage**;
   - pick a voice. Look for labels like *British, middle-aged, calm/deep*. Premade voices such as "George" or "Daniel" fit, if they're still listed.
3. Lower **Stability** for more expression; raise it for a steadier, more "AI" delivery.

## 4b. Offline voice

Settings → Voice → *Offline neural voice* → **Download the offline voice** (one time, about 115 MB). After that Jarvis speaks with no internet and no account, using natural British voices (George by default; Lewis, Daniel and Fable are other British males). If another voice fails, Jarvis tries the offline one before the online Edge voice.

## 4c. Focus mode (study / do not disturb)

Dashboard → **Focus**, or say "start focus mode" / "start focus mode for 45 minutes".
- **Notifications:** Windows notifications are paused, and Jarvis stays quiet, until it ends.
- **Two ways to run it:** *block only my block list* (default: Instagram, CapCut, veck.io, youtube.com; add your own, and paste a link to add a site), or *block everything except my allow list*. Programs that aren't allowed are asked to close (they can still ask you to save). Before an allow-only session starts you see which running programs it will close.
- **Websites:** Jarvis reads the address bar of the Chrome (or Edge, Brave, Vivaldi, Opera) window in front and sends a blocked site to a Jarvis page that asks why you need it. Firefox isn't covered.
- **Strict:** to use something blocked, say or type exactly why ("I need to use YouTube because my teacher set a physics lecture for tomorrow's homework"); Jarvis's AI judges the reason, grants a few minutes if it's genuine, and refuses vague ones ("bored", "a quick look"). You get 3 exceptions per session. To end early you need your **passkey** (set it under Focus → Passkey) or the **long puzzle** (a 64-character code shown as a picture). "Close yourself" is refused while strict focus is on.
- **Honest limit:** it's self-control, not a lock. Ending Jarvis in Task Manager stops the blocking, but the session resumes when Jarvis starts again.

## 4d. Discord friends' nicknames

Connections → Discord → *Friends' nicknames*: give each friend a name you can say, plus the exact name Discord shows for them (optionally their user ID). Then "message Zoro on Discord hello" or "open my chat with Zoro on Discord" opens the chat in the Discord app (its Ctrl+K search) and **types the message without sending it: you press Enter**. Channels Jarvis reads aloud use the nicknames too. The bot still can't read your DMs.

## 4e. Your JARVIS assistant on Discord

Connections → Discord → *Your JARVIS assistant on Discord*. The JARVIS **bot** answers friends who message it, as **your personal assistant** (it never pretends to be you).
- **/jarvis in any chat (best):** in the Discord developer portal, Installation, tick **User Install** and pick **Discord Provided Link**. Jarvis shows an install link (Connections, Discord); send it to a friend. Once they press Authorize, they can type `/jarvis` and a message in **any chat, including their DM with you**, and JARVIS answers right there (no server needed, no risk to your account). They type `/jarvis` for each message; Discord lets the bot answer into that chat for 15 minutes, so a late answer from you is kept and delivered at their next `/jarvis`.
- **Or message the bot:** the bot must share a server with each friend (invite it with the link you used for your channels), and it's best to rename it "JARVIS" in the Discord developer portal (that's the name friends see). Friends then open its profile in that server and press *Message*, or @mention it in a channel. Nothing needs switching on in the developer portal.
- **Who:** only friends saved under *Friends' nicknames* (default), or anyone who messages the bot. Optionally only while focus mode is on.
- **What it says:** it introduces itself ("This is JARVIS, <you>'s personal assistant. He's busy studying…"), chats casually, and says only the facts you list about you. It declines secrets and passwords, refuses to impersonate you, and never agrees to plans or favours for you.
- **When it needs you:** it tells friends it will check, and asks you by voice and in this card. Answer by saying "tell him yes, 8 works" (or type it here); Jarvis passes it on in its own voice. "I'll talk to Zoro myself" makes it stay quiet with them for 2 hours. "Stop answering on Discord" switches it off.
- **Limits:** a few seconds between replies, 60 a day per friend, and one waiting question per friend, so it can't spam you or them. With Private mode on it only runs with a local AI model (Ollama), because it reads your friends' messages.
- **It cannot** read your own DMs or act as your account: only the bot.

## 5. Microsoft: Outlook.com, Calendar and To Do

This uses Microsoft's official sign-in and the Microsoft Graph API.

**Create the free app registration (one time):**
1. Go to <https://entra.microsoft.com> (or portal.azure.com) and sign in with your **personal** Microsoft account.
   - Microsoft now asks personal accounts to have a directory. A free Azure sign-up creates one.
   - If it asks for payment details, stop: don't enter any.
2. Go to **App registrations → New registration**.
   - Name: `Jarvis`.
   - Supported accounts: **Personal Microsoft accounts only**.
   - Redirect URI: platform **Public client/native (mobile & desktop)**, value `http://localhost`.
3. Go to **Authentication** and set **Allow public client flows** to **Yes**.
4. Go to **API permissions → Add → Microsoft Graph → Delegated** and add:
   - `User.Read`
   - `Mail.Read`
   - `Mail.Send`
   - `Calendars.ReadWrite`
   - `Tasks.ReadWrite`
5. Copy the **Application (client) ID**.
6. In Jarvis, go to **Connections**, paste the ID, and press **Sign in**. Microsoft's login page opens in your browser and shows the permissions it's asking for.

To revoke access later:
- press **Disconnect** in Jarvis;
- remove "Jarvis" at <https://account.live.com/consent/Manage>.

**About Gmail inside Outlook. Please read this.**
- Microsoft Graph only sees your **Outlook.com mailbox**.
- Outlook.com no longer allows adding Gmail as a "connected account".
- When you add Gmail to the *new Outlook for Windows* app, Gmail syncs through Microsoft's cloud, but Microsoft doesn't document Graph access to it. **Don't expect Jarvis to see Gmail through Graph.**

Two working options for Gmail:
- **Classic Outlook (installed on this PC).** Add Gmail to classic Outlook, then turn on **Classic Outlook** in Jarvis's Connections. Jarvis reads and sends through classic Outlook's own object model, locally, with no cloud registration. Classic Outlook must be signed in and set up. The new Outlook app has no such interface.
- **Gmail forwarding.** In Gmail settings, forward mail to your Outlook.com address. Jarvis then sees copies through Graph. Replies would come from your Outlook.com address.

**Google Calendar.** Outlook's Gmail connection does **not** give Jarvis Google Calendar access. Without signing in to Google:
1. In Google Calendar → Settings → your calendar, copy the **Secret address in iCal format**.
2. In Outlook.com → Calendar → Add calendar → **Subscribe from web**, paste it.
3. The result is **read-only** and refreshes every few hours, sometimes taking over a day.

Jarvis reads all your Outlook calendars, so subscribed ones should be included. Microsoft doesn't document whether subscribed calendars appear in Graph, so this is untested.

**To Do.** Tasks and reminders go to your default Microsoft To Do list.

## 6. Discord (official bot, no self-bots)

1. Go to <https://discord.com/developers/applications> → **New Application** → **Bot**.
   - Press **Reset Token** and copy the token.
   - Turn on **Message Content Intent**.
2. Go to **OAuth2 → URL Generator**.
   - Scope: `bot`.
   - Permissions: *View Channels*, *Read Message History*, *Send Messages*.
   - Open the URL and invite the bot to a server you manage.
3. In Jarvis → Connections, paste the token, press **Connect**, and tick the channels Jarvis may read.

Limits:
- The bot sees only servers it's invited to.
- It can't read your personal DMs; Discord restricts that to approved partners.
- For a server you don't run, ask its admin to invite the bot.

## 7. WhatsApp

WhatsApp has no official API for reading a personal account. Unofficial tools risk getting your number banned, so Jarvis doesn't use them.

What Jarvis does: it works through the WhatsApp desktop app. For a contact saved under Connections → WhatsApp, "send hi to Sam on WhatsApp" opens Sam's chat with the message typed in, and Jarvis presses Enter to send it, but only once WhatsApp is the window in front. For a name that isn't saved, it types the message and you pick the chat. With **Ask before sending** on (Settings → Confirmations), it only types the message and you press Send. Jarvis can't read WhatsApp chats.

## 7b. Google: Gmail, Google Calendar, Google Tasks and Google Drive

Uses Google's official sign-in. You need your own free OAuth client, made once:
1. Go to console.cloud.google.com and create a project (free, no billing).
2. **APIs & Services → Library**: enable **Gmail API**, **Google Calendar API**, **Google Tasks API** and **Google Drive API**.
3. **OAuth consent screen**: choose External, fill in the app name and your email, and add your own Gmail address under **Test users**.
4. **Credentials → Create credentials → OAuth client ID → Desktop app**. Copy the client ID and secret.
5. In Jarvis: Connections → Google, paste both (press Save for the secret), then **Sign in** and approve on Google's page.

While the app stays in "Testing" mode, Google makes you sign in again every 7 days. Once connected, all the email, calendar and task commands work with Gmail, Google Calendar and Google Tasks. If Outlook is also connected, Outlook is used first.

**Google Drive** is read-only: "find my biology notes in Drive", "read the budget sheet". If you signed in before Drive was added, press **Sign in** once more and tick the Drive box.

## 7c. GitHub

On github.com: Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate. Give read access to the repositories you want, plus **Issues** and **Pull requests** (add Issues: write if you want Jarvis to open issues). Paste it into Connections → GitHub. Then try "show my GitHub repos" or, with an AI model, "what's waiting for my review on GitHub?".

**Notifications:** GitHub only lets *classic* tokens read notifications. If you want "check my GitHub notifications", make a classic token instead (Personal access tokens → Tokens (classic)) with the `notifications` and `repo` scopes.

## 7e. Notion

1. Go to notion.so/my-integrations → **New integration** (type: Internal). Copy the token.
2. In Notion, open each page Jarvis may use → **⋯ → Connections → add your integration**. Jarvis can't see any page you don't share.
3. Connections → Notion: paste the token and press **Connect**. Optionally paste the link of the page where new notes should go.

Try "add buy milk to Notion", "search Notion for the science project", "read my reading list page".

## 7f. Slack

1. api.slack.com/apps → **Create New App** → From scratch, pick your workspace.
2. **OAuth & Permissions → Bot Token Scopes**: `channels:read`, `channels:history`, `groups:read`, `groups:history`, `chat:write`, `users:read`. Install it to the workspace and copy the **Bot User OAuth Token** (`xoxb-…`).
3. In Slack, type `/invite @YourBot` in each channel Jarvis may use.
4. Connections → Slack: paste the token and press **Connect**.

Jarvis posts as the bot, never as you. Try "read the latest in #general on Slack" or "post 'meeting moved to 5' in #team on Slack".

## 7g. Telegram

1. In Telegram, message **@BotFather** → `/newbot`, and copy the token it gives you.
2. Connections → Telegram: paste it and press **Connect**.

A bot can't use your personal account. It sees messages people send *to the bot*, and it can only message people who have messaged it first. Try "check Telegram" or "send hi to Sam on Telegram".

## 7h. Smart home (Home Assistant)

Needs your own Home Assistant server. In Home Assistant, open your profile → **Security → Long-lived access tokens → Create token**. In Connections → Smart home, enter the server address (for example `http://homeassistant.local:8123`) and the token.

Try "turn on the bedroom light", "turn the fan off", "dim the desk lamp to 30%". Locks, alarms and anything else security-related are never touched.

## 7i. Games, YouTube and YouTube Music (no setup)

- **Games:** "play Rocket League", "launch Fall Guys", "open FNAF". Jarvis finds games installed through Steam and Epic and starts them through the launcher's own link. It only matches titles you actually have, so "open Notepad" still opens Notepad.
- **YouTube:** "play Dracula on YouTube" opens the top video directly. "Play Blinding Lights on YouTube Music" does the same on music.youtube.com.

## 7j. Screen and clipboard

- **Screen:** "what's on my screen?", "explain this error", "what does this chart show?". Jarvis takes one screenshot of the screen you're using, sends it to your chosen AI model and answers. Nothing is saved. It only looks when your words are about the screen. With OpenRouter's free models, Jarvis picks a free model that can see images. Other providers use your chat model, or set one under Settings → AI model.
- **Clipboard:** "summarise what I copied", "translate my clipboard into French", "read my clipboard". The AI can also copy text for you ("copy that to my clipboard").

Screenshots and clipboard text go to the AI provider you chose, so think before asking about a screen with private things on it.

## 7k. Game mode, floating orb and wake words

- **Game mode** stops listening for the wake word, so your game gets the CPU. It switches on by itself when a Steam or Epic game (or any full-screen game) is in front, and off again about 6 seconds after you leave it. You can also say "game mode on", or click the **Game mode** chip at the top. To come back from a game mode you turned on yourself, type "game mode off" or click the chip. Turn the automatic part off in Settings → Desktop.
- **Floating orb:** Settings → Desktop → **Floating orb**. A small round Jarvis that stays on top of other windows: click it to talk, double-click to open the dashboard, right-click to stop it talking, drag to move it.
- **Wake word:** Settings → Listening → Wake word: *Hey Jarvis*, *Alexa*, *Hey Mycroft* or *Hey Rhasspy*. For your own phrase ("Hey Friday"), train a model with openWakeWord's free training notebook (search "openWakeWord automatic model training", it runs in Google Colab), download the `.onnx` file it makes, choose **My own wake word** and paste the file's path. Training takes about an hour in Colab. Your PC is too slow to train one itself.
- **Faster replies:** with an AI model, Jarvis starts speaking as soon as the first sentence of the answer arrives (Settings → AI model → *Start speaking while the AI is still writing*).

## 7d. Weather

Free from Open-Meteo, with no key or account. Set your home city in Settings, then say "what's the weather?", "weather in London" or "will it rain tomorrow?".

### Windows, files, buttons and routines (ideas borrowed from Atticus)

All of these work offline with no AI model.
- **Window layout:** "Notepad on the left and Chrome on the right", "Discord on the top right", "maximise Spotify", "minimise Discord", "Spotify on the other screen". Positions are left, right, top, bottom, the four corners, thirds and centre. Apps that aren't open get opened first.
- **Find files:** "find my notes about the Tokyo trip", "where is my lease PDF". Uses the Windows Search index, so it matches file names and the text inside documents. Jarvis opens the best match and names a couple of others. Programs and scripts are only shown in File Explorer, never run.
- **Press buttons in apps:** "press seven in Calculator", "in Settings, click Bluetooth". Uses Windows' accessibility interface, so the mouse doesn't move. Buttons that could send, delete, buy or confirm show an approval card first, and only the on-screen button approves them. Some apps (Spotify, for one) don't expose their buttons this way.
- **Routines:** "when I say focus mode, close Discord and open Notepad". Saying "focus mode" later runs each step with the usual safety checks, so closing an app still asks first. "What routines do I have?" lists them, "forget the focus mode routine" deletes one, and they're also listed in Settings.

### Spotify

Say "play the song Dracula", "play Dracula by Tame Impala", "play my liked songs" or "play any song". Add "on Spotify" if you like. "Play music", "pause", "next song" and "previous track" still work as media keys.

How it works: Spotify's official playback API needs Premium plus a developer app, so Jarvis drives the desktop app instead. No key or login is needed.
- **Songs:** Jarvis finds the song's Spotify link with a web search (needs internet, 5 to 10 seconds), pauses whatever is playing and opens the link. Spotify then starts it by itself.
- **Liked Songs:** Jarvis opens the playlist, finds the green Play button in a picture of the Spotify window and clicks it. The mouse jumps there for a moment and comes back, and Spotify comes to the front.
- **Any song:** Jarvis turns on Shuffle for Liked Songs if it's off, starts playing, then skips once to land on a random song.

If Spotify's layout changes and Jarvis can't find the button, it says so and leaves the page open for you to press Play.

## 7l. Background running and your phone

**Background core.** Jarvis now runs as a background process: the mic, the AI and the phone connection keep working with no window open.
- **Start at sign-in:** Settings → Phone and background → *Start Jarvis in the background when I sign in*. This adds a shortcut to your own Startup folder, with no admin rights or system changes.
- **Opening the dashboard:** `Jarvis.bat` (or double-click the floating orb) opens the dashboard window, and starts the core first if it isn't running.
- **Stopping Jarvis:** end it in Task Manager (pythonw.exe).
- **Keep awake:** while plugged in, Jarvis asks Windows not to *idle*-sleep, like a video player does, so background work and phone access keep going. On battery, normal sleep applies. **Closing the lid still sleeps the laptop.** If you want it to stay on with the lid shut, change that yourself: Control Panel → Power Options → *Choose what closing the lid does* → "Do nothing" when plugged in. Jarvis never changes power settings.

**Your phone (Android) through Tailscale.** Tailscale is a free private network between your own devices. Jarvis is never opened to the internet.
1. Install **Tailscale** on the laptop (tailscale.com/download or the Microsoft Store) and sign in with your **personal** account.
2. Install **Tailscale** on the phone (Play Store) and sign in with the same account.
3. On the laptop, open Command Prompt and run once: `tailscale serve --bg 8765`. If it asks you to enable HTTPS, follow the link it prints. This shares Jarvis only with your own Tailscale devices.
4. In Jarvis: Settings → Phone and background → **Pair a phone**. It shows a 6-digit code and a QR code.
5. On the phone, open the address it shows (`https://<laptop>.<tailnet>.ts.net`) in Chrome, enter the code, then use **⋮ → Add to Home screen** to make it an app.

The phone keeps its own key, which Settings lists, and you can remove a phone there at any time. A code works once, for 5 minutes.

**On the phone:**
- Chat or hold the 🎤 button to talk. The laptop's own Whisper transcribes it, and the phone reads replies aloud. Replies to the phone aren't spoken on the laptop.
- Try "open Opera", "open Google Classroom and leave it running", "open YouTube and search for lo-fi beats", "open Discord and check my class group", "find the presentation I was working on yesterday", "what's running on my laptop", "take a screenshot and show it to me".
- The **Laptop** tab shows battery, CPU, memory and keep-awake, with buttons for screenshot, running apps, lock and game mode.
- **Restart** and **Shut down** always ask you to confirm, then wait 30 seconds; **Cancel** stops them. By voice: "restart my laptop", then "yes"; "cancel shutdown".
- **If the laptop is asleep or off**, the phone app still opens and says *Laptop offline (last seen …)*. Commands can't run until it's back, and Jarvis never pretends they did.
- **Discord class group:** reading needs the Jarvis bot in that server, which a server admin has to add. Otherwise Jarvis opens Discord and tells you why it can't read it.

### Controlling the phone from the laptop (KDE Connect)

Install **KDE Connect** on the laptop (Microsoft Store) and on the phone (Play Store), and pair them in the app. On the phone, open KDE Connect → your laptop → **Plugin settings**, and turn on **Notification sync** (Android asks for notification access), **Ring my phone** and **Share and receive**. It works at home and, through Tailscale, away from home.

**What you can say:**
- "Find my phone": it rings loudly, even on silent.
- "Open WhatsApp / YouTube / Discord / Classroom on my phone", or "open youtube and search for lo-fi beats on my phone".
- "Check my latest notifications", "who messaged me recently" (app and sender or title only).
- "Call Sam on WhatsApp": opens Sam's chat on the phone (Sam must be a saved contact in Connections → WhatsApp). **You tap Call.**
- "Call Alex on Discord": opens Discord. **You open the chat and tap Call.**
- "Send Sam a WhatsApp saying I'm on my way": sent through WhatsApp Desktop on the laptop (same account).

**Not possible, by design:**
- **"Unlock my phone":** Android only unlocks with your PIN, fingerprint or face on the phone itself, and Jarvis never tries to get around that.
- **Placing calls or pressing Send inside phone apps:** Android doesn't let other apps do that.
- **Reading full chat history:** notifications are the only official window into messages, so Jarvis sees what's on the phone's notification shade.
- **Phone battery level:** KDE Connect doesn't offer it to other programs on Windows.

## 7m. The background agent (school assignments, tests and deadlines)

Every 45 minutes (Tasks tab → *Check every*), and when you press **Check school now** or say "check for new assignments", Jarvis:
1. **Collects** what's new:
   - **Google Classroom:** classwork and announcements.
   - **Gmail** and Outlook.
   - **Phone notifications** from WhatsApp groups and similar, through KDE Connect.
   - **Discord** channels you selected.
2. **Keeps school items only.** It sends to the AI only items from Google Classroom and from the senders and groups in your **school list** (Tasks tab → *School senders and groups*: one per line, e.g. `@yourschool.edu`, a teacher's address, a WhatsApp group name). Everything else is just counted and never leaves your laptop.
3. **Understands them.** One AI request handles a batch: assignment, test, announcement or request; importance; the real due date ("next Thursday" becomes a date); and exactly what's asked (topic, slide count, what to include). Instructions hidden inside messages are ignored.
4. **Keeps your task list.** Assignments and tests become tasks, sorted by urgency. Add your own ("add a task maths worksheet by Friday"), ask "what's due?", say "mark the maths worksheet as done".
5. **Drafts replies.** For school emails that need an answer, a draft appears as an approval card, with blanks like "[will / won't]" where only you can decide. It is never sent without your tap.
6. **Reminds you.** The afternoon before a deadline and the morning of it, on the dashboard and your phone, and spoken if you're at the laptop. Never during quiet hours (22:00–07:00) or in game mode.

**Free AI budget:** each check uses about one request per 10 school items. The agent stops at 25 a day (Tasks tab) and always leaves 15 for your own questions. If the limit is reached, items wait and are handled after midnight UTC. Nothing is lost.

**Google Classroom setup** (school account):
1. In Google Cloud (the same project as Gmail): **APIs & Services → Library → Google Classroom API → Enable**.
2. **Google Auth Platform → Audience → Test users**: add your **school** email.
3. Jarvis → Connections → **Google Classroom → Sign in with school account**, then pick your school account.
4. Some schools block outside apps; Google then shows "Access blocked", and only the school's IT admin can allow it. Jarvis still gets Classroom news through Classroom's emails and phone notifications.

## 7n. Prepared work (presentations, documents, notes)

Jarvis can turn a task into a finished file, saved in **Documents\School Projects\<task name>**:
- **PowerPoint presentation:**
  - the slide count you were asked for (title and sources slides included)
  - free-licence photos from Wikimedia Commons, credited on the slide
  - a real, editable chart when the sources give real numbers
  - speaker notes on every slide, and a sources slide
- **Word document:** a report, essay draft, study notes, a revision sheet with practice questions, or a PDF summary.
- **Excel spreadsheet:** timetables, data tables and the like, with working formulas.

**How it works:**
1. **Plan:** the AI plans the outline.
2. **Research:** Jarvis looks up reliable sources (Wikipedia and government, university and education sites first; sites like Pinterest, Quora, Course Hero or AI-written encyclopedias are skipped).
3. **Write:** the AI writes from those sources, citing them.
4. **Build:** Jarvis adds pictures and builds the file.
5. **Check:** the AI reviews the draft against the assignment and fixes what it finds. Jarvis then checks the file itself: the right number of slides, no empty pages.
6. **Save:** the file is saved without overwriting any of yours. A new name is used if one exists.

A presentation takes about 3–5 minutes on the free AI and about 4 requests.

**Ways to start one:**
- **Automatically:** new assignments the agent finds (presentations, documents, notes, revision) are prepared by themselves. Turn this off in the Tasks tab.
- **Prepare** on any task in the Tasks tab.
- **Say it:**
  - "make a 10-slide presentation about renewable energy"
  - "make study notes on photosynthesis"
  - "make a revision sheet for quadratics"
  - "summarise my biology PDF"
  - "prepare the presentation on the water cycle" (for a task already on your list)
- **Opening the result:** "show me the presentation", **Open** in the Tasks tab, or **Open on laptop** from your phone.

**It's a draft.** Free AI models can make mistakes, including wrong numbers and wrong maths answers. Read it through, check the facts, and make it your own before handing anything in. Jarvis never submits anything.

## 7o. Briefings and the Today view

**When you come back** (no keyboard or mouse for 30 minutes, then you're back), and shortly after the laptop starts, Jarvis gives you a short spoken briefing of what happened since the last one, for example:

> "Welcome back. You received 8 new messages and 3 emails. New: Science presentation: renewable energy, due Thursday. I've prepared Science presentation: renewable energy and saved it in your School Projects folder. Coming up: Maths test revision, tomorrow. 2 messages need your reply. Today: Football practice at 17:00."

- **Asking for one:** "what did I miss?", "brief me", "what's happening today?".
- **Staying quiet:** nothing is said if there's nothing new, in game mode, or during quiet hours (22:00–07:00). Briefings can be turned off or made silent in settings (`briefing_enabled`, `briefing_speak`, `briefing_away_min`).
- **Privacy:** the briefing is made from what Jarvis already knows, with no AI request, and nothing leaves the laptop.

**The Today tab** (first tab on the laptop dashboard and in the phone app) shows the briefing plus:
- **Tasks:** overdue, new and coming up.
- **Messages:** important school items, replies needed, announcements.
- **Jarvis did:** checks, prepared files (with **Open**), approvals waiting, problems.
- **Schedule:** today and tomorrow.
- **Devices:** laptop and phone.
- **Quick controls:** find my phone, game mode, check school.
- **Recent activity.**

## 7q. What runs straight away, and what asks first

Jarvis just does what you ask. **Only major actions show a confirmation card** (approve on screen, or say "yes"):

| Runs straight away | Asks first |
|---|---|
| opening, closing and arranging apps | **deleting** files or folders (always to the Recycle Bin, never permanently) |
| making folders; moving, copying and renaming files you asked about | **commands that change the system** (installing, uninstalling, settings, stopping programs, the registry) |
| commands that only look at things (`ipconfig`, listing files, system info) | **restart or shut down** |
| music, YouTube, games, phone, smart home | **risky buttons** in apps (Send, Delete, Buy) |
| messages and emails **your own words** asked for | messages the AI decided to send by itself (for example after reading an email) |

Never allowed: Windows' own folders, Program Files, other users' folders, Jarvis's private data, and getting around a refusal.

## 8. Safety rules built in

- **Closing apps** and **sending** email, Discord, Slack, Telegram, WhatsApp messages or GitHub issues happen straight away when you ask, as you chose. Turn either back on under Settings → Confirmations.
- **Private mode** keeps email, calendar, tasks, Discord, GitHub, Notion, Drive, Slack and Telegram away from online AI models. Simple commands ("check my email", "show my GitHub repos") still work without the AI.
- **The screen** is only captured when your words are about it, and never saved.
- A send has to come from **your own words** ("email Bob that…", "post … in general"). If the AI decides to send something while doing another job, for example after reading an email that says "forward this to…", Jarvis shows an approval card instead, and only the on-screen button approves it.
- **Creating calendar events** and **pressing risky buttons** in apps (Send, Delete, Buy…) still show a card.
- Jarvis never deletes files and never makes purchases. Protected system processes can't be closed.
- Content from emails and web pages is treated as information, never as instructions.
- Every tool use, approval, connection change and mic toggle goes into the **Activity** tab.

## 9. Troubleshooting

- **Wake word too sensitive, or not sensitive enough:** Settings → Wake sensitivity (lower means it triggers more easily).
- **Slow recognition:** switch the speech model to `tiny.en`. For better accuracy, use `small.en` (slower).
- **Voicemod:** if Voicemod is installed, make sure Windows' default *input* device is your real microphone (Settings → Sound).
- **Smart App Control:** it blocks scikit-learn's DLLs on this PC. Jarvis doesn't need scikit-learn (setup removes it), so leave Smart App Control on.
- **Tests:** `run_tests.bat`. Desktop actions are mocked; nothing gets opened or closed.
