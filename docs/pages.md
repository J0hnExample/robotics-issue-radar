# Publish a GitHub Pages index

The [workflow](../.github/workflows/pages.yml) reads current issues from the
GitHub API. It publishes only `index.html`, `all.atom` and `feed.atom`.
It fetches each edition directly from GitHub. Demo data stays out of the release.

## Select repositories

Review the three files under [public](../public/). Each line contains
one GitHub repository in the form `owner/repository`.

| File | Effect |
| --- | --- |
| [repositories.txt](../public/repositories.txt) | Select public repositories for the website and both feeds. |
| [exclusions.txt](../public/exclusions.txt) | Skip these repositories before fetching anything. Case does not matter. |
| [with-titles.txt](../public/with-titles.txt) | Request titles and labels only for the listed, selected repositories. |

The current configuration includes original titles and labels from all
47 repositories. An exclusion overrides both lists. Each entry links to
its source. The [filter](../privacy.py) drops the entire entry from the
page and both feeds if a title or label looks like contact information.
It can miss personal data and can also flag technical terms.

Keep all three files in place. If you add a repository, check its terms
and attribution requirements. Leave it out of `with-titles.txt` to show
only its issue links, numbers, state and dates. The software's MIT license
does not cover upstream content. See the
[GitHub Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)
and [information and privacy rules](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies).

## Check a build locally

Use Python 3.10+ and an authenticated GitHub CLI. Replace `owner/project`
with the intended GitHub Pages project. Each build uses a new directory
outside Git. The command below makes no upload.

```bash
python3 -B -m unittest discover
review=$(mktemp -d)
python3 -B pages.py --repository owner/project "$review/site" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$review/site"
```

Open [the local site](http://127.0.0.1:8080/). Try a title, a label, a
repository, an exact issue number, a state and both feed links. Verify a
returned issue on GitHub. Stop the local server with Ctrl+C.
For an offline UI test, `python3 -B preview.py --demo _site` builds twelve
fictional reports in an empty directory. Keep that demo off the public site.

## First publication

1. Publish the reviewed source on `main` in a new GitHub repository.
   Keep GitHub Issues enabled so both forms work. For a fork, adjust the
   site and issue links in the README.
2. Choose **GitHub Actions** under **Settings → Pages**. This workflow
   expects the default project URL, `https://owner.github.io/project/`.
   Restrict deployments to `main` in the `github-pages` environment.
3. Set the Actions repository variable `RADAR_PAGES` to `enabled`. Run
   **Publish issue index** on `main`. No personal token is needed in Actions.
4. Check the deployed page and both feeds in a browser and an Atom reader.
   Confirm that the opt-out and suggestion forms open in the correct
   repository. Verify the count, first and last links, and the next refresh.

The workflow runs daily at 05:37 UTC and after changes to `public/` on
`main`. Without the variable it skips deployment. The full feed lists
all current entries. The short feed contains the first 100 by update time.
The two feed IDs derive from their URLs. Each entry keeps its GitHub URL
as its ID. Changes to an issue update its entry. This is a snapshot,
not a log of every change between builds.

## Handle an opt-out

1. Review the [public request](../.github/ISSUE_TEMPLATE/opt-out.yml).
   Only the repository name is needed. Add it to `public/exclusions.txt`.
2. Commit the change to `main`. Watch the workflow and check the hosted
   page and both feeds for the excluded repository. Leave the exclusion
   in place for later builds. Repeat the check on any other sites you operate.
3. Withdraw any other copies under your control. Subscribers can retain
   older downloads. The Pages artifact has a one-day retention period.

For urgent withdrawal, set `RADAR_PAGES` to `withdraw` and run the
workflow. It publishes an empty site and empty feeds with the same IDs.
The next scheduled run keeps them empty. Keep the setting until you
verify the exclusion, then switch to `enabled` and run the workflow again.

A failed source refresh also triggers an empty deployment and reports
failure. A failure in Actions itself, an interrupted run or a hosting outage
can leave the previous edition online. Verify the URLs. If necessary,
unpublish the site in **Settings → Pages** while fixing the problem.
Disabling the schedule alone leaves existing content online.
