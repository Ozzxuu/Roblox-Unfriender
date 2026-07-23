(async () => {
  const KEEP = new Set([]);

  const DELAY = 8000, JITTER = 4000, BATCH = 20, BATCH_PAUSE = 90000;

  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const me = await (await fetch("https://users.roblox.com/v1/users/authenticated", { credentials: "include" })).json();
  KEEP.add(me.id);
  const friends = (await (await fetch(`https://friends.roblox.com/v1/users/${me.id}/friends`, { credentials: "include" })).json()).data;
  const targets = friends.filter(f => !KEEP.has(f.id));
  console.log(`${targets.length} to remove, ${friends.length - targets.length} kept.`);
  if (!targets.length) return;
  if (!confirm(`Remove ${targets.length} friends? This cannot be undone.`)) return;

  let tok = (await fetch("https://auth.roblox.com/v2/logout", { method: "POST", credentials: "include" })).headers.get("x-csrf-token");

  let ok = 0, since = 0, backoff = 60000, floods = 0;
  for (let i = 0; i < targets.length;) {
    const f = targets[i];
    const r = await fetch(`https://friends.roblox.com/v1/users/${f.id}/unfriend`, {
      method: "POST", credentials: "include", headers: { "X-CSRF-TOKEN": tok }
    });
    const txt = (await r.clone().text()).toLowerCase();
    if (r.status === 200) {
      ok++; since++; floods = 0; backoff = 60000;
      console.log(`[${i + 1}/${targets.length}] ${f.name} OK`); i++;
    } else if (r.status === 403 && r.headers.get("x-csrf-token")) {
      tok = r.headers.get("x-csrf-token"); continue;
    } else if (r.status === 429 || /too many|try again|flood|slow down/.test(txt)) {
      if (++floods >= 5) { console.warn(`Roblox timeout. Stopped at ${ok}. Re-run later to resume.`); break; }
      console.warn(`Rate-limited, pausing ${backoff / 1000}s...`);
      await sleep(backoff); backoff = Math.min(backoff * 2, 900000); continue;
    } else {
      console.error(`[${i + 1}] ${f.name} failed (${r.status})`); i++;
    }
    if (i < targets.length) {
      if (since >= BATCH) { since = 0; console.log(`Long pause ${BATCH_PAUSE / 1000}s...`); await sleep(BATCH_PAUSE); }
      else await sleep(DELAY + Math.random() * JITTER);
    }
  }
  console.log(`Done: ${ok} removed.`);
})();
