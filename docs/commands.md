# Build and inspect an issue index

Run the commands below from the project directory. Python 3.10+ and its
standard library are enough for the demo and tests. Fetching live issues
also requires an authenticated GitHub CLI (`gh`) with read access.

## Try the explorer offline

```sh
python3 -B -m unittest discover -v
python3 -B preview.py --demo _site
```

Use a new or empty demo directory. Open `_site/index.html` in a browser.
The fictional examples have no external issue links. Both demo feeds
use distinct feed IDs and stable fictional entry IDs.

## Build or refresh from GitHub

Edit the [three source lists](pages.md#select-repositories). To try one
source, put its canonical `owner/repository` name in `repositories.txt`
and, if approved for text, in `with-titles.txt`. Keep `exclusions.txt` in
place even when empty. An exclusion overrides both lists before the first
request. The title list must be a subset of the repository list.

```sh
review=$(mktemp -d)
python3 -B pages.py --repository owner/project "$review/site"
```

Use the hosting project's name for `--repository`. It sets the canonical
Pages URL, feed IDs and issue forms. Each run reads all open and closed
issues from the selected public sources. To update the index, run both
commands again. Choose a new output directory outside Git each time.
No command here uploads files or starts a service.

On success the command prints a JSON summary. `sources` counts selected
repositories after opt-outs. `repositories` counts those with visible
entries. `filtered` counts withheld rows. `entries` and `recent` give the
sizes of the full and short feeds. Source progress goes to standard error.

| File | Contents |
| --- | --- |
| `index.html` | Searchable issue metadata, styles and JavaScript |
| `all.atom` | All visible issues, ordered by latest update, then repository and number |
| `feed.atom` | First 100 entries of that same list, or fewer |

Search and sort locally. Follow the canonical issue link to read the
description or discussion at the original source. For link-only sources
the title is `owner/repository #number` and labels are empty. The query
skips both text fields for those sources.

## Read the feeds

The issue URL is the entry ID and alternate link. Atom `title`, `category`,
`published` and `updated` carry the title, label names and issue timestamps.
The existing extension namespace `urn:ros2-bugindex:issue:1` supplies
`repo`, `number`, `state` and, when applicable, `closed`.
The page and feeds use the same filtered entries. No descriptions,
accounts, comments, reviews, pull requests or attachments are included.

For a complete comparison use `all.atom`. Match entries by ID and compare
their fields, including labels. A snapshot can miss changes between
builds. An absent entry may reflect filtering, withdrawal or an opt-out.
Check the original source before drawing conclusions about its status.

## Errors and withdrawal

A nonzero exit means the build is unsuitable for distribution. Check the
source names, visibility, GitHub CLI access and API quota. If counts change
during pagination the importer retries the source once. Incomplete results
or a changed source policy fail the build. Do not serve partial output.

To prepare an empty edition without network access, keep the same project
name and use a new directory.

```sh
review=$(mktemp -d)
python3 -B pages.py --repository owner/project --withdraw "$review/empty"
```

This preserves both feed IDs and leaves older local directories untouched.
See [opt-out and hosted withdrawal](pages.md#handle-an-opt-out) for replacing
an edition already in circulation.
