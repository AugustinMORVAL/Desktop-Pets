// The moderation page, served at /admin. Every name and bio on it was typed by a stranger: textContent only, never innerHTML.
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
  .pet { background: #221c17; border-radius: 8px; padding: 8px; text-align: center; min-width: 110px; max-width: 220px;
         overflow-wrap: anywhere; }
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

  async function picture(pet) {  // with the password: a private pet's own address refuses everyone but its friends
    const r = await fetch("/admin/files/thumb/" + pet.id + "/" + pet.version, { headers: { authorization: "Bearer " + key } });
    return URL.createObjectURL(await r.blob());
  }

  function walker(pet) {  // the preview is six walk frames side by side
    const box = el("div", "walk");
    const img = new Image();
    img.onload = () => {
      const w = img.naturalWidth / 6 / 2, h = img.naturalHeight / 2;
      box.style.cssText = "width:" + w + "px;height:" + h + "px;background:url(" + img.src + ") 0 0 / " + w * 6 + "px "
        + h + "px;--end:" + -w * 6 + "px";
    };
    picture(pet).then((src) => { img.src = src; }, () => {});
    return box;
  }

  function card(c, names) {
    const box = el("div", "card"), head = el("div", "head"), pets = el("div", "pets");
    head.append(el("b", "", c.name));
    head.append(act("Remove creator", "danger", "DELETE", "/admin/creators/" + c.id,
                    "Delete " + c.name + " and everything they shared?"));
    box.append(head);
    if (names.filter((n) => n === c.name.toLowerCase()).length > 1) {
      box.append(el("div", "warn", "Another creator uses this name too: someone else, or their new key."));
    }
    if (c.families.length) box.append(el("div", "sub", "Families: " + c.families.join(", ")));
    for (const p of c.pets) {
      const tile = el("div", "pet");
      tile.append(walker(p), el("div", "", p.name), el("div", "sub", p.downloads + " downloads"),
                  ...(p.private ? [el("div", "warn", "Private: friends only")] : []),
                  ...["text", "character", "likes"].filter((k) => p.bio[k]).map((k) => el("div", "sub", k + ": " + p.bio[k])),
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
      const names = creators.map((c) => c.name.toLowerCase());
      $("list").replaceChildren(el("h2", "", "Newest first (" + creators.length + ")"),
                                ...creators.map((c) => card(c, names)));
      $("status").textContent = "";
    } catch (e) {
      $("status").textContent = e.message;
      $("login").hidden = false;
    }
  }

  $("login").onsubmit = (e) => { e.preventDefault(); key = $("key").value; load(); };
  if (key) load();
</script>`;
