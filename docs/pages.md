# Publish a GitHub Pages index

The [workflow](../.github/workflows/pages.yml) reads current issues from the
GitHub API. It publishes only `index.html`, `all.atom`, `feed.atom` and `stats.svg`.
It fetches each edition directly from GitHub. Demo data stays out of the release.

## Select repositories

Review the two source lists under [public](../public/). Each line contains
one GitHub repository in the form `owner/repository`.

| File | Effect |
| --- | --- |
| [repositories.txt](../public/repositories.txt) | Select public repositories for the website and both feeds. |
| [with-titles.txt](../public/with-titles.txt) | Request titles and labels only for the listed, selected repositories. |

The current configuration includes original titles and labels from all
46 repositories. An exclusion overrides both lists. Each entry links to
its source. The [filter](../privacy.py) drops the entire entry from the
page and both feeds if a title or label looks like contact information.
It can miss personal data and can also flag technical terms.

Keep both lists in place. If you add a repository, check its terms
and attribution requirements. Leave it out of `with-titles.txt` to show
only its issue links, numbers, state and dates. The software's MIT license
does not cover upstream content. See the
[GitHub Terms of Service](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)
and [information and privacy rules](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies).

## Private source review

Keep the exclusion register outside Git. Only maintainers handling removal
may read it. Store just repository names, with no request text, sender,
reason or history. Keep a protected current copy for recovery. Never
restore from a public list or a guessed empty register.

The value of `RADAR_REVIEW` is a single JSON array. The first element is
the 32-character lowercase hex identifier from [review-id.txt](../public/review-id.txt).
The second is the complete array of excluded `owner/repository` names.
For instance, a **fictional** decision might look like this.

```json
["0123456789abcdef0123456789abcdef",["Example/Excluded"]]
```

Generate a fresh independent identifier with
`python3 -c 'import secrets; print(secrets.token_hex(16))'` whenever
the decision changes, including restoration. The identifier carries no
project information. Review the active lists and exclusions together.
Use an empty array only after explicitly checking there are no exclusions.
Keep the JSON in an owner-only file outside any checkout. For a local
build, set it only for the process, for example
`RADAR_REVIEW="$(cat "$review_file")" python3 -B pages.py --repository owner/project "$review/site"`
with `review_file` pointing to that file and `review` a new private directory.
Never paste an actual decision into shell history or enable command tracing.
For Pages, use a repository Actions secret named `RADAR_REVIEW`. Only the
trusted export and check steps receive it. Review workflow changes before
allowing access. Missing, invalid or mismatched evidence stops collection
and cannot authorize keeping a hosted copy. Withdrawal works independently.

## Review a repository opt-in

1. Read the [inclusion request](../.github/ISSUE_TEMPLATE/opt-in.yml).
   Confirm the repository is public on GitHub and check its canonical
   name and relevance to robotics, including use as a dependency.
2. Compare the name with the source and exclusion lists, ignoring case.
   Never reveal a private decision, requester or reason in a public
   response, commit, log or issue. A neutral “No change to the index”
   suffices. An opt-in never lifts an exclusion.
   Keep the lists unchanged for pending, declined or excluded requests.
   Restoring an excluded project requires a separate approved decision.
3. Check the project's terms and attribution requirements. Keep the
   review notes private. For an approved source, add its canonical
   name once to `repositories.txt`. Add it to `with-titles.txt` only with
   separate approval for original titles and labels.
4. [Check a build locally](#check-a-build-locally) before publishing.
   Verify links and any approved text in the explorer and full feed.
   The recent feed should match the first 100 entries of the full feed.

## Check a build locally

Use Python 3.10+ and an authenticated GitHub CLI. Replace `owner/project`
with the intended GitHub Pages project. Each build uses a new directory
outside Git. The command below makes no upload.

```bash
python3 -B -m unittest discover
review=$(mktemp -d)
RADAR_REVIEW="$(cat "$review_file")" python3 -B pages.py --repository owner/project "$review/site" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$review/site"
```

Open [the local site](http://127.0.0.1:8080/). Try a title, a label, a
repository, an exact issue number, a state and both feed links. Verify a
returned issue on GitHub. Stop the local server with Ctrl+C.
For an offline UI test, `python3 -B preview.py --demo _site` builds twelve
fictional reports in an empty directory. Keep that demo off the public site.

## First publication

1. Prepare the [linked counts](#show-the-counts-in-the-readme) and
   [private reporting](#private-reporting) for the intended repository.
   Keep the offline README during setup. Once approved, put the reviewed
   source on `main` and verify the two public forms in a signed-in browser
   without submitting. Keep GitHub Issues enabled. Leave Pages off until
   the private reporting check below also passes.
2. Choose **GitHub Actions** under **Settings → Pages**. This workflow
   expects the default project URL, `https://owner.github.io/project/`.
   Restrict deployments to `main` in the `github-pages` environment.
3. After approval, set [pages-mode.txt](../public/pages-mode.txt) to
   `enabled owner/project` on `main`. Substitute the hosting repository's
   exact name and case. This change triggers **Publish issue index**.
   No personal token is needed in Actions.
4. Check the deployed page, `stats.svg` and both feeds. Confirm the
   graphic matches the current edition before making the prepared README
   visible. Open both feeds in an Atom reader.
   Confirm that the inclusion and suggestion forms open in the correct
   repository and that opt-out and security links open the same private
   form. Verify the count, first and last links, and the next refresh.

The workflow runs daily at 05:37 UTC and after changes to `public/` on
`main`. The shipped mode is `disabled`. It skips collection, upload and
deployment after checkout. This replaces the old `RADAR_PAGES` variable.
When upgrading, check for pending runs of the old workflow and cancel
them before changing modes. The full feed lists
all current entries. The short feed contains the first 100 by update time.
The two feed IDs derive from their URLs. Each entry keeps its GitHub URL
as its ID. Changes to an issue update its entry. This is a snapshot,
not a log of every change between builds.

## Show the counts in the README

Prepare the release copy of the [README](../README.md) before publishing.
Directly below the title, link both the `stats.svg` image and the text
“Open the issue explorer” to the project’s Pages URL. Use that URL plus
`stats.svg` as the image source. Check the image, its alternative text
and both links before launch. The development README links directly to
its own issue forms. For a release, point both issue links at the release
repository. Check its default branch for `opt-in.yml` and `suggestion.yml`
and verify their titles on GitHub. Never offer an opt-out as an issue.
If hosting stops, hide the hosted counts and use the local instructions.

Compare the counts and UTC time with the explorer and `all.atom`. The
summary counts every visible issue once and each repository with at least
one visible issue once. An empty index shows zeros. Search filters and the
100-entry limit on `feed.atom` have no effect on these counts.

Each fresh edition replaces the image at the same URL. No README edit
is required. After deployment, check the hosted graphic and links. After
the first two scheduled refreshes, compare the UTC time in GitHub’s
rendered image with the explorer and record any cache delay.

## Private reporting

The [policy](../SECURITY.md), [issue chooser](../.github/ISSUE_TEMPLATE/config.yml)
and [custom form](../.github/VULNERABILITY_REPORT.yml) belong on the
default branch. For forks, update all project links and set
`PRIVATE_REPORT_PROJECT` in [pages.py](../pages.py) to the exact repository
only after reviewing its own reporting setup. Other builds omit the link.

GitHub supports [private vulnerability reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository)
on public repositories. A policy file alone does not turn it on. After
separate authorization to go public and enable private reporting, check
who can read reports and who monitors security alerts. Leave the CWE
requirement off. From a signed-in account without administrative or
security permissions, check both form choices without submitting. GitHub
may show its default form if the custom YAML is invalid. If either choice
is missing, fix the configuration before publishing the index.

GitHub handles both choices as proposed security advisories. This
project also uses the form for confidential opt-outs. Both count toward
GitHub's reporting limits. Triage security reports separately. If a
report mixes the two, keep the original private and separate the
security work before sharing anything.

## Handle an opt-out

1. Read the confidential request privately. Only the repository name
   is needed. Stop pending approvals and check all other collection jobs,
   cached editions and test copies you operate. For urgent requests
   withdraw first. A disabled schedule alone leaves the old site online.
2. Add the name to the private review, including known aliases. Rotate
   the review ID and update its private counterpart. Remove the project
   from both active lists in an ordinary source update. Omit request details
   and reasons from commits and public replies. The list diff or a saved
   copy may still identify the project.
3. Before resuming, check that the source is never requested and is absent
   from initial results, search, labels, both feeds and counts. Check all
   four hosted files after the authorized refresh. Subscribers may retain
   copies. The Pages artifact has a one-day retention period.
4. Keep the exclusion even when the project is absent from both lists.
   A separate restoration decision and a new review ID are required
   before lifting it. Review title and label rights separately.
5. Confirm removal privately and [close the proposal](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/fix-reported-vulnerabilities/manage-vulnerability-reports).
   Never promote an opt-out to a draft, add collaborators, request a CVE,
   publish a credit or publish the report. Keep identifying details out
   of commits and public replies.

For urgent withdrawal, commit `withdraw owner/project` in the mode file.
It skips collection and publishes an empty site and two empty feeds with
the same IDs. The graphic shows “Issue counts unavailable”. Keep this mode
until the hosted files are empty and the exclusion is verified. Restore
`enabled owner/project` to rebuild from the current lists. Switching to
`disabled` leaves existing content online.

## Recover from a failed refresh

The export has 35 minutes. Each GitHub call gets up to 120 seconds.
A timeout or HTTP 5xx normally retries the same page once after ten
seconds. For throttling, including 429, the importer waits only for a
usable [GitHub retry time](https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api#exceeding-the-rate-limit)
within the remaining budget. A changing count still permits one restart
of that repository.

A renamed, inaccessible, private or disabled repository, a disabled issue
tracker or incomplete pagination removes that source from this edition.
The exporter discards all of its rows, including pages already fetched.
Other verified repositories refresh normally. The Actions summary reports
the number omitted. Check the upstream project before changing a list.
Every refresh retries the approved names, so recovered sources return
automatically. A replacement project requires a fresh review.

The explorer, statistics and both feeds use the same verified selection.
The edition marker records coverage against the approved lists after
exclusions. Upload validation and the deployment guard use that selection,
including verified trackers with no visible entries. A change to a project's
visibility, name or tracker availability before deployment blocks the upload
to Pages. Check what is still hosted and start a fresh run on current main.

| What the run reports | What to check |
| --- | --- |
| Reduced coverage | Check the counts in the run summary. Affected sources are absent from this edition. Check the next refresh for recovery. |
| Verified hosted edition retained | No upload or deployment. The original timestamp and all four files stay in place without an age limit. Retry the workflow after the outage. |
| Publishing an empty edition | The export could not confirm a safe snapshot. Verify that the page and both feeds are empty and counts are unavailable. Fix the source, quota or policy problem and run a fresh build. |
| Approval check or hosted verification failed | Assume the previous edition may still be visible. Check all four URLs. If removal is urgent, unpublish in **Settings → Pages** while fixing the problem. |

The workflow opts into retention with `--keep-verified` (requires
`curl`). If all sources fail with temporary timeouts or server errors
after retries, it checks the actual
HTTPS files. A checksum in successful HTML binds the site, both feeds,
the statistics graphic, the effective source lists, review identifier and screening code.
Neither the excluded names nor a digest of those names are published.
A fresh query must confirm every repository verified in that edition is
still public under the same name with an active tracker. The check detects
mixed editions, changed coverage and changed policy.
It assumes a trusted Pages origin. Editions without the coverage marker,
withdrawal, invalid review, unresolved quota, authentication failures,
hard source failures with no verified sources and the time limit cannot
use this path. Zero verified sources never counts as a successful refresh.

Both failure paths report a failed run. Before upload, the workflow
checks that the graphic matches the explorer summary and withdrawal mode.
Before deployment, it checks the build attempt, the current mode and
the latest `main` revision again. It also checks the verified sources for
a normal build. After deployment, the hosted copies of all four files must
match the digest of the packaged files.

After a rejection, start a new run on current `main` instead of
retrying only the deploy job. A change during deployment, a canceled run
or a hosting outage still requires a manual check of all four URLs.
