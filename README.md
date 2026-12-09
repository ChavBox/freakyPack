# Minecraft sound resource pack

`convert_audio.py` builds Minecraft Java Edition sound replacements from
recordings in `Sounds/`. It does **not** read `mobSounds.md`; that document is
for reference only. The script uses the input folder names and file basenames,
the Minecraft asset index, and vanilla `sounds.json` event definitions to find
replacement paths.

## Dependencies

- Python 3.10 or newer (the script uses only the standard library).
- FFmpeg with the `libvorbis` encoder and `loudnorm` audio filter enabled.
- A local Minecraft Java asset cache:
  - `.minecraft/assets/indexes/*.json`
  - `.minecraft/assets/objects/<first two hash characters>/<hash>`

The script searches for `.minecraft/assets/` in the project directory and then
`~/.minecraft/assets/`. Use `--assets-dir` or `--asset-index` to select a
different installation or asset index. By default, the vanilla OGG objects
must be in the cache so the converter can match their integrated loudness.
`--no-loudness-match` disables that step.

## Input folder structure

Put each recording in a category folder under `Sounds/`. The folder identifies
the mob/category, and the filename (without its extension) should match a
Minecraft sound asset filename. Matching ignores case, spaces, hyphens, and
underscores. Supported input formats are `.m4a`, `.mp3`, and `.wav`.

For example:

```text
Sounds/
├── Zombie/
│   ├── say1.m4a
│   ├── say2.mp3
│   ├── say3.wav
│   ├── hurt1.mp3
│   └── death.m4a
├── Enderman/
│   ├── scream1.mp3
│   ├── scream2.mp3
│   └── scream3.mp3
├── Wolf/
│   └── Classic/
│       ├── bark1.mp3
│       └── growl1.mp3
├── Cat/
│   └── Royal/
│       └── ambient1.mp3
├── Zombie Horse/
│   ├── idle1.mp3
│   └── death.mp3
└── misc/
    ├── hit1.mp3
    ├── click.wav
    └── trigger.m4a
```

Wolf variant folders can be `Classic`, `Big`, `Cute`, `Puglin`, `Angry`,
`Grumpy`, or `Sad`. Other category folders include names such as `Iron Golem`,
`Wandering Trader`, `Zombie Horse`, and `Happy Ghast plus baby`. `Happy Ghast`
and `Happy Ghast plus baby` are both categorized as Happy Ghast. Use `misc/`
for miscellaneous/player sounds, such as `hit1`, `click`, `explode1`, `trigger`,
and `harp2`.

Files are matched against vanilla asset names within the category's Minecraft
sound folder. For example, `Sounds/Enderman/scream1.mp3` matches
`mob/endermen/scream1.ogg`. Category folders can contain sounds whose vanilla
assets live outside the mob folder: for example, `Sounds/Cow/milk1.mp3` matches
`entity/cow/milk1.ogg`, `Sounds/Creeper/fuse.mp3` matches `random/fuse.ogg`,
and `Sounds/Blaze/fire.mp3` matches `fire/fire.ogg`. When an event has
additional vanilla sound variants, the converter fills its unrecorded slots by
randomly choosing from the recordings that matched that event. Each recording
must match a vanilla asset or one of the custom-event filename routes below;
unsupported names are reported and skipped. Some vanilla sound events share
asset paths; if incompatible recordings are assigned to the same output file,
the converter reports the conflict, skips that output, continues other work,
and exits with a failure status.

Events whose vanilla files are shared can use separate recordings through
generated `sounds.json` overrides. These recordings go in the same category
folders but use event-specific filenames:

| Input folder | Event-specific filenames | Minecraft event |
| --- | --- | --- |
| `Spider/` | `hurt1`, `hurt2`, etc. | `entity.spider.hurt` |
| `Pig/` | `hurt1`, `hurt2`, etc. | `entity.pig.hurt` |
| `Cow/` | `death1`, `death2`, etc. | `entity.cow.death` |
| `Sheep/` | `hurt1`, `hurt2`, etc. | `entity.sheep.hurt` |
| `Sheep/` | `death1`, `death2`, etc. | `entity.sheep.death` |
| `Chicken/` | `death1`, `death2`, etc. | `entity.chicken.death` |
| `Cat/` | `death1`, `death2`, etc. | `entity.cat.death` |
| `Cat/Royal/` | `royal_purreow1`, `royal_purreow2`, etc. | `entity.cat_royal.purreow` |
| `Cat/Royal/` | `royal_purr1`, `royal_purr2`, etc. | `entity.cat_royal.purr` |
| `Cat/Royal/` | `royal_hiss1`, `royal_hiss2`, etc. | `entity.cat_royal.hiss` |
| `Ender Dragon/` | `growl1`, `growl2`, etc. | `entity.ender_dragon.growl` |

Use the listed event-specific names for recordings that should differ from the
shared/default recordings. Numbered custom recordings must not exceed the
vanilla event's slot count; out-of-range numbers are reported and skipped.
Explicitly recorded slots are kept, while missing custom variants are filled
randomly from both event-specific recordings and recordings mapped to the
corresponding shared/default slots. The converter writes custom OGGs to
`assets/minecraft/sounds/custom/` and adds or updates event definitions in
`assets/minecraft/sounds.json` inside the resource pack. It reads the
installation's vanilla `sounds.json` only to identify event slot names; it does
not modify Minecraft's local copy. The resulting resource pack and its
`sounds.json` can therefore be distributed and used in another Minecraft
installation. If no event-specific recordings are present, the shared/default
recordings are also copied into separate custom assets so the events are
independently overridable. Unrecorded custom variants are filled from that
event's available recordings. Existing unrelated event definitions in the pack's
`sounds.json` are preserved. Overrides are generated when matching recordings
exist for either the event-specific names or their shared vanilla assets.

Cat Royal `royal_purreow1`-`royal_purreow3` recordings map to the Royal Cat
ambient assets `ambient1`, `ambient4`, and `ambient5`, respectively, because
those are the assets used by Minecraft's Royal Cat purreow event. They overlap
with the corresponding Royal Cat ambient recordings. Royal Cat purr and hiss
events use the regular Cat assets, so replacing them also affects regular Cats.
Numbered recordings are checked against the selected Minecraft version's actual
slot count; an out-of-range recording is reported as unmatched.

Horse and Zombie Horse recordings are interchangeable. A recording in either
folder can populate the corresponding regular Horse or Zombie Horse assets.
For each Zombie Horse asset, a recording in `Zombie Horse/` takes precedence;
recordings in `Horse/` are used only when no corresponding Zombie Horse recording
exists.

Recordings under either `Happy Ghast` or `Happy Ghast plus baby` are categorized
as Happy Ghast. Their `ambient1`-`ambient14`, `hurt1`-`hurt6`, and `death`
recordings also populate the corresponding Ghastling sounds. Ambient recordings
are renamed to the Ghastling `ghastling1`-`ghastling14` asset names; hurt and
death keep their names. Additional ambient slots beyond Ghastling's seven are
not created because Minecraft has no matching Ghastling assets for them.

## Usage

Preview output paths and random slot assignments:

```bash
python3 convert_audio.py --dry-run --seed 1234
```

Convert all matching recordings:

```bash
python3 convert_audio.py
```

By default, OGG files are written under:

```text
freakyPack/assets/minecraft/sounds/
```

The script matches integrated loudness to each corresponding vanilla OGG,
encodes Vorbis at quality 5, and outputs 48 kHz audio. Existing files are not
overwritten unless `--overwrite` is specified.

Useful options:

```bash
# Limit the conversion to one category or event
python3 convert_audio.py --only-category Zombie
python3 convert_audio.py --only-event entity.enderman.scream

# Select an asset cache/index or another input/output directory
python3 convert_audio.py --assets-dir ~/.minecraft/assets
python3 convert_audio.py --asset-index ~/.minecraft/assets/indexes/34.json
python3 convert_audio.py --source-dir ./Sounds --output-dir ./freakyPack/assets/minecraft/sounds

# Repeatable random assignments, replacement of old files, or alternate settings
python3 convert_audio.py --seed 1234
python3 convert_audio.py --overwrite
python3 convert_audio.py --no-loudness-match
python3 convert_audio.py --quality 7
```
