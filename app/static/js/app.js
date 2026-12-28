/* Niezapominajka 1.0 – skrypty interfejsu (bez zewnętrznych bibliotek)
   Copyright (C) 2026 Maksymilian Staszewski – licencja AGPL-3.0-or-later. */
(function () {
  "use strict";
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const csrf = document.body.dataset.csrf || "";

  /* ---------- Menu boczne na telefonie ---------- */
  const sidebar = $("#sidebar"), scrim = $("#scrim");
  function drawer(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("open", open);
    scrim && scrim.classList.toggle("open", open);
  }
  $$("[data-drawer]").forEach(b => b.addEventListener("click", () => drawer(!sidebar.classList.contains("open"))));
  scrim && scrim.addEventListener("click", () => drawer(false));
  document.addEventListener("keydown", e => { if (e.key === "Escape") drawer(false); });

  /* ---------- Przyciski: drukuj / cofnij / odśwież (bez skryptów wbudowanych w HTML – CSP) ---------- */
  $$("[data-action]").forEach(b => b.addEventListener("click", () => {
    const a = b.dataset.action;
    if (a === "print") window.print();
    else if (a === "back") history.back();
    else if (a === "reload") location.reload();
  }));

  /* ---------- Ostrzeżenia, które można ukryć na tym urządzeniu ---------- */
  $$("[data-dismiss-key]").forEach(box => {
    const key = "nz-hide-" + box.dataset.dismissKey;
    try { if (localStorage.getItem(key) === "1") { box.hidden = true; return; } } catch (e) {}
    const btn = box.querySelector("[data-dismiss]");
    btn && btn.addEventListener("click", () => {
      box.hidden = true;
      try { localStorage.setItem(key, "1"); } catch (e) {}
    });
  });

  /* ---------- Potwierdzenia ---------- */
  const cdlg = $("#confirm-dialog");
  $$("form[data-confirm]").forEach(form => {
    form.addEventListener("submit", e => {
      if (form.dataset.confirmed === "1") return;
      e.preventDefault();
      if (!cdlg || !cdlg.showModal) {
        if (window.confirm(form.dataset.confirm)) { form.dataset.confirmed = "1"; HTMLFormElement.prototype.submit.call(form); }
        return;
      }
      $("#confirm-title").textContent = form.dataset.confirmTitle || "Potwierdź";
      $("#confirm-text").textContent = form.dataset.confirm;
      const ok = $("#confirm-ok");
      const label = form.dataset.confirmOk || "Usuń";
      ok.querySelector("span").textContent = label;
      ok.className = "btn " + (label === "Usuń" ? "btn-danger-solid" : "btn-primary");
      ok.querySelector("svg").style.display = label === "Usuń" ? "" : "none";
      cdlg.returnValue = "";
      cdlg.onclose = () => {
        if (cdlg.returnValue === "ok") { form.dataset.confirmed = "1"; HTMLFormElement.prototype.submit.call(form); }
      };
      cdlg.showModal();
    });
  });

  /* ---------- Hasła ---------- */
  $$("[data-toggle-pw]").forEach(btn => btn.addEventListener("click", () => {
    const inp = document.getElementById(btn.dataset.togglePw);
    if (!inp) return;
    inp.type = inp.type === "password" ? "text" : "password";
    btn.setAttribute("aria-label", inp.type === "password" ? "Pokaż hasło" : "Ukryj hasło");
  }));
  $$("input[data-strength]").forEach(inp => {
    const bar = document.getElementById(inp.dataset.strength);
    const rules = document.getElementById(inp.dataset.strength + "-rules");
    const userEl = inp.dataset.username ? document.getElementById(inp.dataset.username) : null;
    function check() {
      const v = inp.value, login = userEl ? (userEl.value || "").toLowerCase() : "";
      const res = {
        len: v.length >= 12,
        lower: /[a-ząćęłńóśźż]/.test(v),
        upper: /[A-ZĄĆĘŁŃÓŚŹŻ]/.test(v),
        digit: /\d/.test(v),
        special: /[^\p{L}\p{N}\s]|_/u.test(v),
        variety: new Set(v).size >= 6 && !(login && v.toLowerCase().includes(login)),
      };
      let score = Object.values(res).filter(Boolean).length;
      if (v.length >= 16 && score === 6) score = 7;
      if (rules) $$("li", rules).forEach(li => li.classList.toggle("ok", !!res[li.dataset.rule]));
      if (bar) {
        bar.style.width = (v ? Math.max(8, score / 7 * 100) : 0) + "%";
        bar.style.background = score >= 7 ? "var(--ok)" : score === 6 ? "#6E9B5A" : score >= 4 ? "var(--soon)" : "var(--overdue)";
      }
    }
    inp.addEventListener("input", check);
    userEl && userEl.addEventListener("input", check);
    check();
  });

  /* ---------- Kopiowanie ---------- */
  $$("[data-copy]").forEach(btn => btn.addEventListener("click", async () => {
    const el = document.getElementById(btn.dataset.copy);
    if (!el) return;
    let text = el.textContent.trim();
    if (el.hasAttribute("data-nospace")) text = text.replace(/\s+/g, "");
    if (!(await copyText(text))) {
      const r = document.createRange(); r.selectNodeContents(el);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand("copy");
    }
    const span = btn.lastChild, old = span.textContent;
    span.textContent = "Skopiowano";
    setTimeout(() => (span.textContent = old), 1600);
  }));

  // Klucz 2FA: ręczne zaznaczenie i kopiowanie też daje klucz bez spacji i podziału wierszy.
  $$("[data-nospace]").forEach(el => el.addEventListener("copy", ev => {
    const sel = String(getSelection()).replace(/\s+/g, "");
    if (!sel || !ev.clipboardData) return;
    ev.clipboardData.setData("text/plain", sel); ev.preventDefault();
  }));

  /* ---------- Formularz terminu ---------- */
  const recurring = $("[data-recurring]"), recurFields = $("#recur-fields");
  function syncRecur() { if (recurFields) recurFields.hidden = !recurring.checked; }
  recurring && recurring.addEventListener("change", syncRecur);

  const cat = $("[data-category-select]"), catNew = $("#category_new"), newHint = $("[data-new-hint]");
  cat && cat.addEventListener("change", () => {
    const opt = cat.selectedOptions[0];
    const isNew = cat.value === "__new__";
    if (catNew) { catNew.hidden = !isNew; catNew.required = isNew; if (isNew) catNew.focus(); }
    if (newHint) newHint.hidden = !isNew;
    if (opt && opt.dataset.iv && recurring) {
      recurring.checked = true;
      $("#interval_value").value = opt.dataset.iv;
      $("#interval_unit").value = opt.dataset.iu || "months";
      syncRecur();
    }
  });

  // Osoba odpowiedzialna: z rodzaju sprawy (Panel → Rodzaje spraw), w module Pracownicy – sam pracownik.
  const objSel = $("[data-object-select]"), catSel2 = $("[data-category-select]"), respSel = $("#responsible_employee_id");
  if (respSel && (objSel || catSel2)) {
    const pick = () => ((catSel2 && (catSel2.selectedOptions[0] || {}).dataset?.resp) ||
                        (objSel && (objSel.selectedOptions[0] || {}).dataset?.resp) || "");
    let auto = respSel.value === "" || respSel.value === pick();
    respSel.addEventListener("change", () => { auto = false; });
    [objSel, catSel2].forEach(s => s && s.addEventListener("change", () => {
      if (auto || respSel.value === "") { respSel.value = pick(); auto = true; }
    }));
  }

  /* ---------- Oznaczanie wykonania ---------- */
  function addInterval(d, n, unit) {
    const r = new Date(d.getTime());
    if (unit === "days") { r.setDate(r.getDate() + n); return r; }
    const months = unit === "years" ? n * 12 : n;
    const day = r.getDate();
    r.setDate(1); r.setMonth(r.getMonth() + months);
    const last = new Date(r.getFullYear(), r.getMonth() + 1, 0).getDate();
    r.setDate(Math.min(day, last));
    return r;
  }
  const iso = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  const doneForm = $("[data-done-form]");
  if (doneForm) {
    const plan = $("[data-plan-next]"), nextBox = $("#next-fields"), next = $("#next_date"), doneDate = $("#done_date");
    plan.addEventListener("change", () => { nextBox.hidden = !plan.checked; next.required = plan.checked; });
    next.required = plan.checked;
    const iv = parseInt(doneForm.dataset.iv, 10), iu = doneForm.dataset.iu;
    let touched = false;
    next.addEventListener("input", () => { touched = true; });
    doneDate.addEventListener("change", () => {
      if (!iv || doneForm.dataset.base !== "done" || touched || !doneDate.value) return;
      const p = doneDate.value.split("-").map(Number);
      next.value = iso(addInterval(new Date(p[0], p[1] - 1, p[2]), iv, iu));
    });
  }

  /* ---------- Listy, które od razu zapisują / filtrują, i sekcje pokazywane po zaznaczeniu ---------- */
  // Panel konta: kopiowanie uprawnień z innego konta i przyciski „wszystko / nic” dla rodzajów terminów.
  $$("[data-copy-perms]").forEach(sel => sel.addEventListener("change", () => {
    if (sel.value) location.href = sel.dataset.copyPerms + "?wzor=" + encodeURIComponent(sel.value) + "#perm-box";
  }));
  $$("[data-cat-all]").forEach(btn => btn.addEventListener("click", () => {
    const box = btn.closest("[data-cat-box]");
    $$(`input[type=radio][value="${btn.dataset.catAll}"]`, box).forEach(r => { r.checked = true; });
  }));
  // Kreator: kod instalacyjny podany przez program w adresie (#kod=…) – wpisujemy go i usuwamy z adresu.
  const codeInput = $("[data-install-code]");
  if (codeInput) {
    const m = location.hash.match(/kod=([A-Z0-9-]{14,})/i);
    if (m) { codeInput.value = m[1].toUpperCase(); history.replaceState(null, "", location.pathname + location.search); }
    (codeInput.value ? $("#company_name") : codeInput)?.focus();
  }
    // Formularz wysyłany raz (np. „Załatwione” w zgłoszeniu usterki) – drugi klik nic nie robi.
  $$("form[data-once]").forEach(f => f.addEventListener("submit", e => {
    if (f.dataset.sent) { e.preventDefault(); return; }
    f.dataset.sent = "1"; $$("button[type=submit]", f).forEach(b => { b.disabled = true; });
  }));
  $$("select[data-autosubmit]").forEach(sel => sel.addEventListener("change", () => sel.form.submit()));
  $$("[data-toggle-box]").forEach(cb => {
    const on = document.getElementById(cb.dataset.toggleBox);
    const off = cb.dataset.toggleOff && document.getElementById(cb.dataset.toggleOff);
    const upd = () => { on.hidden = !cb.checked; $$("[data-req]", on).forEach(i => (i.required = cb.checked)); if (off) off.hidden = cb.checked; };
    cb.addEventListener("change", upd); upd();
  });

  /* ---------- Rodzaje spraw: wpisy historii nie mają cyklu ---------- */
  const cycleModule = $("[data-cycle-module]");
  if (cycleModule) {
    const upd = () => { $("[data-cycle]").hidden = cycleModule.value.startsWith("history_"); };
    cycleModule.addEventListener("change", upd); upd();
  }

  /* ---------- Długie listy w kartach: przewijanie na komputerze, „Pokaż wszystkie” na telefonie ---------- */
  const phone = window.matchMedia("(max-width: 700px)");
  const folds = $$("[data-fold]").map(box => ({ box, items: box.dataset.foldItems ? $$(box.dataset.foldItems, box) : Array.from(box.children), open: false }));
  function fold(f) {
    const { box, items } = f;
    box.classList.remove("folded"); box.style.maxHeight = "";
    ["tabindex", "role", "aria-label"].forEach(a => box.removeAttribute(a));
    $$(".fold-more", box).forEach(x => x.classList.remove("fold-more"));
    if (f.btn) f.btn.hidden = true;
    if (items.length <= 6) return;
    if (phone.matches) {
      if (f.open) return;
      items.slice(5).forEach(x => x.classList.add("fold-more"));
      $$(".group-label", box).forEach(h => { if (!h.nextElementSibling.querySelector(".file:not(.fold-more)")) h.classList.add("fold-more"); });
      if (!f.btn) {
        f.btn = document.createElement("button");
        f.btn.type = "button"; f.btn.className = "btn btn-sm fold-btn no-print"; f.btn.textContent = "Pokaż wszystkie (" + items.length + ")";
        f.btn.addEventListener("click", () => { f.open = true; fold(f); const a = $("a, button, select", items[5]); a && a.focus({ preventScroll: true }); });
        box.after(f.btn);
      }
      f.btn.hidden = false;
      return;
    }
    const top = box.scrollTop, r = items[5].getBoundingClientRect();
    box.style.maxHeight = Math.round(r.top - box.getBoundingClientRect().top + top + r.height / 2) + "px";
    box.classList.add("folded");
    box.tabIndex = 0; box.setAttribute("role", "region"); box.setAttribute("aria-label", box.dataset.fold + " – lista przewijana");
    box.scrollTop = top;
  }
  if (folds.length) {
    const all = () => folds.forEach(fold);
    let timer;
    all();
    window.addEventListener("load", all);
    window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(all, 150); });
  }

  /* ---------- Urlopy: wyszukiwarka i filtr nieobecnych ---------- */
  const leaveFilter = $("[data-leave-filter]");
  if (leaveFilter) {
    const q = $("#leave-q"), off = $("#leave-off"), out = $("#leave-n"), none = $("#leave-none");
    const plain = s => s.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim();
    const trs = $$("tr[data-emp]").map(tr => ({ tr, name: plain(tr.dataset.emp), off: "off" in tr.dataset }));
    const total = $$("[data-leave-grid] tr[data-emp]").length;
    const params = new URLSearchParams(location.search);
    q.value = params.get("szukaj") || ""; off.checked = params.get("nieobecni") === "1";
    const apply = () => {
      const text = plain(q.value);
      trs.forEach(x => (x.tr.hidden = !x.name.includes(text) || (off.checked && !x.off)));
      const n = $$("[data-leave-grid] tr[data-emp]:not([hidden])").length;
      $$("[data-leave-grid], [data-leave-table]").forEach(w => (w.hidden = !n));
      none.hidden = n > 0;
      out.textContent = text || off.checked ? "Pokazano " + n + " z " + total : "";
      $$("[data-month-nav] a").forEach(a => {  // filtr zostaje przy zmianie miesiąca
        const u = new URL(a.href);
        text ? u.searchParams.set("szukaj", q.value.trim()) : u.searchParams.delete("szukaj");
        off.checked ? u.searchParams.set("nieobecni", "1") : u.searchParams.delete("nieobecni");
        a.href = u.pathname + u.search;
      });
    };
    leaveFilter.hidden = false;
    q.addEventListener("input", apply); off.addEventListener("change", apply); apply();
  }

  /* Kalendarz firmy na telefonie: przewijamy do dzisiejszego dnia. */
  const leaveGrid = $("[data-leave-grid]");
  if (leaveGrid) {
    const now = $("thead .now", leaveGrid), who = $(".lg-who", leaveGrid);
    if (now) leaveGrid.scrollLeft = now.offsetLeft - who.offsetWidth - 40;
  }

  /* ---------- Urlopy: zaznaczanie dni w kalendarzu ---------- */
  const leaveForm = $("[data-leave-form]");
  if (leaveForm) {
    const D = JSON.parse(leaveForm.dataset.leave);
    const MONTHS = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];
    const field = $("#days"), emp = $("#employee_id"), kind = $("#kind"), resp = $("#responsible");
    const box = $("[data-days]", leaveForm), title = $("[data-month]", leaveForm), sum = $("[data-summary]", leaveForm);
    const chosen = new Set(field.value.split(",").filter(Boolean));
    const start = [...chosen].sort()[0] || D.today;
    let year = +start.slice(0, 4), month = +start.slice(5, 7) - 1;
    const busy = () => D.busy[emp.value] || {};
    const word = n => n + (n === 1 ? " dzień" : " dni");
    const nice = s => s.slice(8) + "." + s.slice(5, 7) + "." + s.slice(0, 4);

    function line(text, bad) { const p = document.createElement("div"); p.textContent = text; if (bad) p.className = "neg"; sum.append(p); }
    function summary() {
      const list = [...chosen].sort();
      field.value = list.join(",");
      sum.innerHTML = "";
      line("Zaznaczono: " + word(list.length));
      const clash = list.filter(d => busy()[d]);
      if (clash.length) line("Te dni mają już inny wpis tego pracownika: " + clash.map(nice).join(", "), true);
      if (!emp.value || !D.limitKinds.includes(kind.value)) return;
      const years = [...new Set(list.map(d => d.slice(0, 4)))];
      (years.length ? years : [D.today.slice(0, 4)]).forEach(y => {
        const b = (D.balances[emp.value] || {})[y], n = list.filter(d => d.startsWith(y)).length;
        if (!b) return;
        if (!b.set) { line("Brak limitu urlopu na " + y + " rok."); return; }
        line("Po zapisaniu zostanie w " + y + " roku: " + word(b.left - n) + (b.left - n < 0 ? " (przekroczony limit)" : ""), b.left - n < 0);
        if (kind.value === "na_zadanie") line("Na żądanie zostanie: " + word(b.od - n) + (b.od - n < 0 ? " (przekroczony limit)" : ""), b.od - n < 0);
      });
    }
    function draw(focusDay) {
      title.textContent = MONTHS[month] + " " + year;
      box.innerHTML = "";
      const names = [], first = (new Date(year, month, 1).getDay() + 6) % 7, count = new Date(year, month + 1, 0).getDate();
      for (let n = 1; n <= count; n++) {
        const key = iso(new Date(year, month, n)), wd = (first + n - 1) % 7, hol = D.holidays[key], taken = busy()[key];
        const b = document.createElement("button");
        b.type = "button"; b.textContent = n; b.dataset.day = key;
        if (n === 1) b.style.gridColumnStart = first + 1;
        if (wd > 4) b.classList.add("we");
        if (hol) { b.classList.add("hol"); names.push(n + " – " + hol); }
        if (key === D.today) b.classList.add("now");
        b.setAttribute("aria-pressed", chosen.has(key));
        const info = [hol, taken].filter(Boolean).join(", ");
        if (info) b.title = info;
        b.setAttribute("aria-label", nice(key) + (info ? ", " + info : ""));
        if (taken && !chosen.has(key)) b.disabled = true;
        b.addEventListener("click", () => { chosen.has(key) ? chosen.delete(key) : chosen.add(key); draw(key); });
        box.append(b);
        if (focusDay === key) b.focus();
      }
      $("[data-holidays]", leaveForm).textContent = names.length ? "Święta: " + names.join(", ") : "";
      summary();
    }
    const move = n => { const d = new Date(year, month + n, 1); year = d.getFullYear(); month = d.getMonth(); draw(); };
    $("[data-prev]", leaveForm).addEventListener("click", () => move(-1));
    $("[data-next]", leaveForm).addEventListener("click", () => move(1));
    $("[data-clear]", leaveForm).addEventListener("click", () => { chosen.clear(); draw(); });
    $$("[data-range]", leaveForm).forEach(btn => btn.addEventListener("click", () => {
      const a = $("#range_from").value, b = $("#range_to").value || a;
      if (!a) { $("#range_from").focus(); return; }
      if (b < a) { $("#range_to").focus(); return; }
      const p = a.split("-").map(Number);
      for (let i = 0; i < 366; i++) {
        const d = new Date(p[0], p[1] - 1, p[2] + i), key = iso(d);
        if (key > b) break;
        if (busy()[key] || (btn.dataset.range === "work" && (d.getDay() % 6 === 0 || D.holidays[key]))) continue;
        chosen.add(key);
      }
      year = p[0]; month = p[1] - 1; draw();
    }));
    let own = resp.value === "" || resp.value === emp.value;
    resp.addEventListener("change", () => { own = false; });
    emp.addEventListener("change", () => { if (own) resp.value = emp.value; draw(); });
    const kindChange = () => { $("#remind-box").hidden = "restricted" in kind.selectedOptions[0].dataset; summary(); };
    kind.addEventListener("change", kindChange);
    leaveForm.addEventListener("submit", e => {
      if (chosen.size) return;
      e.preventDefault(); sum.innerHTML = ""; line("Zaznacz w kalendarzu co najmniej jeden dzień.", true); sum.scrollIntoView({ block: "center" });
    });
    draw(); kindChange();
  }

  /* ---------- Konto użytkownika: uprawnienia ---------- */
  const roleSel = $("[data-role-select]"), permBox = $("#perm-box");
  roleSel && permBox && roleSel.addEventListener("change", () => { permBox.hidden = roleSel.value === "owner"; });
  $$("[data-perm-row]").forEach(row => {
    const boxes = $$("[data-perm]", row), all = $("[data-perm-all]", row);
    const view = boxes.find(b => b.dataset.perm === "view");
    const sync = () => { all.checked = boxes.every(b => b.checked); };
    boxes.forEach(b => b.addEventListener("change", () => {
      if (b !== view && b.checked) view.checked = true;
      if (b === view && !b.checked) boxes.forEach(x => (x.checked = false));
      sync();
    }));
    all.addEventListener("change", () => { boxes.forEach(b => (b.checked = all.checked)); });
    sync();
  });

  /* ---------- Licznik znaków ---------- */
  $$("[data-count]").forEach(out => {
    const ta = document.getElementById(out.dataset.count);
    const upd = () => (out.textContent = ta.value.length);
    ta.addEventListener("input", upd); upd();
  });

  /* ---------- Powiększanie zdjęć ---------- */
  const pdlg = $("#photo-dialog");
  $$("img[data-zoom]").forEach(img => img.addEventListener("click", () => {
    if (!pdlg || !pdlg.showModal) { window.open(img.src, "_blank"); return; }
    $("#photo-dialog-img").src = img.src; pdlg.showModal();
  }));

  /* ---------- Powiadomienia SMS / e-mail ---------- */
  const ndlg = $("#notify-dialog");
  const ua = navigator.userAgent || "";
  const isIOS = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const state = { data: null, channel: "sms", contact: null, firstName: "" };

  function firstName(name) { return (name || "").trim().split(/\s+/)[0] || ""; }
  function fill(tpl) { return (tpl || "").split("{osoba}").join(state.firstName); }

  function renderContacts() {
    const list = $("#notify-contacts");
    list.innerHTML = "";
    const key = state.channel === "sms" ? "phone" : "email";
    const items = state.data.contacts.filter(c => c[key]);
    $("#notify-nocontacts").hidden = items.length > 0;
    $("#notify-nocontacts").textContent = state.channel === "sms"
      ? "Brak osób z numerem telefonu. Uzupełnij telefon w karcie pracownika lub konta."
      : "Brak osób z adresem e-mail. Uzupełnij e-mail w karcie pracownika lub konta.";
    let chosen = items.find(c => state.contact && c.key === state.contact.key) || items.find(c => c.default) || items[0] || null;
    items.forEach(c => {
      const lab = document.createElement("label");
      lab.className = "contact";
      const inp = document.createElement("input");
      inp.type = "radio"; inp.name = "notify-contact"; inp.value = c.key; inp.checked = chosen === c;
      const info = document.createElement("span"); info.className = "cinfo";
      const strong = document.createElement("strong"); strong.textContent = c.name;
      const small = document.createElement("small"); small.textContent = c.info + " · " + c[key] + (c.default ? " · odpowiedzialny" : "");
      info.append(strong, small); lab.append(inp, info); list.append(lab);
      inp.addEventListener("change", () => selectContact(c, true));
    });
    selectContact(chosen, false);
  }

  function selectContact(c, userAction) {
    const prev = state.firstName;
    state.contact = c;
    state.firstName = c ? firstName(c.name) : "";
    const ta = $("#notify-text"), subj = $("#notify-subject");
    const tpl = state.channel === "sms" ? state.data.sms : state.data.email_body;
    if (!userAction || !ta.dataset.edited) {
      ta.value = fill(tpl);
    } else if (prev && state.firstName) {
      ta.value = ta.value.split(prev).join(state.firstName);
    }
    if (!subj.dataset.edited) subj.value = fill(state.data.email_subject);
    $("#notify-send").disabled = !c;
  }

  function setChannel(ch) {
    state.channel = ch;
    $$("[data-channel]", ndlg).forEach(a => a.classList.toggle("active", a.dataset.channel === ch));
    $$("[data-for=email]", ndlg).forEach(el => (el.hidden = ch !== "email"));
    $("#notify-text").dataset.edited = "";
    $("#notify-text").rows = ch === "sms" ? 5 : 9;
    const btn = $("#notify-send");
    btn.querySelector("span").textContent = ch === "sms" ? "Otwórz SMS" : "Otwórz e-mail";
    renderContacts();
  }

  if (ndlg) {
    $("#notify-text").addEventListener("input", e => (e.target.dataset.edited = "1"));
    $("#notify-subject").addEventListener("input", e => (e.target.dataset.edited = "1"));
    $$("[data-channel]", ndlg).forEach(a => a.addEventListener("click", e => { e.preventDefault(); setChannel(a.dataset.channel); }));
    // Ślad w dzienniku zdarzeń: otwarcie SMS / e-maila albo skopiowanie treści.
    async function logNotify(mode, text) {
      const c = state.contact, address = c ? (state.channel === "sms" ? c.phone : c.email) : "";
      const r = await fetch("/api/powiadomienie", {
        method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
        body: JSON.stringify({ csrf, term_id: state.data.term.id, channel: state.channel, mode, recipient: c ? c.name : "", address, text }),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "Błąd zapisu");
    }
    const logError = e => {
      const err = $("#notify-error");
      err.textContent = "Nie udało się zapisać powiadomienia w dzienniku: " + e.message; err.hidden = false;
    };
    $("#notify-send").addEventListener("click", async () => {
      const c = state.contact; if (!c) return;
      const text = $("#notify-text").value.trim();
      const err = $("#notify-error"); err.hidden = true;
      const address = state.channel === "sms" ? c.phone : c.email;
      let url;
      if (state.channel === "sms") {
        url = "sms:" + address + (isIOS ? "&" : "?") + "body=" + encodeURIComponent(text);
      } else {
        url = "mailto:" + encodeURIComponent(address) + "?subject=" + encodeURIComponent($("#notify-subject").value) + "&body=" + encodeURIComponent(text);
      }
      try {
        await logNotify("open", text);
      } catch (e) { logError(e); return; }
      window.location.href = url;
      ndlg.close();
    });
    $("#notify-copy").addEventListener("click", async () => {
      const btn = $("#notify-copy"), label = btn.querySelector("span");
      let text = $("#notify-text").value.trim();
      if (state.channel === "email" && $("#notify-subject").value.trim()) text = $("#notify-subject").value.trim() + "\n\n" + text;
      const ok = await copyText(text);
      label.textContent = ok ? "Skopiowano" : "Nie udało się";
      setTimeout(() => (label.textContent = "Kopiuj"), 1800);
      $("#notify-error").hidden = true;
      if (ok) try { await logNotify("copy", text); } catch (e) { logError(e); }
    });
  }

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); return true; }
    catch (e) {
      const ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select();
      let ok = false; try { ok = document.execCommand("copy"); } catch (e2) {}
      ta.remove(); return ok;
    }
  }

  /* ---------- Tryb ciemny ---------- */
  const root = document.documentElement;
  function themeLabels() {
    $$("[data-theme-label]").forEach(l => (l.textContent = root.dataset.theme === "dark" ? "Tryb jasny" : "Tryb ciemny"));
    const meta = $('meta[name="theme-color"]');
    if (meta) meta.content = root.dataset.theme === "dark" ? "#0F1626" : "#1F3B70";
  }
  themeLabels();
  $$("[data-theme-toggle]").forEach(b => b.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("nz-theme", root.dataset.theme); } catch (e) {}
    themeLabels();
  }));

  /* ---------- Pokazywanie sekcji zależnie od wyboru (np. bramka SMS) ---------- */
  $$("[data-show-group]").forEach(sel => {
    const form = sel.form || document;
    const upd = () => $$("[data-group]", form).forEach(g => (g.hidden = g.dataset.group !== sel.value));
    sel.addEventListener("change", upd); upd();
  });

  $$("[data-notify]").forEach(btn => btn.addEventListener("click", async () => {
    if (!ndlg) return;
    btn.disabled = true;
    try {
      const r = await fetch("/api/terminy/" + btn.dataset.notify + "/powiadomienie", { credentials: "same-origin" });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Błąd");
      state.data = data; state.contact = null;
      $("[data-n=title]", ndlg).textContent = data.term.title;
      $("[data-n=object]", ndlg).textContent = data.term.object;
      $("[data-n=due]", ndlg).textContent = data.term.due;
      $("[data-n=left]", ndlg).textContent = data.term.left;
      $("#notify-error").hidden = true;
      $("#notify-subject").dataset.edited = "";
      setChannel("sms");
      if (ndlg.showModal) ndlg.showModal(); else ndlg.setAttribute("open", "");
    } catch (e) {
      alert("Nie można przygotować powiadomienia: " + e.message);
    } finally { btn.disabled = false; }
  }));

  /* ---------- Aplikacja na telefon (PWA) ---------- */
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")) {
    window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {}));
  }
})();
