// 管理員後台：待審核佇列與審核面板、活動管理、退回理由彈窗。
// 所有 js/*.js 是一般的 <script>，依 index.html 的順序載入，彼此共用最上層的變數與函式。

// ---------- 管理員後台 ----------
// 管理員最常做的是審核：「待審核」分頁左邊是佇列、右邊是審核需要的全部資料（官網、票價、優惠、介紹、重複提醒、上架者紀錄），
// 不用一場一場點進活動頁再回來；處理完自動跳到下一場。違規下架、重新上架到「活動管理」搜尋。

// status：活動管理目前選的審核狀態代碼（字串，"" = 全部）
const admin = { tab: "review", queue: [], current: null, similar: {}, status: "", keyword: "", items: [], total: 0, page: 1,
  filters: {}, requestId: 0, scrollY: 0, selectNext: null };  // selectNext：從通知點進來時要選的活動
const ADMIN_PAGE = 30;
// 活動管理的篩選欄位（category_id、city_id、source、date_from、date_to、sort）
// 每個狀態（代碼）可以做的操作：[新狀態代碼, 按鈕文字, 是否要再按一次確認]
const ADMIN_ACTIONS = {
  [STATUS.PENDING]: [[STATUS.LISTED, "通過並上架", false], [STATUS.REJECTED, "退回…", false]],
  [STATUS.LISTED]: [[STATUS.OFFLINE, "違規下架…", false]],
  [STATUS.OFFLINE]: [[STATUS.LISTED, "重新上架", false]],
  [STATUS.REJECTED]: [],
};
const SOON_DAYS = 7;
const today0 = () => new Date(new Date().toDateString());
// 距離活動開始還有幾天（負數 = 已經開始）
const daysUntil = (iso) => Math.round((toDate(isoDay(iso)) - today0()) / 864e5);
function startTag(e) {
  if (toDate(e.EventEndDate) < today0()) return '<span class="tag">已結束</span>';
  const d = daysUntil(e.EventStartDate);
  if (d > SOON_DAYS) return "";
  return `<span class="tag tag-sale">${d < 0 ? "已開始" : d === 0 ? "今天開始" : `${d} 天後開始`}</span>`;
}

// 讀取失敗：顯示原因和重試按鈕，不要停在載入畫面
function adminError(box, err, retry) {
  if (!box.isConnected) return;
  box.innerHTML = `<div class="card empty"><h2>讀取失敗</h2><p>${esc(err.message)}</p><button class="btn" type="button">重試</button></div>`;
  box.querySelector("button").addEventListener("click", retry);
}

async function viewAdmin() {
  if (!requireRole(ROLE.ADMIN, "#/admin")) return;
  app.innerHTML = `
    <div class="page-head">
      <h1>管理員後台</h1>
    </div>
    <div class="admin-tabs tabs" role="tablist">
      <button role="tab" data-tab="review" aria-selected="${admin.tab === "review"}">待審核 <span class="tab-count" id="pending-count" hidden></span></button>
      <button role="tab" data-tab="manage" aria-selected="${admin.tab === "manage"}">活動管理</button>
    </div>
    <div id="admin-body"></div>`;
  app.querySelectorAll("[data-tab]").forEach((t) => t.addEventListener("click", () => switchAdminTab(t.dataset.tab)));
  if (admin.tab !== "manage") {  // 從通知點進來時，直接選好那場待審核的活動
    const selectId = admin.selectNext;
    admin.selectNext = null;
    return adminQueue(selectId);
  }
  // 從活動頁回來：重新讀取之前看到的筆數，再捲回原位
  const y = admin.scrollY;
  admin.scrollY = 0;
  const back = y > 0 || admin.page > 1;
  await adminManage(1, back ? Math.min(admin.page, 6) : 1);
  if (y && routeNow() === "#/admin") requestAnimationFrame(() => window.scrollTo(0, y));
}

function switchAdminTab(tab, selectId = null) {
  admin.tab = tab;
  app.querySelectorAll("[data-tab]").forEach((x) => x.setAttribute("aria-selected", x.dataset.tab === tab));
  tab === "manage" ? adminManage() : adminQueue(selectId);
}

function setPendingCount(n) {
  const el = document.getElementById("pending-count");
  if (el) { el.textContent = n; el.hidden = !n; }
}

// ----- 待審核：佇列＋審核面板 -----

async function adminQueue(selectId = null) {
  const body = document.getElementById("admin-body");
  body.innerHTML = '<div class="skeleton" style="min-height: 320px"></div>';
  let data;
  try {
    data = await api(`/api/admin/events?status=${STATUS.PENDING}&page_size=200`);
  } catch (err) {
    if (routeNow() === "#/admin" && admin.tab === "review") adminError(body, err, () => adminQueue(selectId));
    return;
  }
  if (routeNow() !== "#/admin" || !body.isConnected || admin.tab !== "review") return;
  if (data.auto_offlined) toast(`自動下架 ${data.auto_offlined} 場已結束的活動`);
  admin.queue = data.items;
  admin.queue.forEach((e) => { admin.similar[e.EventID] = e.Similar ?? []; });
  setPendingCount(data.counts[STATUS.PENDING]);
  if (!admin.queue.length) {
    body.innerHTML = `<div class="card empty queue-done">
      <b>✓ 待審核的活動都處理完了</b>
      <button class="btn" id="to-manage">前往活動管理</button></div>`;
    document.getElementById("to-manage").addEventListener("click", () => switchAdminTab("manage"));
    return;
  }
  body.innerHTML = `
    <div class="review">
      <aside class="card queue" aria-label="待審核佇列">
        <div class="queue-head">
          <b>${data.total} 場待審核</b>
        </div>
        <ol class="queue-list">${admin.queue.map((e) => `
          <li><button type="button" class="queue-item" data-pick="${e.EventID}">
            <span class="queue-title">${esc(e.EventTitle)}</span>
            <span class="muted small">${esc(e.CategoryName)}・${fmtRange(e.EventStartDate, e.EventEndDate)}・${esc(e.CityName)}</span>
            <span class="queue-meta"><span class="muted small">${esc(e.OrganizerName)}</span>
              ${e.Similar?.length ? `<span class="tag ${e.Similar.some((s) => s.Level === "很可能重複") ? "tag-deal" : "tag-warn"}">疑似重複</span>` : ""}
              ${startTag(e)}</span>
          </button></li>`).join("")}
        </ol>
      </aside>
      <section class="card review-panel" id="review-panel" aria-live="polite"></section>
    </div>`;
  body.querySelector(".queue-list").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-pick]");
    if (b) selectReview(Number(b.dataset.pick), true);
  });
  const first = admin.queue.find((e) => e.EventID === selectId) ?? admin.queue[0];
  selectReview(first.EventID);
}

async function selectReview(id, byUser = false) {
  admin.current = id;
  document.querySelectorAll("[data-pick]").forEach((b) => b.setAttribute("aria-current", Number(b.dataset.pick) === id));
  const panel = document.getElementById("review-panel");
  panel.innerHTML = '<div class="skeleton" style="min-height: 360px"></div>';
  let r;
  try {
    r = await api(`/api/admin/events/${id}/review`);
  } catch (err) {
    if (admin.current === id) adminError(panel, err, () => selectReview(id));
    return;
  }
  if (admin.current !== id || !panel.isConnected) return;
  admin.similar[id] = r.similar;
  panel.innerHTML = reviewPanel(r);
  panel.querySelector(".review-actions").addEventListener("click", adminAction);
  // 手機上佇列在面板上面，點選後捲到面板（內容載入後才捲，才捲得到；扣掉固定在上面的選單列）
  if (byUser && matchMedia("(max-width: 900px)").matches) {
    window.scrollTo({ top: panel.getBoundingClientRect().top + scrollY - document.querySelector(".topbar").offsetHeight - 12, behavior: "smooth" });
  }
}

function organizerHistory(rows) {
  if (!rows.length) return '<span class="tag tag-warn">第一次上架</span>';
  const by = Object.fromEntries(rows.map((r) => [r.EventStatus, r.EventCount]));
  return [STATUS.LISTED, STATUS.PENDING, STATUS.REJECTED, STATUS.OFFLINE].filter((s) => by[s])
    .map((s) => (s === STATUS.REJECTED ? `<b class="history-rejected">已退回 ${by[s]}</b>` : `${STATUS_NAME[s]} ${by[s]}`)).join("・");
}

function discountPeriod(d) {
  if (!d.DiscountStartDate && !d.DiscountEndDate) return "無期限";
  return `${d.DiscountStartDate ? fmtDay(d.DiscountStartDate) : ""} – ${d.DiscountEndDate ? fmtDay(d.DiscountEndDate) : "無截止日"}`;
}

function reviewPanel({ event: e, similar, organizer_history: history }) {
  const p = priceView(e.EventOriginalPrice, e.EventURL);
  const sessions = sessionLines(e.EventShowTimes);
  const showSessions = sessions.length > 1 || (sessions.length === 1 && !!clock(sessions[0][0]));
  const actions = (ADMIN_ACTIONS[e.EventStatus] ?? []).filter(([to]) => !(to === STATUS.LISTED && e.IsEnded));
  return `
    <div class="review-head">
      <div class="review-thumb">${eventThumb(e)}</div>
      <div class="review-title">
        <div class="tags"><span class="tag">${esc(e.CategoryName)}</span>${statusTag(STATUS_NAME[e.EventStatus])}${startTag(e)}</div>
        <h2>${esc(e.EventTitle)}</h2>
        <div class="muted small">編號 ${e.EventID}・資料來源：${esc(e.EventDataSource)}</div>
      </div>
    </div>
    ${similar.length ? similarBox(similar) : '<div class="dup-ok">✓ 沒有偵測到日期重疊、名稱相似的其他活動</div>'}
    <dl class="review-facts">
      <div><dt>官方網址</dt><dd>${e.EventURL ? `<a href="${esc(e.EventURL)}" target="_blank" rel="noopener">${esc(e.EventURL)} ↗</a>`
        : '<span class="fact-missing">沒有填，無法對照官網查證</span>'}</dd></div>
      <div><dt>日期</dt><dd>${fmtRange(e.EventStartDate, e.EventEndDate)}
        ${showSessions ? `<div class="muted small">場次：${sessions.slice(0, 3).map((l) => esc(fmtSession(l))).join("、")}${sessions.length > 3 ? ` 等 ${sessions.length} 場` : ""}</div>` : ""}</dd></div>
      <div><dt>地點</dt><dd>${esc(e.CityName)}・${esc(e.VenueName)}<div class="muted small">${esc(e.VenueAddress || "")}</div></dd></div>
      <div><dt>票價</dt><dd class="${p.muted ? "muted" : ""}">${esc(p.main)}</dd></div>
      <div><dt>開賣時間</dt><dd>${e.EventSaleStartDate ? esc(fmtTime(e.EventSaleStartDate)) : '<span class="muted">沒有填（視為已開賣）</span>'}</dd></div>
      <div><dt>上架者</dt><dd>${esc(e.OrganizerName)}（${esc(ROLE_NAME[e.OrganizerRole])}）<div class="small">其他活動：${organizerHistory(history)}</div></dd></div>
    </dl>
    <h3 class="review-sub">優惠 <span class="muted small">${e.Discounts.length} 筆</span></h3>
    ${e.Discounts.length ? `<ul class="review-discounts">${e.Discounts.map((d) => `
      <li><span class="tag tag-deal">${esc(d.DiscountTypeName)}</span> <b>${money(d.DiscountPrice)}</b>
        <span class="muted small">${discountPeriod(d)}</span>
        ${e.EventOriginalPrice !== null && d.DiscountPrice >= e.EventOriginalPrice ? '<span class="fact-missing small">沒有比原價便宜</span>' : ""}
        ${d.DiscountDescription ? `<div class="muted small">${esc(d.DiscountDescription)}</div>` : ""}</li>`).join("")}</ul>`
      : '<p class="muted small">沒有登錄優惠</p>'}
    <h3 class="review-sub">活動介紹</h3>
    ${e.EventDescription ? `<div class="description review-desc">${esc(e.EventDescription)}</div>` : '<p class="fact-missing small">沒有填活動介紹</p>'}
    <div class="review-actions">
      ${actions.map(([to, label, confirm]) => adminButton(e, to, label, confirm || (to === STATUS.LISTED && similar.length > 0), "review")).join("")}
      ${e.IsEnded && e.EventStatus === STATUS.PENDING ? '<span class="muted small">活動已結束，不能上架，請退回</span>' : ""}
      <a class="btn-text review-open" href="#/event/${e.EventID}" target="_blank" rel="noopener">在新分頁看活動頁 ↗</a>
    </div>`;
}

const adminButton = (e, to, label, confirm, ctx) =>
  `<button class="btn ${to === STATUS.LISTED ? "btn-primary" : ""}" data-to="${to}" data-id="${e.EventID}" data-ctx="${ctx}"
    data-title="${esc(e.EventTitle)}" data-label="${label}" ${confirm ? "data-confirm" : ""}>${label}</button>`;

// 審核時的重複提醒：日期重疊、名稱相似（加上同場館或同縣市）的其他已上架或待審核活動（規則見 api/similar.py）
function similarBox(list) {
  const likely = list.some((s) => s.Level === "很可能重複");
  return `<div class="dup-warn ${likely ? "likely" : ""}" role="note">
    <b>${icon("alert")} 偵測到 ${list.length} 場${likely ? "很可能重複" : "相似"}的活動</b>，通過前請確認是不是重複上架：
    ${similarList(list)}</div>`;
}

function similarList(list) {
  return `<ul>${list.map((s) => `<li>
      <span class="tag ${s.Level === "很可能重複" ? "tag-deal" : "tag-warn"}">${esc(s.Level)}</span>
      <a href="#/event/${s.EventID}" target="_blank" rel="noopener">${esc(s.EventTitle)}</a> ${statusTag(STATUS_NAME[s.EventStatus])}
      <div class="muted small">${fmtRange(s.EventStartDate, s.EventEndDate)}・${esc(s.CityName)} ${esc(s.VenueName)}・上架：${esc(s.OrganizerName)}
        ・${s.Reasons.map(esc).join("、")}</div></li>`).join("")}</ul>`;
}

// ----- 活動管理：搜尋所有活動，違規下架、重新上架 -----

// page：要讀第幾頁；pages：一次讀前幾頁（從活動頁回來時用，page 要是 1）
async function adminManage(page = 1, pages = 1) {
  const body = document.getElementById("admin-body");
  if (page === 1) body.innerHTML = '<div class="skeleton" style="min-height: 240px"></div>';
  const requestId = ++admin.requestId; // 連續切換條件時，只採用最後一次的結果
  const params = new URLSearchParams({ page, page_size: ADMIN_PAGE * pages });
  if (admin.status) params.set("status", admin.status);
  if (admin.keyword) params.set("keyword", admin.keyword);
  for (const [key, value] of Object.entries(admin.filters)) if (value) params.set(key, value);
  let data, opts;
  try {
    [data, opts] = await Promise.all([api("/api/admin/events?" + params), getOptions()]);
  } catch (err) {
    if (requestId !== admin.requestId || routeNow() !== "#/admin" || admin.tab !== "manage") return;
    if (page === 1) adminError(body, err, () => { admin.keyword = ""; admin.filters = {}; adminManage(); });
    else { toast(err.message); document.getElementById("admin-more").disabled = false; }
    return;
  }
  if (requestId !== admin.requestId) return;
  if (routeNow() !== "#/admin" || !body.isConnected || admin.tab !== "manage") return;
  if (data.auto_offlined) toast(`自動下架 ${data.auto_offlined} 場已結束的活動`);
  setPendingCount(data.counts[STATUS.PENDING]);
  admin.items = page === 1 ? data.items : admin.items.concat(data.items);
  admin.total = data.total;
  admin.page = page + pages - 1;
  if (page > 1) { // 載入更多：只接在後面，不重畫整頁
    document.getElementById("admin-list").insertAdjacentHTML("beforeend", data.items.map(adminRow).join(""));
    const more = document.getElementById("admin-more");
    more.disabled = false;
    more.hidden = admin.items.length >= data.total;
    return;
  }
  const f = admin.filters;
  const option = (value, text, current) => `<option value="${value}" ${value === (current ?? "") ? "selected" : ""}>${text}</option>`;
  body.innerHTML = `
    <form class="admin-search" id="admin-search" role="search">
      <input class="input" name="keyword" type="search" placeholder="搜尋活動名稱或上架者" value="${esc(admin.keyword)}">
      <button class="btn btn-primary">搜尋</button>
      ${admin.keyword || Object.values(f).some(Boolean) ? '<button type="button" class="btn-text" id="admin-clear">清除</button>' : ""}
    </form>
    <div class="admin-filters" id="admin-filters">
      <select class="input" name="category_id" aria-label="類別"><option value="">全部類別</option>${categoryOptions(opts, Number(f.category_id) || null)}</select>
      <select class="input" name="city_id" aria-label="縣市"><option value="">全部縣市</option>${cityOptions(opts.cities, f.city_id)}</select>
      <select class="input" name="source" aria-label="來源">${option("", "全部來源", f.source)}${option("merchant", "商家上架", f.source)}${option("other", "開放資料、人工建檔", f.source)}</select>
      <input class="input" type="date" name="date_from" aria-label="活動日期從" title="活動日期從" min="2000-01-01" max="2100-12-31" value="${esc(f.date_from)}">
      <input class="input" type="date" name="date_to" aria-label="活動日期到" title="活動日期到" min="2000-01-01" max="2100-12-31" value="${esc(f.date_to)}">
      <select class="input" name="sort" aria-label="排序">${option("", "最新的優先", f.sort)}${option("start", "開始日早的優先", f.sort)}${option("end", "結束日早的優先", f.sort)}</select>
    </div>
    ${countsBar(data.counts, admin.status)}
    <p class="muted small" id="admin-count">共 ${data.total.toLocaleString("zh-TW")} 場</p>
    <section class="card" id="admin-list">${admin.items.map(adminRow).join("") || '<div class="empty">沒有符合條件的活動。</div>'}</section>
    <div class="more"><button class="btn" id="admin-more" ${admin.items.length >= data.total ? "hidden" : ""}>載入更多</button></div>`;
  body.querySelectorAll("[data-status]").forEach((b) => b.addEventListener("click", () => { admin.status = b.dataset.status; adminManage(); }));
  document.getElementById("admin-search").addEventListener("submit", (ev) => {
    ev.preventDefault();
    admin.keyword = new FormData(ev.target).get("keyword").trim();
    adminManage();
  });
  document.getElementById("admin-clear")?.addEventListener("click", () => { admin.keyword = ""; admin.filters = {}; adminManage(); });
  document.getElementById("admin-filters").addEventListener("change", (ev) => {
    if (!ev.target.checkValidity()) return;
    admin.filters[ev.target.name] = ev.target.value;
    adminManage();
  });
  document.getElementById("admin-more").addEventListener("click", (ev) => { ev.target.disabled = true; adminManage(admin.page + 1); });
  document.getElementById("admin-list").addEventListener("click", (ev) => {
    const go = ev.target.closest("[data-review]");
    if (go) switchAdminTab("review", Number(go.dataset.review));
    else adminAction(ev);
  });
}

// 待審核的活動不在這裡直接通過，按「前往審核」到審核面板看完整資料
function adminRow(e) {
  const ended = toDate(e.EventEndDate) < today0();
  const actions = e.EventStatus === STATUS.PENDING
    ? `<button class="btn btn-primary" data-review="${e.EventID}">前往審核</button>`
    : (ADMIN_ACTIONS[e.EventStatus] ?? []).filter(([to]) => !(to === STATUS.LISTED && ended))
      .map(([to, label, confirm]) => adminButton(e, to, label, confirm, "manage")).join("");
  return `<div class="admin-row" data-row="${e.EventID}">
    <div style="min-width: 0">
      <a href="#/event/${e.EventID}">${esc(e.EventTitle)}</a> ${statusTag(shownStatus(e))}
      <div class="muted small">${esc(e.CategoryName)}・${fmtRange(e.EventStartDate, e.EventEndDate)}${ended ? "（已結束）" : ""}・${esc(e.CityName)} ${esc(e.VenueName)}</div>
      <div class="muted small">上架：${esc(e.OrganizerName)}（${esc(ROLE_NAME[e.OrganizerRole])}）・來源：${esc(e.EventDataSource)} ${saleTag(e.EventSaleStartDate)}</div>
      ${e.EventStatus === STATUS.REJECTED && e.EventRejectReason ? `<div class="reject-note small">退回理由：${esc(e.EventRejectReason)}</div>` : ""}
      ${shownStatus(e) === "違規下架" ? `<div class="reject-note small">下架理由：${esc(e.EventRejectReason)}</div>` : ""}
    </div>
    <div class="row-actions">${actions}</div>
  </div>`;
}

async function adminAction(ev) {
  const btn = ev.target.closest("[data-to]");
  if (!btn) return;
  // 有相似活動時的通過要再按一次確認（不用瀏覽器的 confirm 對話框）
  if (btn.hasAttribute("data-confirm") && !btn.dataset.armed) {
    btn.dataset.armed = "1";
    btn.textContent = `確定${btn.dataset.label}？`;
    btn.classList.add("btn-danger");
    setTimeout(() => { if (btn.isConnected) { delete btn.dataset.armed; btn.textContent = btn.dataset.label; btn.classList.remove("btn-danger"); } }, 4000);
    return;
  }
  const id = Number(btn.dataset.id);
  const to = Number(btn.dataset.to);
  // 退回：跳出彈窗選理由，按「確定退回」才送出；有相似的活動時預先勾選「重複上架」
  let reason = null;
  if (to === STATUS.REJECTED) {
    const dup = admin.similar[id]?.[0];
    reason = await askReason("退回", btn.dataset.title,
      dup ? { reasons: ["重複上架"], note: `和「${dup.EventTitle}」（編號 ${dup.EventID}）重複` } : {});
    if (!reason) return;
  }
  // 違規下架：也要選理由，商家在後台看得到
  if (to === STATUS.OFFLINE) {
    reason = await askReason("下架", btn.dataset.title);
    if (!reason) return;
  }
  btn.disabled = true;
  try {
    const r = await api(`/api/admin/events/${id}/status`, { method: "POST", body: JSON.stringify({ status: to, reason }) });
    toast(`已${r.action}「${btn.dataset.title}」`);
    if (btn.dataset.ctx === "review") {
      // 處理完跳到佇列裡的下一場（最後一場就跳到前一場）
      const i = admin.queue.findIndex((e) => e.EventID === id);
      adminQueue((admin.queue[i + 1] ?? admin.queue[i - 1])?.EventID ?? null);
    } else {
      updateAdminRow(id, r.status, reason);
    }
  } catch (err) {
    toast(err.message);
    btn.disabled = false;
  }
}

// 重新讀取已載入的筆數，留在原本的捲動位置
async function adminReload() {
  const y = scrollY;
  await adminManage(1, Math.min(admin.page, 6));
  window.scrollTo(0, y);
}

// 下架、重新上架後只更新那一列和各狀態的場數，保留捲動位置與已載入的活動
function updateAdminRow(id, status, reason) {
  const e = admin.items.find((x) => x.EventID === id);
  const row = document.querySelector(`[data-row="${id}"]`);
  if (!e || !row) return;
  const bump = (s, n) => {
    const count = document.querySelector(`#admin-body [data-status="${s}"] .count`);
    if (count) count.textContent = Number(count.textContent) + n;
  };
  bump(e.EventStatus, -1);
  bump(status, 1);
  e.EventStatus = status;
  e.EventRejectReason = reason;
  if (!admin.status || Number(admin.status) === status) { row.outerHTML = adminRow(e); return; }
  // 正在看某個狀態：改成別的狀態就從清單移除
  row.remove();
  admin.items = admin.items.filter((x) => x !== e);
  admin.total -= 1;
  document.getElementById("admin-count").textContent = `共 ${admin.total.toLocaleString("zh-TW")} 場`;
  // 移除一筆後，後面每一頁都往前移一筆：重讀已載入的範圍，「載入更多」才不會漏掉
  if (admin.items.length < admin.total) adminReload();
  else if (!admin.items.length) document.getElementById("admin-list").innerHTML = '<div class="empty">沒有符合條件的活動。</div>';
}

// 退回、違規下架的理由彈窗（verb 是「退回」或「下架」）：勾選一個以上的常見理由，可以再寫補充說明。回傳理由文字；按取消回傳 null
async function askReason(verb, title, preset = {}) {
  const opts = await getOptions();
  const dialog = document.createElement("dialog");
  dialog.className = "card dialog";
  dialog.setAttribute("aria-labelledby", "reject-title");
  dialog.innerHTML = `
    <form method="dialog" class="form" id="reject-form">
      <h2 id="reject-title">${verb === "下架" ? "違規下架" : "退回活動"}</h2>
      <p class="muted small">${esc(title)}</p>
      <fieldset class="reasons"><legend class="chip-label">${verb}理由（可複選）</legend>
        ${(verb === "下架" ? opts.takedown_reasons : opts.reject_reasons).map((r) => `<label class="reason"><input type="checkbox" name="reason" value="${esc(r)}" ${preset.reasons?.includes(r) ? "checked" : ""}><span>${esc(r)}</span></label>`).join("")}
      </fieldset>
      <label class="field"><span>補充說明（選填，例如要修改哪裡）</span><textarea class="input" name="note" rows="3" maxlength="120">${esc(preset.note ?? "")}</textarea></label>
      <p class="error" id="reject-error" role="alert"></p>
      <div class="filter-actions">
        <button type="button" class="btn-text" value="cancel" id="reject-cancel">取消</button>
        <button class="btn btn-danger" value="ok">確定${verb}</button>
      </div>
    </form>`;
  document.body.append(dialog);
  return new Promise((resolve) => {
    const form = dialog.querySelector("form");
    const close = (value) => { dialog.close(); dialog.remove(); resolve(value); };
    dialog.querySelector("#reject-cancel").addEventListener("click", () => close(null));
    dialog.addEventListener("cancel", (ev) => { ev.preventDefault(); close(null); }); // 按 Esc
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const picked = [...form.querySelectorAll('[name="reason"]:checked')].map((i) => i.value);
      const note = form.elements.note.value.trim();
      if (!picked.length && !note) { dialog.querySelector("#reject-error").textContent = "請至少勾選一個理由，或寫下補充說明"; return; }
      close([picked.join("；"), note && `補充：${note}`].filter(Boolean).join("；").slice(0, 255));
    });
    dialog.showModal();
    dialog.querySelector('[name="reason"]').focus();
  });
}
