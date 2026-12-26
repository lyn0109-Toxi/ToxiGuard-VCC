// Only encrypted records enter IndexedDB. Keys live in the mounted component.
const encoder = new TextEncoder();
const random = n => crypto.getRandomValues(new Uint8Array(n));
const format = "vcc.d7.v1";
const slot = "registers";

export async function derive(pass, salt) {
  const material = await crypto.subtle.importKey("raw", encoder.encode(pass), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({name:"PBKDF2", salt, iterations:600000, hash:"SHA-256"},
    material, {name:"AES-GCM", length:256}, false, ["encrypt","decrypt"]);
}

function parameters(scope, rev, iv) {
  return {name:"AES-GCM", iv, additionalData:encoder.encode([format,scope,rev].join("/"))};
}

export async function seal(scope, key, salt, csv) {
  const iv = random(12), rev = crypto.randomUUID();
  const ciphertext = await crypto.subtle.encrypt(parameters(scope,rev,iv), key, encoder.encode(csv));
  return {rev, salt, iv, ciphertext};
}

export async function openRecord(scope, key, record) {
  const bytes = await crypto.subtle.decrypt(parameters(scope,record.rev,record.iv), key, record.ciphertext);
  return new TextDecoder("utf-8",{fatal:true}).decode(bytes);
}

// Check the revision and write within the same readwrite transaction, including on first use.
export function transact(db, scope, expected, next) {
  return new Promise((resolve,reject) => {
    const write = expected !== undefined;
    const tx = db.transaction(slot, write ? "readwrite" : "readonly");
    const store = tx.objectStore(slot);
    const request = store.get(scope);
    let old, conflict = false;
    tx.onabort = () => reject(new Error(conflict ? "conflict" : "storage"));
    tx.oncomplete = () => resolve(old);
    request.onsuccess = () => {
      old = request.result;
      if (!write) return;
      if ((old ? old.rev : null) !== expected) {
        conflict = true;
        tx.abort();
      } else if (next === null) {
        store.delete(scope);
      } else {
        store.put(next, scope);
      }
    };
  });
}

async function disk(...args) {
  const db = await new Promise((resolve,reject) => {
    const req = indexedDB.open(format, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(slot);
    req.onerror = () => reject(new Error("storage"));
    req.onblocked = () => reject(new Error("storage"));
    req.onsuccess = () => resolve(req.result);
  });
  try { return await transact(db, ...args); } finally { db.close(); }
}

export async function saveChanged(active, data, storage = disk) {
  if (!active || !data.csv || active.scope !== data.scope || active.session !== data.session) return;
  if (active.csv === data.csv) return;
  const record = await seal(data.scope, active.key, active.salt, data.csv);
  await storage(data.scope, active.rev, record);
  active.rev = record.rev;
  active.csv = data.csv;
}

const css =
  "section{font:inherit;color:var(--st-text-color,inherit);border:1px solid #80a5ab66;border-radius:12px;padding:.65rem .85rem}" +
  "p{font-size:.86rem;line-height:1.55;margin:.25rem 0;word-break:keep-all}strong{font-size:.95rem}" +
  "details{margin:0}summary{cursor:pointer;font-weight:600;font-size:.95rem}" +
  ".line{display:flex;align-items:center;flex-wrap:wrap;gap:.65rem;margin:.6rem 0}" +
  "label{display:flex;gap:.3rem;flex-direction:column;font-size:.85rem}label.ack{flex-direction:row;align-items:center}" +
  "input,select,button{font:inherit;color:inherit;background:transparent;border:1px solid #89a9af;border-radius:7px;padding:.48rem .6rem;max-width:100%;box-sizing:border-box}" +
  "button{font-size:.88rem;font-weight:600;cursor:pointer}button.primary{background:#076d64;color:white;border-color:#076d64}" +
  "button:disabled{opacity:.55;cursor:default}button:hover:enabled{outline:2px solid #52958c}button.remove{color:#aa4e38}" +
  ".error{font-weight:600;border-left:3px solid #c8643e;padding-left:.55rem}.good{color:#087569;font-weight:600}" +
  "@media(prefers-color-scheme:dark){.good{color:inherit}button.remove{color:inherit}}";

function controller(host) {
  let active, pending, last, queue = Promise.resolve();
  const run = fn => {
    queue = queue.then(fn).catch(e => {
      active = pending = null;
      if (!last) return;
      const t = translate(last.data.lang);
      const note = e.message === "conflict"
        ? t("다른 탭에서 저장본이 변경되었습니다. 자동 저장을 중지했습니다. 이 세션의 CSV를 받고 새 세션에서 복원·병합하세요.",
            "Another tab changed the copy. Autosave stopped. Save this CSV and merge it after restoring in a new session.")
        : t("브라우저 보관을 사용할 수 없습니다. 현재 세션의 이력은 CSV로 저장하세요.",
            "Browser storage unavailable. Save this session as a CSV.");
      const root = host.querySelector("[data-backup]");
      if (root) root.replaceChildren(make("p",note,"error"));
    });
  };
  const translate = lang => (ko,en) => lang === "ko" ? ko : en;
  function make(tag,text,cls) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }
  function button(container,text,fn,cls) {
    const b = make("button",text,cls);
    b.type = "button";
    b.onclick = () => {
      if (b.disabled) return;
      b.disabled = true;
      run(async () => { try { if (b.isConnected) await fn(); } finally { b.disabled = false; } });
    };
    container.append(b);
    return b;
  }
  function input(container,text,type) {
    const label = make("label", text, type === "checkbox" ? "ack" : "");
    const el = make("input");
    el.type = type;
    el.autocomplete = "off";
    if (type === "password") el.maxLength = 256;
    label.append(el);
    container.append(label);
    return el;
  }
  async function paint(component) {
    const {data, setTriggerValue} = component;
    const root = host.querySelector("[data-backup]");
    if (!root) return;
    const t = translate(data.lang);
    const name = s => s === "demo" ? t("시연용","Demo") : t("업무용","Work");
    const box = make("details"), summary = make("summary");
    const style = make("style",css);
    const message = make("p");
    message.role = "status";
    box.append(summary);
    if (!globalThis.crypto?.subtle || !globalThis.indexedDB) throw Error("storage");
    if (pending && data.scope) {
      if (pending.session === data.session && pending.scope === data.scope && pending.csv === data.csv)
        active = pending;
      pending = null;
    }
    if (active && (!data.csv || active.scope !== data.scope || active.session !== data.session)) active = null;
    if (pending && pending.session !== data.session) pending = null;
    if (active) {
      if (active.csv !== data.csv) {
        root.replaceChildren(style,make("p", t("암호화해 저장 중…", "Encrypting and saving…")));
        await saveChanged(active, data);
      }
      summary.textContent = name(active.scope) + " · " +
        t("이 브라우저에 자동 저장됨", "Autosaved in this browser") + " · " + data.count + t("건"," requests");
      summary.className = "good";
      box.append(make("p", t("이 화면을 닫거나 다시 열면 자동 저장이 중지될 수 있습니다. 저장 상태를 확인하고 CSV도 따로 보관하세요.",
                              "Leaving or reopening this screen can stop autosave. Check the status and keep a separate CSV.")));
      const line = make("div",null,"line");
      button(line, t("자동 저장 중지","Stop autosave"), async () => {
        active = null;
        await paint(component);
      });
      const ack = input(line, t("브라우저 저장본 삭제 확인","Confirm deletion of the browser copy"), "checkbox");
      const remove = button(line,t("저장본 삭제","Delete copy"), async () => {
        if (!ack.checked || !active) return;
        await disk(active.scope,active.rev,null);
        active = null;
        await paint(component);
      },"remove");
      remove.disabled = true;
      ack.onchange = () => { remove.disabled = !ack.checked; };
      box.append(line);
      root.replaceChildren(style,box);
      return;
    }
    const items = [];
    for (const scope of data.scope ? [data.scope] : ["work","demo"]) {
      const saved = await disk(scope);
      if (saved || data.scope) items.push([scope, saved]);
    }
    if (!items.length) {
      root.replaceChildren(style,make("p",t("첫 요청을 추가하면 이 브라우저의 암호화 자동 저장을 켤 수 있습니다.",
                                          "Add a request to enable encrypted autosave in this browser.")));
      return;
    }
    summary.textContent = data.scope ? t("브라우저 자동 저장 꺼짐 · 설정","Browser autosave off · Set up")
                                     : t("이 브라우저의 암호화 이력 복원","Restore an encrypted browser copy");
    box.append(make("p", t("개인 기기에서만 사용하세요. 암호는 이 브라우저에서만 쓰이며 복구할 수 없습니다. 사이트 데이터 삭제 시 저장본도 사라집니다. CSV도 별도로 보관하세요.",
      "Personal devices only. The passphrase stays in this browser and cannot be recovered. Clearing site data removes the copy. Keep a separate CSV.")));
    if (!data.scope)
      box.append(make("p",t("복원을 누르면 이력을 복호화해 현재 VCC 서버 세션으로 전송합니다.", "Restore decrypts the register and sends it to this VCC server session.")));
    for (const [scope,saved] of items) {
      const line = make("div",null,"line");
      const password = input(line,name(scope) + " · " + t("저장 암호","Passphrase"), "password");
      const repeat = saved ? null : input(line,t("암호 확인","Repeat passphrase"),"password");
      const title = !saved ? t("자동 저장 시작","Start autosave") : data.scope
        ? t("같은 이력에 다시 연결","Reconnect identical register") : t("복원하고 자동 저장","Restore and autosave");
      button(line,title,async () => {
        const pass = password.value;
        const matches = !repeat || repeat.value === pass;
        password.value = "";
        if (repeat) repeat.value = "";
        message.className = "error";
        if (!matches || pass.trim().length < 12) {
          message.textContent = t("12자 이상 입력하고 두 암호가 일치하는지 확인하세요.","Use at least 12 characters and check that both entries match.");
          return;
        }
        const salt = saved ? saved.salt : random(16);
        const key = await derive(pass,salt);
        let csv = data.csv;
        if (saved) {
          try { csv = await openRecord(scope,key,saved); }
          catch {
            message.textContent = t("암호가 맞지 않거나 저장본을 읽을 수 없습니다.","Incorrect passphrase or unreadable copy.");
            return;
          }
          if (data.scope && data.csv !== csv) {
            message.textContent = t("이력이 다릅니다. 현재 CSV를 먼저 받고 빈 세션에서 저장본을 복원한 다음 병합하세요.",
                                     "The registers differ. Download this CSV, restore in an empty session and merge.");
            return;
          }
          if ((await disk(scope))?.rev !== saved.rev) throw Error("conflict");
        }
        const state = {scope,session:data.session,salt,key,rev:saved?.rev ?? null,csv:saved ? csv : ""};
        if (!data.scope) {
          pending = state;
          message.className = "";
          message.textContent = t("서버에서 이력 검증 중…","Validating the register on the server…");
          setTriggerValue("restore",{scope,session:data.session,csv});
        } else {
          active = state;
          await paint(component);
        }
      }, "primary");
      box.append(line);
      if (!saved) box.append(make("p",t("다른 계정에 사용하지 않는 긴 암호를 정하세요. 최소 12자입니다.",
        "Use a long, unique passphrase of at least 12 characters.")));
    }
    box.append(message);
    root.replaceChildren(style,box);
  }
  return component => {
    last = component;
    run(() => paint(component));
  };
}

export default function render(component) {
  const host = component.parentElement;
  host.__d7Render ??= controller(host);
  host.__d7Render(component);
}
