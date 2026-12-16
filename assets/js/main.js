// Mobile navigation toggle
document.addEventListener("DOMContentLoaded", function () {
  // Language: English (default) / Korean. Content carries <span class="en">/<span class="ko"> pairs;
  // the "ko" class on <html> (set before paint by the inline head script) picks which one shows.
  var root = document.documentElement;
  var titleEn = document.title, titleKo = (document.querySelector('meta[name="title-ko"]') || {}).content;
  var setLang = function (ko) {
    root.classList.toggle("ko", ko);
    root.lang = ko ? "ko" : "en";
    if (titleKo) document.title = ko ? titleKo : titleEn;
    try { sessionStorage.setItem("lang", ko ? "ko" : "en"); } catch (e) {}
  };
  if (root.classList.contains("ko") && titleKo) document.title = titleKo;
  var langBtn = document.querySelector(".lang-toggle");
  if (langBtn) langBtn.addEventListener("click", function () { setLang(!root.classList.contains("ko")); });
  var L = function (en, ko) { return '<span class="en">' + en + '</span><span class="ko">' + ko + '</span>'; };

  var btn = document.querySelector(".nav-toggle");
  var nav = document.querySelector(".nav");
  if (btn && nav) {
    btn.addEventListener("click", function () {
      nav.classList.toggle("open");
    });
  }

  // News: show the latest 5, fold the rest
  var news = document.querySelector(".news");
  if (news && news.children.length > 5) {
    news.classList.add("collapsed");
    var more = document.createElement("button");
    more.className = "news-toggle";
    var MORE = L("Show more", "더 보기"), LESS = L("Show less", "접기");
    more.innerHTML = MORE;
    more.addEventListener("click", function () {
      var collapsed = news.classList.toggle("collapsed");
      more.innerHTML = collapsed ? MORE : LESS;
    });
    news.after(more);
  }

  // Gallery: each year can fold behind a "Show N events" button; the latest year starts open
  document.querySelectorAll(".gallery-fold").forEach(function (g, idx) {
    var n = g.children.length;
    var label = L("Show " + n + (n === 1 ? " event" : " events"), "행사 " + n + "개 보기"), less = L("Show less", "접기");
    if (idx > 0) g.classList.add("collapsed");
    var btn = document.createElement("button");
    btn.className = "news-toggle gallery-fold-toggle";
    btn.innerHTML = idx > 0 ? label : less;
    btn.addEventListener("click", function () {
      var collapsed = g.classList.toggle("collapsed");
      btn.innerHTML = collapsed ? label : less;
    });
    g.after(btn);
  });

  // Research Impact: count numbers up and grow bars when the block scrolls into view
  var animBlocks = document.querySelectorAll("[data-animate]");
  if (animBlocks.length && "IntersectionObserver" in window &&
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    var countUp = function (el) {
      var end = parseInt(el.getAttribute("data-count"), 10) || 0;
      var t0 = null, dur = 1200;
      var step = function (t) {
        if (t0 === null) t0 = t;
        var p = Math.min((t - t0) / dur, 1);
        el.textContent = Math.round(end * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    };
    animBlocks.forEach(function (block) {
      block.classList.add("pre");
      block.querySelectorAll("[data-count]").forEach(function (el) { el.textContent = "0"; });
      block.querySelectorAll(".stat, .keywords li").forEach(function (el, i) { el.style.transitionDelay = (i * 60) + "ms"; });
      block.querySelectorAll(".bars .b").forEach(function (el, i) { el.style.transitionDelay = (i * 70) + "ms"; });
      block.querySelectorAll(".keywords li").forEach(function (el, i) {
        el.style.setProperty("--d", (i * 60) + "ms");
      });
    });
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        io.unobserve(e.target);
        e.target.classList.remove("pre");
        e.target.querySelectorAll("[data-count]").forEach(countUp);
        // Clear stagger delays afterwards so hover effects respond instantly
        setTimeout(function () {
          e.target.querySelectorAll(".stat, .keywords li, .bars .b").forEach(function (el) { el.style.transitionDelay = ""; });
        }, 2000);
      });
    }, { threshold: 0.3 });
    animBlocks.forEach(function (b) { io.observe(b); });
  }

  // Home terminal: type "cat README.md", then stream its output
  var cmd = document.querySelector(".term-body .cmd");
  var readme = document.querySelector(".term-body .readme");
  var last = document.querySelector(".term-body .last");
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (cmd && readme && last && !reduce) {
    var cmdText = cmd.textContent;
    var cursor = last.querySelector(".cursor");
    // Keep README markup (highlighted keywords): type through its text nodes in order
    var walker = document.createTreeWalker(readme, NodeFilter.SHOW_TEXT);
    var nodes = [];
    // Only the language on screen is typed; the hidden one keeps its text
    var hiddenLang = root.classList.contains("ko") ? ".en" : ".ko";
    while (walker.nextNode()) {
      if (walker.currentNode.parentElement.closest(hiddenLang)) continue;
      nodes.push({ node: walker.currentNode, text: walker.currentNode.nodeValue });
    }
    var clearReadme = function () { nodes.forEach(function (n) { n.node.nodeValue = ""; }); };
    var fillReadme = function () { nodes.forEach(function (n) { n.node.nodeValue = n.text; }); };

    readme.style.minHeight = readme.offsetHeight + "px";
    cmd.textContent = "";
    clearReadme();
    last.style.visibility = "hidden";
    cmd.after(cursor);

    // Re-measure once web fonts are in, if output hasn't started yet
    var started = false;
    (document.fonts ? document.fonts.ready : Promise.resolve()).then(function () {
      if (started) return;
      readme.style.minHeight = "";
      fillReadme();
      readme.style.minHeight = readme.offsetHeight + "px";
      clearReadme();
    });

    var typeCmd = function (i, done) {
      cmd.textContent = cmdText.slice(0, i);
      if (i < cmdText.length) setTimeout(function () { typeCmd(i + 1, done); }, 85);
      else done();
    };
    var typeReadme = function (n, i, done) {
      if (n >= nodes.length) return done();
      var cur = nodes[n];
      cur.node.nodeValue = cur.text.slice(0, i);
      if (i < cur.text.length) setTimeout(function () { typeReadme(n, i + 1, done); }, 6);
      else typeReadme(n + 1, 0, done);
    };

    setTimeout(function () {
      typeCmd(1, function () {
        setTimeout(function () {
          started = true;
          cursor.remove();
          typeReadme(0, 0, function () {
            last.appendChild(cursor);
            last.style.visibility = "";
            readme.style.minHeight = "";
          });
        }, 350);
      });
    }, 900);
  }
  // Media protection: block right-click, drag, long-press save and video download
  var isMedia = function (el) { return el && el.closest && el.closest("img, video, .lightbox"); };
  document.addEventListener("contextmenu", function (e) { if (isMedia(e.target)) e.preventDefault(); });
  document.addEventListener("dragstart", function (e) { if (isMedia(e.target)) e.preventDefault(); });
  document.querySelectorAll("img").forEach(function (img) { img.setAttribute("draggable", "false"); });
  document.querySelectorAll("video").forEach(function (v) {
    v.setAttribute("controlsList", "nodownload noplaybackrate");
    v.setAttribute("disablePictureInPicture", "");
  });

  // Full-size photos open in an in-page viewer instead of a raw image tab
  var links = document.querySelectorAll('a[href$=".jpg"], a[href$=".jpeg"], a[href$=".png"]');
  if (links.length) {
    var box = document.createElement("div");
    box.className = "lightbox";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.innerHTML = '<button class="lightbox-close" aria-label="Close">&times;</button><img alt="" draggable="false">';
    document.body.appendChild(box);
    var big = box.querySelector("img");
    var close = function () { box.classList.remove("open"); big.removeAttribute("src"); document.body.style.overflow = ""; };
    box.addEventListener("click", function (e) { if (e.target !== big) close(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    links.forEach(function (a) {
      a.addEventListener("click", function (e) {
        e.preventDefault();
        var thumb = a.querySelector("img");
        big.src = a.getAttribute("href");
        big.alt = thumb ? thumb.alt : "";
        box.classList.add("open");
        document.body.style.overflow = "hidden";
      });
    });
  }

  // Conferences: D-day countdowns, KST times, area filter
  var confTable = document.querySelector(".conf-table");
  if (confTable) {
    var now = Date.now(), DAY = 86400000;
    var kst = function (ms) {
      var d = new Date(ms + 9 * 3600000);
      var mon = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][d.getUTCMonth()];
      var hh = ("0" + d.getUTCHours()).slice(-2), mm = ("0" + d.getUTCMinutes()).slice(-2);
      return "(KST " + mon + " " + d.getUTCDate() + ", " + hh + ":" + mm + ")";
    };
    confTable.querySelectorAll(".kst[data-utc]").forEach(function (el) {
      el.textContent = kst(Date.parse(el.dataset.utc));
    });
    confTable.querySelectorAll(".conf-dl[data-utc]").forEach(function (el) {
      if (Date.parse(el.dataset.utc) < now) el.classList.add("passed");
    });
    confTable.querySelectorAll(".conf-dday[data-utc]").forEach(function (el) {
      var t = Date.parse(el.dataset.utc), left = t - now;
      if (left < 0) { el.innerHTML = L("passed", "마감"); el.classList.add("past"); return; }
      var days = Math.floor(left / DAY);
      el.textContent = days === 0 ? "D-day" : "D-" + days;
      if (days <= 14) el.classList.add("soon");
      else if (days <= 45) el.classList.add("near");
    });
    // Month calendar: last month through 12 months ahead, with a "today" line
    var calBox = document.querySelector(".conf-cal"), calData = document.getElementById("conf-data");
    if (calBox && calData) {
      var MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      var today = new Date(), y0 = today.getFullYear(), m0 = today.getMonth() - 1, NM = 13;
      var t0 = Date.UTC(y0, m0, 1), t1 = Date.UTC(y0, m0 + NM, 1);
      var pct = function (t) { return ((t - t0) / (t1 - t0) * 100).toFixed(3) + "%"; };
      var inWin = function (t) { return t >= t0 && t < t1; };
      var fmt = function (t) { var d = new Date(t + 9 * 3600000); return MON[d.getUTCMonth()] + " " + d.getUTCDate() + ", " + d.getUTCFullYear(); };
      var el = function (tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; };
      var grid = function () {
        var g = el("div", "cal-grid");
        for (var i = 0; i < NM; i++) {
          var c = el("div", "cal-col" + (i === 1 ? " now" : ""));
          c.style.left = pct(Date.UTC(y0, m0 + i, 1));
          c.style.width = (100 / NM) + "%";
          g.appendChild(c);
        }
        return g;
      };
      var head = el("div", "cal-row cal-head");
      head.appendChild(el("div", "cal-label"));
      var ht = el("div", "cal-track");
      ht.appendChild(grid());
      for (var i = 0; i < NM; i++) {
        var d = new Date(Date.UTC(y0, m0 + i, 1)), mi = d.getUTCMonth();
        var lab = el("div", "cal-month");
        lab.innerHTML = L(MON[mi], (mi + 1) + "월");
        if (i === 0 || mi === 0) lab.appendChild(el("span", "cal-year", " " + String(d.getUTCFullYear()).slice(2)));
        lab.style.left = pct(d.getTime()); lab.style.width = (100 / NM) + "%";
        ht.appendChild(lab);
      }
      head.appendChild(ht);
      calBox.appendChild(head);
      var body = el("div", "cal-body");
      JSON.parse(calData.textContent).forEach(function (c) {
        var row = el("div", "cal-row conf-cal-row"); row.dataset.area = c.area;
        var lab = el("div", "cal-label");
        var a = el("a", null, c.name + (c.year ? " " + c.year : "")); a.href = c.link || "#"; a.target = "_blank"; a.rel = "noopener";
        lab.appendChild(a); row.appendChild(lab);
        var tr = el("div", "cal-track"); tr.appendChild(grid());
        c.confs.forEach(function (x) {
          var s = Date.parse(x.start + "T00:00:00+09:00"), e = Date.parse(x.end + "T23:59:59+09:00");
          if (e < t0 || s >= t1) return;
          var b = el("div", "cal-conf" + (x.expected ? " expected" : ""));
          b.style.left = pct(Math.max(s, t0));
          b.style.width = "calc(" + pct(Math.min(e, t1)) + " - " + pct(Math.max(s, t0)) + " + 4px)";
          b.title = x.label + ": " + x.start + " ~ " + x.end + (x.place ? " · " + x.place : "");
          tr.appendChild(b);
        });
        c.deadlines.forEach(function (x) {
          var t = Date.parse(x.utc);
          if (x.abs && inWin(Date.parse(x.abs))) {
            var ta = Date.parse(x.abs), ab = el("div", "cal-abs" + (ta < now ? " past" : ""));
            ab.style.left = pct(ta); ab.title = x.label + " abstract: " + fmt(ta) + " (KST)";
            tr.appendChild(ab);
          }
          if (!inWin(t)) return;
          var left = (t - now) / DAY;
          var m = el("div", "cal-dl" + (t < now ? " past" : left <= 14 ? " soon" : left <= 45 ? " near" : ""));
          m.style.left = pct(t);
          m.title = x.label + " deadline: " + fmt(t) + " (KST)" + (t >= now ? " · D-" + Math.floor(left) : "");
          tr.appendChild(m);
          if (t >= now) { var tag = el("span", "cal-tag", "D-" + Math.floor(left)); tag.style.left = pct(t); tr.appendChild(tag); }
        });
        if (c.expected && inWin(Date.parse(c.expected))) {
          var ex = el("div", "cal-dl expected"); ex.style.left = pct(Date.parse(c.expected));
          ex.title = c.name + " deadline expected ~" + MON[new Date(Date.parse(c.expected)).getUTCMonth()] + " (based on last year)";
          tr.appendChild(ex);
        }
        row.appendChild(tr); body.appendChild(row);
      });
      var line = el("div", "cal-today"); line.style.left = "calc(var(--cal-label) + (100% - var(--cal-label)) * " + ((now - t0) / (t1 - t0)).toFixed(4) + ")";
      var tl = el("span"); tl.innerHTML = L("Today", "오늘"); line.appendChild(tl);
      body.appendChild(line);
      calBox.appendChild(body);
      var lg = el("div", "cal-legend");
      lg.innerHTML = '<span><i class="cal-dl"></i>' + L("Deadline", "제출 마감") + '</span><span><i class="cal-dl expected"></i>' + L("Expected deadline", "예상 마감") + '</span>' +
        '<span><i class="cal-abs"></i>' + L("Abstract", "초록 마감") + '</span><span><i class="cal-conf"></i>' + L("Conference", "학회 기간") + '</span><span><i class="cal-conf expected"></i>' + L("Expected conference", "예상 학회 기간") + '</span>';
      calBox.after(lg);
    }

    document.querySelectorAll(".conf-filter button").forEach(function (b) {
      b.addEventListener("click", function () {
        document.querySelectorAll(".conf-filter button").forEach(function (x) { x.classList.toggle("on", x === b); });
        var a = b.dataset.area;
        document.querySelectorAll(".conf-table tbody tr, .conf-cal-row").forEach(function (tr) {
          tr.hidden = a !== "all" && tr.dataset.area !== a;
        });
      });
    });
  }
});
