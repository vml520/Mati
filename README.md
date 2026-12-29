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
  macOS asks you to allow it the first time: <a href="#install-mati">here's how</a>. Needs a Mac with 8 GB of memory.</sub>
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
encrypted on your disk.

🎙️ **It listens and talks back.** Hold the space bar and speak; your Mac hears
you, not the cloud. Turn its voice on and Mati answers out loud, in one of your
Mac's voices or a natural-sounding one.

🎧 **It does stuff.** Radio, podcasts, your own music and films, reminders, the
weather, directions and a morning report. Ask the way you'd ask a person;
there are no commands to learn.

📋 **It helps you get things done.** Say *"Make my move a project"* and Mati
keeps track of it with you, and asks what it depends on before it suggests a
plan.

📚 **It reads what you give it.** Class notes, a book, an essay. It studies
them while you're not talking and can quote them back later. Paste in a long
article and it keeps it to hand for a week, to talk over.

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
> **It's a beta.** This is Mati 0.1. It thinks on your own Mac, not in a data
> centre, so a reply takes 20 seconds to a minute, longer on an older Intel
> Mac. Thanks for trying it early.

<p align="center">
  <a href="https://ko-fi.com/serialtheorist"><img src="https://img.shields.io/badge/Ko--fi-support%20this%20work-FF5E5B?logo=ko-fi&logoColor=white" alt="Support on Ko-fi"></a>
</p>

Mati is funded by the people who use it. If it's useful to you,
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

**You need** a Mac with 8 GB of memory or more (Apple silicon is much faster),
about 5 GB of free disk space, an internet connection while installing, and
10–30 minutes, mostly spent waiting for downloads. No account, and no need to
know GitHub or Terminal.

1. **[Download Mati](https://github.com/vml520/Mati/archive/refs/heads/main.zip)**
   and open the **Mati-main** folder. If your browser doesn't unzip it,
   double-click the zip in your **Downloads** folder.

2. **Double-click `Install Mati.command`.** The first time, macOS says it
   cannot verify the developer. That only means Mati isn't signed with a paid
   Apple certificate. To let it run:

   - **macOS 15 Sequoia or later:** click **Done**, open **System Settings →
     Privacy & Security**, scroll to *Install Mati.command*, click **Open
     Anyway**, and confirm.
   - **Earlier versions:** hold **Control**, click the file, choose **Open**,
     then **Open** again.

3. **Let it work.** A window shows each step as it checks your Mac, installs
   the free tools Mati needs, downloads its language model (Llama 3.2, about
   2 GB) and adds a **Mati** app. If macOS asks to install its developer tools,
   click **Install**. It never asks for your password.

4. **Answer two questions.**

   - **How to lock your memories.** Choose the recommended option (Touch ID,
     or the keychain on a Mac without it) and Mati opens by itself. *Passphrase
     only* means typing it every time Mati starts. Then **write down the
     recovery passphrase** it shows you. On a new Mac it is the only way back
     into your memories, and nobody can recover it for you.
   - **What to call you.** Press Return to skip the rest.

5. **When it says *Mati is installed*,** Mati's window opens in your browser.

**Updating:** download Mati again and double-click `Install Mati.command`. Your
memories and settings stay exactly as they are.

### Starting and stopping Mati

- **To start**, open **Mati** from the Applications folder in your home folder
  (in Finder: **Go → Home → Applications**), or drag it to the Dock. It takes
  10–30 seconds. With Touch ID, your Mac asks for your fingerprint; if nobody
  answers, the window says *Memories are locked* and opens them from there.
- **The window is a page on your own Mac**, not a website. Bookmark it.
- **Closing the tab doesn't stop Mati.** It stays ready; open the Mati app to
  bring the window back.
- **To stop**, open the Mati app and choose **Stop Mati**. It saves first, which
  can take a couple of minutes.
- **Leave Ollama running** (the small llama in the menu bar). It runs the
  language model Mati thinks with.

If Mati won't start, the Mati app says why.

## A tour of the window

The window is quiet on purpose: Mati's face, what it says, and a box to type
in.

- **Mati's face**, an axolotl in the corner, shows whether it is listening,
  thinking, speaking or resting. *Settings → Avatar* makes it a still picture,
  or turns it off.
- **The message box.** Type and press Return, or **hold the space bar and
  talk**. The first time, your browser asks to use the microphone and macOS
  asks to allow speech recognition.
- **To stop a reply**, tap the space bar while the message box is empty, or
  just start on your next message.
- **Replies** appear a line at a time. Longer ones, like the morning report,
  appear on a card you close with **✕**.
- **What's playing** shows in a small label with **Play**, **Pause** and
  **Stop**. Films play in a small panel in the corner and pick up where you
  left off.

The buttons in the top right corner open the menus. Hold the pointer over one
to see its name.

**Settings**

| | |
|---|---|
| **Speak answers aloud** | Mati reads its replies out loud. Lists, tables and code stay on the screen. |
| **Voice**, **Speaking pace** | Your Mac's own voices, or a natural voice, Ximena or Leonel, downloaded once when you pick it (about 75 MB, macOS 15 or later). **Add a voice** takes a voice file of your own. |
| **Media folders** | Folders of your own music, films and recordings. Mati plays from them when you ask and copies nothing. No folders yet? **Samples** fetches a Popeye cartoon and a Mozart symphony to start with. |
| **How much Mati says** | *Brief*, *Normal* or *Thorough*. Shorter answers arrive sooner. |
| **Notify me when Mati answers** | A notification while you're in another window. |
| **Name** | What Mati calls itself. Anything you like. |
| **Avatar** | *Animated*, *Still frame* or *Off*. |
| **Show terminal** | For the curious: the full record of every exchange, and a choice of model. |

**Commands**: **Sleep** (Mati tidies up the day's memories and dreams, and
still answers if you talk to it), **Wake**, **Restart Mati**, **Your media**
(find and play anything in your media folders) and **Encyclopedia** (whether
an offline encyclopedia is set up).

**Library**: everything Mati has read and how far through it is. Give it a
file or paste in text, and it tells you how long reading will take before it
starts.

## Things to try

Ordinary sentences work. A few to start with:

- "Good morning."
- "What's the weather like?" The first time, Mati asks which town you're in.
- "Play some jazz." Then "next station", or "Stop the music."
- "Play my music." or "Play a film."
- "Pause." … "Resume."
- "Play a podcast about ancient Rome."
- "Remind me to call the dentist tomorrow at 10am."
- "How far is San Antonio from Austin?"
- "Make my move to Mexico a project." Later: "Show me my projects."
- "What did we talk about yesterday?"

Your first conversation has no memories in it, and Mati will say so. It hasn't
met you yet.

---

## Your privacy

**Your conversations never leave your Mac.** Mati and its language model both
run on your computer, and so does dictation. Turn off your Wi-Fi and Mati
talks to you exactly the same.

**Your memories are encrypted.** The key stays behind Touch ID, in your
keychain, or only in your head (a passphrase you type each time Mati starts).
Without it your memories are unreadable: to another account on your Mac, to
someone who takes the disk, and to your backups. One thing is not encrypted:
the record of *when* you talked, which Mati needs to find memories before you
unlock them. Someone with your disk could learn roughly what you talked about
and when, but not the words.

**Mati goes online only when you ask for something that needs it**, and sends
only what that needs:

| you ask for | where it goes | what is sent |
|---|---|---|
| the weather | open-meteo.com | your town's position, **rounded to about a kilometre** |
| a radio station | radio-browser.info | what you asked to hear, and a country |
| a place or directions | OpenStreetMap, Apple Maps | the place name you asked about |
| a podcast | gpodder.net | the search words |
| something to read or watch | archive.org | the search words |
| local deals | Flipp | a postal code and what you are shopping for |
| a natural voice | GitHub, Hugging Face | nothing about you: a one-time download |
| the media samples | archive.org | nothing about you: a one-time download |

The only thing it does by itself is check the **news feeds you add**, every
four hours, and you start with none. Every request carries the same plain
label, "Mati/0.1 (personal assistant)", and nothing that identifies you or your
Mac. **Mati never reads your location**: a place is a town name you typed.

**One option, off unless you turn it on:** Mati can use a cloud model instead
of the one on your Mac. Then your conversation goes to that company. The
[technical README](Mati/README.md#talking-to-something-other-than-your-own-machine)
explains it.

## What to expect

Mati is good at remembering *you* and keeping it private. It isn't trying to
out-think the big cloud chatbots, and it tells you when it doesn't know.

- **It's slow.** 20 seconds to a minute a reply, longer on an older Intel Mac.
- **It's a small model.** It can be confidently wrong about facts.
- **It finds memories by your words.** Asking with the words you used before
  works best.
- **It says when it doesn't remember** rather than invent a past with you,
  though it sometimes slips, especially on dates. Correct it, and it keeps the
  correction.
- **One person, one Mac.** No sync, no sharing.
- **Reminders understand simple times**: "in two hours", "at 3pm", "tomorrow
  morning", "tonight". Anything else, it asks.

## Why Mati is different

Mati's memory grows with every conversation, so no two Matis are alike. It
keeps what it lived with you apart from what it read, and says *"I remember"*
only about the first. Its four principles (always be faithful, always be
honest, always be just, always choose harmony) are written into its program,
not left to a model's good behaviour.

Curious how it works? The [technical README](Mati/README.md) and
[ARCHITECTURE.md](ARCHITECTURE.md) have the details, including running Mati
from Terminal and every setting.

## Moving Mati to another Mac

Everything Mati is lives in the **Mati** folder in your home folder. Stop Mati
(Mati app → **Stop Mati**), copy the folder, and use your **recovery
passphrase** on the new Mac. The steps are in the
[technical README](Mati/README.md#it-fits-on-a-flash-drive).

## Uninstalling

1. **Stop Mati.** Open the Mati app and choose **Stop Mati**.
2. **Delete the Mati folder** in your home folder. This deletes your memories,
   settings and everything Mati learned, for good. Nothing else has a copy.
3. **Delete the Mati app** from the Applications folder in your home folder.
4. **Remove Mati's key from your keychain**, which deleting the folder leaves
   behind. Open **Keychain Access**, search for `ollin-vault` (a fixed label)
   and delete what it finds. Or, in Terminal, run this until it says the item
   could not be found:

   ```sh
   security delete-generic-password -s ollin-vault
   ```

5. **Optionally, remove Ollama.** If you installed it only for Mati, quit it
   from its menu-bar icon and drag **Ollama** from Applications to the Trash;
   the model it downloaded is in the hidden folder `.ollama` in your home
   folder.

## Support the work

Mati is free, and there is no paid tier. If it's useful to you, a tip funds the
work directly:

- **[Ko-fi](https://ko-fi.com/serialtheorist)**: one-off or monthly.
- **GitHub Sponsors**: the Sponsor button at the top of this page.

## License

Mati is licensed under the **Apache License 2.0**. See [LICENSE](LICENSE) and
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
