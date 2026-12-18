#!/usr/bin/env python3
"""Local index of the textures on Poly Haven (https://polyhaven.com/textures).

Stores facts about each texture, not the images. Python stdlib only.

  polyhaven.py refresh                         re-fetch the list from Poly Haven
  polyhaven.py search oak veneer               search the index and your notes
  polyhaven.py show white_oak_veneer           everything known about one texture
  polyhaven.py note white_oak_veneer --shop "..." --description "..." --tags a,b
  polyhaven.py categories                      list categories with counts

The index (textures/polyhaven/index.json) is generated. Your notes live in
textures/polyhaven/notes.json, which refresh never writes to.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "textures", "polyhaven")
INDEX_PATH = os.path.join(DATA_DIR, "index.json")
NOTES_PATH = os.path.join(DATA_DIR, "notes.json")

SOURCE_URL = "https://api.polyhaven.com/assets?type=textures"
PAGE_URL = "https://polyhaven.com/a/{id}"
FILES_URL = "https://api.polyhaven.com/files/{id}"
# Poly Haven's API terms require a User-Agent that names the software.
USER_AGENT = "texture-index/1.0"
MM_PER_INCH = 25.4

NOTES_COMMENT = ("Your own notes on Poly Haven textures, by texture id. Never changed by a refresh. "
                 "Each entry may have description, shopMaterial and tags. "
                 "Edit here or with: tools/polyhaven.py note <id>")


class PolyHavenError(Exception):
    """A problem to show the user as one plain message."""


# ---------- files ----------

def write_atomic(path, text):
    """Write beside the target and swap it in, so a failure leaves the old file whole."""
    tmp = None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp",
                                   dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as e:
        raise PolyHavenError(f"Could not write {path}: {e}. The old file is unchanged.")
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:  # -sig: Notepad may add a BOM
            return json.load(f)
    except (OSError, ValueError) as e:
        raise PolyHavenError(f"Could not read {path}: {e}")


def load_index():
    if not os.path.exists(INDEX_PATH):
        raise PolyHavenError("There is no index yet. Run the refresh command first.")
    index = read_json(INDEX_PATH)
    if not isinstance(index, dict) or not isinstance(index.get("assets"), dict):
        raise PolyHavenError(f"{INDEX_PATH} is damaged. Run the refresh command to rebuild it.")
    return index


def load_notes():
    if not os.path.exists(NOTES_PATH):
        return {}
    data = read_json(NOTES_PATH)
    notes = data.get("notes") if isinstance(data, dict) else None
    if not isinstance(notes, dict):
        raise PolyHavenError(f'{NOTES_PATH} needs a "notes" object at the top level.')
    for asset_id, note in notes.items():
        ok = (isinstance(note, dict)
              and all(isinstance(note.get(k, ""), str) for k in ("description", "shopMaterial"))
              and isinstance(note.get("tags", []), list)
              and all(isinstance(t, str) for t in note.get("tags", [])))
        if not ok:
            raise PolyHavenError(f'The note for "{asset_id}" in {NOTES_PATH} is not valid: description and '
                                 "shopMaterial must be text, and tags must be a list of text.")
    return notes


def save_notes(notes):
    data = {"_comment": NOTES_COMMENT, "notes": dict(sorted(notes.items()))}
    write_atomic(NOTES_PATH, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def format_index(index):
    """JSON with one field per line and lists kept inline: short, and clear in git diffs."""
    def enc(value):
        return json.dumps(value, ensure_ascii=False)
    lines = [f"  {enc(k)}: {enc(v)}," for k, v in index.items() if k != "assets"]
    blocks = []
    for asset_id, asset in index["assets"].items():
        fields = ",\n".join(f"      {enc(k)}: {enc(v)}" for k, v in asset.items())
        blocks.append(f"    {enc(asset_id)}: {{\n{fields}\n    }}")
    return "{\n" + "\n".join(lines) + '\n  "assets": {\n' + ",\n".join(blocks) + "\n  }\n}\n"


# ---------- refresh ----------

def fetch_listing():
    req = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise PolyHavenError(f"Poly Haven answered with an error ({e.code} {e.reason}). The old index is unchanged.")
    except (OSError, ValueError) as e:
        raise PolyHavenError(f"Could not get the list from Poly Haven: {e}. The old index is unchanged.")


def tidy(n):
    """The API has float noise (99.99999); round it, and show whole numbers as whole."""
    n = round(float(n), 2)
    return int(n) if n == int(n) else n


def build_asset(asset_id, raw):
    mm = raw["dimensions"]
    return {
        "name": raw["name"],
        "category": raw["category"],
        "categories": sorted(raw["categories"]),
        "tags": raw["tags"],
        "description": raw.get("description") or "",
        "attributes": raw.get("attributes") or {},
        "authors": sorted(raw["authors"]),
        "dimensionsMm": [tidy(v) for v in mm],
        "repeatInches": [tidy(v / MM_PER_INCH) for v in mm],
        "maxResolution": raw["max_resolution"],
        "thumbnail": raw["thumbnail_url"],
        "page": PAGE_URL.format(id=asset_id),
    }


def build_index(listing):
    if not isinstance(listing, dict) or not listing:
        raise PolyHavenError("Poly Haven returned an empty or unexpected list. The old index is unchanged.")
    assets = {}
    for asset_id in sorted(listing):
        try:
            assets[asset_id] = build_asset(asset_id, listing[asset_id])
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise PolyHavenError(f'Poly Haven\'s data for "{asset_id}" is not in the expected form '
                                 f"({type(e).__name__}: {e}). The old index is unchanged.")
    return {
        "_comment": "Generated by tools/polyhaven.py refresh. Do not edit: put your own notes in notes.json.",
        "source": SOURCE_URL,
        "credit": "Powered by Poly Haven (https://polyhaven.com)",
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "licence": "The texture files are CC0 1.0 (https://polyhaven.com/license)",
        "apiTerms": "https://github.com/Poly-Haven/Public-API/blob/master/ToS.md",
        "filesLookup": FILES_URL,
        "units": "dimensionsMm is the real size in millimetres, from the API. repeatInches is the same in inches.",
        "count": len(assets),
        "assets": assets,
    }


def print_ids(label, ids, assets):
    print(f"{label}: {len(ids)}")
    for asset_id in ids[:40]:
        print(f"  {asset_id}  ({assets[asset_id].get('name', '')})")
    if len(ids) > 40:
        print(f"  ... and {len(ids) - 40} more")


def cmd_refresh(args):
    old = None
    if os.path.exists(INDEX_PATH):
        try:
            old = load_index()["assets"]
        except PolyHavenError as e:
            print(f"Note: {e} Rebuilding it now.", file=sys.stderr)
    index = build_index(fetch_listing())
    new = index["assets"]
    if old and len(new) < len(old) / 2 and not args.force:
        raise PolyHavenError(f"Poly Haven returned only {len(new)} textures, but the index has {len(old)}. "
                             "That looks like a fault, so the old index is unchanged. "
                             "Use refresh --force to accept it.")
    write_atomic(INDEX_PATH, format_index(index))
    print(f"Saved {index['count']} textures to {INDEX_PATH}")
    if old is not None:
        print_ids("Added", sorted(set(new) - set(old)), new)
        print_ids("Removed", sorted(set(old) - set(new)), old)
        print(f"Changed: {sum(1 for i in new if i in old and new[i] != old[i])}")
    # The index is already saved, so a problem in the notes is only a warning here.
    try:
        orphans = sorted(set(load_notes()) - set(new))
        if orphans:
            print("Your notes mention textures that are no longer listed (notes kept): " + ", ".join(orphans))
    except PolyHavenError as e:
        print(f"Warning: {e}", file=sys.stderr)


# ---------- search ----------

def words_of(text):
    return re.findall(r"[^\W_]+", text.lower())


def stem(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def has_word(term, words):
    """True if any word starts with the term, so "tile" finds "tiles" but "oak" does not find "soaked"."""
    return any(w.startswith(term) for w in words)


def slug_path(path):
    return "/".join("-".join(words_of(part)) for part in path.split("/"))


def category_filter(query, assets):
    """Ids in a category. A full path ("wood", "Wood/Veneer") wins; otherwise match words in any category."""
    slug = slug_path(query.strip("/ "))
    exact = {i for i, a in assets.items() if (slug_path(a["category"]) + "/").startswith(slug + "/")}
    if exact:
        return exact
    terms = [stem(w) for w in words_of(query)]
    found = set()
    for asset_id, a in assets.items():
        for label in [a["category"], *a["categories"]]:
            words = words_of(label)
            if terms and all(has_word(t, words) for t in terms):
                found.add(asset_id)
                break
    if not found:
        raise PolyHavenError(f'No category matches "{query}". Run the categories command to see them.')
    return found


def score(terms, asset_id, asset, note):
    """0 if any term is missing; otherwise higher for matches in stronger fields."""
    fields = [
        (8, words_of(" ".join([note.get("shopMaterial", ""), note.get("description", ""), *note.get("tags", [])]))),
        (6, words_of(asset_id + " " + asset["name"])),
        (4, words_of(asset["category"] + " " + " ".join(asset["categories"]))),
        (3, words_of(" ".join(asset["tags"]))),
        (1, words_of(asset["description"] + " " + json.dumps(asset["attributes"]) + " " + " ".join(asset["authors"]))),
    ]
    total = 0
    for term in terms:
        points = sum(weight for weight, words in fields if has_word(term, words))
        if not points:
            return 0
        total += points
    return total


def size_text(asset):
    return " x ".join(f"{v:g}" for v in asset["repeatInches"]) + " in"


def cmd_search(args):
    terms = [stem(w) for w in words_of(" ".join(args.words))]
    if not terms and args.category is None and args.shop is None:
        raise PolyHavenError("Give at least one word to search for, or use --category or --shop.")
    assets, notes = load_index()["assets"], load_notes()
    allowed = category_filter(args.category, assets) if args.category is not None else None
    shop_terms = [stem(w) for w in words_of(args.shop or "")]
    hits = []
    for asset_id, asset in assets.items():
        note = notes.get(asset_id, {})
        if allowed is not None and asset_id not in allowed:
            continue
        if args.shop is not None:
            shop_words = words_of(note.get("shopMaterial", ""))
            if not shop_words or not all(has_word(t, shop_words) for t in shop_terms):
                continue
        points = score(terms, asset_id, asset, note) if terms else 1
        if points:
            hits.append((-points, asset_id))
    hits.sort()
    shown = hits[:args.limit]
    for _, asset_id in shown:
        asset, note = assets[asset_id], notes.get(asset_id, {})
        print(f"{asset_id}  |  {asset['name']}  |  {asset['category']}  |  {size_text(asset)}")
        if note.get("shopMaterial"):
            print(f"    shop material: {note['shopMaterial']}")
        if note.get("description"):
            print(f"    your note: {note['description']}")
    if not hits:
        print("No textures match.")
    else:
        more = f", showing {len(shown)} (use --limit to see more)" if len(shown) < len(hits) else ""
        print(f"\n{len(hits)} found{more}. Powered by Poly Haven.")


# ---------- show / note / categories ----------

def print_note(note):
    if not note:
        print("Your notes:    (none)")
        return
    print("Your notes:")
    print(f"  Shop material: {note.get('shopMaterial') or '-'}")
    print(f"  Description:   {note.get('description') or '-'}")
    print(f"  Tags:          {', '.join(note.get('tags', [])) or '-'}")


def require_known(asset_id, assets):
    if asset_id in assets:
        return
    terms = [stem(w) for w in words_of(asset_id)]
    near = [i for i in assets if terms and all(has_word(t, words_of(i)) for t in terms)][:5]
    hint = f" Did you mean: {', '.join(near)}?" if near else " Use the search command to find the id."
    raise PolyHavenError(f'"{asset_id}" is not a texture in the index.{hint}')


def cmd_show(args):
    index, notes = load_index(), load_notes()
    assets = index["assets"]
    if args.id not in assets and args.id in notes:
        print(f"{args.id} is no longer in the Poly Haven index, but you have a note for it.")
        print_note(notes[args.id])
        return
    require_known(args.id, assets)
    a = assets[args.id]
    attributes = "; ".join(f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in a["attributes"].items())
    print(f"{a['name']}  ({args.id})")
    print(f"Category:      {a['category']}")
    print(f"Also under:    {', '.join(a['categories'])}")
    print(f"Tags:          {', '.join(a['tags'])}")
    print(f"Description:   {a['description'] or '-'}")
    print(f"Attributes:    {attributes or '-'}")
    print(f"Real size:     {size_text(a)}  ({' x '.join(f'{v:g}' for v in a['dimensionsMm'])} mm)")
    print(f"repeatInches:  {json.dumps(a['repeatInches'])}")
    print(f"Max size:      {' x '.join(str(v) for v in a['maxResolution'])} pixels")
    print(f"Authors:       {', '.join(a['authors'])}")
    print(f"Page:          {a['page']}")
    print(f"Thumbnail:     {a['thumbnail']}")
    print(f"Files lookup:  {index['filesLookup'].replace('{id}', args.id)}")
    print_note(notes.get(args.id))
    print("Powered by Poly Haven. Texture files are CC0.")


def cmd_note(args):
    notes = load_notes()
    given = [v for v in (args.shop, args.description, args.tags) if v is not None]
    if args.clear:
        if given:
            raise PolyHavenError("Use --clear on its own. It removes the whole note.")
        if args.id not in notes:  # a note for a delisted texture can still be cleared
            require_known(args.id, load_index()["assets"])
            print(f"{args.id} has no note to clear.")
            return
        del notes[args.id]
        save_notes(notes)
        print(f"Cleared the note for {args.id}.")
        return
    require_known(args.id, load_index()["assets"])
    if not given:
        print_note(notes.get(args.id))
        return
    note = dict(notes.get(args.id, {}))
    if args.shop is not None:
        note["shopMaterial"] = args.shop.strip()
    if args.description is not None:
        note["description"] = args.description.strip()
    if args.tags is not None:
        note["tags"] = list(dict.fromkeys(t.strip() for t in args.tags.split(",") if t.strip()))
    note = {k: v for k, v in note.items() if v}  # an empty value removes that field
    if note:
        notes[args.id] = note
    else:
        notes.pop(args.id, None)
    save_notes(notes)
    print(f"Saved the note for {args.id}.")
    print_note(note)


def cmd_categories(args):
    assets = load_index()["assets"].values()
    tops, paths, labels = Counter(), Counter(), Counter()
    for a in assets:
        parts = a["category"].split("/")
        tops[parts[0]] += 1
        if len(parts) > 1:
            paths["/".join(parts[:2])] += 1
        labels.update(a["categories"])
    print("Main categories (each texture is in one):")
    for top in sorted(tops):
        print(f"{tops[top]:5}  {top}")
        for path in sorted(p for p in paths if p.startswith(top + "/")):
            print(f"{paths[path]:9}  {path}")
    print("\nOlder category labels (a texture can have several):")
    for label, n in sorted(labels.items()):
        print(f"{n:5}  {label}")


# ---------- command line ----------

def positive_int(text):
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError("must be a whole number of 1 or more")
    return int(text)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Local index of Poly Haven textures (facts only, no images).")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("refresh", help="re-fetch the list from Poly Haven; your notes are not touched")
    p.add_argument("--force", action="store_true", help="accept a list less than half the size of the old one")
    p.set_defaults(run=cmd_refresh)

    p = sub.add_parser("search", help="search the index and your notes")
    p.add_argument("words", nargs="*", help="all words must match")
    p.add_argument("--category", help='for example wood, "Wood/Veneer", tiles')
    p.add_argument("--shop", nargs="?", const="", metavar="TEXT",
                   help="only textures with a shop material (containing TEXT, if given)")
    p.add_argument("--limit", type=positive_int, default=25, help="how many to show (default 25)")
    p.set_defaults(run=cmd_search)

    p = sub.add_parser("show", help="show everything about one texture")
    p.add_argument("id")
    p.set_defaults(run=cmd_show)

    p = sub.add_parser("note", help="add, change or clear your note on a texture")
    p.add_argument("id")
    p.add_argument("--shop", metavar="TEXT", help="the shop material it matches")
    p.add_argument("--description", metavar="TEXT", help="your description")
    p.add_argument("--tags", metavar="A,B", help="your tags, separated by commas (replaces the old ones)")
    p.add_argument("--clear", action="store_true", help="remove the whole note")
    p.set_defaults(run=cmd_note)

    p = sub.add_parser("categories", help="list the categories with counts")
    p.set_defaults(run=cmd_categories)

    args = parser.parse_args()
    try:
        args.run(args)
    except PolyHavenError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
