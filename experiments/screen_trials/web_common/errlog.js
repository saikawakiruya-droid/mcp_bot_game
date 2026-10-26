// ページの例外をサーバーの /log へ送る(確認用)。モジュールより先に普通の script として読む。
(function () {
  const send = (m) => fetch("/log", { method: "POST", body: JSON.stringify({ m: String(m) }) });
  window.addEventListener("error", (e) => send("error: " + e.message + " @" + e.filename + ":" + e.lineno));
  window.addEventListener("unhandledrejection", (e) => send("rejection: " + (e.reason && e.reason.stack || e.reason)));
  window.__log = send;
})();
