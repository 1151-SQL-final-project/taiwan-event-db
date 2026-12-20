// 共用：小工具（日期、票價、跳脫）、登入狀態、呼叫後端 API、選單。
// 所有 js/*.js 是一般的 <script>，依 index.html 的順序載入，彼此共用最上層的變數與函式。

const app = document.getElementById("app");
const WEEKDAYS = "日一二三四五六";

// 代碼：資料庫和後端存的是代碼（數字），名稱只用來顯示。要和 api/codes.py、資料庫的對照表一致
const STATUS = { PENDING: 1, LISTED: 2, REJECTED: 3, OFFLINE: 4 };          // 審核狀態（EventTable.EventStatus）
const STATUS_NAME = { 1: "待審核", 2: "上架中", 3: "已退回", 4: "已下架" };
const ROLE = { USER: 1, MERCHANT: 2, ADMIN: 3 };                            // 使用者角色（UserTable.UserRole）
const ROLE_NAME = { 1: "使用者", 2: "商家", 3: "管理員" };
// 通知類型（SQL 算出來的）：1–3 使用者的收藏、4–6 商家的審核結果、7 管理員的待審核
const NOTIFY = { SALE: 1, START: 2, END: 3, APPROVED: 4, RETURNED: 5, TAKEN_DOWN: 6, PENDING: 7 };

// ---------- 小工具 ----------

// 活動資料來自外部（開放資料），放進畫面前一律跳脫，避免夾帶 HTML
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const toDate = (iso) => (iso ? new Date(iso.slice(0, 19)) : null);
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const money = (n) => `NT$${Number(n).toLocaleString("zh-TW")}`;

// 圖示：線條 SVG，顏色跟著文字（currentColor），取代 emoji（各系統的 emoji 樣式不同）。
// 圖形大多取自 Lucide（https://lucide.dev，ISC 授權）；store 是依同樣線條風格自己畫的簡化版
const ICONS = {
  calendar: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  pin: '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
  ticket: '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 17v2M13 11v2"/>',
  clock: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M5 3 2 6M22 6l-3-3M6.38 18.7 4 21M17.64 18.67 20 21"/>',
  store: '<path d="M3 9.5 4.5 4h15L21 9.5"/><path d="M3 9.5a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/><path d="M5 12.5V20h14v-7.5"/><path d="M10 20v-4h4v4"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4M12 17h.01"/>',
  star: '<path d="M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.12 2.12 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.12 2.12 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.12 2.12 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.12 2.12 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.12 2.12 0 0 0 1.597-1.16z"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
};
const icon = (name) => `<svg class="icon icon-${name}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

function fmtDay(iso, withYear = false) {
  const d = toDate(iso);
  if (!d) return "";
  const year = withYear || d.getFullYear() !== new Date().getFullYear() ? `${d.getFullYear()}/` : "";
  return `${year}${d.getMonth() + 1}/${d.getDate()}（${WEEKDAYS[d.getDay()]}）`;
}
// 開賣時間要到時、分：11/1（六）12:00
function fmtTime(iso) {
  const d = toDate(iso);
  return d ? `${fmtDay(iso)} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : "";
}
// 還沒開賣：有開賣時間而且還沒到
const notOnSale = (iso) => !!iso && toDate(iso) > new Date();
const saleTag = (iso) => (notOnSale(iso) ? `<span class="tag tag-sale">${icon("ticket")} ${esc(fmtTime(iso))} 開賣</span>` : "");
function fmtRange(start, end) {
  return ymd(toDate(start)) === ymd(toDate(end)) ? fmtDay(start) : `${fmtDay(start)} – ${fmtDay(end)}`;
}

// 票價規則：0 = 免費、null = 資料沒有票價（不代表要收費或還沒決定，所以請使用者看官網）。
// 所有目前有效的優惠（學生、早鳥、敬老、團體）中最低的價格比原價便宜時，大字顯示「NT$… 起」，原價劃掉
function priceView(original, url, best = null) {
  if (original === 0) return { main: "免費", tag: '<span class="tag tag-free">免費</span>' };
  if (best !== null && best !== undefined && (original === null || best < original)) {
    return { main: `${money(best)} 起`, old: original !== null ? money(original) : "", tag: '<span class="tag tag-deal">有優惠</span>' };
  }
  if (original === null) return { main: url ? "票價請見官網" : "票價未公布", muted: true, tag: "" };
  return { main: money(original), tag: "" };
}
// 卡片上劃掉的原價
const oldPrice = (p) => (p.old ? `<span class="price-old">${esc(p.old)}</span>` : "");
// 優惠截止：有寫時間（例如 12:00）就顯示時間，只有日期時只顯示日期
const fmtDeadline = (iso) => (iso.slice(11, 16) !== "00:00" ? fmtTime(iso) : fmtDay(iso));

// 審核狀態標籤（傳入顯示的名稱）：待審核、上架中、已退回、已下架，以及細分已下架的違規下架、已結束
const STATUS_TAG = { "待審核": "tag-warn", "上架中": "tag-free", "已退回": "tag-deal", "已下架": "", "違規下架": "tag-deal" };
const statusTag = (s) => `<span class="tag ${STATUS_TAG[s] ?? ""}">${esc(s)}</span>`;
// 顯示用的狀態名稱（收藏頁沒有理由欄位，只會分成已結束和已下架）：已下架再分成「違規下架」（管理員有寫理由）、「已結束」、「已下架」（商家自己下架）
const shownStatus = (e) => (e.EventStatus !== STATUS.OFFLINE ? STATUS_NAME[e.EventStatus] : e.EventRejectReason ? "違規下架"
  : e.EventEndDate.slice(0, 10) < ymd(new Date()) ? "已結束" : "已下架");
const isoDay = (iso) => (iso ? iso.slice(0, 10) : "");

function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.hidden = true), 2600);
}

// 確認彈窗：回傳 true（確定）或 false（取消、按 Esc）
function askConfirm(title, text, okText = "確定") {
  const dialog = document.createElement("dialog");
  dialog.className = "card dialog";
  dialog.setAttribute("aria-labelledby", "confirm-title");
  dialog.innerHTML = `<h2 id="confirm-title">${esc(title)}</h2><p>${esc(text)}</p>
    <div class="filter-actions"><button type="button" class="btn-text" id="confirm-cancel">取消</button>
      <button type="button" class="btn btn-primary" id="confirm-ok">${esc(okText)}</button></div>`;
  document.body.append(dialog);
  return new Promise((resolve) => {
    const close = (value) => { dialog.close(); dialog.remove(); resolve(value); };
    dialog.querySelector("#confirm-cancel").addEventListener("click", () => close(false));
    dialog.querySelector("#confirm-ok").addEventListener("click", () => close(true));
    dialog.addEventListener("cancel", (ev) => { ev.preventDefault(); close(false); });
    dialog.showModal();
  });
}

// 已經結束的活動（結束日在今天以前）
const isEnded = (endIso) => endIso.slice(0, 10) < ymd(new Date());

// ---------- 登入狀態與 API ----------

const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { value === null ? localStorage.removeItem(key) : localStorage.setItem(key, value); } catch { /* 略過 */ } },
};
let token = store.get("token");
let me = null;
let savedIds = new Set();

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && token) logout(false);
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("；") : data.detail;
    throw Object.assign(new Error(detail || `發生錯誤（${res.status}）`), { status: res.status });
  }
  return data;
}

async function loadMe() {
  if (!token) { me = null; savedIds = new Set(); updateNav(); return; }
  try {
    me = await api("/api/me");
    // 收藏只開放給「使用者」角色
    savedIds = me.UserRole === ROLE.USER ? new Set((await api("/api/saves")).map((e) => e.EventID)) : new Set();
  } catch { me = null; }
  updateNav();
}

function logout(showToast = true) {
  token = null; me = null; savedIds = new Set();
  store.set("token", null);
  updateNav();
  if (showToast) toast("已登出");
}

function updateNav() {
  document.getElementById("nav-account").textContent = me ? me.UserName : "登入";
  // data-roles：這個選單項目給哪些角色看（寫角色名稱；guest = 沒登入）
  const role = me ? ROLE_NAME[me.UserRole] : "guest";
  document.querySelectorAll("[data-roles]").forEach((a) => (a.hidden = !a.dataset.roles.split(",").includes(role)));
  refreshNotifications(); // 通知鈴鐺（notify.js）：登入後才看得到
}

let optionsCache = null;
const getOptions = async () => (optionsCache ??= await api("/api/options"));

// 等資料回來時使用者可能已經換頁；這時不要再畫這一頁，否則會蓋掉新的頁面
const routeNow = () => location.hash || "#/";
