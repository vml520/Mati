<p align="center">
  <img src="app/icons/icon-512.png" width="120" alt="Mati's icon: one big, friendly eye">
</p>

<h1 align="center">Mati</h1>

<p align="center">
  <b>The sidekick that lives on your Mac, remembers you, and tells no one.</b><br>
  Free. No account. No subscription. Your conversations stay on your computer.
</p>

<p align="center">
  <a href="https://github.com/vml520/Mati/archive/refs/heads/main.zip"><img src="docs/easy-install.svg" width="300" alt="Easy Install: download Mati for Mac"></a>
</p>

<p align="center">
  <sub>Download it, open the <b>Mati-main</b> folder, and double-click <b>Install Mati.command</b>.<br>
  macOS asks you to allow it the first time: <a href="#install-it">here's how</a>. Needs a Mac with 8 GB of memory.</sub>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/chat-dark.png">
    <img src="docs/screenshots/chat-light.png" width="760" alt="Mati's window. The axolotl sits in the corner; the reply reads: Yesterday you told me your chem test moved to Friday, and that you study better with jazz on.">
  </picture>
</p>

## Meet Mati

🧠 **It remembers you.** Your test got moved, your friend's birthday, the music
you study to. Ask *"What did we talk about yesterday?"* and it can actually
tell you.

🔒 **It's private.** Mati runs on your own Mac, and so does the language model
behind it. Your conversations don't go to a server, and your memories are
encrypted on your disk. [Your privacy](#your-privacy) lists everything Mati can
ever send, and exactly what goes with it.

🎧 **It does stuff.** Radio, podcasts, reminders, the weather, directions and a
morning report. Just ask the way you'd ask a person; there are no commands to
learn.

📚 **It reads what you give it.** Class notes, a book, an essay. It studies
them while you're not talking, and can quote them back later.

🌙 **It sleeps on it.** At night it goes over the day, tidies up its memories
and dreams. In the morning it can tell you what it thought about.

💸 **It's actually free.** No ads, no "Pro" plan, nothing held back. Open
source, under Apache-2.0.

<table>
  <tr>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/radio-dark.png">
        <img src="docs/screenshots/radio-light.png" alt="Asking for jazz: five stations listed, the closest one playing.">
      </picture>
      <br><b>Radio and podcasts.</b> Ask for jazz, get five stations.
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/report-dark.png">
        <img src="docs/screenshots/report-light.png" alt="The morning report: today's plans, the weather and a reminder that is due.">
      </picture>
      <br><b>Your morning report.</b> Plans, weather, what's due.
    </td>
    <td width="33%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/library-dark.png">
        <img src="docs/screenshots/library-light.png" alt="The library: the books and notes Mati has read, and an offline encyclopedia.">
      </picture>
      <br><b>The library.</b> What it has read, and what you gave it.
    </td>
  </tr>
</table>

> [!NOTE]
> **It's a beta.** This is Mati 0.1. It thinks on your own Mac instead of in a
> data centre, so a reply takes about 20 seconds to a minute, longer on an
> older Intel Mac. Some features are still being checked. Thanks for trying it
> early.

<p align="center">
  <a href="https://ko-fi.com/serialtheorist"><img src="https://img.shields.io/badge/Ko--fi-support%20this%20work-FF5E5B?logo=ko-fi&logoColor=white" alt="Support on Ko-fi"></a>
</p>

Mati is funded by the people who use it. There is no paid tier and nothing is
held back. If Mati is useful to you,
**[a tip on Ko-fi](https://ko-fi.com/serialtheorist)** keeps the work going.

**New here?** [Install Mati](#install-mati) ·
[Start and stop it](#starting-and-stopping-mati) ·
[A tour of the window](#a-tour-of-the-window) ·
[Things to try](#things-to-try) ·
[Your privacy](#your-privacy) ·
[What to expect](#what-to-expect) ·
[Uninstall](#uninstalling)

---

## Install Mati

### What you need

- **A Mac.** Apple silicon (M1 or later) is much faster. Intel Macs work, but a
  reply can take a minute.
- **8 GB of memory or more.** Apple menu → *About This Mac* shows how much yours
  has.
- **About 5 GB of free disk space**, mostly for the language model.
- **An internet connection while installing.** After that Mati works offline,
  apart from the things listed under [Your privacy](#your-privacy).
- **10–30 minutes**, most of it waiting for downloads.

You do not need an account anywhere, and you do not need to know anything
about GitHub or Terminal.

### Install it

1. **[Download Mati](https://github.com/vml520/Mati/archive/refs/heads/main.zip)**
   — a zip file of a few megabytes. If your browser does not open it by itself,
   double-click it in your **Downloads** folder. You now have a folder called
   **Mati-main**.

2. **Open that folder and double-click `Install Mati.command`.**

   The first time, macOS stops it with a message that it cannot verify the
   developer. That is because Mati is not signed with a paid Apple developer
   certificate — not because anything is wrong with it. To let it run:

   - **macOS 15 Sequoia or later:** click **Done**. Open **System Settings →
     Privacy & Security**, scroll down to the message about
     *Install Mati.command*, click **Open Anyway**, and confirm.
   - **Earlier versions of macOS:** hold **Control**, click the file, choose
     **Open**, then click **Open** again.

3. **A Terminal window opens and the installer does the rest**, showing each
   step as it goes:

   1. checks that your Mac can run Mati
   2. installs Apple's free Command Line Tools if they are missing — a window
      asks; click **Install**
   3. installs a few small Python packages Mati uses
   4. installs [Ollama](https://ollama.com), the free program that runs the
      language model
   5. downloads the language model, Llama 3.2 (about 2 GB)
   6. puts Mati in a folder called **Mati** in your home folder
   7. runs the first-time setup — see the next step
   8. adds a **Mati** app to the **Applications** folder in your home folder

   It never asks for your administrator password.

4. **Answer the setup questions.** Mati asks:

   - **Whether to lock your memories.** Choose the recommended option: Touch
     ID on a Mac that has it, or the keychain on a Mac that does not — either
     way Mati opens by itself when it starts. (*Passphrase only* means typing
     your passphrase every time Mati starts.) Mati then shows a **recovery
     passphrase**. **Write it down and keep it somewhere safe.** If this Mac's
     keychain is ever lost — a new Mac, a wiped disk — it is the only way back
     into your memories, and nobody can recover it for you.
   - **What to call you**, and a little about you. Only the name is needed;
     press Return to skip the rest.

5. **When the window says *Mati is installed*,** Mati starts and its window
   opens in your web browser.

**Prefer Terminal?** Paste this instead. It runs the same installer:

```sh
bash -c "$(curl -fsSL 'https://raw.githubusercontent.com/vml520/Mati/main/Install%20Mati.command')"
```

**Updating.** Download the zip again and double-click `Install Mati.command`.
It replaces Mati's program files and leaves your memories, your settings and
your key exactly as they are.

### Starting and stopping Mati

- **To start**, open **Mati** from the Applications folder in your home folder
  (in Finder: **Go → Home**, then **Applications**). Drag it to the Dock to keep
  it handy. Starting takes 10–30 seconds — a few minutes on an older Mac — and,
  if your memories are locked with Touch ID, your Mac asks for your fingerprint.
  Then Mati's window opens in your browser. If nobody was there to answer
  Touch ID, or your memories open only with a passphrase, the window says
  *Memories are locked* and opens them from there.
- **The window is a page at `http://127.0.0.1:8756`.** That address is your own
  Mac, not a website. You can bookmark it.
- **Closing the browser tab does not stop Mati.** It keeps running quietly so it
  is ready when you come back. Open the Mati app again to bring the window back.
- **To stop**, open the Mati app while Mati is running and choose **Stop Mati**.
  It saves first, which can take a couple of minutes.
- **Ollama runs alongside it** — a small llama in the menu bar. Leave it
  running; Mati needs it to speak.

If Mati will not start, the Mati app says why, and everything Mati printed is in
the file `mati.log` inside `Mati/.cache` in your home folder. (Finder hides
folders whose names start with a dot; press **⌘ ⇧ .** to show them.)

## A tour of the window

The window is quiet on purpose: Mati's face, what it says, and a box to type
in.

- **Mati's face** — an axolotl in the top corner of the window, showing what
  Mati is doing: listening, thinking, speaking, resting. The colour of the frame
  around it shows how settled Mati's memory is; it is there to be felt rather
  than read, and you can ignore it. On slower Macs the face starts as a still
  picture or switched off — *Settings → Avatar* changes that.
- **The message box** at the bottom — *Say something*. Type, then press Return
  or click the arrow.
- **Mati's reply** appears in the middle of the window, a line at a time. Longer
  answers with a structure, such as the morning report, appear on a card that
  stays until you close it with **✕**.
- **"Still thinking… please wait."** Replies are worked out on your own
  computer, so they take from about 20 seconds to a minute or more. Mati says
  something like "Let me think." straight away; the answer follows.
- **What's playing.** When radio or a podcast is on, a small label shows what
  is playing, with **Play**, **Pause** and **Stop** buttons under it.
- **Stations.** Ask for radio and the stations found appear in a list. Click
  one, or say "next station" or "the third one". **×** closes the list.
- **Films.** Public-domain films from the Internet Archive play in their own
  panel; **✕** closes it.
- **"Memories are locked."** Shown only when Mati started without its key —
  nobody answered Touch ID, or your memories open only with a passphrase.
  Click **Use Touch ID** or **Try again**, or type your passphrase and click
  **Unlock**. Until then Mati still talks, but cannot read or keep memories.

The small buttons in the top right corner open Mati's menus. They appear when
the pointer is over the window; hold it over one to see its name.

**Settings**

| | |
|---|---|
| **Show terminal** | adds the Terminal button (below). Off until you turn it on. |
| **Notify me when Mati answers** | a notification when an answer arrives while you are looking at another window. |
| **How much Mati says** | *Brief* (fastest, about 22 seconds), *Normal* (about 32) or *Thorough* (slowest). Shorter answers arrive sooner. |
| **Speak answers aloud** | Mati reads its answers out loud, using your Mac's own voices, offline. |
| **Speaking pace**, **Voice** | how fast, and which of your Mac's voices. |
| **Name** | what Mati calls itself — anything you like. |
| **Avatar** | *Animated*, *Still frame* or *Off*. |

**Commands** — things to do now. Each says what it costs before you choose it.

| | |
|---|---|
| **Sleep** | Mati rests: it tidies up the day's memories and dreams. It still answers if you talk to it. |
| **Wake** | ends a sleep. |
| **Restart Mati** | saves, then starts fresh. About two minutes before it answers again. |
| **Encyclopedia — Check** | whether an offline encyclopedia is set up. |

**Library** — what Mati has read, and what you give it to read.

- **What Mati has read** lists each text it has studied and how far through it
  is. **Archive** puts a text away; Mati can still find it by its words.
  **Reshelf** brings it back. **Deshelve** removes it, and asks first.
- **Give Mati something to read**: choose a plain-text file, or paste text, then
  click **Add**. Before anything starts, Mati says how long reading it will
  take. It reads when it is not busy talking to you.
- **Encyclopedias** you have added appear here too. Mati can look things up in
  them offline, on your own Mac. Setting one up takes a few steps in Terminal;
  they are in the [technical README](Mati/README.md#adding-an-encyclopedia).

**Terminal** — only when *Show terminal* is on, and for the curious: the full
record of every exchange, a choice of language model, and maintenance buttons.
You never need it to use Mati. **Done** goes back.

## Things to try

Mati understands ordinary sentences; there are no commands to learn. A few to
start with:

- "Good morning."
- "What's the weather like?" — the first time, Mati asks which town you are in.
- "Play some jazz." — then "next station", or "Stop the music."
- "Play a podcast about ancient Rome."
- "Remind me to call the dentist tomorrow at 10am."
- "How far is San Antonio from Austin?"
- "Give me the morning report."
- "What did we talk about yesterday?"

Mati is new to you, and you are new to it. The first conversation has no
memories in it, and Mati will say so — that is correct; it has not met you yet.

---

## Your privacy

**Your conversations never leave your Mac.** Mati and the language model it
speaks through both run on your own computer. Turn off your Wi-Fi and Mati
talks to you exactly the same.

**Your memories are encrypted on your disk.** At setup you choose where the key
lives: behind **Touch ID**, in your **keychain**, or nowhere on the Mac at all
(**passphrase only**, which you type each time Mati starts). Without the key,
your memories are unreadable — to another account on your Mac, to someone who
takes the disk, and to your backups. Keep the **recovery passphrase** setup
showed you: on a new Mac, it is the only way back in.

One thing is not encrypted: Mati's index of *when* things were said, which it
needs in order to find memories before you unlock them. Someone with your disk
could learn roughly what you talked about and when, but not the words.

**Mati only goes online when you ask for something that needs it**, and then
it sends only what that request needs:

| you ask for | where it goes | what is sent |
|---|---|---|
| the weather | open-meteo.com | your town's position, **rounded to about a kilometre** |
| a radio station | radio-browser.info | what you asked to hear, and a country |
| a place or directions | OpenStreetMap, Apple Maps | the place name you asked about |
| a podcast | gpodder.net | the search words |
| something to read | archive.org | the search words |
| local deals | Flipp | a postal code and what you are shopping for |

The only thing it does by itself is check the **news feeds you add**, every
four hours — and you start with none. Every request carries the same plain
label, "Mati/0.1 (personal assistant)", and nothing that identifies you or your
Mac.

**Mati never reads your location.** A place is a town name you typed, rounded
to about a kilometre before it is kept. There is no tracking of any kind.

**One optional exception, off unless you turn it on:** Mati can use a cloud
model instead of the one on your Mac. If you choose that, your conversation
goes to that company. It is described in the
[technical README](Mati/README.md#talking-to-something-other-than-your-own-machine).

## What to expect

Mati is good at remembering *you* and keeping it private. It is not trying to
out-think the big cloud chatbots, and it will tell you when it does not know.

- **It is slow.** Replies take about 20 seconds to a minute on Apple silicon,
  and around a minute on an older Intel Mac.
- **It is a small model.** It can be confidently wrong about facts. For the
  strongest possible answer to a hard question, a large cloud chatbot will do
  better; Mati's strength is continuity and privacy.
- **It finds memories by your words.** Asking with the words you used before
  works best; a paraphrase that shares no words may not bring the memory back.
- **It is built to say when it doesn't remember** rather than make up a past
  with you — but a small model sometimes gets this wrong, especially about
  dates. Correct it, and it keeps the correction.
- **One person, one Mac.** There is no sync and no sharing.
- **Reminders understand simple times** — "in two hours", "at 3pm", "tomorrow
  morning", "tonight". Anything else, it asks rather than guesses.
- **Reading takes time.** Mati studies a little at a time while you are not
  talking, and tells you when a piece did not stick.
- **What it looks up on its own is its least reliable knowledge,** and it marks
  it that way.

## How Mati works, in short

Mati's memory is a physical simulation on your Mac — a *phase field* — that
changes a little with every conversation, so two people's Matis grow apart
over time. It keeps what it lived with you separate from what it read, and
is built to say *"I remember"* only about the first. Its four principles — always be
faithful, always be honest, always be just, always choose harmony — are kept
by its program, not by hoping the model behaves. At night it sleeps: it goes
over the day and dreams.

**For the technically curious** — the architecture, what was measured, the
honest limitations, running it from Terminal, and every setting — read the
[technical README](Mati/README.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## Moving Mati to another Mac

Everything Mati is fits in the **Mati** folder in your home folder — only a few
megabytes besides the language model. Stop Mati first (Mati app → **Stop
Mati**), then copy the folder. On the new Mac, your **recovery passphrase** is
the only way into your memories. The steps are in the
[technical README](Mati/README.md#it-fits-on-a-flash-drive).

## Uninstalling

1. **Stop Mati.** Open the Mati app and choose **Stop Mati**.
2. **Delete the Mati folder** in your home folder. This deletes your memories,
   your settings and everything Mati learned. It cannot be undone, and nothing
   else has a copy.
3. **Delete the Mati app** from the Applications folder in your home folder.
4. **Remove Mati's key from your keychain.** Deleting the folder leaves it
   behind, protecting nothing. Open **Keychain Access**, search for
   `ollin-vault` (a fixed label), and delete what it finds. Or, in Terminal:

   ```sh
   security delete-generic-password -s ollin-vault
   ```

   Run it again until it says the item could not be found.
5. **Optionally, remove Ollama and the model.** Ollama is a separate program.
   If you installed it only for Mati, quit it from its menu-bar icon and drag
   **Ollama** from Applications to the Trash; the model it downloaded is in the
   hidden folder `.ollama` in your home folder.

## Support the work

Mati is free, and there is no paid tier. If it is useful to you, a tip funds
the work directly:

- **[Ko-fi](https://ko-fi.com/serialtheorist)** — one-off or monthly.
- **GitHub Sponsors** — the Sponsor button at the top of this page.

## License

Mati is licensed under the **Apache License 2.0** — see [LICENSE](LICENSE) and
[NOTICE](NOTICE).

**Built with Llama.** Mati's default configuration uses Meta's Llama 3.2 (3B),
licensed under the
[Llama 3.2 Community License](https://github.com/meta-llama/llama-models/blob/main/models/llama3_2/LICENSE),
Copyright © Meta Platforms, Inc., and subject to Meta's
[Acceptable Use Policy](https://www.llama.com/llama3_2/use-policy). Mati does
not bundle any model; you download it through Ollama, and its licence is
between you and its authors.

Place data is © OpenStreetMap contributors (ODbL). Weather data is by
Open-Meteo.com (CC-BY 4.0). [NOTICE](NOTICE) lists every service and
component and what each requires.
