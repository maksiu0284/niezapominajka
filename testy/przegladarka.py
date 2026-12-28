"""Pomocnicze do testów w prawdziwej przeglądarce (Playwright + Chromium): budowa stron, wyjście poza ekran,
zrzuty i wysyłanie formularzy. Dane wyłącznie fikcyjne. Gdy Playwright albo Chromium nie są dostępne,
testy korzystające z tego pliku są pomijane.

Zrzuty: NIEZAPOMINAJKA_ZRZUTY=folder (domyślnie folder tymczasowy testu).
"""
import os
import re
from html.parser import HTMLParser

SZEROKOSCI = (320, 360, 390, 768, 1024, 1366, 1920)

# Długie dane: polskie znaki i ciągi bez spacji (punkt 6 poprawek 1.2.0).
DLUGI_CIAG = "Bardzodługiciągbezspacjiżółćgęśląjaźń" * 4
DLUGA_FIRMA = ("Przedsiębiorstwo Produkcyjno-Usługowo-Handlowe „Żółta Gęśla Jaźń” Źdźbło i Wspólnicy "
               "Spółka z ograniczoną odpowiedzialnością Spółka komandytowa")


def playwright_albo_pomin():
    import pytest
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("brak biblioteki playwright (wymagania/testy.txt)")
    p = sync_playwright().start()
    try:
        exe = os.environ.get("NIEZAPOMINAJKA_TEST_CHROME") or None
        b = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
    except Exception as exc:  # brak przeglądarki w środowisku
        p.stop()
        pytest.skip(f"brak Chromium dla Playwright: {str(exc)[:120]}")
    return p, b


# ------------------------------------------------------------------ budowa HTML (bez przeglądarki)
class _Budowa(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stos, self.bledy, self.ids = [], [], {}
        self.selecty = []  # [nazwa/id, liczba opcji, wymagany]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and "form" in self.stos:
            self.bledy.append("formularz w formularzu")
        if "select" in self.stos and tag not in ("option", "optgroup"):
            self.bledy.append(f"<{tag}> wewnątrz <select> {self.selecty[-1][0] if self.selecty else ''}")
        if tag == "select":
            self.selecty.append([a.get("id") or a.get("name") or "?", 0, "required" in a])
        if tag == "option" and self.selecty and "select" in self.stos:
            self.selecty[-1][1] += 1
        if a.get("id"):
            self.ids[a["id"]] = self.ids.get(a["id"], 0) + 1
        if tag not in self.VOID:
            self.stos.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID and self.stos and self.stos[-1] == tag:
            self.stos.pop()

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if tag in self.stos:
            while self.stos:
                if self.stos.pop() == tag:
                    break


def bledy_budowy(html):
    """Lista błędów budowy strony: formularz w formularzu, w <select> coś innego niż option/optgroup,
    lista wyboru bez pozycji, powtórzony identyfikator elementu."""
    p = _Budowa()
    p.feed(html)
    bledy = list(p.bledy)
    bledy += [f"lista wyboru {n} bez pozycji" for n, ile, _ in p.selecty if ile == 0]
    bledy += [f"powtórzony id={k} ({v}×)" for k, v in p.ids.items() if v > 1]
    return bledy


# ------------------------------------------------------------------ pomiar w przeglądarce
POMIAR_JS = r"""
() => {
  const de = document.documentElement, W = de.clientWidth, H = innerHeight;
  const out = {sw: de.scrollWidth, cw: W, bad: [], covered: []};
  const visible = el => { const s = getComputedStyle(el); return s.visibility !== "hidden" && s.display !== "none" && s.opacity !== "0"; };
  const scrollBox = el => {
    for (let p = el.parentElement; p && p !== document.body && p !== de; p = p.parentElement) {
      const s = getComputedStyle(p);
      if (/(auto|scroll|hidden|clip)/.test(s.overflowX)) {
        const r = p.getBoundingClientRect();
        if (r.left >= -1 && r.right <= W + 1) return true;   // przycięte przez ramkę mieszczącą się na ekranie
      }
    }
    return false;
  };
  const opis = el => el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") +
    (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : "") +
    " „" + (el.textContent || "").trim().slice(0, 40) + "”";
  for (const el of document.body.querySelectorAll("*")) {
    if (el.closest("dialog:not([open]), details:not([open]) > :not(summary), [hidden], template, svg *")) continue;
    const drawer = el.closest(".sidebar");   // zamknięte menu boczne na telefonie jest celowo poza ekranem
    if (drawer && drawer.getBoundingClientRect().right <= 1) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || !visible(el)) continue;
    if (r.right > W + 1 || r.left < -1) {
      if (!scrollBox(el)) out.bad.push(opis(el) + ` [${Math.round(r.left)}–${Math.round(r.right)} przy ${W}]`);
    }
  }
  // Dolny pasek (telefon) nie zasłania ostatnich pól ani przycisków po przewinięciu na dół.
  scrollTo(0, de.scrollHeight);
  const bars = [...document.querySelectorAll(".bottombar")].filter(b => visible(b) && b.getBoundingClientRect().height > 0);
  if (bars.length) {
    const top = bars[0].getBoundingClientRect().top;
    const ctrls = [...document.querySelectorAll("main button, main input:not([type=hidden]), main select, main textarea, main a.btn")]
      .filter(e => visible(e) && e.getBoundingClientRect().height > 0 && !e.closest("dialog:not([open]), [hidden], details:not([open])"));
    const last = ctrls[ctrls.length - 1];
    if (last && last.getBoundingClientRect().bottom > top + 1) out.covered.push(opis(last));
  }
  scrollTo(0, 0);
  return out;
}
"""


def zmierz(page):
    return page.evaluate(POMIAR_JS)


def nazwa_pliku(url):
    return re.sub(r"[^A-Za-z0-9]+", "_", url).strip("_") or "pulpit"
