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

  const data = JSON.parse($("radar-start").textContent);
  // Keep the dictionary order independent of the localized filter menus.
  const {repos, total, pageSize: size} = data;
  const labels = data.labels.slice();
  let issues = data.demo ? data.issues : null;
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
  const defaultFocus = Boolean(data.focus);
  let focused = defaultFocus;
  let selectedRepo = "";
  let selectedLabels = new Set();
  const omitted = new Set(Object.keys(data.focus?.omitted || {}));
  let focusedIssues;
  function searchText(issue) {
    return issue.text ??= (issue.repo + " #" + issue.number + " " + issue.title +
                            " " + issue.labels.join(" ")).toLowerCase();
  }
  // Keep search input literal. In particular a negative word cannot remove
  // a longer word such as "scipy", and #12 never matches #123 or a label.
  const reference = /#\d+(?![\p{L}\p{M}\p{N}_])/gu;
  function containsWord(text, word) {
    for (let i = text.indexOf(word); i >= 0; i = text.indexOf(word, i + 1)) {
      if (!/[\p{L}\p{M}\p{N}_]$/u.test(text.slice(0, i)) &&
          !/^[\p{L}\p{M}\p{N}_]/u.test(text.slice(i + word.length))) return true;
    }
    return false;
  }
  function parseQuery(value) {
    const ids = new Set(), words = [], excluded = [];
    for (const token of new Set(value.toLowerCase().match(/\S+/g))) {
      if (/^#\d+$/.test(token)) ids.add(token);
      else if (token.startsWith("-") && token.length > 1) excluded.push(token.slice(1));
      else words.push(token.startsWith("\\-") ? token.slice(1) : token);
    }
    return {
      ids, words, active:ids.size || words.length || excluded.length,
      matches(item) {
        if (ids.size && !ids.has("#" + item.number) &&
            !item.title.match(reference)?.some(id => ids.has(id))) return false;
        if (!words.length && !excluded.length) return true;
        const text = searchText(item);
        return words.every(word => text.includes(word)) && !excluded.some(word => containsWord(text, word));
      }
    };
  }
  let query;
  function renderTitle(node, title) {
    const ranges = [];
    if (query.ids.size) {
      for (const hit of title.matchAll(reference)) {
        if (query.ids.has(hit[0])) ranges.push([hit.index, hit.index + hit[0].length]);
      }
    }
    if (query.words.length) {
      const lower = title.toLowerCase();
      // Some characters expand when folded (e.g. İ). Keep offsets in the
      // original title so a later highlight cannot split a character.
      const offsets = [];
      if (lower.length !== title.length) {
        let start = 0;
        for (const char of title) {
          for (let j = 0; j < char.toLowerCase().length; j++) offsets.push(start);
          start += char.length;
        }
      }
      for (const word of query.words) {
        for (let i = lower.indexOf(word); i >= 0; i = lower.indexOf(word, i + 1)) {
          const last = i + word.length - 1;
          const end = offsets[last];
          ranges.push([offsets[i] ?? i, end === undefined ? last + 1 :
            end + (title.codePointAt(end) > 0xffff ? 2 : 1)]);
        }
      }
    }
    let cursor = 0;
    for (const [start, end] of ranges.sort((a, b) => a[0] - b[0])) {
      if (end <= cursor) continue;
      if (start < cursor) node.lastChild.append(title.slice(cursor, end));
      else {
        if (start > cursor) node.append(title.slice(cursor, start));
        node.append(el("mark", title.slice(start, end)));
      }
      cursor = end;
    }
    if (cursor < title.length) node.append(title.slice(cursor));
  }
  const collator = new Intl.Collator("en", {sensitivity:"base"});
  if (data.focus) {
    $("scope").hidden = false;
    for (const [id, value, count] of [["robotics", true, data.focus.total], ["include-all", false, total]]) {
      const control = $(id);
      control.append(el("span", number.format(count), "state-count"));
      control.onclick = () => {
        focused = value;
        if (focused && omitted.has(selectedRepo)) selectedRepo = "";
        change();
      };
    }
    $("scope-note").textContent = "The full index includes the robotics projects plus " +
      new Intl.ListFormat("en").format(Object.values(data.focus.omitted)) + ".";
  }
  $("repo-filter").hidden = !repos.length;
  const projects = repos.slice().sort(collator.compare);
  // Only display groups use a folded key. Filters and links keep the upstream names.
  const groupKey = name => name.toLowerCase().replace(/[ -]+/g, " ");
  if (linksOnly) {
    $("search-hint").textContent = "Try #184 #185 to find either issue number.";
    $("search-examples").textContent = "Use # before an exact issue number. Several numbers match any one of them.";
    $("about-language").textContent = "This index lists repositories and issue numbers. Titles and labels stay on GitHub.";
    $("about-screening").hidden = true;
  } else if (labels.length) {
    $("label-filter").hidden = false;
    labels.sort((a, b) => collator.compare(groupKey(a), groupKey(b)));
  }
  for (const b of states) {
    const key = b.dataset.state;
    if (key) b.append(el("span", "", "state-count"));
  }
  summary.append(el("strong", number.format(total)), total === 1 ? " issue in " : " issues in ",
    el("strong", number.format(repos.length)), repos.length === 1 ? " repository" : " repositories");
  $("timestamp").textContent = Number.isFinite(timestamp.getTime())
    ? (data.demo ? "Sample dated " : "Updated ") + shortDate.format(timestamp) + " · " + timestamp.toISOString().slice(11,16) + " UTC"
    : "No update available";
  const project = isPublic && typeof data.projectUrl === "string" &&
    data.projectUrl.match(/^(https:\/\/github\.com\/[a-zA-Z0-9][a-zA-Z0-9-]*\/(?!\.{1,2}$)[\w.-]+)$/);
  if (data.demo) {
    $("edition").hidden = false;
    $("edition").textContent = "Fictional demo";
    $("source-note").hidden = true;
    $("about-title").textContent = "About";
    $("about-sources").textContent = "These issues are fictional.";
    $("about-rights").hidden = true;
  } else if (project) {
    $("source-link").href = project[1];
    $("source-link").hidden = false;
    const form = data.reviewForms ? "preview?template=" : project[1] + "/issues/new?template=";
    if (data.reviewForms) {
      $("edition").hidden = false;
      $("edition").textContent = "Private preview";
      $("feed-help").textContent = "These feeds require the same access as the index.";
    }
    $("requests").hidden = false;
    $("repository-actions").hidden = false;
    $("opt-in").href = $("inclusion-link").href = form + "opt-in.yml";
    const report = project[1] + "/security/advisories/new";
    const contact = data.reviewForms ? "private-report.html" : data.removalUrl === report && report;
    if (contact) {
      $("opt-out").href = $("removal-link").href = contact;
      $("opt-out").hidden = false;
      $("opt-out-unavailable").hidden = true;
      $("removal-link").hidden = false;
      $("report-privacy").hidden = false;
      $("no-contact").hidden = true;
    }
    $("suggestion").hidden = false;
    $("suggestion-link").href = form + "suggestion.yml";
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

  // The fragment never travels with the HTML request. Keep the clean URL
  // for the default view, and make the scope explicit in every shared link.
  // Android may open a downloaded file via content: rather than file:.
  const web = location.protocol === "http:" || location.protocol === "https:";
  const notice = $("restore-note");
  let pendingPage = null;
  function viewURL(shared = false) {
    const url = new URL(location.href);
    const params = new URLSearchParams();
    if (search.value) params.set("q", search.value);
    if (selectedRepo) params.set("repo", selectedRepo);
    for (const name of selectedLabels) params.append("label", name);
    if (state) params.set("state", state);
    if (sort.value !== "updated") params.set("sort", sort.value);
    if (page > 1) params.set("page", page);
    if (shared || params.size || focused !== defaultFocus) {
      params.set("scope", focused ? "robotics" : "all");
    }
    url.hash = params.toString();
    return url.href;
  }
  let editing = false;
  function remember(typing) {
    notice.hidden = true;
    const url = viewURL();
    if (url !== location.href) {
      if (typing && editing) history.replaceState(null, "", url);
      else history.pushState(null, "", url);
    }
    editing = typing;
  }
  function change(typing = false) {
    pendingPage = null;
    page = 1;
    remember(typing);
    // Keep reload and copy in sync immediately. Don't page through stale matches.
    if (typing && issues) {
      updateActions(filterState());
      $("paging").replaceChildren();
      clearTimeout(delay);
      delay = setTimeout(apply, 100);
    } else apply();
  }
  function restore(starting = false) {
    if (search.disabled) return;
    editing = false;
    let invalid = false, damagedPage = false;
    // URLSearchParams silently repairs malformed escapes. Discard only
    // the damaged field so a valid query survives a broken label.
    const fields = location.hash.slice(1).split("&").filter(field => {
      try {
        decodeURIComponent(field);
        return true;
      } catch {
        if (new URLSearchParams(field).has("page")) damagedPage = true;
        else invalid = true;
        return false;
      }
    });
    const params = new URLSearchParams(fields.join("&"));
    function choice(key, values, fallback) {
      const value = params.get(key);
      if (!value) return fallback;
      if (values.includes(value)) return value;
      invalid = true;
      return fallback;
    }
    const scope = choice("scope", data.focus ? ["all", "robotics"] : ["all"], data.focus ? "robotics" : "all");
    selectedRepo = choice("repo", repos, "");
    focused = scope === "robotics" && !omitted.has(selectedRepo);
    selectedLabels = new Set();
    for (const name of params.getAll("label")) {
      if (!name) continue;
      if (!linksOnly && labels.includes(name)) selectedLabels.add(name);
      else invalid = true;
    }
    state = choice("state", ["open", "closed"], "");
    sort.value = choice("sort", ["updated", "created", "oldest"], "updated");
    const early = starting && search.value;
    if (!early) search.value = params.get("q") || "";
    const pages = params.getAll("page");
    page = 1;
    // An empty string represents a supplied but unusable page. No page is null.
    pendingPage = damagedPage || pages.length > 1 ? "" : (pages[0] ?? null);
    notice.textContent = invalid ? "Some saved filters are invalid or unavailable. Showing the remaining filters." : "";
    notice.hidden = !invalid;
    if (early) {
      pendingPage = null;
      history.replaceState(null, "", viewURL());
    }
    apply();
  }
  window.addEventListener("hashchange", () => {
    for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
    restore();
  });
  if (web) {
    $("share").onclick = () => {
      $("share-status").textContent = "";
      $("share-url").value = viewURL(true);
      openDialog($("sharing"), $("share"));
      $("copy-search").focus();
    };
    $("copy-search").onclick = async () => {
      const field = $("share-url");
      try {
        await navigator.clipboard.writeText(field.value);
        $("share-status").textContent = "Search link copied.";
      } catch {
        $("share-status").textContent = "Copy the selected link.";
        field.focus();
        field.select();
      }
    };
  }

  function selectValue(control, value) {
    if (control === repo) {
      selectedRepo = value;
      if (omitted.has(value)) focused = false;
    } else {
      selectedLabels = new Set(typeof value === "string" ? [value] : value);
    }
    change();
    control.focus({preventScroll:true});
    control.scrollIntoView({block:"nearest"});
  }

  // Filter the small dictionary while typing. The issue counts are computed
  // once per view on demand, before applying any selected labels.
  let labelCounts, countLabels;
  function setupPicker(control) {
    const tags = control === label;
    const prefix = control.id + "-";
    const dialog = $(control.getAttribute("aria-controls"));
    const find = $(prefix + "search"), list = $(prefix + "list");
    let active, draft, multiple;
    function finish(value) {
      dialog.close();
      selectValue(control, value);
    }
    function choose(name) {
      if (!multiple) return finish(name);
      if (draft.has(name)) draft.delete(name);
      else draft.add(name);
      show(name);
    }
    function highlight(option) {
      active?.classList.remove("active");
      active = option;
      if (!active) {
        find.removeAttribute("aria-activedescendant");
        return;
      }
      active.classList.add("active");
      find.setAttribute("aria-activedescendant", active.id);
      active.scrollIntoView({block:"nearest"});
    }
    function show(preferred) {
      if (!dialog.open) return;
      if (tags && issues && !labelCounts) labelCounts = countLabels();
      const term = find.value.toLowerCase();
      const choices = (tags ? labels : projects).filter(name =>
        (!tags || !labelCounts || labelCounts.has(name) || selectedLabels.has(name) || draft.has(name)) &&
        name.toLowerCase().includes(term));
      list.replaceChildren(...choices.map((name, i) => {
        const item = el("li");
        item.id = prefix + "option-" + i;
        item.dataset.value = name;
        item.setAttribute("role", "option");
        item.setAttribute("aria-label", name);
        item.setAttribute("aria-selected", String(draft.has(name)));
        item.append(el("span", name, "name"));
        if (tags && [choices[i-1], choices[i+1]].some(other => other && groupKey(other) === groupKey(name))) {
          item.className = "variant";
        }
        if (tags || (focused && omitted.has(name))) {
          const count = tags && labelCounts ? number.format(labelCounts.get(name) || 0) : "…";
          const note = el("small", tags ? count : "Switch to All");
          note.id = item.id + "-note";
          item.append(note);
          item.setAttribute("aria-describedby", note.id);
        }
        item.onclick = () => choose(name);
        return item;
      }));
      const noun = tags ? ["label", "labels"] : ["repository", "repositories"];
      $(prefix + "count").textContent = choices.length
        ? number.format(choices.length) + " " + noun[choices.length === 1 ? 0 : 1]
        : "No matching " + noun[1];
      if (tags) {
        list.setAttribute("aria-multiselectable", String(multiple));
        $("multiple").setAttribute("aria-pressed", String(multiple));
        $("apply-labels").hidden = $("label-mode").hidden = !multiple;
        $("apply-labels").textContent = "Apply (" + draft.size + ")";
      }
      const index = choices.indexOf(preferred || find.value || draft.values().next().value);
      highlight(list.children[Math.max(0, index)]);
    }
    control.onclick = () => {
      if (delay) apply();
      draft = tags ? new Set(selectedLabels) : new Set([selectedRepo]);
      multiple = tags && draft.size > 1;
      find.value = "";
      openDialog(dialog, control);
      find.focus();
      show();
    };
    $(tags ? "all-labels" : "all-repos").onclick = () => finish(tags ? [] : "");
    if (tags) {
      $("multiple").onclick = () => {
        multiple = !multiple;
        draft = !multiple && selectedLabels.size > 1 ? new Set() : new Set(selectedLabels);
        find.focus();
        show();
      };
      $("apply-labels").onclick = () => finish(draft);
    }
    find.oninput = () => show();
    find.onkeydown = event => {
      if (!active || event.isComposing) return;
      if (event.key === "Enter") choose(active.dataset.value);
      else if (event.key === "ArrowDown") highlight(active.nextElementSibling || list.firstElementChild);
      else if (event.key === "ArrowUp") highlight(active.previousElementSibling || list.lastElementChild);
      else return;
      event.preventDefault();
    };
    return () => show(active?.dataset.value);
  }
  setupPicker(repo);
  const refreshLabels = setupPicker(label);
  function iso(time) {
    return typeof time === "number" ? new Date(time * 1000).toISOString().replace(".000Z", "Z") : time;
  }
  function issueRow(issue) {
    // Only the visible page needs formatted times and full canonical URLs.
    if (issue.url === undefined) {
      issue = {...issue, url:"https://github.com/" + issue.repo + "/issues/" + issue.number,
               created:iso(issue.created), updated:iso(issue.updated), closed:iso(issue.closed)};
    }
    const li = el("li", undefined, "row");
    const isOpen = issue.state === "open";
    const status = isOpen ? "open" : "closed";
    li.append(icon(status, "state " + status, isOpen ? "Open" : "Closed"));
    // The exported dataset is untrusted. Only link to canonical GitHub issue paths.
    const expected = "https://github.com/" + issue.repo + "/issues/" + issue.number;
    const linkable = !data.demo && issue.url === expected && Number.isSafeInteger(issue.number) &&
      issue.number > 0 && /^[\w-]+\/[\w.-]+$/.test(issue.repo) && !/\/\.{1,2}$/.test(issue.repo);
    const title = el(linkable ? "a" : "span", undefined, "title");
    renderTitle(title, issue.title);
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
    const updated = sort.value === "updated";
    if (bare) {
      const other = updated ? "Created " + shortDate.format(new Date(issue.created))
                            : "Updated " + shortDate.format(new Date(issue.updated));
      detail.textContent = (isOpen ? "Open" : "Closed") + " · " + other;
    } else {
      const project = button(issue.repo, () => selectValue(repo, issue.repo));
      project.title = "Filter by repository";
      detail.append(project, el("span", "#" + issue.number, "number"));
      if (!isOpen) {
        const closed = el("span", "Closed", "closed");
        closed.setAttribute("aria-hidden", "true"); // The status icon already has a name.
        detail.append(closed);
      }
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
    const date = updated ? issue.updated : issue.created;
    const time = el("time", (updated ? "Updated " : "Created ") + shortDate.format(new Date(date)));
    time.dateTime = date;
    time.title = "Updated " + issue.updated + " · Created " + issue.created +
      (issue.closed ? " · Closed " + issue.closed : "");
    li.append(detail, time);
    return li;
  }

  function go(target) {
    page = target;
    remember(false);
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
  function render(keepFirstPage = false) {
    $("matched").textContent = number.format(matched.length) + (matched.length === 1 ? " result" : " results");
    $("empty").hidden = matched.length !== 0;
    if (!keepFirstPage) $("issues").replaceChildren(...matched.slice((page-1)*size, page*size).map(issueRow));
    paging();
  }
  function byDate(a, b) {
    if (typeof a.created === "number" && typeof b.created === "number") return a.created - b.created;
    // UTC strings can have either suffix and up to six fractional digits.
    const key = value => iso(value).replace(/(Z|\+00:00)$/, "").replace(".", "").padEnd(25, "0");
    const x = key(a.created), y = key(b.created);
    return x < y ? -1 : x > y ? 1 : 0;
  }
  const sorted = new Map();
  function showCounts(open, closed) {
    for (const b of states) {
      const key = b.dataset.state;
      if (!key) continue;
      b.querySelector(".state-count").textContent = open === undefined
        ? "…" : number.format(key === "open" ? open : closed);
    }
  }
  let delay;
  function filterState() {
    const constrained = Boolean(search.value.trim() || selectedRepo || selectedLabels.size);
    const active = constrained || Boolean(state) || focused !== defaultFocus;
    return {constrained, active, filtered:active || sort.value !== "updated"};
  }
  function updateActions({active, filtered}) {
    $("filter-actions").hidden = !filtered && !search.value && notice.hidden;
    $("share").hidden = !web || !active;
    $("share").disabled = $("share").hidden || (!issues && pendingPage !== null);
  }
  function apply() {
    clearTimeout(delay);
    query = parseQuery(search.value);
    delay = null;
    const project = selectedRepo;
    const view = filterState();
    const {constrained} = view;
    const initial = !view.filtered && pendingPage === null;
    for (const b of states) b.setAttribute("aria-pressed", String(b.dataset.state === state));
    $("robotics").setAttribute("aria-pressed", String(focused));
    $("include-all").setAttribute("aria-pressed", String(!focused));
    if (!constrained) {
      const counts = focused ? data.focus : data;
      showCounts(counts.open, counts.total - counts.open);
    }
    repo.textContent = project || "Any repository";
    repo.setAttribute("aria-label", project ? "Repository: " + project : "Any repository");
    repo.title = project || "Find a repository";
    const names = [...selectedLabels];
    label.textContent = names.length > 1 ? names.length + " labels" : names[0] || "All labels";
    label.title = names.join(", ") || "Find a label";
    label.setAttribute("aria-label", names.length ? "Labels: " + label.title : "All labels");
    repo.parentElement.classList.toggle("chosen", Boolean(project));
    label.parentElement.classList.toggle("chosen", names.length > 0);
    updateActions(view);

    // Never present a filter or sort applied to just the first page as a final result.
    const list = $("issues");
    if (!issues) {
      if (constrained) showCounts();
      $("matched").textContent = initial ? "Loading issues…" : "Loading matches…";
      if (!initial) list.replaceChildren();
      else if (!list.childElementCount) list.replaceChildren(...data.issues.map(issueRow));
      return;
    }
    // Preserve keyboard focus on an early link when the rest of the file arrives.
    const keepFirstPage = initial && list.getAttribute("aria-busy") === "true" && list.childElementCount > 0;
    const source = focused ? (focusedIssues ??= issues.filter(item => !omitted.has(item.repo))) : issues;
    const eligible = item => (!project || item.repo === project) && (!query.active || query.matches(item));
    const inState = item => !state || item.state === state;
    // Both alternatives count the same search, before state and paging.
    if (constrained) {
      let open = 0, closed = 0;
      matched = source.filter(item => {
        if (!eligible(item) || (selectedLabels.size && !item.labels.some(name => selectedLabels.has(name)))) return false;
        if (item.state === "open") open++;
        else closed++;
        return inState(item);
      });
      showCounts(open, closed);
    } else matched = state ? source.filter(inState) : source;
    labelCounts = null;
    countLabels = () => {
      const counts = new Map();
      for (const item of selectedLabels.size ? source : matched) {
        if (selectedLabels.size && (!inState(item) || !eligible(item))) continue;
        const names = item.labels.length > 1 ? new Set(item.labels) : item.labels;
        for (const name of names) counts.set(name, (counts.get(name) || 0) + 1);
      }
      return counts;
    };
    refreshLabels();
    // The source is in update order. Never mutate it or reverse equal dates.
    if (sort.value !== "updated") {
      const compare = sort.value === "oldest" ? byDate : (a,b) => byDate(b,a);
      if (matched !== source) matched.sort(compare);
      else {
        const key = focused + ":" + sort.value;
        if (!sorted.has(key)) sorted.set(key, source.slice().sort(compare));
        matched = sorted.get(key);
      }
    }
    if (pendingPage !== null) {
      const requested = Number(pendingPage);
      if (/^[1-9]\d*$/.test(pendingPage) && requested <= Math.ceil(matched.length / size)) {
        page = requested;
      } else {
        notice.textContent += matched.length
          ? " The requested page is invalid or unavailable. Showing the first page."
          : " The requested page is unavailable. No results match these filters.";
        notice.hidden = false;
        $("filter-actions").hidden = false;
      }
      pendingPage = null;
      // Canonicalize explicit page one and stale links without a new history entry.
      if (page === 1) history.replaceState(null, "", viewURL());
    }
    render(keepFirstPage);
    list.setAttribute("aria-busy", "false");
  }
  function reset() {
    state = search.value = selectedRepo = "";
    selectedLabels.clear();
    focused = defaultFocus;
    sort.value = "updated";
    change();
    search.focus();
  }
  if (!total) {
    $("empty").querySelector("h3").textContent = "No issues available";
    $("empty").querySelector("p").textContent = "This edition contains no entries. Check back after the next update.";
    $("clear").hidden = true;
  }
  for (const b of states) b.onclick = () => { state = b.dataset.state; change(); };
  sort.onchange = () => change();
  search.oninput = () => change(true);
  search.onblur = () => { editing = false; };
  $("reset").onclick = $("clear").onclick = reset;
  document.addEventListener("keydown", event => {
    if (event.key === "/" && !event.altKey && !event.ctrlKey && !event.metaKey &&
        !document.querySelector("dialog[open]") && !event.target.matches("input,select")) {
      event.preventDefault();
      search.focus();
      search.select();
    }
  });
  function openDialog(dialog, trigger) {
    // Ensure native focus return even when a tap did not focus the button.
    trigger.focus({preventScroll:true});
    dialog.showModal();
  }
  $("about-btn").onclick = () => openDialog($("about"), $("about-btn"));
  $("subscribe").onclick = () => {
    $("copy-status").textContent = "";
    $("feed-url").hidden = true;
    openDialog($("feeds"), $("subscribe"));
  };
  for (const dialog of document.querySelectorAll("dialog")) {
    dialog.querySelector(".dismiss").onclick = () => dialog.close();
    // Backdrop events target the dialog too. Only a click that starts and
    // ends beyond its border may dismiss it. Ignore padding and text drags.
    const outside = event => {
      const box = dialog.getBoundingClientRect();
      return event.target === dialog && (event.clientX < box.left || event.clientX >= box.right ||
        event.clientY < box.top || event.clientY >= box.bottom);
    };
    let pointer;
    dialog.onpointerdown = event => {
      pointer = event.button === 0 && outside(event) ? event.pointerId : null;
    };
    dialog.onpointerup = event => {
      if (pointer !== event.pointerId || !outside(event)) pointer = null;
    };
    dialog.onpointercancel = () => { pointer = null; };
    dialog.onclick = event => {
      if (pointer != null && outside(event)) dialog.close();
      pointer = null;
    };
  }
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
  const filters = [...states, repo, label, sort, $("robotics"), $("include-all"), $("share")];
  for (const control of [...filters, $("about-btn"), $("subscribe")]) {
    control.disabled = false;
  }
  restore(true);
  if (issues) return;

  // Decode complete inert blocks as they arrive. A following sibling means
  // the parser has left the script, even when the network stops mid-row.
  const blocks = document.getElementsByClassName("radar-block");
  const rows = [];
  let groups, blockSize, next = 0, damaged = false;
  function validTime(value) {
    if (Number.isSafeInteger(value)) return value >= -62135596800 && value <= 253402300799;
    return typeof value === "string" &&
      /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value) && Number.isFinite(Date.parse(value));
  }
  function readBlocks(final) {
    try {
      if (!groups) {
        const header = $("radar-data");
        if (!header || (!final && !header.nextSibling)) return;
        const meta = JSON.parse(header.textContent);
        blockSize = meta.blockSize;
        if (meta.version !== 1 || meta.updated !== data.updated ||
            !Number.isSafeInteger(blockSize) || blockSize < 1) throw Error("Invalid index header");
        groups = meta.labelSets.map(set => set.map(i => {
          if (!Number.isInteger(i) || typeof data.labels[i] !== "string") throw Error("Invalid label");
          return data.labels[i];
        }));
      }
      while (blocks[next] && (final || blocks[next].nextSibling)) {
        const block = JSON.parse(blocks[next].textContent);
        if (!Array.isArray(block) || block.length !== 2) throw Error("Invalid block");
        const [offset, batch] = block;
        if (offset !== rows.length || !Array.isArray(batch) || !batch.length ||
            batch.length !== Math.min(blockSize, total - offset)) throw Error("Invalid block size");
        for (const row of batch) {
          if (!Array.isArray(row) || row.length !== 7) throw Error("Invalid row");
          const [index, number, title, group, created, updated, closed] = row;
          if (!Number.isInteger(index) || typeof repos[index] !== "string" ||
              !Number.isSafeInteger(number) || number <= 0 || typeof title !== "string" ||
              !Number.isInteger(group) || !groups[group] || !validTime(created) || !validTime(updated) ||
              !(closed === null || validTime(closed))) throw Error("Invalid fields");
          rows.push({repo:repos[index], number, title, labels:groups[group], created, updated, closed,
                     state:closed === null ? "open" : "closed", text:null});
        }
        next++;
      }
    } catch {
      damaged = true;
      observer.disconnect();
    }
  }
  const observer = new MutationObserver(() => readBlocks(false));
  observer.observe(document.body, {childList:true});
  document.addEventListener("DOMContentLoaded", () => {
    observer.disconnect();
    // At EOF the last complete script may have no following DOM node.
    if (!damaged) readBlocks(true);
    if (damaged || !groups || next !== blocks.length || rows.length !== total) {
      // An interrupted download must not leave the preview looking complete.
      $("labels").close();
      $("repositories").close();
      $("sharing").close();
      $("feeds").close();
      $("share").hidden = true;
      for (const control of [...filters, search, $("reset"), $("subscribe")]) control.disabled = true;
      $("issues").replaceChildren();
      $("issues").setAttribute("aria-busy", "false");
      $("matched").textContent = "Could not load issues. Reload the page.";
      return;
    }
    issues = rows;
    apply();
    // Warm the default scope first. Queries can populate missing entries at any time.
    if (window.requestIdleCallback) {
      const batches = focusedIssues ? [focusedIssues, issues] : [issues];
      let cursor = 0;
      requestIdleCallback(function warm() {
        const source = batches[0];
        const end = Math.min(cursor + 500, source.length);
        for (; cursor < end; cursor++) searchText(source[cursor]);
        if (cursor === source.length) {
          batches.shift();
          cursor = 0;
        }
        if (batches.length) requestIdleCallback(warm);
      });
    }
  });
})();
