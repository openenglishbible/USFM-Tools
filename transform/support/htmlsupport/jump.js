// Reference search: jumps to references like "Ps 23" or "1 John 2 3".
// The books available in this release are generated into bookmap.js
// (var oebBooks, keyed by space-stripped book name); this file holds the
// names and abbreviations. References to anything not in this
// release get a message instead of a broken link. No dependencies.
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

    function count(n, thing) {
        return n + ' ' + thing + (n === 1 ? '' : 's');
    }

    // "1 John 2 3" -> { target: "1-john.html#002003" }, or { message: ... }
    // when there is no such place in this release.
    function lookup(raw) {
        var ref = parse(raw);
        if (!ref) { return { message: 'Sorry, that reference was not recognised' }; }
        var name = ref.key.replace(/^(\d)/, '$1 ').replace('SongofSolomon', 'Song of Solomon');
        var book = oebBooks[ref.key];
        if (!book) { return { message: name + ' is not in this release' }; }
        var verses = book[1];   // number of verses in each chapter
        var chapter = isNaN(ref.first) ? 1 : ref.first;
        var verse = isNaN(ref.second) ? 1 : ref.second;
        if (verses.length === 1 && isNaN(ref.second)) {
            // "Jude 5" means verse 5
            verse = chapter;
            chapter = 1;
        }
        if (chapter < 1 || chapter > verses.length) {
            return { message: name + ' has ' + count(verses.length, 'chapter') };
        }
        if (!verses[chapter - 1]) {
            return { message: name + ' ' + chapter + ' is not in this release' };
        }
        if (verse < 1 || verse > verses[chapter - 1]) {
            return { message: name + ' ' + chapter + ' has ' + count(verses[chapter - 1], 'verse') };
        }
        return { target: book[0] + '#' + pad(chapter) + pad(verse) };
    }

    document.addEventListener('DOMContentLoaded', function () {
        var form = document.getElementById('navform');
        var input = document.getElementById('txtSearch');
        if (!form || !input) { return; }
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            if (!input.value.trim() || typeof oebBooks === 'undefined') { return; }
            var found = lookup(input.value);
            if (found.target) {
                window.location.href = found.target;
                return;
            }
            var msg = form.querySelector('.jumpmsg');
            if (!msg) {
                msg = document.createElement('small');
                msg.className = 'jumpmsg';
                msg.setAttribute('aria-live', 'polite');
                form.appendChild(msg);
            }
            msg.textContent = found.message;
        });
    });
})();
