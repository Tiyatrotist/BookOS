.pragma library

// Esc/Tab/arrows/chords cannot go through Maliit's text commit, so they are
// posted to the loopback uinput helper (bookos-osk-keys.py).
var URL = "http://127.0.0.1:47311";

function post(path, body) {
    try {
        var x = new XMLHttpRequest();
        x.open("POST", URL + path);
        x.setRequestHeader("X-BookOS-Kbd", "1");
        x.onreadystatechange = function () {
            if (x.readyState === 4 && x.status !== 204)
                console.warn("bookos-osk: " + path + " -> " + x.status);
        };
        x.send(body);
    } catch (e) {
        console.warn("bookos-osk: " + e);
    }
}

function send(combo) { post("/k", combo); }
function releaseAll() { post("/releaseall", ""); }
