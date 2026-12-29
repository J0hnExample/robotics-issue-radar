"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const button = (text, click, cls) => {
    const node = el("button", text, cls);
    node.addEventListener("click", click);
    return node;
  };
  const ns = "http://www.w3.org/2000/svg";
  function icon(id, cls, label) {
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", cls);
    if (label) {
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", label);
    } else {
      svg.setAttribute("aria-hidden", "true");
    }
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#" + id);
    svg.append(use);
    return svg;
  }
  // Contour lines behind the radar are decorative, not a series of measurements.
  for (let i = 0; i < 19; i++) {
    const line = document.createElementNS(ns, "path");
    const a = i * 4.1;
    line.setAttribute("d",
      "M0 " + (97+a*.63) + " C90 " + (120+a*.63) + " 99 " + (38+a) + " 166 " + (53+a) +
      " S247 " + (110+a*.62) + " 311 " + (83+a*.85) + " S401 " + (17+a) + " 491 " + (46+a*.87));
    $("land").append(line);
  }

  const data = JSON.parse($("radar-data").textContent);
  const {issues} = data;
  const isPublic = data.demo === false;
  const linksOnly = isPublic && data.linksOnly === true;
  const number = new Intl.NumberFormat("en-US");
  const shortDate = new Intl.DateTimeFormat("en-GB", {
    timeZone:"UTC", day:"numeric", month:"short", year:"numeric"
  });
  const timestamp = new Date(data.updated);
  const summary = $("counts");
  const search = $("search"), repo = $("repo"), label = $("label"), sort = $("sort");
  const states = document.querySelectorAll("[data-state]");
  const labels = new Set(), repos = new Set();
  const totals = {open:0, closed:0};
  const texts = issues.map(issue => {
    totals[issue.state]++;
    repos.add(issue.repo);
    issue.labels.forEach(tag => labels.add(tag));
    return [issue.repo, "#" + issue.number, issue.title, ...issue.labels].join(" ").toLowerCase();
  });
  function addOptions(select, values) {
    const collator = new Intl.Collator("en", {sensitivity:"base"});
    const options = document.createDocumentFragment();
    for (const value of [...values].sort(collator.compare)) options.append(new Option(value, value));
    select.append(options);
  }
  addOptions(repo, repos);
  if (linksOnly) {
    $("label-filter").hidden = true;
    $("about-rights").textContent = "This index lists repositories and issue numbers. Titles and labels stay on GitHub.";
  } else {
    addOptions(label, labels);
  }
  for (const b of states) {
    const key = b.dataset.state;
    if (key) b.append(el("span", number.format(totals[key]), "state-count"));
  }
  summary.append(el("strong", number.format(issues.length)), issues.length === 1 ? " issue in " : " issues in ",
    el("strong", number.format(repos.size)), repos.size === 1 ? " repository" : " repositories");
  $("timestamp").textContent = Number.isFinite(timestamp.getTime())
    ? (data.demo ? "Sample dated " : "Updated ") + shortDate.format(timestamp) + " · " + timestamp.toISOString().slice(11,16) + " UTC"
    : "No update available";
  if (data.demo) {
    $("edition").hidden = false;
    $("edition").textContent = "Fictional demo";
    $("source-note").textContent = "Fictional issues for offline testing";
    $("about-title").textContent = "About the demo";
    $("about-sources").textContent = "These examples are fictional. They have no GitHub discussions.";
    $("about-rights").hidden = true;
  } else if (isPublic && typeof data.projectUrl === "string" &&
      /^https:\/\/github\.com\/[a-zA-Z0-9][a-zA-Z0-9-]*\/(?!\.{1,2}$)[\w.-]+$/.test(data.projectUrl)) {
    const project = data.projectUrl;
    $("requests").hidden = false;
    $("opt-in").hidden = false;
    $("opt-in").href = $("inclusion-link").href = project + "/issues/new?template=opt-in.yml";
    $("suggestion-link").href = project + "/issues/new?template=suggestion.yml";
    if (project === "https://github.com/J0hnExample/robotics-issue-radar") {
      $("opt-out").hidden = $("removal-link").hidden = false;
      $("opt-out").href = $("removal-link").href = project + "/security/advisories/new";
    }
  }
  const compact = window.matchMedia("(max-width: 550px)");
  function hint() {
    if (linksOnly) {
      search.placeholder = compact.matches
        ? "Repository or #number" : "Search by repository or issue number";
      return;
    }
    search.placeholder = compact.matches
      ? "Search issues" : "Search by title, repository, label or issue number";
  }
  hint();
  compact.addEventListener("change", hint);

  let state = "", matched = [], page = 1;
  const size = 25;
  function selectValue(control, value) {
    control.value = value;
    apply();
    control.focus({preventScroll:true});
    control.scrollIntoView({block:"nearest"});
  }
  function issueRow(issue) {
    const li = el("li", undefined, "row");
    const isOpen = issue.state === "open";
    const status = isOpen ? "open" : "closed";
    li.append(icon(status, "state " + status, isOpen ? "Open" : "Closed"));
    // The exported dataset is untrusted. Only link to canonical GitHub issue paths.
    const expected = "https://github.com/" + issue.repo + "/issues/" + issue.number;
    const linkable = !data.demo && issue.url === expected && Number.isSafeInteger(issue.number) &&
      issue.number > 0 && /^[\w-]+\/[\w.-]+$/.test(issue.repo) && !/\/\.{1,2}$/.test(issue.repo);
    const title = el(linkable ? "a" : "span", issue.title, "title");
    if (linkable) {
      title.href = expected;
      title.target = "_blank";
      title.rel = "noopener noreferrer";
      title.title = "View on GitHub (opens in a new tab)";
      const visit = title.cloneNode(false);
      visit.className = "visit";
      visit.tabIndex = -1;
      visit.setAttribute("aria-label", "View " + issue.repo + " #" + issue.number + " on GitHub");
      visit.append(icon("out", ""));
      li.append(visit);
    }
    li.append(title);
    const detail = el("div", undefined, "details");
    const bare = issue.title === issue.repo + " #" + issue.number && !issue.labels.length;
    if (bare) {
      detail.textContent = (isOpen ? "Open" : "Closed") + " · Created " + shortDate.format(new Date(issue.created));
    } else {
      const project = button(issue.repo, () => selectValue(repo, issue.repo));
      project.title = "Filter by repository";
      detail.append(project, el("span", "#" + issue.number, "number"));
    }
    for (const name of issue.labels) {
      let tone = "";
      if (/bug|defect|regression/i.test(name)) tone = "bug";
      else if (/enhancement|feature|improvement/i.test(name)) tone = "feature";
      else if (/question|discussion|help/i.test(name)) tone = "question";
      const tag = button(name, () => selectValue(label, name), "chip " + tone);
      tag.title = "Filter by label";
      detail.append(tag);
    }
    const time = el("time", shortDate.format(new Date(issue.updated)));
    time.dateTime = issue.updated;
    time.title = "Updated " + issue.updated + " · Created " + issue.created +
      (issue.closed ? " · Closed " + issue.closed : "");
    li.append(detail, time);
    return li;
  }

  function go(target) {
    page = target;
    render();
    $("matched").focus({preventScroll:true});
    $("results").scrollIntoView({block:"start"});
  }
  function paging() {
    const nav = $("paging");
    nav.replaceChildren();
    const last = Math.ceil(matched.length / size);
    if (last < 2) return;
    const prev = button("Previous", () => go(page-1));
    const next = button("Next", () => go(page+1));
    prev.disabled = page === 1;
    next.disabled = page === last;
    nav.append(prev);
    let shown = 0;
    for (const n of new Set([1, page-1, page, page+1, last])) {
      if (n < 1 || n > last) continue;
      if (n > shown+1) {
        const ellipsis = el("span", "…");
        ellipsis.dataset.edge = "";
        nav.append(ellipsis);
      }
      const b = button(String(n), () => go(n));
      if (Math.abs(n-page) > 1) b.dataset.edge = "";
      b.setAttribute("aria-label", "Page " + n);
      if (n === page) b.setAttribute("aria-current", "page");
      nav.append(b);
      shown = n;
    }
    nav.append(next);
  }
  function render() {
    $("matched").textContent = number.format(matched.length) + (matched.length === 1 ? " result" : " results");
    $("empty").hidden = matched.length !== 0;
    $("issues").replaceChildren(...matched.slice((page-1)*size, page*size).map(issueRow));
    paging();
  }
  const byDate = (a,b) => a.created < b.created ? -1 : a.created > b.created ? 1 : 0;
  function apply() {
    const terms = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const ids = terms.filter(t => /^#\d+$/.test(t));
    const project = repo.value, tag = label.value;
    matched = issues.filter((item, index) =>
      (!state || item.state === state) && (!project || item.repo === project) &&
      (!tag || item.labels.includes(tag)) &&
      ids.every(id => id === "#" + item.number) &&
      terms.every(term => texts[index].includes(term)));
    // Input is already ordered by most recently updated.
    if (sort.value === "created") matched.sort((a,b) => byDate(b,a));
    else if (sort.value === "oldest") matched.sort(byDate);
    page = 1;
    for (const b of states) b.setAttribute("aria-pressed", String(b.dataset.state === state));
    for (const control of [repo, label]) control.parentElement.classList.toggle("chosen", Boolean(control.value));
    $("reset").hidden = !(terms.length || state || project || tag);
    render();
  }
  function reset() {
    state = search.value = repo.value = label.value = "";
    sort.value = "updated";
    apply();
    search.focus();
  }
  if (!issues.length) {
    $("empty").querySelector("h3").textContent = "No issues available";
    $("empty").querySelector("p").textContent = "This edition contains no entries. Check back after the next update.";
    $("clear").hidden = true;
  }
  for (const b of states) b.onclick = () => { state = b.dataset.state; apply(); };
  for (const control of [repo, label, sort]) control.onchange = apply;
  let delay;
  search.oninput = () => {
    clearTimeout(delay);
    delay = setTimeout(apply, 100);
  };
  $("reset").onclick = $("clear").onclick = reset;
  document.addEventListener("keydown", event => {
    if (event.key === "/" && !event.altKey && !event.ctrlKey && !event.metaKey &&
        !document.querySelector("dialog[open]") && !event.target.matches("input,select")) {
      event.preventDefault();
      search.focus();
      search.select();
    }
  });
  apply();

  $("about-btn").onclick = () => $("about").showModal();
  $("subscribe").onclick = () => {
    $("copy-status").textContent = "";
    $("feed-url").hidden = true;
    $("feeds").showModal();
  };
  for (const b of document.querySelectorAll(".dismiss")) b.onclick = () => b.closest("dialog").close();
  if (Number.isSafeInteger(data.fullFeedBytes) && data.fullFeedBytes > 0) {
    const bytes = data.fullFeedBytes;
    $("feed-size").textContent = " · " + (bytes >= 1000000
      ? (bytes / 1000000).toFixed(1) + " MB" : Math.ceil(bytes / 1000) + " kB");
  }
  if (isPublic && (location.protocol === "https:" || location.protocol === "http:")) {
    for (const b of document.querySelectorAll("[data-copy]")) {
      b.hidden = false;
      b.onclick = async () => {
        const url = new URL(b.dataset.copy, location.href).href;
        const field = $("feed-url");
        field.hidden = true;
        try {
          await navigator.clipboard.writeText(url);
          $("copy-status").textContent = "Feed URL copied.";
        } catch {
          $("copy-status").textContent = "Copy this URL into your feed reader.";
          field.value = url;
          field.hidden = false;
          field.focus();
          field.select();
        }
      };
    }
  } else {
    $("feed-title").textContent = $("feed-action").textContent = "Atom files";
    $("feed-help").textContent = data.demo
      ? "Both files contain the same fictional issues. They do not receive live updates."
      : "These files contain a snapshot of the index. Search filters do not affect either file.";
  }
})();
