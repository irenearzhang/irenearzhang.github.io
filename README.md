# Irene’s website

Edit `data/`, not the generated HTML at the top level. The site uses static HTML, CSS and a small local script for the theme and word label. Builds need Python 3.9+ and no packages. They never fetch, commit, push or publish anything.

## Common updates

Run from the site folder. These examples only preview changes. **Remove `--dry-run`** to save the entry and rebuild the affected page.

```sh
python3 build.py --dry-run word '唔該' 'm4 goi1' 'please; thank you; excuse me' Cantonese
python3 build.py --dry-run word 'hujan' '' 'rain' Indonesian
python3 build.py --dry-run book 'Ministry of Moral Panic' 'Amanda Lee Koe' --recommend
python3 build.py --dry-run article 2026-12-01 'Article title' 'https://example.org/article'
python3 build.py --dry-run link press 2026-12 'Headline' 'https://example.org/story' --outlet 'Publication'
```

- **Word:** word, pronunciation (use `''` if omitted), meaning, then `Cantonese` or `Indonesian`. Uses the computer’s local date.
- **Book:** adds a title to the top of Read. If the title and author match Reading now, it moves that entry to Read. Repeating the command won’t duplicate it. `--recommend` adds the ribbon. To remove a ribbon, remove `recommended` in `data/books.json`.
- **Article:** date (`YYYY-MM-DD`), title, full HTTPS link. Defaults to ChinaTalk. Add `--outlet 'Other publication'` or repeat `--coauthor 'Name'` as needed. Use this instead of the legacy `workday portfolio add`, which edits the old HTML and can push it.
- **Link:** choose `press`, `podcasts` or `policy`, then month (`YYYY-MM`), title, link and `--outlet`. To add an interview guest by name, edit the intro in `data/elsewhere.json` instead.
- **Goodreads:** no export needed. Check the Read shelf in Dia and use `book` for missing titles. Keep Reading now curated by hand. Leave reviews, ratings, reading dates and private notes out of the site.

## Editing by hand

| Change | Edit |
| --- | --- |
| About letter | `data/letter.html` — one `<p>` per paragraph. |
| Favourites and archive | `data/writing.json` — give a favourite a unique positive `favorite` number and a `note`. Remove both to unfeature it. |
| Reading now, Read, club | `data/books.json` — `reading`, `read` and `club`. `english` adds a translation, `goodreads` matches an alternate title, `series: true` groups volumes under one title. |
| Projects | `data/made.json` — title, URL and note. |
| Podcasts and citations | `data/elsewhere.json` — keep the `podcasts` and `press` IDs so older links work. |
| Policy publications | `data/policy.json` — like Elsewhere, use `YYYY-MM` and list newest first. |

The letter, club blurb, project notes and podcast intro accept `<a href="…">`, `<i>`, `<em>`, `<b>` and `<strong>`. Use `https://` or `mailto:` links. All other copy is plain text. Keep source files public-safe: a GitHub Pages repository can expose its data files too.

## Preview and check

```sh
python3 build.py               # rebuild after manual edits
python3 build.py --check       # validate sources, assets and generated pages; write nothing
python3 -m http.server 8932 --bind 127.0.0.1
```

If the preview is already running, just refresh <http://127.0.0.1:8932/>. Otherwise start it with the last command, and stop it with Ctrl-C. Review the changed pages and `git status --short` before publishing. Keep the source changes and generated pages together. Don’t include exports, credentials or private notes.

## Code and tests

- `build.py` renders the five pages and three old-address redirects. It stages changed files only after all pages render successfully. `books.py` handles shelf updates. `markup.py` escapes plain text and checks the allowed editorial HTML.
- `style.css` holds both palettes. `light.js` follows the visitor’s clock (daytime 07:00–17:59) unless they use the theme switch. The About photo is `images/reader.jpg`; `images/share.jpg` is the larger social preview. `images/profile.jpg` is the uncropped original. Local font licences are in `fonts/OFL.txt`.
- `python3 -m unittest discover -s tests` runs the update tests on temporary copies. Optional: `node --test tests/light.test.cjs` checks the clock and theme behaviour using Node 18+; Node isn’t needed to build or serve the site.
