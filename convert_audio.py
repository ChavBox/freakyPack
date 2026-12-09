#!/usr/bin/env python3
"""Convert recordings under Sounds/ into Minecraft Java resource-pack sounds.

The script uses input folder names and filenames plus Minecraft's sounds.json
and asset index.
"""

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


SUPPORTED_EXTENSIONS = {".m4a", ".mp3", ".wav"}
PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE_DIR = PROJECT_ROOT / "Sounds"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "freakyPack" / "assets" / "minecraft" / "sounds"
DEFAULT_ASSETS_DIRS = (
    PROJECT_ROOT / ".minecraft" / "assets",
    Path.home() / ".minecraft" / "assets",
)
CATEGORY_PREFIXES = {
    "zombie": ("mob/zombie",),
    "skeleton": ("mob/skeleton",),
    "creeper": ("mob/creeper",),
    "spider": ("mob/spider",),
    "enderman": ("mob/endermen",),
    "witch": ("entity/witch",),
    "drowned": ("mob/drowned",),
    "phantom": ("mob/phantom",),
    "villager": ("mob/villager",),
    "pig": ("mob/pig",),
    "cow": ("mob/cow", "entity/cow"),
    "sheep": ("mob/sheep",),
    "chicken": ("mob/chicken",),
    "horse": ("mob/horse",),
    "zombiehorse": ("mob/horse/zombie",),
    "allay": ("mob/allay",),
    "parrot": ("mob/parrot",),
    "cat": ("mob/cat",),
    "wanderingtrader": ("mob/wandering_trader",),
    "squid": ("mob/squid",),
    "bat": ("mob/bat",),
    "ghast": ("mob/ghast",),
    "happyghast": ("mob/happy_ghast",),
    "piglin": ("mob/piglin",),
    "blaze": ("mob/blaze",),
    "zombifiedpiglin": ("mob/zombified_piglin",),
    "zombiepigman": ("mob/zombified_piglin",),
    "pillager": ("mob/pillager",),
    "irongolem": ("mob/irongolem",),
    "ravager": ("mob/ravager",),
    "camel": ("mob/camel",),
    "bee": ("mob/bee",),
    "enderdragon": ("mob/enderdragon",),
    "warden": ("mob/warden",),
    "parrot": ("mob/parrot",),
    "wolfclassic": ("mob/wolf/classic",),
    "wolfbig": ("mob/wolf/big",),
    "wolfcute": ("mob/wolf/cute",),
    "wolfpuglin": ("mob/wolf/puglin",),
    "wolfangry": ("mob/wolf/angry",),
    "wolfgrumpy": ("mob/wolf/grumpy",),
    "wolfsad": ("mob/wolf/sad",),
    "catroyal": ("mob/cat/royal",),
}

MISC_FILE_PATHS = {
    "hit1": "damage/hit1",
    "hit2": "damage/hit2",
    "hit3": "damage/hit3",
    "burp": "random/burp",
    "levelup": "random/levelup",
    "eat1": "random/eat1",
    "eat2": "random/eat2",
    "eat3": "random/eat3",
    "drink": "random/drink",
    "click": "random/click_stereo",
    "explode1": "random/explode1",
    "explode2": "random/explode2",
    "explode3": "random/explode3",
    "explode4": "random/explode4",
    "trigger": "portal/trigger",
    "break1": "block/honeyblock/break1",
    "break2": "block/honeyblock/break2",
    "break3": "block/honeyblock/break3",
    "break4": "block/honeyblock/break4",
    "break5": "block/honeyblock/break5",
    "harp2": "note/harp2",
}

# Input recording names that intentionally differ from their vanilla asset stems.
STEM_ALIASES = {
    "witch": {
        "idle": "ambient",
    },
    "creeper": {
        "fuse": "random/fuse",
    },
    "blaze": {
        "fire": "fire/fire",
    },
    "drowned": {
        "wateridle": "water/idle",
        "waterhurt": "water/hurt",
        "waterdeath": "water/death",
    },
    "wanderingtrader": {
        "trade": "haggle",
        "accept": "yes",
        "deny": "no",
    },
    "enderdragon": {
        "idle": "growl",
        "flap": "wings",
        "hurt": "hit",
        "death": "end",
        "fireball": "mob/ghast/fireball",
    },
    "catroyal": {
        "royalmeow": "ambient",
        "royalpurr": "purr",
        "royalhiss": "hiss",
        "royalhurt": "hurt",
        "royaldeath": "death",
    },
    "misc": {
        "click": "random/click_stereo",
    },
}

WOLF_VARIANTS = {"classic", "big", "cute", "puglin", "angry", "grumpy", "sad"}


@dataclass(frozen=True)
class Recording:
    category: str
    name: str
    path: Path
    asset_paths: tuple[str, ...]


@dataclass
class PlannedAssignment:
    source: Path
    is_explicit: bool
    allowed_sources: set[Path]


@dataclass(frozen=True)
class CustomEventSpec:
    category: str
    input_prefixes: tuple[str, ...]
    output_prefix: str
    fallback_categories: tuple[str, ...] = ()


CUSTOM_EVENT_SPECS = {
    "entity.spider.hurt": CustomEventSpec("spider", ("hurt",), "custom/spider/hurt"),
    "entity.pig.hurt": CustomEventSpec("pig", ("hurt",), "custom/pig/hurt"),
    "entity.cow.death": CustomEventSpec("cow", ("death",), "custom/cow/death"),
    "entity.sheep.hurt": CustomEventSpec("sheep", ("hurt",), "custom/sheep/hurt"),
    "entity.sheep.death": CustomEventSpec("sheep", ("death",), "custom/sheep/death"),
    "entity.chicken.death": CustomEventSpec(
        "chicken", ("death",), "custom/chicken/death"
    ),
    "entity.cat.death": CustomEventSpec("cat", ("death",), "custom/cat/death"),
    "entity.cat_royal.purreow": CustomEventSpec(
        "catroyal", ("royalpurreow",), "custom/cat_royal/purreow"
    ),
    "entity.cat_royal.purr": CustomEventSpec(
        "catroyal", ("royalpurr",), "custom/cat_royal/purr", ("cat",)
    ),
    "entity.cat_royal.hiss": CustomEventSpec(
        "catroyal", ("royalhiss",), "custom/cat_royal/hiss", ("cat",)
    ),
    "entity.ender_dragon.growl": CustomEventSpec(
        "enderdragon", ("growl",), "custom/ender_dragon/growl"
    ),
}


def normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def category_for_path(source: Path, source_root: Path) -> str:
    relative = source.relative_to(source_root)
    if len(relative.parts) < 2:
        raise ValueError(f"recordings must be inside a category folder: {source}")

    folders = [normalize_name(part) for part in relative.parts[:-1]]
    if "royal" in folders and "cat" in folders:
        return "catroyal"
    for folder in folders:
        if folder in {"misc", "random", "player", "playerandrandomotherstuff"}:
            return "misc"
        if folder in {"happyghast", "happyghastplusbaby"}:
            return "happyghast"
        if folder in CATEGORY_PREFIXES:
            return folder
        if folder == "wolf":
            continue
        if folder in WOLF_VARIANTS and "wolf" in folders:
            return f"wolf{folder}"
    joined = "".join(folders)
    if joined in CATEGORY_PREFIXES:
        return joined
    if len(folders) == 1 and folders[0] == "wolf":
        return "wolfclassic"
    raise ValueError(f"unrecognized sound category folder: {relative.parts[0]}")


def discover_assets_dir() -> Path:
    for candidate in DEFAULT_ASSETS_DIRS:
        if (candidate / "indexes").is_dir() and (candidate / "objects").is_dir():
            return candidate
    raise ValueError(
        "Minecraft assets were not found; pass --assets-dir pointing to "
        "the .minecraft/assets directory"
    )


def discover_asset_index(assets_dir: Path) -> Path:
    indexes = assets_dir / "indexes"
    candidates = sorted(
        indexes.glob("*.json"),
        key=lambda item: int(item.stem) if item.stem.isdigit() else -1,
        reverse=True,
    )
    for candidate in candidates:
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if "minecraft/sounds.json" in data.get("objects", {}):
            return candidate
    raise ValueError(f"no usable Minecraft asset index found in {indexes}")


class MinecraftAssets:
    def __init__(self, assets_dir: Path, index_path: Path):
        self.assets_dir = assets_dir
        self.index_path = index_path
        try:
            index_data = json.loads(index_path.read_text(encoding="utf-8"))
            self.objects: dict[str, dict[str, object]] = index_data["objects"]
        except (OSError, KeyError, json.JSONDecodeError) as error:
            raise ValueError(f"cannot read Minecraft asset index {index_path}: {error}") from error
        if "minecraft/sounds.json" not in self.objects:
            raise ValueError(f"{index_path} does not contain minecraft/sounds.json")
        try:
            self.sound_events = json.loads(
                self.object_path("minecraft/sounds.json").read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"cannot read vanilla sounds.json: {error}") from error

    def object_path(self, logical_path: str) -> Path:
        info = self.objects.get(logical_path)
        if info is None:
            raise ValueError(f"asset is not listed in {self.index_path.name}: {logical_path}")
        digest = str(info["hash"])
        return self.assets_dir / "objects" / digest[:2] / digest

    def sound_asset_paths(self) -> set[str]:
        prefix = "minecraft/sounds/"
        return {
            key[len(prefix):-4]
            for key in self.objects
            if key.startswith(prefix) and key.endswith(".ogg")
        }

    def event_slots(self, event: str, seen: frozenset[str] = frozenset()) -> list[str]:
        if event in seen:
            raise ValueError(f"cyclic sound-event reference in sounds.json: {event}")
        definition = self.sound_events.get(event)
        if not isinstance(definition, dict) or not isinstance(definition.get("sounds"), list):
            raise ValueError(f"invalid or missing sound event in sounds.json: {event}")

        slots: list[str] = []
        for sound in definition["sounds"]:
            sound_type = "file"
            if isinstance(sound, str):
                name = sound
            elif isinstance(sound, dict):
                name = sound.get("name")
                sound_type = sound.get("type", "file")
            else:
                raise ValueError(f"invalid sound entry for {event}: {sound!r}")
            if not isinstance(name, str) or not name:
                raise ValueError(f"sound entry has no name for {event}: {sound!r}")

            namespace, separator, asset_name = name.partition(":")
            if separator:
                if namespace != "minecraft":
                    continue
                name = asset_name
            if sound_type == "event":
                slots.extend(self.event_slots(name, seen | {event}))
            elif sound_type == "file":
                path = PurePosixPath(name.removesuffix(".ogg"))
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"unsafe sound asset path in {event}: {name!r}")
                slots.append(path.as_posix())
            else:
                raise ValueError(f"unsupported sound type {sound_type!r} in {event}")
        return list(dict.fromkeys(slots))

    def asset_events(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for event in self.sound_events:
            try:
                slots = self.event_slots(event)
            except ValueError:
                continue
            for slot in slots:
                result.setdefault(slot, []).append(event)
        return result


def target_candidates(category: str, stem: str) -> list[str]:
    name = normalize_name(stem)
    if category == "misc":
        target = MISC_FILE_PATHS.get(name)
        if target:
            return [target]
        return []

    if category in {"horse", "zombiehorse"}:
        prefix_order = (
            ("mob/horse/zombie", "mob/horse")
            if category == "zombiehorse"
            else ("mob/horse", "mob/horse/zombie")
        )
        return list(
            dict.fromkeys(
                f"{prefix}/{name}"
                for prefix in prefix_order
            )
        )

    if category == "catroyal":
        royal_purreow = re.fullmatch(r"royalpurreow([1-3])", name)
        if royal_purreow:
            # Royal purreow uses ambient1, ambient4, and ambient5 in sounds.json.
            slot = {"1": 1, "2": 4, "3": 5}[royal_purreow.group(1)]
            return [f"mob/cat/royal/ambient{slot}"]

    if category in {"happyghast", "happyghastplusbaby"}:
        paths = []
        if re.fullmatch(r"ambient\d+", name):
            paths.append(f"mob/ghastling/ghastling{name.removeprefix('ambient')}")
        elif re.fullmatch(r"hurt\d+", name):
            paths.append(f"mob/ghastling/{name}")
        elif name == "death":
            paths.append("mob/ghastling/death")
        for prefix in CATEGORY_PREFIXES["happyghast"]:
            paths.insert(0, f"{prefix}/{name}")
        return paths

    aliases = STEM_ALIASES.get(category, {})
    candidates = [name]
    target_prefixes = CATEGORY_PREFIXES.get(category)
    if category == "catroyal" and any(
        name.startswith(prefix) for prefix in ("royalpurr", "royalhiss")
    ):
        target_prefixes = ("mob/cat",)
    for alias, replacement in aliases.items():
        if name == alias or re.fullmatch(rf"{re.escape(alias)}\d+", name):
            suffix = name[len(alias):]
            candidates.append(replacement + suffix)

    if not target_prefixes:
        return []

    result: list[str] = []
    for candidate in candidates:
        if candidate.startswith(
            ("mob/", "random/", "damage/", "block/", "note/", "portal/", "fire/")
        ):
            result.append(candidate)
            continue
        for prefix in target_prefixes:
            result.append(f"{prefix}/{candidate}")
    return list(dict.fromkeys(result))


def custom_event_asset(category: str, stem: str) -> tuple[str, str] | None:
    name = normalize_name(stem)
    for event, spec in CUSTOM_EVENT_SPECS.items():
        if category != spec.category:
            continue
        for prefix in spec.input_prefixes:
            match = re.fullmatch(rf"{re.escape(prefix)}(\d*)", name)
            if match:
                slot = int(match.group(1) or "1")
                return event, f"{spec.output_prefix}{slot}"
    return None


def custom_event_for_asset(asset: str) -> str | None:
    for event, spec in CUSTOM_EVENT_SPECS.items():
        if re.fullmatch(rf"{re.escape(spec.output_prefix)}\d+", asset):
            return event
    return None


def match_source_assets(
    source: Path,
    source_root: Path,
    available_assets: set[str],
) -> tuple[str, list[str]]:
    category = category_for_path(source, source_root)
    custom_asset = custom_event_asset(category, source.stem)
    if custom_asset:
        return category, [custom_asset[1]]

    candidates = target_candidates(category, source.stem)
    normalized_assets: dict[str, list[str]] = {}
    for asset in available_assets:
        normalized_assets.setdefault(normalize_name(asset), []).append(asset)
    matches = list(
        dict.fromkeys(
            asset
            for candidate in candidates
            for asset in normalized_assets.get(normalize_name(candidate), [])
        )
    )
    if not matches:
        raise ValueError(
            f"no matching Minecraft sound asset for {source.relative_to(source_root)}"
        )
    return category, matches


def write_sounds_override(
    sounds_json_path: Path,
    custom_event_assets: dict[str, list[str]],
) -> None:
    if sounds_json_path.exists():
        try:
            sounds = json.loads(sounds_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"cannot read existing sound definitions {sounds_json_path}: {error}") from error
        if not isinstance(sounds, dict):
            raise ValueError(f"sound definitions must be a JSON object: {sounds_json_path}")
    else:
        sounds = {}

    for event, asset_paths in custom_event_assets.items():
        sounds[event] = {"replace": True, "sounds": asset_paths}

    sounds_json_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = sounds_json_path.with_name(f".{sounds_json_path.name}.tmp")
    try:
        temporary.write_text(
            json.dumps(sounds, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(sounds_json_path)
    finally:
        temporary.unlink(missing_ok=True)


def merge_assignment(
    assignments: dict[Path, PlannedAssignment],
    destination: Path,
    source: Path,
    is_explicit: bool,
    allowed_sources: set[Path],
) -> None:
    previous = assignments.get(destination)
    if previous is None:
        assignments[destination] = PlannedAssignment(source, is_explicit, set(allowed_sources))
        return
    if previous.source == source:
        previous.is_explicit |= is_explicit
        previous.allowed_sources.update(allowed_sources)
        return
    if is_explicit:
        if previous.is_explicit or source not in previous.allowed_sources:
            raise ValueError(
                f"conflicting recordings map to shared Minecraft asset {destination}: "
                f"{previous.source} and {source}"
            )
        previous.source = source
        previous.is_explicit = True
        previous.allowed_sources.update(allowed_sources)
    elif previous.source in allowed_sources:
        previous.allowed_sources.update(allowed_sources)
    else:
        raise ValueError(
            f"conflicting recordings map to shared Minecraft asset {destination}: "
            f"{previous.source} and {source}"
        )


def measure_loudness(ffmpeg: str, source: Path) -> float:
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostats",
        "-i",
        str(source),
        "-af",
        "loudnorm=I=-23:TP=-1.0:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"could not measure vanilla loudness for {source}: {result.stderr[-1200:]}")
    blocks = re.findall(r"\{\s*\"input_i\".*?\}", result.stderr, re.DOTALL)
    if not blocks:
        raise RuntimeError(f"ffmpeg did not report loudness for {source}")
    try:
        loudness = float(json.loads(blocks[-1])["input_i"])
    except (ValueError, KeyError, json.JSONDecodeError) as error:
        raise RuntimeError(f"invalid loudness measurement for {source}: {error}") from error
    if not -70.0 <= loudness <= -5.0:
        raise RuntimeError(f"vanilla loudness is outside normalizable range for {source}: {loudness}")
    return loudness


def convert(
    ffmpeg: str,
    source: Path,
    destination: Path,
    quality: int,
    target_loudness: float | None,
    overwrite: bool,
) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(
        f".{destination.stem}.{random.SystemRandom().getrandbits(64):016x}.tmp.ogg"
    )
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-n",
        "-i",
        str(source),
        "-vn",
    ]
    if target_loudness is not None:
        command.extend(["-af", f"loudnorm=I={target_loudness:.2f}:TP=-1.0:LRA=11"])
    command.extend(
        ["-c:a", "libvorbis", "-q:a", str(quality), "-ar", "48000", str(temporary)]
    )
    try:
        result = subprocess.run(command, check=False)
        if result.returncode:
            print(f"Conversion failed ({result.returncode}): {source}", file=sys.stderr)
            return False
        if overwrite:
            temporary.replace(destination)
        else:
            try:
                destination.hardlink_to(temporary)
            except FileExistsError:
                print(f"Not overwriting existing file: {destination}", file=sys.stderr)
                return False
            temporary.unlink()
        print(f"Created: {destination}")
        return True
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--assets-dir", type=Path, help="Minecraft .minecraft/assets directory")
    parser.add_argument("--asset-index", type=Path, help="Minecraft assets/indexes/*.json")
    parser.add_argument("--only-category", action="append", default=[], help="limit to category folder(s)")
    parser.add_argument("--only-event", action="append", default=[], help="limit to Minecraft event(s)")
    parser.add_argument("--seed", type=int, help="seed random selection for repeatable slot filling")
    parser.add_argument("--dry-run", action="store_true", help="show planned outputs without converting")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace existing OGG files (default: leave existing files unchanged)",
    )
    parser.add_argument(
        "--no-loudness-match",
        action="store_true",
        help="skip matching output loudness to the corresponding vanilla OGG",
    )
    parser.add_argument(
        "-q",
        "--quality",
        type=int,
        default=5,
        choices=range(0, 11),
        metavar="0-10",
        help="Vorbis quality (default: 5)",
    )
    args = parser.parse_args()

    try:
        if not args.source_dir.is_dir():
            raise ValueError(f"source directory not found: {args.source_dir}")
        assets_dir = args.assets_dir or discover_assets_dir()
        index_path = args.asset_index or discover_asset_index(assets_dir)
        assets = MinecraftAssets(assets_dir, index_path)
        available_assets = assets.sound_asset_paths()
        asset_events = assets.asset_events()
    except ValueError as error:
        parser.error(str(error))

    source_paths = sorted(
        path for path in args.source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not source_paths:
        print(
            f"No supported audio recordings found in {args.source_dir}. "
            "Supported formats: .m4a, .mp3, .wav",
            file=sys.stderr,
        )
        return 1

    category_filter = {
        "happyghast" if normalize_name(item) in {"happyghast", "happyghastplusbaby"}
        else normalize_name(item)
        for item in args.only_category
    }
    event_filter = set(args.only_event)
    failures = 0
    recordings: list[Recording] = []
    for source in source_paths:
        try:
            category, paths = match_source_assets(source, args.source_dir, available_assets)
            if category_filter and category not in category_filter:
                continue
            recordings.append(Recording(category, source.stem, source, tuple(paths)))
        except ValueError as error:
            if not category_filter or any(
                normalize_name(item) in normalize_name(str(source.relative_to(args.source_dir)))
                for item in args.only_category
            ):
                print(f"Skipping {source}: {error}", file=sys.stderr)
                failures += 1

    if not recordings:
        print("No recordings matched Minecraft sound assets.", file=sys.stderr)
        return 1

    chooser: random.Random | random.SystemRandom
    chooser = random.Random(args.seed) if args.seed is not None else random.SystemRandom()
    recordings_by_asset: dict[str, list[Recording]] = {}
    for recording in recordings:
        for asset in recording.asset_paths:
            if recording not in recordings_by_asset.setdefault(asset, []):
                recordings_by_asset[asset].append(recording)

    for asset, candidates in recordings_by_asset.items():
        if asset.startswith("mob/horse/zombie/"):
            zombiehorse_recordings = [
                recording
                for recording in candidates
                if recording.category == "zombiehorse"
            ]
            if zombiehorse_recordings:
                recordings_by_asset[asset] = zombiehorse_recordings

    custom_event_assets: dict[str, list[str]] = {}
    custom_event_sources: dict[str, dict[str, list[Recording]]] = {}
    custom_event_explicit_sources: dict[str, dict[str, list[Recording]]] = {}
    custom_event_vanilla_slots: dict[str, list[str]] = {}
    for event, spec in CUSTOM_EVENT_SPECS.items():
        if event_filter and event not in event_filter:
            continue
        vanilla_slots = assets.event_slots(event)
        custom_event_vanilla_slots[event] = vanilla_slots
        explicit_assets = [
            asset
            for asset in recordings_by_asset
            if custom_event_for_asset(asset) == event
        ]
        explicit_sources = {
            asset: recordings_by_asset[asset] for asset in explicit_assets
        }
        for asset, candidates in list(explicit_sources.items()):
            slot_number = int(re.search(r"\d+$", asset).group())
            if slot_number < 1 or slot_number > len(vanilla_slots):
                for recording in candidates:
                    print(
                        f"Skipping out-of-range custom sound slot {recording.path}: "
                        f"{event} has {len(vanilla_slots)} vanilla slot(s), "
                        f"but this recording requests slot {slot_number}.",
                        file=sys.stderr,
                    )
                    failures += 1
                recordings_by_asset.pop(asset, None)
                del explicit_sources[asset]
        fallback_categories = (spec.category, *spec.fallback_categories)
        fallback_by_slot = {
            asset: [
                recording
                for recording in recordings_by_asset.get(asset, [])
                if recording.category in fallback_categories
            ]
            for asset in vanilla_slots
        }
        fallback_sources = list(
            dict.fromkeys(
                recording
                for candidates in fallback_by_slot.values()
                for recording in candidates
            )
        )
        if not explicit_sources and not fallback_sources:
            continue
        slot_count = len(vanilla_slots)
        custom_slots = [
            f"{spec.output_prefix}{slot}" for slot in range(1, slot_count + 1)
        ]
        custom_event_assets[event] = custom_slots
        explicit_pool = list(
            dict.fromkeys(
                recording
                for candidates in explicit_sources.values()
                for recording in candidates
            )
        )
        custom_event_explicit_sources[event] = {
            slot: explicit_sources.get(slot, []) for slot in custom_slots
        }
        custom_event_sources[event] = {}
        for index, slot in enumerate(custom_slots):
            slot_explicit_sources = custom_event_explicit_sources[event][slot]
            if slot_explicit_sources:
                custom_event_sources[event][slot] = slot_explicit_sources
                continue
            slot_fallback_sources = fallback_by_slot[vanilla_slots[index]]
            if not slot_fallback_sources:
                slot_fallback_sources = fallback_sources
            custom_event_sources[event][slot] = list(
                dict.fromkeys([*explicit_pool, *slot_fallback_sources])
            )

    assignments: dict[Path, PlannedAssignment] = {}
    conflicted_destinations: set[Path] = set()
    seen_events: set[str] = set()
    for recording in recordings:
        for matched_asset in recording.asset_paths:
            matched_events = list(asset_events.get(matched_asset, []))
            custom_event = custom_event_for_asset(matched_asset)
            if custom_event:
                matched_events.append(custom_event)
            for event, vanilla_slots in custom_event_vanilla_slots.items():
                spec = CUSTOM_EVENT_SPECS[event]
                if (
                    event in custom_event_assets
                    and recording.category in (spec.category, *spec.fallback_categories)
                    and matched_asset in vanilla_slots
                ):
                    matched_events.append(event)
            for event in matched_events:
                if event_filter and event not in event_filter:
                    continue
                if event in CUSTOM_EVENT_SPECS and (
                    event not in custom_event_assets
                    or (
                        custom_event != event
                        and not (
                            recording.category
                            in (
                                CUSTOM_EVENT_SPECS[event].category,
                                *CUSTOM_EVENT_SPECS[event].fallback_categories,
                            )
                            and matched_asset in custom_event_vanilla_slots[event]
                        )
                    )
                ):
                    continue
                if event in seen_events:
                    continue
                if event in custom_event_assets:
                    slots = custom_event_assets[event]
                    source_by_slot = custom_event_sources[event]
                    event_recordings = list(
                        dict.fromkeys(
                            candidate
                            for candidates in source_by_slot.values()
                            for candidate in candidates
                        )
                    )
                    explicit_by_asset = {
                        slot: (
                            custom_event_explicit_sources[event][slot][0]
                            if custom_event_explicit_sources[event][slot]
                            else None
                        )
                        for slot in slots
                    }
                else:
                    slots = assets.event_slots(event)
                    event_recordings = []
                    for slot in slots:
                        for candidate in recordings_by_asset.get(slot, []):
                            if candidate not in event_recordings:
                                event_recordings.append(candidate)
                    explicit_by_asset = {
                        asset: next(
                            (candidate for candidate in recordings_by_asset.get(asset, [])
                             if candidate in event_recordings),
                            None,
                        )
                        for asset in slots
                    }
                if not event_recordings:
                    continue
                allowed_sources = {item.path for item in event_recordings}
                for slot in slots:
                    explicit_source = explicit_by_asset[slot]
                    slot_candidates = (
                        source_by_slot[slot]
                        if event in custom_event_assets
                        else event_recordings
                    )
                    if explicit_source:
                        source = explicit_source.path
                    else:
                        source = chooser.choice(slot_candidates).path
                    destination = args.output_dir / f"{slot}.ogg"
                    sources_to_assign = [source]
                    if (
                        event in custom_event_assets
                        and custom_event_explicit_sources[event][slot]
                    ):
                        sources_to_assign = [
                            candidate.path
                            for candidate in custom_event_explicit_sources[event][slot]
                        ]
                    for source_path in sources_to_assign:
                        if destination in conflicted_destinations:
                            continue
                        try:
                            merge_assignment(
                                assignments,
                                destination,
                                source_path,
                                explicit_source is not None,
                                allowed_sources,
                            )
                        except ValueError as error:
                            print(f"Assignment conflict: {error}", file=sys.stderr)
                            assignments.pop(destination, None)
                            conflicted_destinations.add(destination)
                            failures += 1
                seen_events.add(event)

    if event_filter:
        missing_events = event_filter - seen_events
        for event in sorted(missing_events):
            print(f"No input recordings mapped to requested event: {event}", file=sys.stderr)
            failures += 1
    if not assignments:
        print("No output files could be planned.", file=sys.stderr)
        return 1

    print(f"Planned {len(assignments)} OGG files from {len(recordings)} matching recordings.")
    if args.dry_run:
        for destination, assignment in sorted(assignments.items()):
            print(f"{assignment.source} -> {destination}")
        if custom_event_assets:
            print(
                f"Would update {args.output_dir.parent / 'sounds.json'} with "
                f"{', '.join(sorted(custom_event_assets))}."
            )
        return 1 if failures else 0

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        parser.error("ffmpeg was not found; install ffmpeg and ensure it is on PATH")
    encoder_check = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"], check=False, capture_output=True, text=True
    )
    if encoder_check.returncode or "libvorbis" not in encoder_check.stdout:
        parser.error("the ffmpeg installation must include the libvorbis encoder")

    loudness_cache: dict[Path, float] = {}
    converted = 0
    converted_destinations: set[Path] = set()
    for destination, assignment in sorted(assignments.items()):
        if destination.exists() and not args.overwrite:
            print(f"Not overwriting existing file: {destination}", file=sys.stderr)
            failures += 1
            continue
        target_loudness: float | None = None
        if not args.no_loudness_match:
            try:
                asset_name = destination.relative_to(args.output_dir).with_suffix("").as_posix()
                custom_event = custom_event_for_asset(asset_name)
                if custom_event:
                    vanilla_slots = assets.event_slots(custom_event)
                    slot_match = re.search(r"(\d+)$", asset_name)
                    slot_number = int(slot_match.group(1))
                    if slot_number < 1 or slot_number > len(vanilla_slots):
                        raise ValueError(
                            f"custom sound slot {asset_name} is outside the "
                            f"{len(vanilla_slots)} vanilla slot(s) for {custom_event}"
                        )
                    slot_index = slot_number - 1
                    asset_name = vanilla_slots[slot_index]
                reference = assets.object_path(f"minecraft/sounds/{asset_name}.ogg")
                if not reference.is_file():
                    raise ValueError(
                        f"vanilla reference sound is not downloaded: {reference}; "
                        "use --no-loudness-match to convert without matching"
                    )
                if reference not in loudness_cache:
                    loudness_cache[reference] = measure_loudness(ffmpeg, reference)
                target_loudness = loudness_cache[reference]
            except (ValueError, RuntimeError) as error:
                print(f"Could not match loudness for {destination}: {error}", file=sys.stderr)
                failures += 1
                continue
        if convert(
            ffmpeg,
            assignment.source,
            destination,
            args.quality,
            target_loudness,
            args.overwrite,
        ):
            converted += 1
            converted_destinations.add(destination)
        else:
            failures += 1
    generated_custom_events = {
        event: [
            asset
            for asset in asset_paths
            if args.output_dir.joinpath(*asset.split("/")).with_suffix(".ogg")
            in converted_destinations
            or args.output_dir.joinpath(*asset.split("/")).with_suffix(".ogg").is_file()
        ]
        for event, asset_paths in custom_event_assets.items()
    }
    generated_custom_events = {
        event: asset_paths for event, asset_paths in generated_custom_events.items() if asset_paths
    }
    if generated_custom_events:
        try:
            write_sounds_override(args.output_dir.parent / "sounds.json", generated_custom_events)
            print(f"Updated sound event definitions: {', '.join(sorted(generated_custom_events))}")
        except ValueError as error:
            print(f"Could not update sound event definitions: {error}", file=sys.stderr)
            failures += 1
    print(f"Converted {converted} of {len(assignments)} planned sounds.")
    if failures:
        print(f"Completed with {failures} missing, conflicting, or failed items.", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
