// 探點：單頁式網頁。網址 # 後面決定顯示哪一頁：
//   #/ 首頁　#/search 找活動（#/search?keyword=… 帶著搜尋條件）　#/event/12 活動詳情　#/saves 我的收藏　#/stats 數據　#/login 登入／註冊
//   #/merchant 商家後台　#/merchant/new 上架活動　#/merchant/copy/12 複製成新活動　#/merchant/edit/12 修改活動　#/admin 管理員後台
// 三種角色：使用者（查詢、收藏）、商家（上架、修改自己的活動）、管理員（審核、下架、統計）。
// 畫面上依角色顯示不同選單，但真正的權限檢查在後端（api/common.py 的 require_role）。
//
// 網頁程式分成 web/js/ 裡的幾個檔案（index.html 依序載入）：
//   core.js 共用工具與 API　cards.js 活動卡片與插圖　home.js　search.js　event.js　saves.js　stats.js
//   auth.js 登入與角色檢查　merchant.js 商家後台　admin.js 管理員後台　notify.js 通知鈴鐺　app.js（本檔）路由與啟動，最後載入

// ---------- 路由 ----------

const routes = [
  [/^#\/?$/, viewHome, "home", ""],
  [/^#\/search(\?.*)?$/, viewSearch, "search", "找活動"],
  [/^#\/event\/(\d+)$/, viewEvent, null, "活動"],
  [/^#\/saves$/, viewSaves, "saves", "我的收藏"],
  [/^#\/stats$/, viewStats, "stats", "數據"],
  [/^#\/login$/, viewLogin, "login", "帳號"],
  [/^#\/merchant$/, viewMerchant, "merchant", "商家後台"],
  [/^#\/merchant\/new$/, () => viewEventForm(null), "merchant-new", "上架新活動"],
  [/^#\/merchant\/copy\/(\d+)$/, (id) => viewEventForm(null, id), "merchant-new", "上架新活動"],
  [/^#\/merchant\/edit\/(\d+)$/, (id) => viewEventForm(id), "merchant", "修改活動"],
  [/^#\/admin$/, viewAdmin, "admin", "管理員後台"],
];

function viewNotFound() {
  app.innerHTML = `<div class="card empty"><h2>找不到頁面</h2><p>網址可能打錯了，或頁面已經移除。</p><a class="btn" href="#/">回首頁</a></div>`;
}

// 分頁標題：活動名稱或頁面名稱｜探點
function setTitle(text) {
  document.title = text ? `${text}｜探點` : "探點";
}

// 最近一個「列表頁」（活動頁、登入頁以外）：活動頁的「← 回…」回到這裡
let lastListPage = null;

async function router() {
  const hash = location.hash || "#/";
  if (!/^#\/(event|login)(\/|$)/.test(hash)) lastListPage = hash;
  const [pattern, view, nav, title] = routes.find(([re]) => re.test(hash)) ?? [/^/, viewNotFound, null, "找不到頁面"];
  setTitle(title);
  setMenu(false);
  if (me) refreshNotifications(); // 換頁時順便更新通知的色點（不用一直問後端）
  document.querySelectorAll("[data-nav]").forEach((a) => a.dataset.nav === nav ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try {
    await view(...(hash.match(pattern) ?? []).slice(1));
  } catch (err) {
    app.innerHTML = `<div class="card empty"><h2>出了點問題</h2><p>${esc(err.message)}</p><a class="btn" href="#/">回首頁</a></div>`;
  }
}

// ---------- 手機選單 ----------

const menuButton = document.getElementById("menu-btn");
function setMenu(open) {
  document.getElementById("main-nav").classList.toggle("open", open);
  menuButton.setAttribute("aria-expanded", String(open));
}
menuButton.addEventListener("click", () => setMenu(menuButton.getAttribute("aria-expanded") !== "true"));
// 點目前所在的頁面不會換網址，也要收起選單
document.getElementById("main-nav").addEventListener("click", (ev) => { if (ev.target.closest("a")) setMenu(false); });

// ---------- 啟動 ----------

window.addEventListener("hashchange", router);
loadMe().then(router);
