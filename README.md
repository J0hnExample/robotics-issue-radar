# Robotics Issue Radar

Follow GitHub issues across 47 ROS 2, Gazebo and related repositories.
Search the original titles, filter by project, label or status, and
open the discussion on GitHub.

[Repositories](public/repositories.txt) · [Subscribe](#subscribe) · [Run locally](#quick-start)

![Issue explorer with title search, repository and label filters, and the opt-out link](docs/explorer.png)

## Find an issue

Try `ros2/rclcpp timer` and choose **Open**. Click a label to narrow the
results. To find an exact issue number, type `#` before the number.
Search runs in your browser.

The index includes bug reports, questions and feature requests. Each
result shows the original title and labels, repository, issue number,
status and update date. Click the title to read the discussion on GitHub.
Titles and labels keep their original language. A filter excludes entries
that appear to contain contact details.

## Subscribe

On a hosted edition, choose **Subscribe** and copy a feed URL into your
Atom reader. For a local build, open the files next to `index.html`.
The [hosted explorer](https://j0hnexample.github.io/robotics-issue-radar/)
and both feed URLs below require the operator to enable GitHub Pages.

| Feed | What you get |
| --- | --- |
| [All issues](https://j0hnexample.github.io/robotics-issue-radar/all.atom) | Every listed issue, open or closed |
| [Recent updates](https://j0hnexample.github.io/robotics-issue-radar/feed.atom) | The 100 most recently updated issues, or fewer if the index is smaller |

Both feeds use the same titles and labels as the site. The default Pages
schedule refreshes them daily. Search filters only affect the browser.
Each issue keeps its ID when its status changes. The full feed is large. Some readers limit how many entries
they download or keep.

## Opt out or suggest a change

[Request removal](https://github.com/J0hnExample/robotics-issue-radar/issues/new?template=opt-out.yml)
to exclude a repository from the site and both feeds. Requests are public
when the project is public.
Enter only `owner/repository`. A maintainer applies the exclusion and
checks the next build. Readers may keep copies they already downloaded.

[Suggest an improvement](https://github.com/J0hnExample/robotics-issue-radar/issues/new?template=suggestion.yml)
with an example, who it would help and how to check the result.

## Quick start

Run from the project directory with Python 3.10 or later. Try the explorer
offline with twelve fictional reports. No account or package installation
is needed for the demo.

```bash
python3 -B preview.py --demo _site
```

Open `_site/index.html`. Try `heightmap #184`, then clear the filters.
Use an empty directory for each demo.

For current data, authenticate the GitHub CLI (`gh`) and review the
[source and title lists](docs/pages.md#select-repositories). Replace
`owner/project` with the project that will host the index. This determines
feed identities and links. The command only writes local files.

```bash
review=$(mktemp -d)
python3 -B pages.py --repository owner/project "$review/site"
```

Open `$review/site/index.html`. To refresh, repeat both commands in a
new directory. Every build checks all selected sources. Follow each
issue link for the current description, comments and related changes
on GitHub.

See the [command reference](docs/commands.md) for the feed format, tests
and error handling, and the [Pages guide](docs/pages.md) for hosting and
withdrawals.

## License

The [MIT license](LICENSE) covers this project's software and documentation.
Upstream titles, labels and discussions remain subject to their own terms.
