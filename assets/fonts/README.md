Place optional `.ttf` or `.otf` fonts here.

If this folder is empty, the renderer falls back to common system fonts.

## Bundled fonts

All bundled fonts are licensed under the SIL Open Font License 1.1. Each font's
license file sits next to it. They were downloaded as raw files from the
[google/fonts](https://github.com/google/fonts) repository (`main` branch).

| File | Family | Used for | Source path in google/fonts | License |
|---|---|---|---|---|
| `Montserrat-Variable.ttf` | Montserrat (variable weight) | "classic" world, general text | `ofl/montserrat` | `Montserrat-OFL.txt` |
| `Anton-Regular.ttf` | Anton | "alert" world headlines and big numbers | `ofl/anton/Anton-Regular.ttf` | `Anton-OFL.txt` |
| `Inter-Variable.ttf` | Inter (variable optical size and weight) | "phone" world UI text and headlines | `ofl/inter/Inter[opsz,wght].ttf` | `Inter-OFL.txt` |
| `Newsreader-Variable.ttf` | Newsreader (variable weight and optical size) | "paper" world headlines and resume text | `ofl/newsreader/Newsreader[opsz,wght].ttf` | `Newsreader-OFL.txt` |

Files were renamed to drop the brackets in the upstream names; the font data is
unchanged. SHA-256:

- `Anton-Regular.ttf`: `a4ba3a92350ebb031da0cb47630ac49eb265082ca1bc0450442f4a83ab947cab`
- `Inter-Variable.ttf`: `29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031`
- `Newsreader-Variable.ttf`: `8a08d13f8a6c0d51be379a60af84f945f65369a67e509ee3c3bdcc421254d7c1`

If a bundled file is missing, `app/media/worlds.py` falls back to Montserrat and
then to a system font, so renders never fail on a missing font.
