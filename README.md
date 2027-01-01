# J.A.R.V.I.S

> **Made by a 13-year-old.** Every feature here was built and tested by one teenager, one idea at a time.

**See him in 3D: [ishanp2013.github.io/Jarvis](https://ishanp2013.github.io/Jarvis/)**

![The Jarvis dashboard: the Today briefing, your team of agents and the gold hologram orb](docs/screenshots/today.png)

A personal AI assistant for Windows 11, in the spirit of Iron Man's Jarvis. Say **"Hey Jarvis"** and talk naturally. Jarvis can:
- run your laptop, play your music and read your email
- control your Android phone
- watch your school sources for assignments and deadlines
- prepare finished presentations, notes and even code files (like a small game)
- brief you when you come back
- keep you focused with a strict **Focus mode** that blocks distracting apps and websites
- answer your Discord friends for you, as your personal assistant, while you're busy
- talk the way you like, from polite to playfully "toxic"

A gold hologram orb animates as it speaks.

Jarvis runs in the background, starts with Windows and is reachable from your phone anywhere through a private network. It's built to stay light on a mid-range laptop (developed on an Intel Core i7-14650HX). Wake word and speech recognition run on your PC, and common commands work with no AI and no internet.

---

## Screenshots

The dashboard has a tab for each part of Jarvis. The names and school items in these pictures are examples.

| | |
|---|---|
| ![Team: chat with Jarvis and his specialists](docs/screenshots/team.png)<br>**Team:** talk to Jarvis or any specialist | ![Focus mode: block lists and strict mode](docs/screenshots/focus.png)<br>**Focus mode:** block distractions, strict if you want |
| ![Settings: name, personality and how you talk to Jarvis](docs/screenshots/settings.png)<br>**Settings:** name, personality, wake word | ![Today: briefing, tasks, messages and schedule](docs/screenshots/today.png)<br>**Today:** what needs you, at a glance |

---

## Contents

1. [Features](#features)
2. [Requirements](#requirements)
3. [Install (step by step)](#install-step-by-step)
4. [Choose an AI model](#choose-an-ai-model) (including a free local model with Ollama)
5. [Voice, wake word and press-and-talk](#voice-wake-word-and-press-and-talk)
6. [Personality](#personality)
7. [Run in the background](#run-in-the-background) (start with Windows, close and restart)
8. [Connect your accounts](#connect-your-accounts) (Google, Microsoft, GitHub, **Discord**, Slack, Telegram, Notion, WhatsApp, smart home)
9. [Discord: nicknames, your assistant and /jarvis](#discord-nicknames-your-assistant-and-jarvis)
10. [Your phone](#your-phone)
11. [The background agent (school)](#the-background-agent-school)
12. [Prepared work (presentations, documents, notes)](#prepared-work)
13. [Code files: "make me a game"](#code-files-make-me-a-game)
14. [Background tasks, places and screen control](#background-tasks-places-and-screen-control)
15. [Focus mode (study / do not disturb)](#focus-mode-study--do-not-disturb)
16. [Showing and teaching](#showing-and-teaching) (explaining with cards, pointing, scheduled jobs)
17. [The cockpit](#the-cockpit) (a full-screen view that follows what he's doing)
18. [Two models, learning, and staying up to date](#two-models-learning-and-staying-up-to-date)
19. [Briefings and the Today tab](#briefings-and-the-today-tab)
20. [More features](#more-features)
21. [Things you can say](#things-you-can-say)
22. [Privacy and safety](#privacy-and-safety)
23. [Troubleshooting](#troubleshooting)
24. [Project layout and tests](#project-layout-and-tests)

---

## Features

| Area | What Jarvis does |
|---|---|
| **Voice** | "Hey Jarvis" wake word (or Alexa, Hey Mycroft, Hey Rhasspy, or your own), **or press-and-talk: hold a key of your choice and speak**. Speech recognition on your PC. Natural British voice. Keep talking without repeating the wake word. Interrupt it any time. Starts speaking while the AI is still writing. |
| **Personality** | Choose how Jarvis talks: Jarvis (calm, dry wit), Normal, Helpful, Kind, Polite or Toxic (playful trash-talk with firm limits). It changes the tone, never what Jarvis can do. |
| **Focus mode** | Study / do-not-disturb: pauses Windows notifications, closes blocked apps, keeps Chrome off blocked websites, and in strict mode asks you for a real reason (judged by the AI) before letting anything through. Block-list or allow-only. Three ways out early in strict mode: a genuine reason told to Jarvis (the AI judges it), your passkey, or a long puzzle. |
| **Discord assistant** | Your own JARVIS bot answers friends as **your personal assistant**: it introduces itself, chats casually, says only what you allow, refuses secrets, and asks you (by voice and in the app) when it needs a decision. Friends can use `/jarvis` in any chat, even their DM with you. Friend **nicknames** let you say hard-to-pronounce Discord names. |
| **Code files** | "Make me a racing game in HTML": Forge writes the files and saves them in *Documents\Jarvis Projects*, never overwriting and never running them. |
| **AI** | Your choice of Claude, ChatGPT, Gemini, OpenRouter, BazaarLink and OrcaRouter (free models), Groq, Mistral, DeepSeek, Grok, or fully offline with Ollama / LM Studio. Shares a daily AI budget so free plans last, and switches to backup models when one runs out. |
| **Two brains, learning** | An online model for heavy work and a local one for the rest, switchable by voice. Can learn about you from your chats (off until you switch it on) and keep up with the news. |
| **Instagram and email** | Your video views, likes, comments, sends and followers, with an alert when one takes off (read only). "Summarize my emails" says what to watch out for and what to do. |
| **Windows** | Open, close, switch and arrange apps. Find files ("the presentation I was working on yesterday"). Press buttons in apps. Media keys, lock, restart and shut down with confirmation. Routines. Screen understanding ("explain this error"). Clipboard ("translate what I copied"). |
| **Music, video, games** | Spotify desktop app (works with a free account): a song, Liked Songs, any song. YouTube and YouTube Music. Steam and Epic games. |
| **Accounts** | Gmail, Google Calendar, Tasks, Drive, Classroom, Outlook, Microsoft To Do, GitHub, Discord, Slack, Telegram, WhatsApp, Notion, Home Assistant, weather, web research with sources. |
| **Phone** | **From your phone:** chat, talk, screenshot the laptop, see what's running, open apps, lock, restart. **From the laptop:** find your phone, open apps on it, read its notifications. |
| **Background agent** | Checks Classroom, Gmail and phone notifications every 45 minutes. Understands assignments and tests, keeps a task list, drafts replies for your approval, and reminds you before deadlines. |
| **Prepared work** | Turns tasks into finished PowerPoint decks, Word documents, study notes, revision sheets and spreadsheets, researched from reliable sources and saved in *Documents\School Projects*. |
| **Briefings** | "Welcome back. You received 8 messages… I've prepared your science presentation…", spoken when you return, plus a Today tab on the laptop and phone. |
| **Dashboard** | A holographic HUD: a 3D Jarvis core that pulses with your voice and his (a flat 2D core in low-power mode), a boot sequence, live system meters, and a **Team** tab that works like Discord: talk to Jarvis, watch the **#team** channel as agents hand work to each other, or chat directly with one specialist. |
| **System control** | Operator makes folders; moves, copies and renames files; and runs Windows commands. Harmless things just happen. Only major actions ask first: deleting (always to the Recycle Bin), commands that change the system, restart/shutdown and risky buttons. Windows' own folders are never touched. |
| **Jarvis and his team** | Jarvis talks to you and passes work to five specialists: **Scholar** (school, tasks), **Forge** (makes files), **Herald** (messages), **Operator** (laptop and phone), **Scout** (research). Each uses only its own tools, and only Herald has the tools for sending messages, enforced in code. Common commands use no AI; a chat question costs 1 request; delegated work costs 2 or more. Scout searches the web before answering. |

---

## Requirements

- **Windows 10 or 11.**
- **Python 3.11**, from python.org or the Microsoft Store (other versions, like 3.12 or 3.13, don't work).
- **A microphone and speakers.**
- **About 1.5 GB of free disk space** for the Python packages and speech models.
- **Optional:** an Android phone, for the phone features.
- **Optional, for a free private AI on your own PC:** [Ollama](https://ollama.com). A recent laptop with an NVIDIA graphics card (8 GB or more) runs a good model comfortably; see [Choose an AI model](#choose-an-ai-model).
- **Optional, for the Discord features:** a free Discord account and your own Discord bot (set up step by step below).

---

## Install (step by step)

### Step 1: Install Python 3.11
1. Get **Python 3.11.9** (the last 3.11 with an installer) from <https://www.python.org/downloads/release/python-3119/>, or Python 3.11 from the Microsoft Store.
2. During install, tick **"Add python.exe to PATH"**.
3. Check it: open **Command Prompt** and type `py -3.11 --version`. It should print `Python 3.11.x`. (The Microsoft Store version has no `py`: type `python3.11 --version` instead.)

### Step 2: Get Jarvis
Either:
- **With Git:** `git clone https://github.com/ishanp2013/Jarvis.git`, or
- **Without Git:** on GitHub, **Code → Download ZIP**, then unzip it somewhere permanent (for example your Desktop).

### Step 3: Run the setup
1. Open the Jarvis folder and double-click **`setup.bat`**.
2. Wait while it:
   - creates its own Python environment in `%LOCALAPPDATA%\JarvisAssistant\venv`, so your system Python stays untouched;
   - installs the packages;
   - downloads the wake-word and speech models (about 160 MB, one time).
3. When it asks **"Create a desktop shortcut?"**, type `y`.

### Step 4: Start Jarvis
- Double-click **`Jarvis.bat`** (or the desktop shortcut). The dashboard window opens, and the background core starts if it isn't running yet.
- Or double-click **`Jarvis-Web.bat`** to use the dashboard in your browser at <http://127.0.0.1:8765>.
- Windows may ask for **microphone permission**. Allow it.
- Wait for **"Standing by"**, then say **"Hey Jarvis"**. You'll hear a chime; then say something like **"open YouTube"**.
- You can also press **Talk** (Ctrl+Space) or type in the box. To interrupt, say "Hey Jarvis", press **Stop** or press **Esc**. **Mic** turns the microphone off completely.

Common commands already work at this point, even with no AI.

### Step 5: Updating later
Jarvis looks for updates once a day, whether you used Git or the ZIP. If there is one, Jarvis says what changed and asks; he installs it only when you say yes, never over your own uncommitted changes, and goes back if it won't start. You can also say "check for updates".

When you download a newer version (or edit the code), just **close the Jarvis window completely and open Jarvis again** from `Jarvis.bat` or the shortcut. Jarvis notices that its background engine is older than the code and restarts it by itself. You can also press **Settings → Phone and background → Restart Jarvis**. If something still looks old, end `pythonw.exe` in Task Manager and start Jarvis again.

---

## Choose an AI model

Go to **Settings → AI model**, pick a provider, paste its key, press **Save**. Keys are stored in Windows Credential Manager, never in files.

| Provider | Cost | Where to get a key |
|---|---|---|
| **OpenRouter** (recommended free start) | Free models available (about 50 requests/day) | <https://openrouter.ai/keys>. Set the model to `openrouter/free`. |
| Google Gemini | Free tier (18+ only; not free in UK/EEA) | <https://aistudio.google.com/apikey> |
| BazaarLink | Free models (small daily allowance) | <https://bazaarlink.ai>. Model `auto:free`. |
| OrcaRouter | Free models available | <https://www.orcarouter.ai>. Model `orcarouter/free`. |
| Groq, Mistral | Free tiers | console.groq.com, console.mistral.ai |
| Anthropic Claude | Paid per use | <https://console.anthropic.com> |
| OpenAI ChatGPT | Paid per use | <https://platform.openai.com> |
| DeepSeek, xAI Grok | Paid per use | their developer consoles |
| **Ollama** / LM Studio | **Free, private, offline, on your PC** | <https://ollama.com>. Full steps below. |

### A free, private AI on your own PC with Ollama (step by step)
Nothing you say leaves your computer, there are no keys and no limits.

1. **Install Ollama** from <https://ollama.com/download> (or run `winget install Ollama.Ollama`). It runs quietly in the system tray.
2. **Pick a model that fits your PC**, then download it once by opening Command Prompt and running `ollama pull <model>`:
   | Your PC | Model to pull | Size |
   |---|---|---|
   | Older laptop, no graphics card, 8 to 16 GB RAM | `qwen2.5:3b` (or `qwen2.5:1.5b` if it's slow) | about 2 GB |
   | NVIDIA graphics card with 6 to 8 GB | `qwen2.5:7b` (fast, good at using tools) | about 4.7 GB |
   | NVIDIA graphics card with 8 GB or more, 16 GB RAM | `qwen3.5:9b` (smarter, a little slower) | about 6.6 GB |
3. In Jarvis: **Settings → AI model → Ollama**, type the exact model name (for example `qwen2.5:7b`) in **Ollama model**, and press **Save**. Leave the URL as `http://127.0.0.1:11434`.
4. **"Thinking" models (like qwen3.5)** reason before answering, which can take 20 seconds or more. Jarvis switches that off by default so replies take 2 to 3 seconds. (Advanced: set `ollama_think` to `true` in your settings file to turn it back on.)
5. Say "Hey Jarvis, what's the capital of France?" to test. The first answer after a long pause takes a few extra seconds while the model loads into memory.

Tips: close heavy programs if replies get slow (a 9B model uses about 6 GB of video memory and some RAM). If Jarvis goes silent on AI questions, Ollama may have stalled: right-click its tray icon, choose **Quit**, and start it again.

**Backups:** under **Settings → AI model → Backups**, press **+ Add backup** as many times as you like. For each one, pick the service, paste its key and press **Save** (empty model = that service's usual one). The arrows change the order. When a model hits its limit, runs out of credit or its key stops working, Jarvis carries on with the next one and goes back once the first resets (free plans: midnight UTC). Every model gets the same conversation and memories, because Jarvis keeps those himself. If a request had already done something (sent a message, moved a file) when the limit hit, it isn't repeated: Jarvis switches and asks you to say it again.

> **API keys are separate from subscriptions.** ChatGPT Plus, Claude Pro or Google AI Pro don't include API use. Never use someone else's account or key.

**Private mode** (Settings → AI model) is on by default. It keeps your email, calendar, tasks and messages away from online AI models. Simple commands like "check my email" still work without the AI.

**Daily budget:** Jarvis counts every request to an online model. The background agent uses at most 25 a day and always leaves 15 for your own questions. Change these in the **Tasks** tab to match your plan.

---

## Voice, wake word and press-and-talk

### Choose how you talk to Jarvis
Settings → **Listening → How do you want to talk to Jarvis?**
- **Wake word:** say "Hey Jarvis" (or another phrase, see below). Good when your hands are busy.
- **Press and talk:** hold a key while you speak and let go when you're done, with no wake word at all. Good in noisy rooms, or if you don't want a microphone listening all the time: it's only open while you hold the key and when Jarvis asks you something.
  1. Pick **Press and talk**.
  2. Press **Change key**, then hold the key (or combination) you want and let go, for example `F8`, `Right Ctrl` or `Ctrl + Space`.
  3. It works in any window. To change it later, press **Change key** again.
  4. Enter, Backspace and Esc can't be used. The key still does its normal job in other programs, so pick one you rarely use. A recording stops at 30 seconds.

**Voice** (Settings → Voice):
- **Microsoft neural (default, free):** `en-GB-RyanNeural` is a deep, calm British voice.
- **ElevenLabs (optional):**
  1. Make a free account at elevenlabs.io and create an API key (Profile → API keys).
  2. Paste the key and press **Save**.
  3. Press **Load my voices and usage** and pick a voice, or paste a voice ID from the ElevenLabs voice library. Library voices may need a paid plan.
  4. Adjust **Stability**, **Similarity** and **Style**.
- **Fish Audio (optional, free tier):**
  1. Make an account at fish.audio and create an API key (API → API keys).
  2. Settings → Voice → **Fish Audio**, paste the key and press **Save**.
  3. Find a voice on fish.audio, open it and paste its page link into **Voice** (empty = Fish's default voice).
  4. Keep the model on **S2.1 Pro Free** to stay on the free developer tier.
- If the chosen voice fails (no key, credits used up, no internet), Jarvis falls back to the Microsoft voice.
- **Windows offline voice:** works with no internet.

**Wake word** (Settings → Listening):
- Pick *Hey Jarvis*, *Alexa*, *Hey Mycroft* or *Hey Rhasspy*, and press **Use this wake word**.
- **Your own phrase** (for example "Hey Friday"):
  1. Train a model with openWakeWord's free training notebook. Search "openWakeWord automatic model training"; it runs in Google Colab and takes about an hour.
  2. Download the `.onnx` file it makes.
  3. Choose **My own wake word** and paste the file's path.
- **Wake sensitivity:** lower triggers more easily.

---

## Personality

Settings → **Personality → How should Jarvis behave?** takes effect immediately, with no restart.

| Choice | How Jarvis talks |
|---|---|
| **Jarvis** (default) | Calm, capable, dry British wit. Ends replies with your honorific ("sir"). |
| **Normal** | Plain and neutral. |
| **Helpful** | Practical: the answer first, then the most useful next step. |
| **Kind** | Warm and encouraging. |
| **Polite** | Courteous and respectful (uses "sir"). |
| **Toxic** | Playful, savage trash-talk like a brutal group chat ("ur desktop is my apartment now, deal with it dumas"). |

- It changes **tone only**: facts, tools and safety rules never change. Toxic keeps firm limits: it roasts what you did or asked, never your body, family, identity or health, never uses slurs or anything cruel, and drops the jokes if you seem upset or the topic is serious.
- Quick built-in replies ("what time is it", "open Notepad") keep their short fixed wording; the personality applies to AI answers.
- "Sir" is only added in the **Jarvis** and **Polite** personalities. Change what it calls you under **Settings → You → Jarvis calls you**.
- If a personality doesn't seem to apply, check **Settings → Personality** again, because a stale page can show the wrong choice; then reopen Jarvis.

---

## Run in the background

Settings → **Phone and background**:
1. Tick **Start Jarvis in the background when I sign in to Windows**. This adds a shortcut to your own Startup folder; no admin rights are needed.
2. Tick **Keep the laptop awake while it's plugged in** so background work and phone access keep going. On battery, normal sleep applies.
   > Closing the lid still sleeps the laptop. If you want Jarvis to keep working with the lid shut while charging, change that yourself: Control Panel → Power Options → *Choose what closing the lid does* → "Do nothing" when plugged in.
3. To open the dashboard, use `Jarvis.bat`, or double-click the floating orb.
4. **Close or restart Jarvis completely** (the background engine, the window and the orb):
   - Say **"close yourself"** (also "quit Jarvis", "shut down Jarvis", even "kill urself" if you're annoyed) and it says goodbye and closes. Say **"restart yourself"** to restart it.
   - Or use **Settings → Phone and background → Close Jarvis / Restart Jarvis**.
   - Strict Focus mode refuses to close (see [Focus mode](#focus-mode-study--do-not-disturb)). If nothing else works, end `pythonw.exe` in Task Manager.

---

## Connect your accounts

All connections are optional and use each service's **official** sign-in or API. You can disconnect any of them in **Connections**.

### Google: Gmail, Calendar, Tasks, Drive
1. Go to <https://console.cloud.google.com> and **create a project** (free, no billing).
2. **APIs & Services → Library**: enable **Gmail API**, **Google Calendar API**, **Google Tasks API** and **Google Drive API**.
3. **Google Auth Platform → Audience** (or *OAuth consent screen*):
   - User type **External**.
   - Fill in the app name and your email.
   - Under **Test users**, add your Gmail address. Without this, Google shows *Error 403: access_denied*.
4. **Credentials → Create credentials → OAuth client ID → Desktop app**, then copy the **client ID** and **client secret**.
5. In Jarvis → **Connections → Google**: paste the client ID, paste the secret and press **Save**, then press **Sign in**.
6. On Google's page you'll see *"Google hasn't verified this app"*. That's normal for your own app: click **Continue** and tick every box.

While the app is in Testing mode, Google makes the sign-in expire every 7 days (Jarvis then says "Google sign-in has expired", and background checks of Gmail stop). To stop that, go to **Google Auth Platform → Audience** and press **Publish app** (status *In production*). It stays your private, unverified app: you still see the "hasn't verified" page when signing in, but the sign-in no longer expires weekly. Then sign in again in Jarvis once.

### Google Classroom (school account)
1. In the same Google Cloud project, enable the **Google Classroom API**.
2. Add your **school** email under **Test users**.
3. Jarvis → **Connections → Google Classroom → Sign in with school account**, and choose your school account.
4. If Google says *"Access blocked"*, your school doesn't allow outside apps, and only the school's IT admin can change that. Use **Classroom by email** below instead.

#### Classroom by email (when the school account can't be connected)
Classroom emails you about new work, announcements, teacher comments and due dates. Forward **only those** from your school Gmail to your personal Gmail, and Scholar picks them up in the background (every 45 minutes), turning new work into tasks with due dates. Nothing connects to your school account.

1. **Classroom → ⚙️ Settings → Notifications**: turn on **Allow email notifications** (and the kinds you want).
2. **School Gmail → ⚙️ → See all settings → Forwarding and POP/IMAP → Add a forwarding address**: enter your personal Gmail. Google emails a confirmation code to your personal Gmail; open that email and confirm.
3. Still in that tab, leave **Disable forwarding** selected and save. (This keeps the rest of your school mail where it is; the filter below forwards only Classroom's emails.)
4. **School Gmail → search box → Show search options**: in **From** type `classroom.google.com`, then **Create filter** → tick **Forward it to** and choose your personal Gmail → **Create filter**.
5. Make sure your personal Gmail is connected in Jarvis (**Connections → Google**) and the sign-in hasn't expired (see above).

If your school ever turns forwarding off, Gmail shows it on that settings tab; nothing breaks in Jarvis, the Classroom emails just stop arriving.

### Microsoft: Outlook.com, Calendar, To Do
1. Go to <https://entra.microsoft.com> with your **personal** Microsoft account. If it asks for payment details, stop.
2. **App registrations → New registration**:
   - Name `Jarvis`.
   - **Personal Microsoft accounts only**.
   - Redirect URI: *Public client/native*, `http://localhost`.
3. **Authentication**: set **Allow public client flows** to **Yes**.
4. **API permissions → Microsoft Graph → Delegated**: add `User.Read`, `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite` and `Tasks.ReadWrite`.
5. Copy the **Application (client) ID**, paste it into Jarvis → **Connections → Microsoft**, and press **Sign in**.

If classic Outlook is installed and signed in, you can tick **Classic Outlook** instead, with no registration.

### GitHub
1. github.com → Settings → Developer settings → **Personal access tokens**:
   - **Fine-grained token:** read access to your repos, Issues and Pull requests (Issues: write to open issues).
   - **Classic token** with `repo` and `notifications`, if you want "check my GitHub notifications". GitHub doesn't give fine-grained tokens access to notifications.
2. Jarvis → **Connections → GitHub**: paste the token and press **Connect**.

### Discord (your own bot): the basics
This makes the JARVIS bot, which everything in [the Discord section below](#discord-nicknames-your-assistant-and-jarvis) uses.

1. Go to <https://discord.com/developers/applications> (sign in) and press **New Application**. Name it **JARVIS**: that is the name your friends will see.
2. In the left menu click **Bot**:
   - Press **Reset Token**, confirm, and **copy the token** (you only see it once). Treat it like a password.
   - Under **Authorization Flow**, turn **Public Bot ON** (so friends are allowed to add it) and **Requires OAuth2 Code Grant OFF** (if it's on, adding the app fails with "Integration requires code grant").
   - Press **Save Changes**.
   - Turn on **Message Content Intent** only if you want Jarvis to *read server channels aloud*. The friend assistant doesn't need it.
3. **Invite the bot to a server** (optional, needed for reading channels or for friends who message the bot in a server): **OAuth2 → URL Generator**, tick scope `bot`, and permissions *View Channels*, *Read Message History*, *Send Messages*, then open the generated link and pick your server. For a class server, ask its admin.
4. In Jarvis: **Connections → Discord**, paste the token, press **Connect**, and tick the channels Jarvis may read.

The bot can read only channels it was invited to, and it **can't read your personal DMs**. Jarvis never uses your own Discord account or token (that would break Discord's rules).

### Slack (your own bot)
1. Go to <https://api.slack.com/apps> → **Create New App → From scratch**.
2. **OAuth & Permissions → Bot Token Scopes**: `channels:read`, `channels:history`, `groups:read`, `groups:history`, `chat:write`, `users:read`.
3. **Install to Workspace** and copy the `xoxb-…` token.
4. In each channel, type `/invite @YourBot`.
5. Jarvis → **Connections → Slack**: paste the token and press **Connect**.

While Jarvis is running, someone who writes `@YourBot who are you` in one of those channels gets an introduction back within about half a minute.

### Telegram (your own bot)
1. In Telegram, message **@BotFather**, send `/newbot`, and copy the token.
2. Jarvis → **Connections → Telegram**: paste it and press **Connect**.
3. People must message your bot once before Jarvis can reply to them.

While Jarvis is running, the bot answers **"who are you"** (and `/start`) by itself, saying whose assistant it is, using the first name from Settings. Anyone who finds your bot can ask. It answers nothing else by itself.

### Notion
1. Go to <https://www.notion.so/my-integrations> → **New integration** (Internal) and copy the token.
2. In Notion, open each page Jarvis may use → **⋯ → Connections** → add your integration.
3. Jarvis → **Connections → Notion**: paste the token and press **Connect**. Optionally paste the link of the page where notes should go.

### WhatsApp
- Install **WhatsApp Desktop** on the laptop and sign in.
- In **Connections → WhatsApp**, save contacts (name and number) so "send hi to Sam on WhatsApp" can open the right chat. Numbers stay on your PC.
- **Checking replies:** ask "has Sam replied on WhatsApp?", "has Sam seen my message on WhatsApp?", "what did Sam say on WhatsApp?" or "check my WhatsApp". No AI request is used.
  - "Check my WhatsApp" reads only the chat list (names, times, last-message previews, unread counts); nothing is opened.
  - Questions about one person open that chat in WhatsApp Desktop and read the messages it has loaded (usually the most recent few dozen): who sent each, when, whether yours were sent, delivered or read, and reactions like a 👍 on your message. Opening a chat marks its new messages as read, just like you opening it; afterwards Jarvis goes back to the chat you had open, unless that was a group where only admins can post. It takes about 10 to 20 seconds.
  - Older chats are found with WhatsApp's own search, and the search box is cleared afterwards. Groups where only admins can post work too. If WhatsApp is minimised, its window shows without taking focus, then goes back. WhatsApp Desktop has to be running.
  - Turn it off with **Connections → WhatsApp → Let Jarvis read the WhatsApp chat list**.

### Smart home (Home Assistant)
1. In Home Assistant: your profile → **Security → Long-lived access tokens → Create token**.
2. Jarvis → **Connections → Smart home**: enter the address (for example `http://homeassistant.local:8123`) and the token.

Locks and alarms are never touched.

### Instagram (your video numbers)

For a Creator or Business account. Connect it to Instagram on [composio.dev](https://composio.dev), then paste that project's API key in **Connections → Instagram**. Use the developer (**Platform**) side of Composio. Give the connection the `basic` and `manage_insights` permissions (plus `content_publish` if you want to post), and give the key only **Connected accounts: read** and **Tool execution: write**.

Ask "how are my videos doing?", "did anything go viral?" or "how many followers do I have?". Jarvis gives views, likes, comments and sends for your recent posts, adds a line to the briefing, checks once an hour and tells you when a video takes off (in **I'm out** mode he calls your phone). Jarvis never replies or messages, and posts only a video you approve. Your numbers pass through Composio.

#### Posting your videos

Say "post video 1" (or "post today's videos"). Jarvis plays it and shows a card with the caption, which you can edit. It is posted only when you press **Post it**. This needs the `instagram_business_content_publish` permission as well. Put your videos in `video/out/Day 1/` as `1 - Title.mp4`, `2 - Title.mp4` and so on, with their captions in `Captions.txt` in the same folder, each under a line like `===== 1 - TITLE =====`.

"Make today's videos" hands the job to Claude Code, using a video kit in the `video/` folder. The kit isn't part of this repository, so this works only if you have your own.

### Email summaries and the morning brief

Say "summarize my emails" and Jarvis reads the last week of your inbox and tells you what to be careful about and what to do, without asking which ones. With Gmail, he also names recent spam that looks like it's from a person, in case a real letter landed there. Right after a summary you can say "send him a reply saying I'm on it, and build it with Claude Code": the reply waits on a card for your approval, then he asks what the site needs. "Give me my morning brief" (or "good morning" before noon) adds that to the usual briefing.

### No setup needed
- **Spotify:** the Microsoft Store desktop app, signed in. Works with a free account.
- **YouTube and YouTube Music:** open in your browser.
- **Steam and Epic games:** found automatically.
- **Weather:** Open-Meteo. Set your home city in Settings.
- **Web search:** several free search engines (DuckDuckGo, Brave, Yahoo and others), with sources and no key.

---

## Discord: nicknames, your assistant and /jarvis

Do the [Discord basics](#discord-your-own-bot-the-basics) first (a bot token connected in **Connections → Discord**).

### 1. Friends' nicknames (say names you can pronounce)
Discord names like `xX_z0r0_Xx` are hard to say, so give each friend a nickname.
1. **Connections → Discord → Friends' nicknames**.
2. **Nickname you say:** for example `Zoro`.
3. **Their Discord name, exactly:** their username (the part after the `@`) or their display name, copied exactly. Use the username or user ID if you can: anyone can copy a display name, so with only that, Jarvis won't use your private note about them.
4. **User ID (optional, makes matching exact):** in Discord turn on **Settings → Advanced → Developer Mode**, right-click the friend, and choose **Copy User ID**.
5. **A short note about them (optional):** for example `huge Drake fan, plays Valorant, in my class`. Your assistant may use it naturally when chatting with **that friend only** ("my boss told me you're a huge Drake fan"). It never adds details beyond the note, and never shows one friend's note to another.
6. Press **Add**. Every friend then appears in the list with their **own note box, always showing what's saved**. Change a note any time by typing in it and clicking away (it saves by itself, and says "Note saved."). To fix a friend's name or ID, press **Edit name / ID**, change it and press **Add**: their note is kept.

What you can then say:
- **"Open my chat with Zoro on Discord"** opens that chat in the Discord app (using its Ctrl+K search).
- **"Message Zoro on Discord: see you at 5"** opens the chat and **types** the message, but **you press Enter** to send it. Jarvis never presses Send for you in your own account.
- When Jarvis reads a channel aloud, it calls people by their nicknames.

### 2. The JARVIS assistant (answers your friends for you)
The bot replies as **your personal assistant** (it never pretends to be you), using your own AI model.
1. **Connections → Discord → Your JARVIS assistant on Discord**.
2. **What I'm up to:** what it tells friends, for example "busy studying for tomorrow's math exam".
3. **The only things it may say about me:** write facts in the **third person** ("He has a science exam on Wednesday. He is busy all this week.") with real days and names (exam dates, subjects, what you're doing this week). It uses these to **answer on its own** ("is he free tomorrow?" → "he's tied up with exams all week"), and asks you only about things the facts don't cover. Anything not written here is never shared.
4. **Who can talk to it:** *only friends saved under Friends' nicknames* (recommended), or anyone who messages the bot.
5. Optional: **Only while focus mode is on**.
6. Tick **Let my JARVIS bot answer friends**. The status line should say it's connected.

What it does:
- It introduces itself first ("Hi! This is JARVIS, <your name>'s personal assistant. He's busy studying…"), then chats in short, casual messages.
- It refuses secrets and passwords, refuses to impersonate you, never agrees to plans, favours or payments for you, and is kind and tells you right away if a friend seems upset.
- **When it needs you:** it tells your friend it'll check, then asks you **by voice and as a card in this section**. Answer by saying **"tell him yes, 8 works"** (or type it in the card). Jarvis passes your answer on in its own voice. Say **"I'll talk to Zoro myself"** and it stays quiet with that friend for 2 hours. Say **"stop answering on Discord"** to switch it off.
- **Study-mode announcement:** when you start [Focus mode](#focus-mode-study--do-not-disturb), the bot messages each saved friend: "Hi Zoro! This is JARVIS, <you>'s personal assistant. <you> is in study mode for about 45 minutes, so he won't be replying. If you need to ask him something, type /jarvis followed by your message…". Turn it off with the **"When it starts, the bot tells my saved Discord friends…"** tick in the Focus tab, or send it yourself any time with **Tell them now**. A bot can only message someone by their **user ID**, so friends without one are skipped (Jarvis tells you who). Jarvis saves a friend's ID automatically the first time they message the bot or use `/jarvis`, or you can paste it into the **user ID box under that friend** in Connections → Discord (it saves when you click away). Nobody is told twice within an hour, at most 30 friends at a time, with a pause between messages. Friends who share no server with the bot, or who have DMs closed, can't be reached, and Jarvis reports that too.
- It won't spam: one waiting question per friend, a few seconds between replies, and 60 replies a day per friend.
- With **Private mode** on, it only works with a local AI model (Ollama), because it reads your friends' messages.

### 3. `/jarvis`: friends reach it from any chat, even their DM with you
A bot can't see messages in your own DM, so friends **type `/jarvis`** and JARVIS answers right there, with no ban risk to you.

**You (once), in the Discord developer portal:**
1. Open your app → **Installation**.
2. Under *Installation Contexts*, tick **User Install** (and keep **Guild Install** ticked).
3. Under *Install Link*, choose **Discord Provided Link**. Under *Default Install Settings → User Install → Scopes*, keep `applications.commands`.
4. Make sure **Bot → Public Bot** is on and **Requires OAuth2 Code Grant** is off (see the basics above).
5. In Jarvis, switch the assistant on. Jarvis registers the `/jarvis` command by itself (it can take a few minutes to appear). Under the assistant settings it shows a **link for your friends**: press **Copy** and send it to them.

**Each friend (once):** open the link and press **Authorize**. This adds the JARVIS app to their own account.

**Each time they want to talk:**
1. Open their DM with you.
2. Type `/jarvis`, press Tab or Enter on the suggestion, click the `message` box, write their message and press Enter.
3. JARVIS replies in that chat, visible to both of you.

Notes: they type `/jarvis` for every message, because the bot only sees the command, not the rest of your chat. If you answer a question later than 15 minutes after they asked, Discord no longer lets the bot reply into that chat, so Jarvis keeps your answer and delivers it at their next `/jarvis`. Friends can remove the app any time: Discord → Settings → **Authorized Apps** → JARVIS → **Deauthorize**.

---

## Your phone

### Call Jarvis (Android app, from anywhere, free)
Your own app (in `android/`) lets you talk to Jarvis from anywhere, and lets the laptop ring your phone. It needs no VPN and no shared Wi-Fi, only your own free Firebase project. Messages are encrypted between phone and laptop, and the database only lets in your paired phone.

1. In the [Firebase console](https://console.firebase.google.com) create a project (free Spark plan) and add an Android app with the package name `com.jarvis.phone`. Put its `google-services.json` in `android/app/`.
2. Create a **Realtime Database** (locked mode), and enable **Anonymous** sign-in under Authentication.
3. In **Project settings → Service accounts**, generate a private key. Save it in `C:\JarvisKeys\`, and save your database address in `C:\JarvisKeys\database.txt`. Never share the key or put it in this folder.
4. Build the app with Android Studio, or with Gradle and JDK 17 (`gradle assembleDebug`), and install the APK on your phone.
5. Plug the phone in, choose **File transfer**, open the app until it says Ready, then in Jarvis press **Settings → Phone and background → Pair phone**.
6. Unplug it, open the app and press **Call Jarvis**. The laptop has to be on, online and running Jarvis.

**See the laptop's screen.** Press **See my laptop's screen** in the app for a live view. It runs only while you're looking, is encrypted between phone and laptop, and nothing is saved.

**Jarvis calls you.** Turn on **I'm out** (same card), or say "I'm going out" and answer yes. While it's on, he rings your phone for deadline reminders, important messages and finished background tasks (not during quiet hours). Say "I'm back" to turn it off. What you say on a call is encrypted between phone and laptop; the short text of a ring goes through Firebase Cloud Messaging without that extra layer.

### A. Control the laptop from your phone (anywhere, through Tailscale)
1. Install **Tailscale** on the laptop (<https://tailscale.com/download> or the Microsoft Store) and sign in with your personal account.
2. Install **Tailscale** on your phone (Play Store) and sign in with the **same** account.
3. On the laptop, open **Command Prompt** and run once:
   ```
   tailscale serve --bg 8765
   ```
   If it asks to enable HTTPS, open the link it prints and allow it. This shares Jarvis only with your own Tailscale devices, not the internet.
4. In Jarvis: **Settings → Phone and background → Pair a phone** (this card appears once Tailscale is installed). A 6-digit code and a QR code appear.
5. On the phone, open the address shown (`https://<laptop>.<tailnet>.ts.net`) in Chrome, or scan the QR code, then enter the code.
6. Chrome menu **⋮ → Add to Home screen**, so Jarvis works like an app.

**On the phone:**
- **Today:** your briefing, what's coming up, what Jarvis did, and your schedule.
- **Chat:** type or hold 🎤 to talk. The laptop's Whisper transcribes it, and the phone reads the reply aloud.
- **Tasks:** your task list, prepared work (with *Open on laptop*), and *Check school now*.
- **Laptop:** battery, CPU, memory and status, quick-open buttons, screenshot, what's running, lock, game mode, and restart or shut down (always confirmed, with a 30-second cancellable countdown).

If the laptop is asleep or off, the app still opens and shows **"Laptop offline (last seen …)"**. Commands can't run until it's back.

### B. Control your phone from the laptop (KDE Connect, Android)
1. Install **KDE Connect** on the laptop (Microsoft Store) and on the phone (Play Store).
2. With both on the same Wi-Fi, open KDE Connect on both and **pair** them.
3. On the phone, open KDE Connect → your laptop → **Plugin settings**, and turn on:
   - **Notification sync** (allow notification access when Android asks)
   - **Ring my phone**
   - **Share and receive**
4. In Jarvis → **Connections**, the phone card shows *connected*.

**Not possible, by design:**
- **Unlocking the phone:** Android only unlocks with your PIN or fingerprint, and Jarvis never tries to get around that.
- **Pressing Call or Send inside phone apps:** Jarvis opens the chat and you tap. WhatsApp messages are sent through WhatsApp Desktop on the laptop instead.

---

## The background agent (school)

Every 45 minutes (or when you press **Check school now**), Jarvis:
1. Collects what's new from **Google Classroom**, **Gmail/Outlook**, **WhatsApp on this PC** (each chat's latest message, read from the chat list without opening anything), **phone notifications** and selected **Discord** channels.
2. Sends school items to the AI, plus **personal messages that could hold a to-do** (newsletters, no-reply and notification emails are skipped). Turn that off with **Also add to-dos from my personal messages** on the Tasks tab; private mode with an online AI keeps personal messages out too.
3. Works out what each one means: assignment, test, announcement or request, how important it is, the **real due date** ("next Thursday" becomes a date), and exactly what's asked.
4. Adds assignments, tests and **anything someone asks you to do** ("can you bring my charger tomorrow?") to your **task list** on the Tasks tab, sorted by urgency, with where it came from.

**Common sense about tasks.** Login codes, password resets and sign-in alerts are skipped and never become tasks. Every other message is sorted first: nothing to do, a quick action (never written up), a **Maybe** that waits for your yes (optional things such as sign-ups), or real work, which is the only kind he may prepare by himself. WhatsApp groups count only if they are on your school list. Every task from a message has **Source** (the original message) and **Not a task** (so he learns).

WhatsApp is read in the background only when its window is already open or you've been away from the keyboard for a minute, so it never pops up while you're working.
5. Drafts replies to school emails as **approval cards**, with blanks like "[will / won't]" where only you can decide. Nothing is sent without your tap.
6. **Reminds you** the afternoon before a deadline and the morning of it, on the laptop and your phone.

**Set it up:**
1. Open the **Tasks** tab.
2. Under **School senders and groups**, add one per line:
   - your school's email domain (for example `@yourschool.edu`)
   - teachers' email addresses
   - WhatsApp group names (for example `Class 9B`)
3. Connect **Google Classroom** (above), and turn on KDE Connect's **Notification sync** for WhatsApp groups.
4. Optionally adjust the check interval and the AI budget.

You can also manage tasks yourself: "add a task maths worksheet by Friday", "what's due?", "mark the maths worksheet as done".

---

## Prepared work

Jarvis can turn a task into a finished file, saved in **Documents\School Projects\<task name>**:
- **PowerPoint decks:**
  - the requested number of slides
  - free-licence photos from Wikimedia Commons, credited on the slide
  - a real chart when the sources give real numbers
  - speaker notes and a sources slide
- **Word documents:** reports, study notes, revision sheets with practice questions, PDF summaries.
- **Excel spreadsheets**, with working formulas.

**How it works:**
1. **Plan:** the AI plans the outline.
2. **Research:** Jarvis researches reliable sources (Wikipedia and government, university and education sites first).
3. **Write:** the AI writes from those sources, citing them.
4. **Build:** Jarvis adds pictures and builds the file.
5. **Check:** the AI reviews the draft against the assignment, and Jarvis checks the file itself (slide count, no empty pages).
6. **Save:** existing files are never overwritten.

A presentation takes about 3 to 5 minutes and about 4 AI requests.

**Ways to start one:**
- **Automatically:** new assignments are prepared by themselves. You can turn this off in the Tasks tab.
- **Prepare button:** on any task in the Tasks tab.
- **Say it:** "make a 10-slide presentation about renewable energy", "make study notes on photosynthesis", "summarise my biology PDF".
- **Open it:** "show me the presentation", **Open** in the Tasks or Today tab, or *Open on laptop* from your phone.

> **It's a draft.** AI models can make mistakes, including wrong numbers and maths. Read it, check it and make it your own before handing anything in. Jarvis never submits work.

---

## Code files: "make me a game"

Forge can write real code files for you, not just documents.
1. Say or type, for example: **"Create a basic racing game in HTML. Save it in a folder and tell me when you're done."** (other examples: "make me a simple to-do web page", "write a Python script that renames my photos").
2. Wait while the AI writes the code. On a local model this takes about a minute; Jarvis says when it's done.
3. Open **Documents\Jarvis Projects\<project name>** and **double-click the `.html` file** to play it in your browser.

Safety: Jarvis only saves plain text and web files (`.html`, `.css`, `.js`, `.json`, `.txt`, `.md`, `.py`, `.svg`, `.csv`, `.xml`), at most 400 KB each, **never overwrites** an existing file (it adds `(2)`), and **never runs** the code. Read code before running anything you didn't write.

---

## Background tasks, places and screen control

### Several jobs in one request
Ask for a few things at once and Jarvis splits them up, starts them in the background and tells you as each one finishes:

> "Check for good restaurants near me with at least 4 stars and read the reviews. Also research the major news in the world right now."

- **Research jobs run at the same time** (up to three), each with its own search, so one slow job doesn't hold up the others.
- **Screen jobs take turns**, because there is one mouse, one keyboard and one window in front. They run in the background too.
- Anything else in your sentence (an email to send, a file to make) is still handled by Jarvis as normal.
- The **Today** tab has an "In the background" card with a **Stop all** button. Say "what's running in the background" or "stop everything" too.

### Restaurant ratings and reviews (Google Places)
Web search can't give star ratings or read reviews, so for places Jarvis uses Google Places with your own key:
1. In Google Cloud, enable **Places API (New)** and create an API key (Google gives a free monthly allowance; set a budget alert).
2. Paste it in **Connections, Places**, press Save, and set your **Home city** in Settings ("near me" means there).
3. Ask: "find ramen places near me, 4 stars or more, and read me the reviews". Jarvis lists the best few with their ratings and a few real reviews each. Without a key it tells you what to add.

### Screen control: "do this in any app"
For jobs no other command covers ("in Notepad, type my shopping list", "in Word, make the heading bold", "in Chrome, open the school portal") Jarvis works step by step: it looks at the window, picks **one** next step, does it, and looks again until the job is done.

- **How it looks:** it reads the window's controls through Windows' accessibility interface (buttons, text boxes, tabs and menus, numbered). Only if a window shows almost nothing that way does it use a screenshot, read by your picture-capable AI model.
- **It stays in one app:** the app you name, or the window in front, plus that app's own dialogs.
- **It asks first** before anything that sends, buys, deletes, signs out, closes things (Alt+F4, Delete) or opens an app you didn't mention. Say yes, or press approve on the card.
- **It never types into password fields,** gives up after 7 minutes or if it gets stuck repeating itself, and treats text it reads in a window as information, never as orders.
- **Forms:** it fills them with what you said and what you asked it to remember, asks for what it's missing, and never makes up details about you. Saying "don't submit" means it asks first. It can miss choice questions, so check every answer.
- **Chrome accounts:** if Chrome has a personal and a school or work profile, it opens the right one (personal unless the task is about school), so you don't get the "Who's using Chrome?" screen.
- **Press Esc or Stop at any time to stop it.** (A click or keystroke that already happened can't be undone.)

What it's good at: multi-step jobs in ordinary apps where speed doesn't matter. What it isn't: a fast game bot. Every step needs a look and an AI decision (a second or more), so real-time games such as 2048 at speed, admin windows and apps that expose no controls at all work badly or not at all.

### Websites and apps with Claude Code
"Open a new chat in Claude Code and build a website for a coffee shop. Tell me when you're done." Jarvis asks which model and what it must have, then Claude Code builds it in **Documents\\Jarvis Projects**, in the background. Claude Code may write files in that new folder (and run read-only commands) on its own. For anything else it asks, Jarvis reads it out and waits for your yes, and passes its questions on to you. "Open the website" shows the result.

It needs [Claude Code](https://claude.com/claude-code) (18+, paid) installed and signed in. With an account Jarvis can't tell is personal, it stays off until you tick the box under Settings, Builder.

### Builder: Jarvis changes himself
Say what you want changed: "add a christmas theme to the UI", "make the dashboard purple", "add a clock to the interface".

1. Claude Code or Codex builds it in a throwaway copy of the folder (your unsaved work included, `notes/` left out).
2. The tests run, and if the look changed, a picture is taken before and after.
3. An approval card shows the preview. **Say "yes" or "no"**, or click.
4. Yes applies it to your files (nothing is committed or pushed) and restarts Jarvis. "Undo the last change" takes it out again.

Needs one of these installed and signed in with your own account. Jarvis uses whichever is signed in (or set `builder_ai` to `claude` or `codex`):

| Tool | Sign in | Age and cost | What it can touch |
| --- | --- | --- | --- |
| [Claude Code](https://claude.com/claude-code) | `claude auth login` | 18+, paid | Reads and edits files in the copy only |
| [Codex](https://developers.openai.com/codex) | `codex login` | 13+ with a parent's permission, works on the free ChatGPT plan | Also runs commands. Writes only to the copy and has no network, but **can read other files on the computer** |

Parts of Jarvis's code (and anything the tool reads) are sent to Anthropic or OpenAI and count against that account's allowance. With an account Jarvis can't tell is personal, Builder stays off until you tick the box under Settings, Builder. Codex support has not been tried with a real Codex yet.

On the approval card, **Try it** opens a clickable preview in your browser (press F11 for full screen). It runs on made-up data and changes nothing.

Don't want to open anything? Just say what's wrong, such as **"I can't see Santa"** or **"check the preview"**. Jarvis opens the preview in a hidden window, takes a few pictures, looks at them and tells you what he sees. It can take a few minutes, and he can miss something that only appears now and then. This needs Microsoft Edge and an AI model that can see pictures (with Ollama, install one with vision; Jarvis picks it for this automatically).

**If you are an AI assistant setting this up:** tell the person which of these two Builder can use, and let them sign in themselves.

### Robot vacuum (Ecovacs Deebot)
Say "start the vacuum", "send the vacuum home", "how's the vacuum doing?", "make it beep", "set suction to max" or "clean the kitchen". Starting a clean always asks first; pausing, stopping and sending it home don't.

- **It's unofficial.** Ecovacs has no public API for individual users, so this uses the community `deebot-client` library (the same one Home Assistant uses; the Deebot N10 is in its device list). Ecovacs could break it with a server change.
- **It needs its own Python.** `deebot-client` needs Python 3.13 or newer, so Jarvis runs a small helper (`jarvis/tools/ecovacs_helper.py`) with a separate Python 3.13 in a folder called `.vacuum-venv` next to Jarvis. Set it up once:
  ```
  winget install --id Python.Python.3.13 --scope user
  & "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m venv .vacuum-venv
  .\.vacuum-venv\Scripts\python.exe -m pip install deebot-client
  ```
- **Use a second Ecovacs account** (in the Ecovacs app, share the robot to it), so Jarvis doesn't log your phone app out. It must be an email and password account, not a Google or Apple sign-in.
- **Connect it:** Connections, Robot vacuum. Enter the email, password and two-letter country (for example `ae`) and press Connect. The password is kept in the Windows credential store, and it reaches the helper through a pipe, never on a command line.
- **Limits:** one request at a time (each logs in and out), a few seconds each; "clean the kitchen" needs a saved map with named rooms; fan speeds are quiet, normal, max and max plus.
- `deebot-client` is GPL-3.0. It stays a separate program and isn't part of this repository.

---

## Focus mode (study / do not disturb)

Focus mode helps you stop getting distracted. It pauses notifications, closes distracting apps, keeps Chrome off distracting websites, and in strict mode makes you justify any exception.

### Set it up (once)
1. Open the **Focus** tab.
2. **Set a passkey** (Passkey section, at least 6 characters). In strict mode this is how you end focus early, so make it something you won't type on impulse. Without one, the only way out is the long puzzle.
3. Fill in your lists:
   - **Block list:** apps (one name per line, for example `Instagram`, `CapCut`) and websites. To add a website, **paste its link** into "Paste a website link to block" and press **Add**: Jarvis keeps just the domain (`youtube.com`, `veck.io`). You can also pick a running app from the dropdown and press **Block it**.
   - **Allow list:** the apps and websites that stay open in allow-only mode (defaults include Google Classroom, Docs, Drive, Google and Wikipedia). Add your own.
4. Choose how it works:
   - **Block only what's on my block list** (default): everything else stays available.
   - **Block everything except what's on my allow list:** only your allow list stays open. Before it starts you'll see which running programs it will ask to close, so you can cancel.
5. Decide the options: **Strict**, **Pause Windows notifications**, and **Let my JARVIS bot answer friends on Discord while it's on**.

### Use it
1. Set the minutes and press **Start focus mode**, or say **"start focus mode for 45 minutes"**.
2. What happens: Windows notifications pause; blocked apps are asked to close (politely, so they can still ask you to save); if a blocked website opens in the browser window in front, Chrome is sent to a Jarvis page that asks why you need it.
3. **If you really need something blocked** (strict): type or say exactly why, for example *"I need to use YouTube because my teacher set a physics lecture for tomorrow's homework."* Jarvis's AI judges the reason. A specific schoolwork reason gets a few minutes (up to 10); vague ones ("I'm bored", "a quick look", "for a break") are refused. You get **3 exceptions per session**, and after a "no" you wait a minute and a half before asking again.
4. **To end early (strict mode has three ways):** (a) **tell Jarvis a genuine reason**, such as "I finished my chemistry assignment" or "I have to leave for class": the AI decides, and refuses vague ones like "I'm bored" (wait 90 seconds after a refusal before asking again); (b) enter your **passkey**; or (c) press **Show the puzzle instead** and type the whole 64-character code exactly (it's drawn as a picture, so it can't be pasted). In strict mode **"close yourself" is refused** too.
5. When time runs out, Jarvis says so, restores your notifications and (if it switched it on) turns the Discord assistant off.

Voice: "start focus mode", "start study mode for 2 hours", "how long is left?", "end focus mode", and "I need to use YouTube because …".

### Good to know
- Websites are checked in **Chrome, Edge, Brave, Vivaldi and Opera**, in the window that's in front. **Firefox isn't covered.**
- It is **self-control, not a lock**: ending Jarvis in Task Manager stops the blocking. But the session is saved, so it **resumes** when Jarvis starts again, and changing the lists mid-session doesn't change the running session.
- Tip: in Chrome, **⋮ → Cast, save and share → Install page as app** turns Google Classroom into its own window, which is easy to put on the allow list.

---

## Showing and teaching

| Say this | What happens |
|---|---|
| "Explain how black holes form" | He talks you through it while cards appear down the left of the screen: points, timelines, diagrams and photos, with captions. |
| "Explain to me visually how 2 times 3 is 6" | A counting picture, drawn without the AI so the sum is always right. |
| "Explain this page" | He reads the window in front and rings the words he's talking about. |
| "Show me how to save this as a copy" | He rings the button to click, waits for you to click it, then shows the next one. He never clicks for you. |
| *(hold the talk key, circle something)* "What's this?" | Answers about the part you circled. A gold line and a little Jarvis orb follow your mouse so you can aim, and "Got it" flashes when the circle counts. Needs press-and-talk. |
| "Quiz me on fractions", "Chart my reading: Monday 10, Tuesday 25" | A quiz or chart in a small window. |
| "Remember how to do this as morning setup" | After a screen task, saves the way he did it. Say "do morning setup" later. |
| "Every weekday at 8, sum up the tech news" | A scheduled job. "What's scheduled?" and "cancel the tech news schedule" manage it. |

Good to know:
- Schedules only run while the laptop is on and Jarvis is running. More than 10 minutes late, that day is skipped. A scheduled job can't send anything without asking you.
- A small local model can get facts wrong or ring the wrong button, so check anything that matters.
- Photos in explanations come from Wikipedia and are **off** until you set `wikipedia_contact` in `settings.json` to a web address or e-mail. Wikipedia asks programs to say who to contact, and it receives that with each photo request.
- Press **Esc** to stop any of these.

## The cockpit

Press **Cockpit** at the top of the dashboard for a full-screen view with Jarvis in the middle and your calendar, tasks, messages and background work around him. **Exit cockpit** takes you back.

It changes by itself:

| What's happening | What you see |
|---|---|
| Waiting | Gold, "Standing by" |
| He's listening or speaking | Blue while he listens, gold while he speaks, with a moving sound wave |
| He's making slides or a document | Purple while he researches (with the sources he's reading), green while he builds it |
| Something needs your OK | Red, with the same approval card as the dashboard. **Y** is yes and **N** is no. A card that sends something has to be clicked. |
| Focus mode | A big countdown, what's due next, and how much he has blocked. **End early** takes you to the Focus tab. |
| Game mode | Everything goes still, with the laptop's processor and memory |

**Hide messages** covers the messages panel, and they're also hidden while your laptop screen is showing on your phone. In a narrow window the side panels are left out.

## Two models, learning, and staying up to date

All of this is off until you turn it on, in **Settings**.

**Sharing the work** (Settings → AI model → *How to share the work*). In split mode, everyday requests are answered by the model on this PC, and heavy ones (slides, essays, research, long questions, note-taking) go to [Groq](https://console.groq.com), which needs its free key. Requests about your messages, email, calendar or screen stay on this PC. When Groq reaches its limit, everything runs on this PC until it resets.

You can switch by voice, in your own words: "switch to the qwen 9 billion local model", "switch to online AI groq", "go back to split mode". Choosing Groq sends it everything, subject to private mode.

**Learning about you** (Settings → Memory and privacy). Jarvis takes short notes from what *you* say to him, never from other people's messages, and uses them later: if you said you have class at a time, a drafted reply can say so. If it's unclear whether a plan repeats, he asks. Notes start with "Noticed:" and you can edit or forget each one. In split mode Groq takes the notes, so it sees what you said; tick *Take those notes on this PC only* to stop that. Small models miss things and get some wrong, so look through the list now and then.

**Staying up to date.** *Search the web before answering* makes Jarvis search first when a question needs recent facts. *Catch up on the news once a day* saves headlines on your topics; say "what's new today". The search words and topics go to public search sites.

## Briefings and the Today tab

- **When you come back:** after 30+ minutes without keyboard or mouse, and when the laptop starts, Jarvis gives a short spoken briefing. It covers new messages and emails, new assignments, files it prepared, what's due, replies needed, approvals waiting, and today's calendar.
- **On demand:** say "what did I miss?" or "what's happening today?". "Brief me", "morning brief" and "good morning" (before noon) add your email summary.
- **When it stays quiet:** if nothing is new, in game mode, or between 22:00 and 07:00.
- **No AI for the usual briefing:** it is made locally from templates, and nothing leaves the laptop. Asking for your *morning brief* also summarizes your email with your AI model (on this PC in split mode; in private mode, never online).
- **Today tab:** the first tab on the dashboard and the phone app. It shows the same information visually, plus devices, quick controls and recent activity.

---

## More features

| Feature | How to use it |
|---|---|
| **Background tasks** | Several jobs in one request: research runs in parallel, screen jobs take turns, each reports when done. See [Background tasks](#background-tasks-places-and-screen-control). |
| **Screen control** | "In Notepad, type my list": works in any app step by step through Windows' accessibility interface, asks before risky steps, Esc stops it. |
| **Robot vacuum** | "Start the vacuum", "send it home", "clean the kitchen" for an Ecovacs Deebot, through a small helper program. Asks before starting a clean. See [Robot vacuum](#robot-vacuum-ecovacs-deebot). |
| **Places and reviews** | Restaurants and other places with a minimum star rating and real reviews (Google Places, your own key). |
| **Screen understanding** | "What's on my screen?", "explain this error". One screenshot goes to your AI and nothing is saved. With OpenRouter, Jarvis picks a free model that can see images. |
| **Clipboard** | "Summarise what I copied", "translate my clipboard into French", "read my clipboard". |
| **Game mode** | Turns on by itself when a Steam/Epic or full-screen game is in front, and stops wake-word listening so the game runs smoothly. Or say "game mode on", or click the **Game mode** chip. |
| **Floating orb** | Settings → Desktop → **Floating orb**: a small always-on-top Jarvis. Click to talk, double-click for the dashboard, right-click to stop, drag to move. |
| **Window layout** | "Notepad on the left and Chrome on the right", "maximise Spotify", "Discord on the top right". |
| **Find files** | "Find my notes about the Tokyo trip", "find the presentation I was working on yesterday". |
| **Buttons in apps** | "Press seven in Calculator". Risky buttons (Send, Delete, Buy) ask first. |
| **Routines** | "When I say study mode, close Discord and play lo-fi on YouTube." |
| **Memory** | "Remember that my maths teacher is Ms Rao", "what do you remember?" |
| **Confirmations** | Settings → Confirmations: choose whether closing apps and sending messages asks first. |
| **Close / restart** | "Close yourself", "restart yourself", or the buttons under Settings → Phone and background. |
| **Creator credit** | Ask "who made you?" and Jarvis answers that it was created by Ishan. |

---

## Things you can say

| | |
|---|---|
| **Apps & web** | "Open Opera", "close Discord", "switch to Spotify", "open Google Classroom", "play Dracula on YouTube" |
| **Music** | "Play my liked songs", "play any song", "play the song Dracula", "next song", "volume up" |
| **Games** | "Play Rocket League", "game mode on" |
| **Info** | "What's the weather?", "search the web for the newest Python version", "system status" |
| **Email & calendar** | "Do I have any unread emails?", "what's on my calendar tomorrow?", "email Ms Rao that I'll be late" |
| **School** | "What's due?", "check for new assignments", "add a task history essay by Monday", "mark the essay as done" |
| **Prepared work** | "Make a 10-slide presentation about volcanoes", "make a revision sheet for quadratics", "show me the presentation" |
| **Phone** | "Find my phone", "open WhatsApp on my phone", "who messaged me recently?", "call Sam on WhatsApp" |
| **Laptop** (from the phone) | "Take a screenshot and show it to me", "what's running on my laptop", "restart my laptop" |
| **Briefing** | "What did I miss?", "brief me" |
| **Focus** | "Start focus mode for 45 minutes", "how long is left?", "end focus mode", "I need to use YouTube because my teacher set a physics lecture" |
| **Discord** | "Open my chat with Zoro on Discord", "message Zoro on Discord: see you at 5", "tell him yes, 8 works" (answering your assistant), "I'll talk to Zoro myself", "stop answering on Discord" |
| **Make files and code** | "Create a racing game in HTML and save it in a folder", "write a Python script that renames my photos" |
| **Screen** | "What is this on my screen?", "explain this error" |
| **Jarvis itself** | "Close yourself", "restart yourself" |
| **Small talk** | "Hi", "who are you?", "tell me a joke" |

---

## Privacy and safety

- **Secrets:** API keys and tokens are kept in **Windows Credential Manager**, and Google/Microsoft sign-ins are encrypted with Windows DPAPI. Logs mask anything that looks like a secret.
- **Microphone:** **Mic** closes it completely. Speech is recognised on your PC.
- **Phone access:** the server listens only on your PC. Your phone reaches it through Tailscale, which covers only your own devices. Phones must be paired with a one-time code, and you can remove them at any time.
- **Sends:** a message, email or post from you goes out only when your own words ask for it. If a name isn't a clear match, he asks "Did you mean X?" and sends nothing. His own bots do a few things by themselves: the Discord one answers saved friends and tells them when you start focus mode (you can switch both off), and the Telegram and Slack ones say who they are when asked. If the AI decides to send something itself (for example after reading an email), you get an approval card. Instructions hidden inside emails or web pages are treated as data, never obeyed.
- **Private mode** keeps personal data away from online AI, including online backup models. The school agent only sends items from your listed school senders.
- **Never does:** unlock your phone, delete files, make purchases, create API keys, or use unofficial WhatsApp tools or self-bots. The Discord features only ever use **your own bot**, never your personal account or token, so they put your account at no risk.
- **Discord assistant:** it only says what you wrote in "the only things it may say about me", never pretends to be you, refuses passwords and secrets, and asks you rather than guessing. Your friends' messages go only to your chosen AI model (and, with Private mode on, only to a local one).
- **Focus mode:** it can close programs you listed (politely, so they can ask you to save) and redirect blocked websites; it never touches Windows itself, never reads page contents, and keeps your passkey only as a salted hash.
- **Code files:** saved as plain text, never overwritten, never run.
- **Activity log:** everything is recorded in the **Activity** tab.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| **Google: Error 403 access_denied** | Add your Gmail address under **Test users** in Google Cloud (Google Auth Platform → Audience). |
| **"… API is switched off in your Google Cloud project"** | Enable that API under APIs & Services → Library, wait a minute, and try again. |
| **"Google hasn't verified this app"** | Normal for your own app: click **Continue**. |
| **Connect button stuck / dashboard frozen** | Jarvis restarted; the page reloads by itself. Otherwise refresh it. |
| **Phone shows "Laptop offline"** | The laptop is asleep, off or not on Tailscale. Check that both devices are signed in to Tailscale and that `tailscale serve --bg 8765` was run. |
| **No phone notifications** | Turn on **Notification sync** for the laptop in the phone's KDE Connect app. |
| **AI says the usage limit is reached** | Free plans have daily limits. It resets (OpenRouter: midnight UTC). Basic commands keep working. |
| **Wake word too sensitive / not sensitive enough** | Settings → Listening → **Wake sensitivity**. |
| **Slow speech recognition** | Settings → Listening → speech model `tiny.en` (faster) or `small.en` (more accurate). |
| **Voice stopped working** | The free Microsoft voice occasionally fails. Jarvis falls back to the Windows voice by itself. |
| **Smart App Control** | Jarvis doesn't need scikit-learn (setup removes it), so you can leave Smart App Control on. |
| **Jarvis behaves like an old version after an update** | Close the Jarvis window **completely**, then open it from `Jarvis.bat`/the shortcut (that restarts the engine), or press Settings → Phone and background → **Restart Jarvis**. As a last resort, end `pythonw.exe` in Task Manager. |
| **Jarvis stops answering AI questions (using Ollama)** | Ollama may have stalled or the PC is short of memory. Quit Ollama from its tray icon, start it again, and close heavy programs. |
| **Discord: "Integration requires code grant"** | In the developer portal, **Bot → Requires OAuth2 Code Grant: OFF**, **Public Bot: ON**, then **Save Changes** and try the link again. |
| **Discord: friend can't find or add the app** | **Bot → Public Bot** must be on; Installation → **User Install** ticked and **Install Link: Discord Provided Link**. Use the link Jarvis shows (Connections → Discord → Copy). |
| **Discord: `/jarvis` doesn't appear for a friend** | They must have pressed **Authorize** on your link first. Wait a few minutes after you first switch the assistant on, then restart their Discord (Ctrl+R). |
| **Discord assistant never replies** | Check that **Let my JARVIS bot answer friends** is ticked and the status says *connected*; that the friend is saved under Friends' nicknames with their **username** matching their account; and that they message the **bot** or use `/jarvis` (the bot can't see messages sent to your own account). With Private mode on you need Ollama. |
| **Discord assistant asks you things your notes already answer** | Write the facts more plainly in "the only things it may say about me" (use dates and names), and restart Jarvis after updating. |
| **Focus mode doesn't block a site** | Only the browser window **in front** is checked, in Chrome, Edge, Brave, Vivaldi or Opera (not Firefox). Add the exact domain to the list (paste the link). |
| **Focus mode: can't end it** | Enter your passkey, or use the puzzle (type the whole code exactly). Ending Jarvis in Task Manager also stops it, and it resumes when Jarvis restarts. |

More detail on every connection is in **[SETUP.md](SETUP.md)**.

---

## Project layout and tests

```
jarvis/
  app.py          background core, API, game mode, floating orb, briefings
  brain.py        command router, tools, AI providers, streaming, screen reading
  speech.py       wake word, speech-to-text, text-to-speech
  listener.py     microphone loop
  web.py          local server for the dashboard, orb and phone (pairing, device keys)
  ai.py           background AI requests and the daily budget
  power.py        keep awake while plugged in
  autostart.py    start at sign-in
  focus.py        focus (study / do-not-disturb) mode: app and website blocking, strict mode, passkey and puzzle
  background.py   splits a request into tasks; research tasks run in parallel, screen tasks take turns
  computer.py     screen control: look (accessibility tree), decide one step, act, repeat; approvals and Esc
  tools/vacuum.py, tools/ecovacs_helper.py   robot vacuum: Jarvis side, and the helper run by a separate Python 3.13
  discord_assistant.py  the JARVIS bot: answers friends as your assistant, /jarvis command, asks you when needed
  personality.py  the personalities (Jarvis, Normal, Helpful, Kind, Polite, Toxic)
  hotkey.py       the global press-and-talk key
  team/           Jarvis's team: the agents (Jarvis, Scholar, Forge, Herald, Operator, Scout), their tools and permissions
  agent/          background agent: sources, triage, tasks, worker, research, briefing, file builders
  tools/          one module per app or service (spotify, google, classroom, phone, github, discord, codefiles, …)
ui/               dashboard, floating orb, phone app (service worker for offline), focus block page
tests/            test suite
```

The dashboard bundles [Three.js](https://threejs.org) (MIT) and the Orbitron and Rajdhani fonts (SIL Open Font License) in `ui/vendor`, so it works offline.

Run the tests with **`run_tests.bat`**. Desktop actions and online services are mocked, so nothing is opened, closed or sent.

Settings, history and the task list are kept in `%LOCALAPPDATA%\JarvisAssistant`, never in this folder.
