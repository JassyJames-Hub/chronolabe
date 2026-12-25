"""Sort apps into categories by name, as ActivityWatch does with its rules. The user's own choice always wins."""
UNSORTED = "Not sorted"
APPS = {
    "AI tools": "Claude, ChatGPT, Codex, Perplexity, Gemini, Copilot, Ollama, LM Studio",
    "Building": "Terminal, iTerm2, Warp, Ghostty, kitty, Alacritty, Code, Visual Studio Code, Cursor, Windsurf, Zed, "
                "Xcode, Simulator, Sublime Text, Android Studio, IntelliJ IDEA, PyCharm, WebStorm, Docker Desktop, "
                "GitHub Desktop, Postman, TablePlus",
    "Web": "Safari, Google Chrome, Firefox, Arc, Dia, Brave Browser, Microsoft Edge, Opera, Vivaldi, Orion",
    "Messages": "Mail, Messages, FaceTime, Slack, WhatsApp, Telegram, Signal, Discord, Microsoft Teams, "
                "Microsoft Outlook, zoom.us, Zoom, Spark, Superhuman",
    "Design": "Figma, Sketch, Framer, Blender, Canva, Affinity Designer, Affinity Photo, Adobe Photoshop, "
              "Adobe Illustrator, Final Cut Pro, DaVinci Resolve, CapCut, Preview, Photos",
    "Documents": "Notes, Pages, Numbers, Keynote, TextEdit, Obsidian, Notion, Bear, Craft, Linear, Microsoft Word, "
                 "Microsoft Excel, Microsoft PowerPoint, Calendar, Reminders, Things, Todoist",
    "Media": "Music, Spotify, TV, Podcasts, VLC, IINA, QuickTime Player, Books, Kindle, Steam",
    "Mac": "Finder, System Settings, System Preferences, App Store, Activity Monitor, 1Password, Passwords",
}
AI_SITES = ("chatgpt.com chat.openai.com claude.ai gemini.google.com aistudio.google.com notebooklm.google.com "
            "perplexity.ai copilot.microsoft.com grok.com chat.deepseek.com chat.mistral.ai poe.com meta.ai "
            "lovable.dev bolt.new v0.app").split()
NAMES = list(APPS) + [UNSORTED]
_OF = {app.lower(): name for name, apps in APPS.items() for app in apps.split(", ")}


def ai_site(host):
    return next((s for s in AI_SITES if host == s or host.endswith("." + s)), None)


def of(app, chosen):
    if app in AI_SITES:
        return chosen.get(app) or "AI tools"
    return chosen.get(app) or _OF.get(app.lower(), UNSORTED)
