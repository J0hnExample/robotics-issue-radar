# Build and inspect an issue index

Run the commands below from the project directory. Python 3.10+ and its
standard library are enough for the demo and tests. Fetching live issues
also requires an authenticated GitHub CLI (`gh`) with read access.

[Run offline](#try-the-explorer-offline) · [Build from GitHub](#build-or-refresh-from-github) · [Atom feeds](#read-the-feeds)

## Find an issue

**Robotics focus** starts with ROS 2, Gazebo and related projects. Choose
**All repositories** to include SciPy, Protobuf, OpenBLAS and Assimp.
You can switch without losing your search, or pick a single project.
The two scope buttons show how many issues each scope covers. **Open**
and **Closed** count matches for your search, repository and label across
all pages, even when you select one status. The header and both feeds
always cover the full index.

Search ignores case. Ordinary words must all occur somewhere in the
title, repository, issue number or labels. Matching title text is
highlighted. These rules also apply when you reopen an older link.

- Search for `#184` to find issue 184 or a reference like `[#184]` in
  a title. `#1840` and references in labels do not count.
- Use `timer #184 #185` to require `timer` and either number.
- Use `-CI` to exclude the whole word CI, including `[ci]`, while
  keeping `scipy`. Letters, combining marks, digits and underscores
  belong to words. Hyphens and other punctuation separate them.
  `ros-controls` and a lone `-` stay literal. Type `\-CI` to search for
  the literal text `-CI`.

Choose **Any repository** and type part of the owner or project name.
The list shows every repository. Picking one outside Robotics focus
switches to All repositories. Switching back clears an incompatible
project. Choose **Any repository** in the dialog to clear just the project.

Try `ros2/rclcpp timer` and choose **Open**. Click a label on a result
or open **All labels** and type part of a name. The counts reflect your
search, scope, project and status before the label filter. Similar
spellings are grouped together. Pick an exact spelling with a tap or
the arrow keys and Enter. To match any of several labels, choose
**Select multiple**, pick the labels and choose **Apply**. An issue
counts once even when several labels match. A selected label that no
longer matches stays visible with zero results. Escape cancels edits.
Choose **All labels** in the dialog to remove only that filter.

On the web, **Share search** appears next to **Clear filters** when you
enter a search term, select a repository, label or issue state, or change
the repository scope. Choose **Copy link** to share the search, filters,
sort order and results page. Sorting or paging alone keeps the action hidden.
Local HTML files can still reopen saved searches and use browser history.
Sharing is available only on the web.

After an update the explorer keeps available filters and warns if a
filter or page is missing. A missing page takes you back to page one.
**Clear filters** returns to the first page in Robotics focus, or to
All repositories when the edition has no focus preset.

Search runs in your browser. The part of the address after `#` stays out
of web requests, but search terms appear in copied links and browser
history. Check what you share.

The index includes bug reports, questions and feature requests. Each
result shows the original title and labels, repository, issue number,
status and the date used for sorting. **Recently updated** shows the
update date. **Newest first** and **Oldest first** show the creation
date. All dates use UTC. The explorer follows your system’s light or dark
theme. Click the title to read the discussion on GitHub.
Titles and labels keep their original language. A filter excludes entries
that appear to contain contact details.

## Try the explorer offline

```sh
python3 -B -m unittest discover -v
python3 -B preview.py --demo _site
```

Use a new or empty demo directory. Open `_site/index.html` in a browser.
The fictional examples have no external issue links. Both demo feeds
use distinct feed IDs and stable fictional entry IDs. Open `_site/stats.svg`
to preview the README counts for these fictional issues.

## Build or refresh from GitHub

Edit the [two source lists](pages.md#select-repositories). To try one
source, put its canonical `owner/repository` name in `repositories.txt`
and, if approved for text, in `with-titles.txt`. Prepare the
[private review](pages.md#private-source-review) in `review_file`. An exclusion overrides both lists before the first
request. The title list must be a subset of the repository list.

```sh
review=$(mktemp -d)
RADAR_REVIEW="$(cat "$review_file")" python3 -B pages.py --repository owner/project "$review/site"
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
| `stats.svg` | Open, indexed and closed issues, represented repositories and the UTC edition time |

The first page can be read while the rest of the file loads. Search and
sorting use the full offline index. The browser decodes numbered blocks
of screened entries and checks their order and total before showing
filtered results. Reload an interrupted download. For data import use
the Atom feeds. The internal HTML layout can change between versions.

Follow the canonical issue link to read the
description or discussion at the original source. For link-only sources
the title is `owner/repository #number` and labels are empty. The query
skips both text fields for those sources.

## Why an issue can be missing

The contact filter withholds the entire issue if its title or any label
resembles contact information, a private path or control text. Technical
strings can look similar. Examples include decorators, package names with
`@`, a node name assignment or a long numeric timeout. A blocked label also
removes its issue from the initial results and both feeds. The label picker
uses only visible issues.

The `filtered` count includes invalid metadata, too. Each withheld issue
counts once, even with multiple matches. This number cannot tell you how
many technical reports were lost or how many matches are real contacts.
Opt-outs are applied before fetching and do not contribute to this count.
Check the original repository when completeness matters.

## Read the feeds

The issue URL is the entry ID and alternate link. Atom `title`, `category`,
`published` and `updated` carry the title, label names and issue timestamps.
Read `repo`, `number`, `state` and `closed` by their XML namespace
`urn:ros2-bugindex:issue:1`. This identifier stays the same across project
name changes. The `closed` timestamp appears only on closed issues.
Reopening an issue removes that field and keeps the entry ID.

The page and feeds use the same filtered entries. No descriptions,
accounts, comments, reviews, pull requests or attachments are included.

For a complete comparison use `all.atom`. Match entries by ID and compare
their fields, including labels. A snapshot can miss changes between
builds. An absent entry may reflect filtering, a source outage,
withdrawal or an opt-out.
Check the original source before drawing conclusions about its status.

## Errors and withdrawal

A nonzero exit means the build is unsuitable for distribution. Check the
source names, visibility, GitHub CLI access and API quota. If counts change
during pagination the importer retries the source once. If a repository
cannot be verified, the exporter discards every page from that repository.
Check the `sources` and `omitted` counts for reduced coverage. Each refresh
tries the approved list again. A changed policy, exhausted global quota
or no verified sources stops the build.

To prepare an empty edition without network access, keep the same project
name and use a new directory.

```sh
review=$(mktemp -d)
python3 -B pages.py --repository owner/project --withdraw "$review/empty"
```

The graphic says “Issue counts unavailable”. This preserves both feed IDs
and leaves older local directories untouched.
See [opt-out and hosted withdrawal](pages.md#handle-an-opt-out) for replacing
an edition already in circulation.
