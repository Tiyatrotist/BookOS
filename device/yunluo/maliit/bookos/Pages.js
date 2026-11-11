.pragma library

// Key data for the three pages. Every row sums to 13 units. Shifted labels are
// explicit because JS toUpperCase maps i -> I, but Turkish needs i -> İ.
// t: char | shift | bksp | enter | space | lang | page | hk (helper key) | gap
// l/s: label / shifted label, h: corner hint, w: width units, n: helper key name, p: target page

function ch(l, s, h) { return { t: "char", l: l, s: s, h: h || "", w: 1 }; }
function ex(t, l, w, more) {
    var k = { t: t, l: l, s: l, h: "", w: w };
    for (var p in more) k[p] = more[p];
    return k;
}
function run(lo, up) {
    var out = [];
    for (var i = 0; i < lo.length; i++) out.push(ch(lo[i], up[i]));
    return out;
}
function hk(l, n, w) { return ex("hk", l, w, { n: n }); }

var DIGIT_SHIFT = "!'^+%&/()=";
function digits() {
    var out = [];
    for (var i = 0; i < 10; i++) out.push(ch("1234567890"[i], DIGIT_SHIFT[i], DIGIT_SHIFT[i]));
    out.push(ch("-", "_", "_"));
    out.push(ex("bksp", "", 2, { g: "bksp" }));
    return out;
}

function bottom(first, target) {
    return [ex("page", first, 2, { p: target }), ex("page", "Fn", 1, { p: "fn" }),
            ex("lang", "", 1, { g: "globe" }), ex("space", " ", 6),
            ch("@", "@"), ch("?", "?"), ch("!", "!")];
}

function sym(str) {
    var out = [];
    for (var i = 0; i < str.length; i++) out.push(ch(str[i], str[i]));
    return out;
}

var PAGES = {
    abc: [
        digits(),
        run("qwertyuıopğü", "QWERTYUIOPĞÜ").concat([ch("'", "\"")]),
        run("asdfghjklşi", "ASDFGHJKLŞİ").concat([ex("enter", "", 2, { g: "enter" })]),
        [ex("shift", "", 2, { g: "shift" })].concat(run("zxcvbnmöç", "ZXCVBNMÖÇ"),
            [ch(".", ":", ":"), ch(",", ";", ";")]),
        bottom("?123", "sym")
    ],
    sym: [
        digits(),
        sym("@#₺$€%&*()=£¥"),
        sym("~`|\\{}[]<>^").concat([ex("enter", "", 2, { g: "enter" })]),
        sym("!?:;\"'_/+-.,°"),
        bottom("ABC", "abc")
    ],
    fn: [
        [hk("F1", "f1", 2), hk("F2", "f2", 2), hk("F3", "f3", 2), hk("F4", "f4", 2),
         hk("F5", "f5", 2), hk("F6", "f6", 2), ex("gap", "", 1)],
        [hk("F7", "f7", 2), hk("F8", "f8", 2), hk("F9", "f9", 2), hk("F10", "f10", 2),
         hk("F11", "f11", 2), hk("F12", "f12", 2), ex("gap", "", 1)],
        [hk("Home", "home", 2), hk("End", "end", 2), hk("PgUp", "pgup", 2), hk("PgDn", "pgdn", 2),
         hk("Ins", "ins", 2.5), hk("Del", "del", 2.5)],
        [hk("Esc", "esc", 3), hk("Tab", "tab", 3), ex("enter", "", 3, { g: "enter" }),
         ex("bksp", "", 4, { g: "bksp" })],
        [ex("page", "ABC", 2, { p: "abc" }), ex("page", "?123", 2, { p: "sym" }),
         ex("lang", "", 1, { g: "globe" }), ex("space", " ", 8)]
    ]
};

// Precompute each key's x offset in units so the QML only multiplies.
for (var name in PAGES) {
    PAGES[name].forEach(function (row) {
        var x = 0;
        row.forEach(function (k) { k.x = x; x += k.w; });
    });
}

function rows(page) { return PAGES[page] || PAGES.abc; }
