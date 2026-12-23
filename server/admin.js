// The moderation page, served at /admin. Every name on it was typed by a stranger: textContent only, never innerHTML.
export default `<!DOCTYPE html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Desktop Pets marketplace: moderation</title>
<style>
  body { margin: 0 auto; max-width: 860px; padding: 24px 16px; background: #221c17; color: #fff;
         font: 14px/1.4 -apple-system, "Segoe UI", sans-serif; }
  h1 { font-size: 24px; } h2 { font-size: 15px; margin-top: 28px; }
  input, button { font: inherit; border-radius: 4px; border: 1px solid #5e4f42; padding: 6px 14px;
                  background: #3b3027; color: #fff; }
  button { cursor: pointer; } button.primary { background: #f0a35e; border-color: #f0a35e; color: #000; font-weight: 600; }
  button.danger { color: #ff99a4; }
  .card { background: #30271f; border: 1px solid #1a1511; border-radius: 8px; padding: 14px 16px; margin: 10px 0; }
  .head { display: flex; gap: 8px; align-items: center; } .head b { flex: 1; font-size: 16px; }
  .pets { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
  .pet { background: #221c17; border-radius: 8px; padding: 8px; text-align: center; min-width: 110px; }
  .walk { margin: 0 auto 6px; animation: walk 0.7s steps(6) infinite; }
  .sub { color: #d6c6b4; font-size: 12px; } .warn { color: #ffcf70; font-size: 12px; }
  @keyframes walk { to { background-position-x: var(--end); } }
</style>
<h1>Marketplace moderation</h1>
<form id="login">
  <input id="key" type="password" placeholder="Admin password" autocomplete="current-password" required>
  <button class="primary">Show</button>
</form>
<p id="status" class="sub"></p>
<div id="list"></div>
<script>
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text ?? "" });
  let key = sessionStorage.getItem("key") || "";

  async function call(method, path) {
    const r = await fetch(path, { method, headers: { authorization: "Bearer " + key } });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error);
    return data;
  }

  function act(text, cls, method, path, question) {
    const b = el("button", cls, text);
    b.onclick = async () => {
      if (question && !confirm(question)) return;
      b.disabled = true;
      try { await call(method, path); await load(); } catch (e) { $("status").textContent = e.message; b.disabled = false; }
    };
    return b;
  }

  function walker(pet) {  // the preview is six walk frames side by side
    const box = el("div", "walk");
    const img = new Image();
    img.onload = () => {
      const w = img.naturalWidth / 6 / 2, h = img.naturalHeight / 2;
      box.style.cssText = "width:" + w + "px;height:" + h + "px;background:url(" + img.src + ") 0 0 / " + w * 6 + "px "
        + h + "px;--end:" + -w * 6 + "px";
    };
    img.src = "/thumb/" + pet.id + "/" + pet.version;
    return box;
  }

  function card(c, taken) {
    const box = el("div", "card"), head = el("div", "head"), pets = el("div", "pets");
    head.append(el("b", "", c.name));
    if (!c.approved) head.append(act("Approve", "primary", "POST", "/admin/approve/" + c.id));
    head.append(act(c.approved ? "Remove creator" : "Reject", "danger", "DELETE", "/admin/creators/" + c.id,
                    "Delete " + c.name + " and everything they shared?"));
    box.append(head);
    if (!c.approved && taken.has(c.name.toLowerCase())) {
      box.append(el("div", "warn", "An approved creator already uses this name: this is someone else, or their new key."));
    }
    if (c.families.length) box.append(el("div", "sub", "Families: " + c.families.join(", ")));
    for (const p of c.pets) {
      const tile = el("div", "pet");
      tile.append(walker(p), el("div", "", p.name), el("div", "sub", p.downloads + " downloads"),
                  act("Remove", "danger", "DELETE", "/admin/pets/" + p.id, "Remove " + p.name + "?"));
      pets.append(tile);
    }
    box.append(pets);
    return box;
  }

  async function load() {
    $("status").textContent = "Loading…";
    try {
      const { creators } = await call("GET", "/admin/list");
      sessionStorage.setItem("key", key);
      $("login").hidden = true;
      const waiting = creators.filter((c) => !c.approved), ok = creators.filter((c) => c.approved);
      const taken = new Set(ok.map((c) => c.name.toLowerCase()));
      $("list").replaceChildren(
        el("h2", "", "Waiting for approval (" + waiting.length + ")"), ...waiting.map((c) => card(c, taken)),
        el("h2", "", "Approved (" + ok.length + ")"), ...ok.map((c) => card(c, taken)));
      $("status").textContent = "";
    } catch (e) {
      $("status").textContent = e.message;
      $("login").hidden = false;
    }
  }

  $("login").onsubmit = (e) => { e.preventDefault(); key = $("key").value; load(); };
  if (key) load();
</script>`;
