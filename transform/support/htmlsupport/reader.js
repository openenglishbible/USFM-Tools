// Reader conveniences for book pages: verse permalinks and per-book
// reading-position memory. No dependencies.
(function () {
    var page = location.pathname.split('/').pop();
    var store = 'pos:' + page;

    // Clicking a verse or chapter number puts its fragment in the address
    // bar without scrolling, so the link can be copied and shared. Without
    // JS the plain anchor still works (it just also scrolls).
    document.addEventListener('click', function (event) {
        if (!event.target.closest) { return; }
        var link = event.target.closest('a.verse, a.chapter');
        if (!link) { return; }
        event.preventDefault();
        try { history.replaceState(null, '', link.getAttribute('href')); } catch (e) {}
    });

    // Verse numbers and footnotes sit in the margins, level with their place
    // in the text. Where verses share a line set their numbers side by side.
    function spaceNumbers() {
        var links = Array.prototype.slice.call(document.querySelectorAll('a.verse, a.chapter'));
        links.forEach(function (a) { a.style.left = a.style.width = ''; });
        var range = document.createRange();
        var items = links.map(function (a) {
            range.selectNodeContents(a);
            var text = range.getBoundingClientRect();
            var box = a.getBoundingClientRect();
            return { a: a, top: box.top, bottom: box.bottom, column: box.width, width: text.width };
        });
        var gap = parseFloat(getComputedStyle(document.documentElement).fontSize) * 0.3;
        for (var i = 0; i < items.length; i = j) {
            var j = i + 1;
            while (j < items.length && items[j].top < (items[j - 1].top + items[j - 1].bottom) / 2 &&
                   items[j].bottom > items[j - 1].top) { j++; }
            if (j - i < 2) { continue; }
            var right = items[i].column;
            for (var k = j - 1; k >= i; k--) {
                right -= items[k].width;
                items[k].a.style.left = right + 'px';
                items[k].a.style.width = (items[k].width + 1) + 'px';
                right -= gap;
            }
        }
    }
    // Move a footnote down where it would run into the one above. On narrow
    // screens notes open inline instead, so need no adjustment.
    function spaceNotes() {
        var notes = Array.prototype.slice.call(document.querySelectorAll('.rightnote'));
        notes.forEach(function (n) { n.style.marginTop = ''; });
        if (!notes.length || getComputedStyle(notes[0]).position !== 'absolute') { return; }
        var boxes = notes.map(function (n) { return n.getBoundingClientRect(); });
        var bottom = -Infinity;
        notes.forEach(function (n, i) {
            var shift = Math.max(0, bottom - boxes[i].top);
            if (shift) { n.style.marginTop = shift + 'px'; }
            bottom = boxes[i].bottom + shift + 6;
        });
    }
    function spaceMargins() { spaceNumbers(); spaceNotes(); }
    document.addEventListener('DOMContentLoaded', function () {
        spaceMargins();
        // Switching font can move the text without changing the body size
        var button = document.getElementById('fonttoggle');
        if (button) { button.addEventListener('click', function () { setTimeout(spaceMargins, 0); }); }
        if (document.fonts && document.fonts.addEventListener) {
            document.fonts.ready.then(spaceMargins);
            document.fonts.addEventListener('loadingdone', spaceMargins);
        }
        // Resizing the window or opening a note changes the body size
        if (window.ResizeObserver) { new ResizeObserver(spaceMargins).observe(document.body); }
    });

    // Remember how far down the page the reader was, per book.
    function save() {
        try { localStorage.setItem(store, String(Math.round(window.scrollY))); } catch (e) {}
    }
    var pending = null;
    window.addEventListener('scroll', function () {
        if (pending !== null) { return; }
        pending = window.setTimeout(function () { pending = null; save(); }, 500);
    }, { passive: true });
    window.addEventListener('pagehide', save);

    // Restore on return - but never override an explicit #reference.
    document.addEventListener('DOMContentLoaded', function () {
        if (location.hash) { return; }
        var saved = NaN;
        try { saved = parseInt(localStorage.getItem(store), 10); } catch (e) {}
        if (saved > 200) {
            window.scrollTo(0, saved);
        }
    });
})();
