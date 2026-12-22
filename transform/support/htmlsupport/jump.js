// Reference search: jumps to references like "Ps 23" or "1 John 2 3".
// The books available in this release are generated into bookmap.js
// (var oebBooks, keyed by space-stripped book name); this file holds the
// names and abbreviations. Unknown or unbuilt books get a message
// instead of a broken link. No dependencies.
(function () {
    // Every book, with common abbreviations that are not simply the start of
    // its name. Keys match those in bookmap.js.
    var names = {
        'Genesis': 'gn', 'Exodus': '', 'Leviticus': 'lv', 'Numbers': 'nm nb',
        'Deuteronomy': 'dt', 'Joshua': 'jsh', 'Judges': 'jg jdg jdgs', 'Ruth': 'rth',
        '1Samuel': '1sm', '2Samuel': '2sm', '1Kings': '1kgs', '2Kings': '2kgs',
        '1Chronicles': '', '2Chronicles': '', 'Ezra': 'er', 'Nehemiah': '',
        'Esther': '', 'Job': 'jb', 'Psalms': 'pss psm', 'Proverbs': 'prv',
        'Ecclesiastes': 'qoh', 'SongofSolomon': 'songofsongs sg sos canticles',
        'Isaiah': '', 'Jeremiah': 'jr', 'Lamentations': '', 'Ezekiel': 'ezk',
        'Daniel': 'dn', 'Hosea': '', 'Joel': 'jl', 'Amos': '', 'Obadiah': '',
        'Jonah': 'jnh', 'Micah': 'mc', 'Nahum': '', 'Habakkuk': 'hk hb',
        'Zephaniah': 'zp zph', 'Haggai': 'hg', 'Zechariah': 'zc zch',
        'Malachi': 'ml', 'Matthew': 'mt', 'Mark': 'mk mrk', 'Luke': 'lk',
        'John': 'j jn jhn', 'Acts': 'actsoftheapostles', 'Romans': 'rm',
        '1Corinthians': '', '2Corinthians': '', 'Galatians': '', 'Ephesians': '',
        'Philippians': 'php', 'Colossians': 'cl', '1Thessalonians': '1ths',
        '2Thessalonians': '2ths', '1Timothy': '1tm', '2Timothy': '2tm',
        'Titus': 'tt', 'Philemon': 'pm phlm phm', 'Hebrews': '', 'James': 'js jas jm',
        '1Peter': '1pt', '2Peter': '2pt', '1John': '1jn 1jhn', '2John': '2jn 2jhn',
        '3John': '3jn 3jhn', 'Jude': 'jd', 'Revelation': 'rv apocalypse'
    };
    var ordinals = { 'i': '1', 'ii': '2', 'iii': '3', '1st': '1', '2nd': '2',
                     '3rd': '3', 'first': '1', 'second': '2', 'third': '3' };

    // The bookmap key for a typed name. Where the start of a name fits
    // several books prefer one in this release.
    function findBook(name) {
        var key;
        for (key in names) {
            if (key.toLowerCase() === name || names[key].split(' ').indexOf(name) >= 0) { return key; }
        }
        for (key in oebBooks) {
            if (key.toLowerCase().indexOf(name) === 0) { return key; }
        }
        for (key in names) {
            if (key.toLowerCase().indexOf(name) === 0) { return key; }
        }
        return null;
    }

    function pad(n) {
        return ('000' + n).slice(-3);
    }

    // Accepts eg "Ps 23", "ps23:4", "1 John 2 3", "I Cor 13.4-7", "Jn 3v16".
    // Returns null if it cannot be read, else the book key and any numbers.
    function parse(raw) {
        var text = raw.toLowerCase().trim().replace(/^(iii|ii|i|1st|2nd|3rd|first|second|third)\s+/,
            function (all, word) { return ordinals[word]; });
        var m = /^([1-3]?\s*[a-z][a-z\s]*?)[.\s]*(?:(\d+)(?:[\s:.,v]+(\d+))?.*)?$/.exec(text);
        if (!m) { return null; }
        var key = findBook(m[1].replace(/\s+/g, ''));
        return key && { key: key, first: parseInt(m[2], 10), second: parseInt(m[3], 10) };
    }

    // "1 John 2 3" -> "1-john.html#002003"; null when no built book matches.
    function lookup(raw) {
        if (typeof oebBooks === 'undefined') { return null; }
        var ref = parse(raw);
        if (!ref || !oebBooks[ref.key]) { return null; }
        return oebBooks[ref.key] + '#' + pad(ref.first || 1) + pad(ref.second || 1);
    }

    document.addEventListener('DOMContentLoaded', function () {
        var form = document.getElementById('navform');
        var input = document.getElementById('txtSearch');
        if (!form || !input) { return; }
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            var target = lookup(input.value);
            if (target) {
                window.location.href = target;
                return;
            }
            var msg = form.querySelector('.jumpmsg');
            if (!msg) {
                msg = document.createElement('small');
                msg.className = 'jumpmsg';
                msg.setAttribute('aria-live', 'polite');
                form.appendChild(msg);
            }
            msg.textContent = 'Book not found in this release';
        });
    });
})();
