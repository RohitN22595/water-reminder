<div align="center">

# Water Buddy

**A tiny pixel friend who walks onto your desktop and reminds you to drink water**

Walks in from the screen edge · Asks in a speech bubble · One click to log a glass · Walks off again

[Watch the demo](#demo) · [Get started](#quick-start) · [Use your own character](#use-your-own-character) · [More projects](https://codesmash.in/projects) · [Rohit and CodeSmash](#rohit-and-codesmash) · [License](#license)

</div>

---

Reminder pop-ups get swiped away. A friend walking up to your desk does not. Water Buddy is a small Windows app: every 45 minutes a pixel-art character walks in from the right edge of your screen, raises his bottle and asks you to drink some water. Click **I drank water** and he takes a sip, celebrates, and walks off. Click **Remind me in 5 min** and he comes back later.

## Demo

![Water Buddy walking in, asking, drinking and walking away](docs/water-buddy-demo.gif)

## Features

| Feature | What you see |
| --- | --- |
| A reminder with a face | A pixel character walks onto your desktop, stops, and asks you to drink water. |
| One-click answers | **I drank water** or **Remind me in 5 min**, right in his speech bubble. No windows to open. |
| Water-glass card | The speech card is a glass of water. Its wave rises a little with every glass you drink today. |
| Daily count, no limits | "5 glasses today". It resets at midnight and never caps you. |
| Smooth motion | 60 fps gliding with the GIF's own walk cycle, soft shadow, and a quick "+1" celebration. |
| Gentle nagging | Ignore him and he asks again every 90 seconds, up to 3 times. |
| Stays out of the way | Transparent, always on top, no taskbar button. Lives in the system tray between visits. |
| One copy at a time | Starting it again replaces the running copy instead of stacking duplicates. |
| Private | Everything stays on your PC. The only file it writes is `stats.json` with today's count. |

## What you need

- Windows 10 or 11 (tested on Windows 11).
- 64-bit Python 3.11, 3.12 or 3.13 from [python.org](https://www.python.org/downloads/). Keep the **Python Launcher** option enabled during installation so Windows can run the `py` command.
- An internet connection for the first setup.

## Quick start

1. Download or clone this repository and open the folder in File Explorer.
2. Double-click **Start Water Buddy.cmd**. On the first run it creates a local `.venv` folder and installs the packages, which can take a few minutes.
3. A water-drop icon appears in the system tray. Your buddy walks in after 45 minutes.

Want to see him right away? Run the launcher with `--test` from PowerShell in the project folder:

```powershell
& ".\Start Water Buddy.cmd" --test
```

### Manual setup in PowerShell

```powershell
git clone https://github.com/RohitN22595/water-remainder.git
cd water-remainder
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe water_buddy.py --test
```

Use `pythonw.exe` instead of `python.exe` to run it without a console window.

### Start with Windows

Press **Win + R**, type `shell:startup` and press **Enter**. Right-click inside that folder, choose **New > Shortcut**, and point it to `Start Water Buddy.cmd`.

## How to use

| Where | Action | What happens |
| --- | --- | --- |
| Speech bubble | **I drank water** | He sips, shows "+1", and walks away. Next visit in 45 minutes. |
| Speech bubble | **Remind me in 5 min** | He says he'll be back and leaves. Next visit in 5 minutes. |
| Tray icon | Double-click | Calls him right now. |
| Tray icon | Right-click | Menu: remind me now, next reminder time, +1 glass, reset today's count, quit. |
| Character | Right-click | Same menu as the tray icon. |

### Options

| Option | Default | What it changes |
| --- | --- | --- |
| `--every` | `45` | Minutes between reminders |
| `--snooze` | `5` | Minutes for **Remind me later** |
| `--walk` | `240` | How far he walks onto the screen, in pixels |
| `--scale` | `0.8` | Character size |
| `--nag` | `90` | Seconds before he asks again if you ignore him |
| `--test` | off | First reminder after 3 seconds |

Example: `.\.venv\Scripts\pythonw.exe water_buddy.py --every 30 --scale 1.0`

## Use your own character

The character comes from one animated GIF: `Gemini_Generated_Gif_eem056eem056eem0.gif`, made with Google Gemini. It has 30 frames at 640 × 360.

| Frames | Animation |
| --- | --- |
| 0–11 | Walks in from the left and raises a water bottle |
| 12–20 | Drinks |
| 21–29 | Turns around and walks back out |

The app mirrors the frames, so he enters from the right edge of the screen. To use your own character:

1. Create a GIF with the same three parts in the same frame ranges. A plain, checkerboard or transparent background all work.
2. Replace the GIF file with yours, keeping the same file name, or change `GIF` at the top of `sprites.py`.
3. Delete the `frames` folder and start the app again. `sprites.py` removes the background and rebuilds the frames.

To check the cut-out frames on their own, run `python sprites.py`. They are written to `frames/`.

### How the background removal works

AI-generated GIFs often have a fake checkerboard "transparent" background drawn into every frame. `sprites.py` cleans it in four steps:

1. Rebuilds the real background pixel by pixel from the frames where the character isn't covering that spot.
2. Keeps every pixel that differs from that background.
3. Fills white areas such as a shirt or shoes when they sit inside the character's outline. Real gaps, like the space between an arm and the body, stay see-through.
4. Strips the pale halo around the outline and removes leftover specks.

## Troubleshooting

- **Windows says `py` is unavailable.** Install Python with the launcher option enabled, then open a new terminal.
- **Nothing appears after starting.** He only walks in when a reminder is due. Double-click the tray icon, or start with `--test`.
- **The tray icon is hidden.** Click the **^** arrow in the taskbar and drag the water drop onto the taskbar.
- **Two characters show up.** Update to the latest version. A new launch now closes the old copy automatically.
- **He looks too small or too big.** Use `--scale`, for example `--scale 1.0`.

## Project files

```text
water-remainder/
├── water_buddy.py                          The app: animation, speech card, tray menu
├── sprites.py                              Background removal and frame cache
├── Gemini_Generated_Gif_eem056eem056eem0.gif   The character animation
├── Start Water Buddy.cmd                   Windows launcher and first-run setup
├── requirements.txt                        Python dependencies
├── docs/water-buddy-demo.gif               Demo for this README
├── LICENSE
└── README.md
```

`frames/` (cleaned frames) and `stats.json` (today's count) are created on first run.

## Rohit and CodeSmash

Water Buddy is a project by **Rohit N**, a developer from **IIT Guwahati**. [Rohit on GitHub](https://github.com/RohitN22595)

**Want more projects like this?** Get them at [codesmash.in/projects](https://codesmash.in/projects).

| Product | Explore |
| --- | --- |
| **CodeSmash Projects** | More projects like Water Buddy, ready to download and build on. [See all projects](https://codesmash.in/projects) |
| **CodeSmash Marketplace** | Ready-to-use software packages and templates like this one, including the 2D Animation Videos Kit and the 2027 Habit Tracker for Google Sheets. [Browse the marketplace](https://codesmash.in/marketplace) |
| **CodeSmash** | A coding platform for DSA practice and interview preparation, with problem sets, quizzes, mock online assessments and coding battles. [Visit CodeSmash](https://codesmash.in/) |
| **Focus Desk** | A Windows webcam study dashboard with eye tracking and phone detection. [View on GitHub](https://github.com/RohitN22595/Start-Focus-Desk) |
| **Air Harp** | A webcam-powered musical instrument you play in midair. [View on GitHub](https://github.com/RohitN22595/air-harp) |

## Contributing

Fork the repo, make a change, and open a pull request. For animation or UI changes, describe what you tested and include a screenshot or short clip.

## License

Water Buddy's original code and documentation are available under the [MIT License](LICENSE). You may use, modify and share them with the copyright and license notice included.

The included character animation is Rohit's own likeness. You may use it to run and try this project. For your own app or product, please make your own character. Third-party dependencies (PySide6/Qt under LGPLv3, Pillow, NumPy, SciPy) keep their own license terms.
