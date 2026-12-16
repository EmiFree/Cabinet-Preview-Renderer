# Poly Haven texture index

A local, searchable list of every texture on [Poly Haven](https://polyhaven.com/textures). It holds facts about each texture (name, category, real size, links), not the images.

- `index.json`: the list from Poly Haven. Generated, so don't edit it.
- `notes.json`: your own notes, such as which shop material a texture matches. A refresh never changes it.

## Commands

Run these in PowerShell from the main project folder:

```
runtime\python-win-amd64\python.exe tools\polyhaven.py search oak veneer
runtime\python-win-amd64\python.exe tools\polyhaven.py search marble --category stone --limit 10
runtime\python-win-amd64\python.exe tools\polyhaven.py show white_oak_veneer
runtime\python-win-amd64\python.exe tools\polyhaven.py categories
runtime\python-win-amd64\python.exe tools\polyhaven.py refresh
```

Add a note (put your own material name in place of the example text):

```
runtime\python-win-amd64\python.exe tools\polyhaven.py note white_oak_veneer --shop "Your material name" --description "Your description" --tags door,panel
```

- Each option replaces only its own part of the note. `--tags` replaces all the old tags.
- `note white_oak_veneer` shows the note. Add `--clear` to remove it.
- `search --shop` lists every texture that has a shop material. `search --shop oak` lists those whose shop material contains "oak".
- A search finds textures that match all of your words, in the index and in your notes.

## Sizes

`repeatInches` is the real width and height that one copy of the image covers, in inches. It has the same meaning as `repeatInches` in `textures/registry.json`.

## Using a texture

The index does not download images. Open the `page` link to download one, or look up its files at `https://api.polyhaven.com/files/<id>`.

## Licence

- The texture files are CC0: free for any use, including commercial, with no credit needed. See https://polyhaven.com/license.
- The list comes from Poly Haven's API, which is free for commercial use. If this tool or its results are shown to other people, its terms ask for a visible credit such as "Powered by Poly Haven". See https://github.com/Poly-Haven/Public-API/blob/master/ToS.md.
- CC0 covers the texture files. It may not cover the descriptions and thumbnail pictures.
