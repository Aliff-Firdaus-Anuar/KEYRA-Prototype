(function () {
  try {
    var d = document.documentElement;
    var t = localStorage.getItem("keyra_theme");
    var m = localStorage.getItem("keyra_motion");
    var s = localStorage.getItem("keyra_size");
    if (t === "light" || t === "dark") d.setAttribute("data-theme", t);
    if (m === "off" || m === "on") d.setAttribute("data-motion", m);
    if (s === "1" || s === "2" || s === "3" || s === "4") d.setAttribute("data-size", s);
  } catch (e) {
    /* ignore storage restrictions */
  }
})();
