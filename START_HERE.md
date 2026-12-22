# Start here (for Georgio)

1. Unzip this folder to `C:\Projects\orchard-scanner`, not inside OneDrive. `CLAUDE.md` must sit directly in it.
2. Copy `map_keys.json` from `C:\Dashboard\orchard-dashboard` into it, if you want the MapTiler layer.
3. Open the folder in Claude Code:
   - **Desktop app:** the Code tab, then choose this folder.
   - **Terminal:** install with `irm https://claude.ai/install.ps1 | iex` in PowerShell, then `cd C:\Projects\orchard-scanner` and `claude`.
4. Check the model with `/model`. Update Claude Code if Opus 5.6 is not listed.
5. Press Shift+Tab until it shows plan mode, then paste the prompt below.

You do not need `/init`: `CLAUDE.md` is already written, and is loaded in every session.

## First prompt

```
Read CLAUDE.md and everything in docs/, look at the four images in docs/images, and skim reference/v0.1.

Then plan the rebuild of the dashboard. Give me:
1. the structure and the stack, and why
2. two or three genuinely different design directions for the main map screen, on a phone and on a laptop, with your recommendation
3. milestones, each one something I can run
4. anything in the docs that is unclear, contradictory or a bad idea

Don't write code until I approve the plan.
```

## After you approve the plan

```
Set up git, then build milestone 1. Run the tests, load both scans from samples/, and show me how to run it. Stop there so I can try it.
```
