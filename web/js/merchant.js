// 商家後台：總覽、我的活動、上架與修改表單。
// 所有 js/*.js 是一般的 <script>，依 index.html 的順序載入，彼此共用最上層的變數與函式。

// ---------- 商家後台 ----------

// status：目前展開的審核狀態代碼（字串，例如 "3"）、MERCHANT_ALL（全部）或 ""（收起）
const merchant = { status: "" };

// 商家後台：最上面是「上架新活動」和退回提示，接著是活動總數、最多收藏和四個狀態；
// 預設不列活動，點活動總數（全部）或狀態才在下面列出，再點一次收起。活動都用和找活動一樣的卡片（一行三張），被退回的換成提示的顏色；
// 退回理由在修改活動的表單最上面
// 看全部時把要處理的排前面：已退回 → 待審核 → 上架中 → 已下架；同一個狀態裡，開賣或早鳥截止近的排前面
const MERCHANT_ALL = "all";
const MERCHANT_ORDER = { [STATUS.REJECTED]: 0, [STATUS.PENDING]: 1, [STATUS.LISTED]: 2, [STATUS.OFFLINE]: 3 };
function merchantSortKey(e) {
  const soon = [notOnSale(e.EventSaleStartDate) ? e.EventSaleStartDate : null, e.EarlyBirdEnd].filter(Boolean).sort()[0];
  return [MERCHANT_ORDER[e.EventStatus_FK] ?? 9, soon ? 0 : 1, (soon ?? e.EventStartDate).slice(0, 16)];
}
function compareKeys(a, b) {
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
  return 0;
}

async function viewMerchant() {
  if (!requireRole(ROLE.MERCHANT, "#/merchant")) return;
  app.innerHTML = '<div class="skeleton" style="min-height: 320px"></div>';
  const [events, summary] = await Promise.all([api("/api/merchant/events"), api("/api/merchant/summary").catch(() => null)]);
  if (routeNow() !== "#/merchant") return;
  // 分頁的場數由後端 GROUP BY 審核狀態算出；摘要載入失敗時改用清單自己數
  const by = Object.fromEntries((summary?.by_status ?? []).map((r) => [r.EventStatus_FK, r]));
  const counts = Object.fromEntries([STATUS.PENDING, STATUS.LISTED, STATUS.REJECTED, STATUS.OFFLINE].map((s) =>
    [s, summary ? by[s]?.EventCount ?? 0 : events.filter((e) => e.EventStatus_FK === s).length]));
  const total = Object.values(counts).reduce((a, b) => a + b, 0);
  // 最多收藏只看上架中的活動（其他狀態使用者看不到、也收藏不了）；同數時取清單裡先出現的
  const top = events.filter((e) => e.EventStatus_FK === STATUS.LISTED && e.SaveCount > 0)
    .reduce((best, e) => (!best || e.SaveCount > best.SaveCount ? e : best), null);
  const sorted = events.map((e) => [merchantSortKey(e), e]).sort(([a], [b]) => compareKeys(a, b)).map(([, e]) => e);
  const pick = (s) => `aria-pressed="${s === merchant.status}"`;
  app.innerHTML = `
    <h1>商家後台</h1>
    <a class="publish-card" href="#/merchant/new">
      <span class="publish-plus" aria-hidden="true">＋</span>
      <span class="publish-text"><b>上架新活動</b><span>填寫活動資料送出審核，也可以從過去的活動帶入資料</span></span>
      <span class="publish-arrow" aria-hidden="true">→</span>
    </a>
    ${counts[STATUS.REJECTED] ? `<button type="button" class="m-alert">
      <span class="m-alert-text"><b>${icon("alert")} 有 ${counts[STATUS.REJECTED]} 場活動被退回</b><span>修改後可以重新送審</span></span></button>` : ""}
    <h2 class="list-bar">我的活動</h2>
    <div class="m-overview">
      <button type="button" class="card m-stat m-pick" data-status="${MERCHANT_ALL}" ${pick(MERCHANT_ALL)}>
        <span class="m-stat-label">活動總數</span>
        <span class="m-stat-value" id="m-total">${total.toLocaleString("zh-TW")} <small>場</small></span></button>
      ${top ? `<a class="card m-stat m-top-link" id="m-top" href="#/event/${top.EventID}"><span class="m-stat-label">最多收藏</span>
        <span class="m-top-title">${esc(top.EventTitle)}</span>
        <span class="m-top-count">${icon("star")} ${top.SaveCount.toLocaleString("zh-TW")} 人收藏</span></a>`
        : `<div class="card m-stat" id="m-top"><span class="m-stat-label">最多收藏</span>
        <span class="m-top-empty">上架中的活動還沒有人收藏</span></div>`}
    </div>
    <div class="m-status" role="group" aria-label="依審核狀態查看活動">${Object.keys(counts).map((s) => `
      <button type="button" class="m-pick" data-status="${esc(s)}" ${pick(s)}>
        <span class="m-status-count">${counts[s].toLocaleString("zh-TW")}</span><span class="m-status-name">${esc(STATUS_NAME[s])}</span></button>`).join("")}</div>
    <div id="m-list">
      ${sorted.length ? `<div class="grid m-grid">${sorted.map(merchantCard).join("")}</div>` : ""}
      <div class="card empty" id="m-empty" hidden>這個狀態沒有活動。</div>
      ${events.length ? "" : '<div class="card empty">還沒有上架活動。按上方「上架新活動」開始。</div>'}
    </div>`;
  const list = app.querySelector("#m-list");
  // 活動一次全部放進頁面，切換時只顯示／隱藏：不用重畫整頁，就不會閃，圖片也不用重新載入
  list.querySelectorAll("img").forEach((img) => { img.loading = "eager"; });
  const applyStatus = () => {
    const all = merchant.status === MERCHANT_ALL;
    const items = [...list.querySelectorAll(".m-item")];
    items.forEach((el) => { el.hidden = !(all || el.dataset.eventStatus === merchant.status); });
    list.querySelectorAll(".m-grid").forEach((grid) => { grid.hidden = !grid.querySelector(".m-item:not([hidden])"); });
    list.querySelector("#m-empty").hidden = !(events.length && merchant.status && items.every((el) => el.hidden));
    app.querySelectorAll(".m-pick").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.status === merchant.status)));
  };
  app.querySelectorAll(".m-pick").forEach((b) => b.addEventListener("click", () => {
    merchant.status = merchant.status === b.dataset.status ? "" : b.dataset.status;
    applyStatus();
  }));
  // 退回提示：一定是打開已退回（不會收起），手機上清單可能在畫面外，捲過去
  app.querySelector(".m-alert")?.addEventListener("click", () => {
    merchant.status = String(STATUS.REJECTED);
    applyStatus();
    list.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  });
  list.querySelectorAll("[data-remove-event]").forEach((b) => b.addEventListener("click", () =>
    removeMyEvent(events.find((x) => x.EventID === Number(b.dataset.removeEvent)))));
  list.querySelectorAll("[data-withdraw]").forEach((b) => b.addEventListener("click", () =>
    withdrawMyEvent(events.find((x) => x.EventID === Number(b.dataset.withdraw)))));
  applyStatus();
}

// 待審核不能直接改（管理員才不會通過沒看過的內容）：撤回後內容放回上架表單的草稿，改好再送出
async function withdrawMyEvent(e) {
  const key = `draft:${me.UserID}:new`;
  const text = [e.SaveCount ? `有 ${e.SaveCount} 人收藏，所以原本這筆會留著並改成「已下架」，重新送出的是新的一筆。` : "",
    "內容會放回上架表單，改好後再送出審核；沒有重新送出，管理員就看不到這場活動。",
    store.get(key) ? "注意：目前還沒送出的上架草稿會被蓋掉。" : ""].join("");
  if (!(await askConfirm(`要撤回「${e.EventTitle}」嗎？`, text, "撤回修改"))) return;
  const oldDraft = store.get(key);
  try {
    const d = await api(`/api/events/${e.EventID}`);
    const draft = JSON.stringify({
      fields: { title: d.EventTitle, category_id: d.EventCategory_FK, venue_id: d.EventVenue_FK,
        start_date: isoDay(d.EventStartDate), end_date: isoDay(d.EventEndDate), price: d.EventOriginalPrice ?? "",
        url: d.EventURL ?? "", sale_start: (d.EventSaleStartDate ?? "").slice(0, 16), image_url: d.EventImageURL ?? "",
        description: d.EventDescription ?? "" },
      discounts: d.Discounts,
      sessions: (d.EventShowTimes || "").split(";").filter(Boolean).map((s) => s.split("|")),
    });
    // 先存好草稿才撤回，內容不會不見
    store.set(key, draft);
    if (store.get(key) !== draft) throw new Error("瀏覽器不能存草稿，所以沒有撤回");
    try {
      await api(`/api/merchant/events/${e.EventID}?expect=${STATUS.PENDING}`, { method: "DELETE" });
    } catch (err) {
      store.set(key, oldDraft);
      throw err;
    }
    toast("已撤回，改好後再送出審核");
    location.hash = "#/merchant/new";
  } catch (err) {
    toast(err.message);
    if (routeNow() === "#/merchant") viewMerchant();
  }
}

// 上架中是下架；還沒公開的是刪除（有人收藏時改成已下架，規則在後端）
const REMOVE_LABEL = { [STATUS.LISTED]: "下架", [STATUS.REJECTED]: "刪除" };
async function removeMyEvent(e) {
  const label = REMOVE_LABEL[e.EventStatus_FK];
  const text = e.EventStatus_FK === STATUS.LISTED ? "下架後使用者就看不到，也不能自己重新上架；要再上架可以複製成新活動送審。"
    : e.SaveCount ? `有 ${e.SaveCount} 人收藏這場活動，所以會改成「已下架」，資料會留著。`
    : "這場活動的資料和優惠會永久刪除，不能復原。";
  if (!(await askConfirm(`要${label}「${e.EventTitle}」嗎？`, text, label))) return;
  try {
    const { result } = await api(`/api/merchant/events/${e.EventID}`, { method: "DELETE" });
    store.set(`draft:${me.UserID}:${e.EventID}`, null);
    toast(result === "deleted" ? "已刪除活動" : "已下架活動");
  } catch (err) {
    toast(err.message);
  }
  if (routeNow() === "#/merchant") viewMerchant();
}

// 和找活動的活動卡片一樣（圖片、類別、票價、日期、場館），左上角加審核狀態，下方加收藏數與操作按鈕
function merchantCard(e) {
  const p = priceView(e.EventOriginalPrice, e.EventURL, e.BestDiscountPrice);
  return `<article class="card event-card m-card m-item ${e.EventStatus_FK === STATUS.REJECTED ? "m-card-rejected" : ""}" data-event-status="${e.EventStatus_FK}">
    <a class="m-thumb" href="#/event/${e.EventID}" tabindex="-1" aria-hidden="true">${eventThumb(e)}${statusTag(shownStatus(e))}</a>
    <div class="event-body">
      <div><span class="tag">${esc(e.CategoryName)}</span> ${p.tag} ${saleTag(e.EventSaleStartDate)}
        ${e.EarlyBirdEnd ? `<span class="tag tag-deal">早鳥 ${esc(fmtDay(e.EarlyBirdEnd))} 截止</span>` : ""}</div>
      <h3><a href="#/event/${e.EventID}">${esc(e.EventTitle)}</a></h3>
      <div class="event-meta">
        <div>${icon("calendar")} ${fmtRange(e.EventStartDate, e.EventEndDate)}</div>
        <div>${icon("pin")} ${esc(`${e.CityName}・${e.VenueName}`)}</div>
        <div>${icon("star")} ${e.SaveCount} 人收藏・優惠 ${e.DiscountCount} 筆</div>
      </div>
      ${shownStatus(e) === "違規下架" ? `<div class="reject-note small">下架理由：${esc(e.EventRejectReason)}</div>` : ""}
      <div class="price-row">
        <span class="price ${p.muted ? "muted" : ""}">${esc(p.main)}</span>${oldPrice(p)}
        ${e.EventStatus_FK === STATUS.OFFLINE ? `<a class="btn m-edit" href="#/merchant/copy/${e.EventID}">複製成新活動</a>`
          : e.EventStatus_FK === STATUS.PENDING ? `<button type="button" class="btn m-edit" data-withdraw="${e.EventID}">撤回修改</button>`
          : `<button type="button" class="btn-text m-remove" data-remove-event="${e.EventID}">${REMOVE_LABEL[e.EventStatus_FK]}</button>
          <a class="btn m-edit" href="#/merchant/edit/${e.EventID}">修改</a>`}
      </div>
    </div>
  </article>`;
}

function discountRow(opts, d = {}) {
  return `<div class="discount-row" data-discount>
    <label class="field"><span>優惠類型 <b class="req" aria-hidden="true">*</b></span><select class="input" name="d_type">${opts.discount_types.map((t) =>
      `<option value="${t.DiscountTypeID}" ${t.DiscountTypeID === Number(d.DiscountType_FK) ? "selected" : ""}>${esc(t.DiscountTypeName)}</option>`).join("")}</select></label>
    <label class="field"><span>優惠價 <b class="req" aria-hidden="true">*</b></span><input class="input" name="d_price" type="number" min="0" max="10000000" required value="${d.DiscountPrice ?? ""}"></label>
    <label class="field wide"><span>說明（選填）</span><input class="input" name="d_desc" maxlength="100" placeholder="例如：憑學生證購票" value="${esc(d.DiscountDescription ?? "")}"></label>
    <label class="field"><span>開始日期（選填）</span><input class="input" name="d_start" type="date" value="${isoDay(d.DiscountStartDate)}"></label>
    <label class="field"><span>截止日期（早鳥必填）</span><input class="input" name="d_end" type="date" value="${isoDay(d.DiscountEndDate)}"></label>
    <button type="button" class="btn-text" data-remove aria-label="刪除這筆優惠">刪除</button>
  </div>`;
}

function sessionRow([start, end] = []) {
  return `<div class="session-row" data-session>
    <label class="field"><span>開始時間 <b class="req" aria-hidden="true">*</b></span><input class="input" name="s_start" type="datetime-local" required value="${esc((start ?? "").slice(0, 16))}"></label>
    <label class="field"><span>結束時間（選填）</span><input class="input" name="s_end" type="datetime-local" value="${esc(end && end !== start ? end.slice(0, 16) : "")}"></label>
    <button type="button" class="btn-text" data-remove-session aria-label="刪除這個場次">刪除</button>
  </div>`;
}

const DESCRIPTION_MAX = 5000; // 和 api/routes/merchant.py 相同

// id：修改這場活動；沒有 id 是上架新活動，可以從自己過去的活動帶入日期以外的資料
// copyId：從已下架的活動「複製成新活動」進來，自動帶入那一場
async function viewEventForm(id, copyId = null) {
  const here = routeNow();
  if (!requireRole(ROLE.MERCHANT, here)) return;
  app.innerHTML = '<div class="skeleton" style="min-height: 320px"></div>';
  const [opts, venues, e, mine] = await Promise.all([getOptions(), api("/api/venues"),
    id ? api(`/api/events/${id}`) : null, id ? [] : api("/api/merchant/events").catch(() => [])]);
  if (routeNow() !== here) return;
  // 只能改自己的、上架中或已退回的活動（後端也會擋，這裡先說明，不要讓人填完才發現）
  if (id && (e.EventOrganizer_FK !== me.UserID || [STATUS.OFFLINE, STATUS.PENDING].includes(e.EventStatus_FK))) {
    const own = e.EventOrganizer_FK === me.UserID;
    app.innerHTML = `<div class="card empty"><h2>這場活動不能修改</h2>
      <p>${own && e.EventStatus_FK === STATUS.PENDING ? "審核中的活動不能修改，請到商家後台按「撤回修改」。" : own ? "已下架的活動不能修改，可以複製成新活動再送審。" : "這不是你上架的活動。"}</p>
      <a class="btn" href="#/merchant">回商家後台</a>
      ${own && e.EventStatus_FK === STATUS.OFFLINE ? `<a class="btn btn-primary" href="#/merchant/copy/${e.EventID}">複製成新活動</a>` : ""}</div>`;
    return;
  }
  const venueOptions = (list, selected) => list.map((v) =>
    `<option value="${v.VenueID}" ${v.VenueID === selected ? "selected" : ""}>${esc(v.CityName)}・${esc(v.VenueName)}</option>`).join("");
  app.innerHTML = `
    <a class="back btn-text" href="#/merchant">← 回商家後台</a>
    <div class="form-head">
      <div class="form-title">
        <h1>${id ? "修改活動" : "上架新活動"}</h1>
        ${id ? `<p class="muted">目前狀態：${statusTag(STATUS_NAME[e.EventStatus_FK])}</p>` : ""}
      </div>
      ${mine.length ? `<div class="copy-from">
        <select class="input" id="copy-from" aria-label="帶入過去活動數據（日期以外的資料會自動填好）">
          <option value="" disabled selected hidden>帶入過去活動數據</option>${mine.map((m) =>
          `<option value="${m.EventID}">${esc(m.EventTitle)}・${fmtDay(m.EventStartDate, true)}</option>`).join("")}</select>
        <button type="button" class="btn-text" id="clear-form">清除全部</button>
      </div>` : ""}
    </div>
    ${id && e?.EventStatus_FK === STATUS.REJECTED ? `<div class="reject-note"><b>退回理由</b>：${esc(e.EventRejectReason || "未註明理由")}</div>` : ""}
    <div id="draft-note"></div>
    <p class="muted small"><b class="req">*</b> 必填</p>
    <form class="card panel form" id="event-form">
      <label class="field"><span>活動名稱 <b class="req" aria-hidden="true">*</b></span><input class="input" name="title" required maxlength="100" value="${esc(e?.EventTitle ?? "")}"></label>
      <div class="form-grid">
        <label class="field"><span>類別 <b class="req" aria-hidden="true">*</b></span><select class="input" name="category_id" required><option value="">請選擇類別</option>${categoryOptions(opts, e?.EventCategory_FK)}</select></label>
        <div class="venue-field"><label class="field"><span>場館 <b class="req" aria-hidden="true">*</b></span><select class="input" name="venue_id" id="venue-select" required>
          <option value="">請選擇場館</option>${venueOptions(venues, e?.EventVenue_FK)}</select></label>
          <input class="input" type="search" id="venue-search" placeholder="打字找場館，例如：松山" aria-label="打字找場館" aria-describedby="venue-hint">
          <span class="muted small" id="venue-hint" aria-live="polite"></span></div>
        <label class="field"><span>開始日期 <b class="req" aria-hidden="true">*</b></span><input class="input" type="date" name="start_date" required value="${isoDay(e?.EventStartDate)}"></label>
        <label class="field"><span>結束日期 <b class="req" aria-hidden="true">*</b></span><input class="input" type="date" name="end_date" required value="${isoDay(e?.EventEndDate)}"></label>
        <label class="field"><span>全票價格（選填：免費填 0，未公布留空）</span><input class="input" type="number" min="0" max="10000000" name="price" value="${e?.EventOriginalPrice ?? ""}"></label>
        <label class="field"><span>活動網址（選填）</span><input class="input" type="url" name="url" maxlength="255" placeholder="https://" value="${esc(e?.EventURL ?? "")}"></label>
        <label class="field"><span>開賣時間（選填）</span><input class="input" type="datetime-local" name="sale_start" value="${e?.EventSaleStartDate ? e.EventSaleStartDate.slice(0, 16) : ""}"></label>
      </div>
      <div id="venue-overlap" class="venue-overlap" aria-live="polite" hidden></div>
      <details class="venue-new" id="venue-new">
        <summary>找不到場館？新增場館</summary>
        <div class="form-grid">
          <label class="field"><span>場館名稱</span><input class="input" id="v-name" maxlength="50"></label>
          <label class="field"><span>縣市</span><select class="input" id="v-city">${opts.cities.map((c) => `<option value="${c.CityID}">${esc(c.CityName)}</option>`).join("")}</select></label>
          <label class="field wide"><span>完整地址</span><input class="input" id="v-address" maxlength="100" placeholder="例如：臺北市大安區和平東路一段162號"></label>
        </div>
        <button type="button" class="btn" id="v-add">新增場館</button>
      </details>
      <div class="field">
        <span>活動圖片（選填）</span>
        <div class="image-picker">
          <div class="image-preview" id="image-preview" aria-live="polite"></div>
          <div class="image-controls">
            <label class="btn" for="image-file">上傳圖片</label>
            <input type="file" id="image-file" accept="${IMAGE_TYPES.join(",")}" hidden>
            <input class="input" type="url" id="image-link" maxlength="255" placeholder="或貼上圖片網址 https://" aria-label="圖片網址">
            <p class="muted small">JPG、PNG、WebP 或 GIF，5 MB 以內</p>
            <button type="button" class="btn-text" id="image-remove" hidden>移除圖片</button>
          </div>
        </div>
        <input type="hidden" name="image_url" value="${esc(e?.EventImageURL ?? "")}">
      </div>
      <label class="field"><span>活動說明（選填）</span><textarea class="input" name="description" rows="5" maxlength="${DESCRIPTION_MAX}">${esc(e?.EventDescription ?? "")}</textarea>
        <span class="desc-count" id="desc-count"></span></label>
      <div>
        <h2>場次（選填）</h2>
        <p class="muted small">有固定演出時間才需要填，要在活動日期內。</p>
        <div id="sessions">${(e?.EventShowTimes || "").split(";").filter(Boolean).map((s) => sessionRow(s.split("|"))).join("")}</div>
        <button type="button" class="btn" id="add-session">＋ 新增場次</button>
      </div>
      <div>
        <h2>優惠（選填）</h2>
        <p class="muted small">早鳥優惠要填截止日期。</p>
        <div id="discounts">${(e?.Discounts ?? []).map((d) => discountRow(opts, d)).join("")}</div>
        <button type="button" class="btn" id="add-discount">＋ 新增一筆優惠</button>
      </div>
      <div id="similar-warn" hidden></div>
      <p class="error" id="form-error" role="alert"></p>
      <div class="filter-actions"><a class="btn-text" href="#/merchant">取消</a>
        <button class="btn btn-primary">${id ? "儲存並重新送審" : "送出審核"}</button></div>
    </form>`;

  const form = document.getElementById("event-form");
  const box = document.getElementById("discounts");
  document.getElementById("add-discount").addEventListener("click", () => box.insertAdjacentHTML("beforeend", discountRow(opts)));
  box.addEventListener("click", (ev) => ev.target.closest("[data-remove]")?.closest("[data-discount]").remove());

  const sessionBox = document.getElementById("sessions");
  document.getElementById("add-session").addEventListener("click", () => sessionBox.insertAdjacentHTML("beforeend", sessionRow()));
  sessionBox.addEventListener("click", (ev) => ev.target.closest("[data-remove-session]")?.closest("[data-session]").remove());

  // 結束日期不能選得比開始日期（或今天）早；活動說明顯示字數
  const syncForm = () => {
    const { start_date, end_date, description } = form.elements;
    const today = ymd(new Date());
    end_date.min = start_date.value > today ? start_date.value : today;
    document.getElementById("desc-count").textContent = `${description.value.length.toLocaleString("zh-TW")} / ${DESCRIPTION_MAX.toLocaleString("zh-TW")} 字`;
  };
  form.addEventListener("input", syncForm);
  form.addEventListener("change", syncForm);

  // 打字找場館：下拉選單只留下符合的場館（台、臺視為相同），只剩一個就直接選；目前選的一定留著
  let venueList = venues;
  const venueSelect = document.getElementById("venue-select");
  const venueSearch = document.getElementById("venue-search");
  const norm = (text) => text.toLowerCase().replaceAll("台", "臺");
  const renderVenues = (list, value) => {
    venueSelect.innerHTML = '<option value="">請選擇場館</option>' + venueOptions(list, null);
    venueSelect.value = value;
  };
  const resetVenues = () => {
    venueSearch.value = "";
    document.getElementById("venue-hint").textContent = "";
    renderVenues(venueList, venueSelect.value);
  };
  venueSearch.addEventListener("input", () => {
    const words = norm(venueSearch.value).split(/\s+/).filter(Boolean);
    const before = venueSelect.value;
    const match = venueList.filter((v) => words.every((w) => norm(`${v.CityName} ${v.VenueName}`).includes(w)));
    const value = words.length && match.length === 1 ? String(match[0].VenueID) : before;
    renderVenues(venueList.filter((v) => match.includes(v) || String(v.VenueID) === value), value);
    document.getElementById("venue-hint").textContent = !words.length ? "" : match.length ? `找到 ${match.length} 個場館` : "找不到，可以在下面新增場館";
    if (value !== before) showOverlap();
  });
  venueSearch.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ev.preventDefault(); }); // 不要送出表單

  // 草稿：每次修改就存在這台電腦的瀏覽器（依帳號、活動分開），離開再回來自動還原；送出成功或捨棄後刪掉
  const draftKey = `draft:${me.UserID}:${id || "new"}`;
  const draft = store.get(draftKey); // 先讀出來，下面準備表單時會重寫
  const FIELDS = ["title", "category_id", "venue_id", "start_date", "end_date", "price", "url", "sale_start", "image_url", "description"];
  const readForm = () => ({
    fields: Object.fromEntries(FIELDS.map((n) => [n, form.elements[n].value])),
    discounts: [...box.querySelectorAll("[data-discount]")].map((row) => {
      const v = (name) => row.querySelector(`[name=${name}]`).value;
      return { DiscountType_FK: v("d_type"), DiscountPrice: v("d_price"), DiscountDescription: v("d_desc"),
        DiscountStartDate: v("d_start"), DiscountEndDate: v("d_end") };
    }),
    sessions: [...sessionBox.querySelectorAll("[data-session]")].map((row) =>
      [row.querySelector("[name=s_start]").value, row.querySelector("[name=s_end]").value]),
  });
  const writeForm = (d) => {
    resetVenues();
    FIELDS.forEach((n) => { if (n !== "image_url") form.elements[n].value = d.fields[n] ?? ""; });
    setImage(d.fields.image_url);
    box.innerHTML = d.discounts.map((x) => discountRow(opts, x)).join("");
    sessionBox.innerHTML = d.sessions.map((x) => sessionRow(x)).join("");
    syncForm();
    showOverlap();
  };
  const initial = JSON.stringify(readForm());
  const isDirty = () => JSON.stringify(readForm()) !== initial;
  let submitted = false;
  const saveDraft = () => {
    if (submitted) return;
    const now = JSON.stringify(readForm());
    store.set(draftKey, now === initial ? null : now);
  };
  form.addEventListener("input", saveDraft);
  form.addEventListener("change", saveDraft);
  // 按鈕（新增、刪除優惠或場次，移除圖片）也會改到內容，等畫面更新完再存
  form.addEventListener("click", () => setTimeout(() => { if (form.isConnected) saveDraft(); }));
  window.addEventListener("hashchange", () => {
    if (!submitted && store.get(draftKey)) toast("還沒送出，內容已存成草稿");
  }, { once: true });

  // 選好場館和日期後，列出同場館、日期重疊的已上架活動，安排日期時避開撞期
  const overlap = document.getElementById("venue-overlap");
  let overlapSeq = 0;
  const showOverlap = async () => {
    const { venue_id, start_date, end_date } = form.elements;
    const seq = ++overlapSeq;
    if (!venue_id.value || !start_date.value || !end_date.value || end_date.value < start_date.value) { overlap.hidden = true; return; }
    const query = new URLSearchParams({ venue_id: venue_id.value, start_date: start_date.value, end_date: end_date.value, event_id: id || 0 });
    const list = await api(`/api/merchant/venue-events?${query}`).catch(() => null);
    if (seq !== overlapSeq || !list) return;
    const venue = esc(venue_id.selectedOptions[0].textContent.split("・").pop());
    overlap.innerHTML = list.length
      ? `<b>這段期間 ${venue} 還有 ${list.length} 場已上架的活動</b>，安排日期時可以參考：
        <ul>${list.map((o) => `<li><a href="#/event/${o.EventID}" target="_blank" rel="noopener">${esc(o.EventTitle)}</a>
          <span class="muted small">${esc(o.CategoryName)}・${fmtRange(o.EventStartDate, o.EventEndDate)}</span></li>`).join("")}</ul>`
      : `✓ 這段期間 ${venue} 沒有其他已上架的活動。`;
    overlap.classList.toggle("has-events", list.length > 0);
    overlap.hidden = false;
  };
  ["venue_id", "start_date", "end_date"].forEach((name) => form.elements[name].addEventListener("change", showOverlap));
  showOverlap();

  // 活動圖片：上傳的檔案存在伺服器（uploads/…），或直接用外部圖片網址；表單只送出 image_url
  const preview = document.getElementById("image-preview");
  const link = document.getElementById("image-link");
  const setImage = (url) => {
    form.elements.image_url.value = url || "";
    link.value = url && !url.startsWith("uploads/") ? url : "";
    document.getElementById("image-remove").hidden = !url;
    if (form.isConnected) saveDraft();
    preview.classList.remove("is-error");
    preview.innerHTML = url ? `<img src="${esc(url)}" alt="活動圖片預覽" referrerpolicy="no-referrer">`
      : '<span class="muted small">還沒有圖片</span>';
    preview.querySelector("img")?.addEventListener("error", () => {
      preview.classList.add("is-error");
      preview.innerHTML = '<span class="small">圖片無法顯示，請確認網址或重新上傳</span>';
    });
  };
  const upload = async (file) => {
    if (!file) return;
    preview.innerHTML = '<span class="muted small">上傳中…</span>';
    try {
      setImage(await uploadImage(file));
      toast("已上傳圖片");
    } catch (err) {
      setImage(form.elements.image_url.value);
      toast(err.message);
    }
  };
  setImage(form.elements.image_url.value);
  syncForm();
  document.getElementById("image-file").addEventListener("change", (ev) => { upload(ev.target.files[0]); ev.target.value = ""; });
  link.addEventListener("change", () => setImage(link.value.trim()));
  document.getElementById("image-remove").addEventListener("click", () => setImage(""));
  preview.addEventListener("dragover", (ev) => { ev.preventDefault(); preview.classList.add("is-drop"); });
  preview.addEventListener("dragleave", () => preview.classList.remove("is-drop"));
  preview.addEventListener("drop", (ev) => { ev.preventDefault(); preview.classList.remove("is-drop"); upload(ev.dataTransfer.files[0]); });

  // 從過去的活動帶入：名稱、類別、場館、票價、網址、圖片、說明、優惠都填好；日期、開賣時間、優惠期間留給商家重填
  const copyFrom = async (sourceId) => {
    try {
      if (isDirty() && !(await askConfirm("要蓋掉目前的內容嗎？", "帶入過去活動會換掉你已經填的資料。", "帶入並蓋掉"))) {
        document.getElementById("copy-from").selectedIndex = 0;
        return;
      }
      const src = await api(`/api/events/${sourceId}`);
      if (!form.isConnected) return;
      form.reset();
      resetVenues();
      sessionBox.innerHTML = "";
      const set = (name, value) => (form.elements[name].value = value ?? "");
      set("title", src.EventTitle); set("category_id", src.EventCategory_FK); set("venue_id", src.EventVenue_FK);
      set("price", src.EventOriginalPrice); set("url", src.EventURL); set("description", src.EventDescription);
      setImage(src.EventImageURL);
      box.innerHTML = src.Discounts.map((d) => discountRow(opts, { ...d, DiscountStartDate: null, DiscountEndDate: null })).join("");
      syncForm();
      showOverlap();
      saveDraft();
      toast(`已帶入「${src.EventTitle}」的資料，請填上日期`);
      form.elements.start_date.focus();
    } catch (err) { toast(err.message); }
  };
  document.getElementById("copy-from")?.addEventListener("change", (ev) => ev.target.value && copyFrom(ev.target.value));
  // 清除全部：表單回到空白（帶入的資料、優惠、提醒、草稿都清掉）
  const clearForm = () => {
    form.reset();
    resetVenues();
    setImage("");
    box.innerHTML = "";
    sessionBox.innerHTML = "";
    document.getElementById("draft-note").innerHTML = "";
    document.getElementById("copy-from").selectedIndex = 0;
    ["venue-overlap", "similar-warn"].forEach((boxId) => (document.getElementById(boxId).hidden = true));
    document.getElementById("form-error").textContent = "";
    delete form.dataset.similarChecked;
    syncForm();
    saveDraft();
    form.elements.title.focus();
  };
  document.getElementById("clear-form")?.addEventListener("click", async () => {
    if (isDirty() && !(await askConfirm("要清除全部內容嗎？", "清除後不能復原。", "清除"))) return;
    clearForm();
  });

  // 還原草稿
  if (draft) {
    try {
      writeForm(JSON.parse(draft));
      document.getElementById("draft-note").innerHTML = `<div class="notice draft-note">已還原上次沒送出的草稿。
        <button type="button" class="btn-text" id="draft-drop">捨棄草稿</button></div>`;
      document.getElementById("draft-drop").addEventListener("click", async () => {
        if (!(await askConfirm("要捨棄草稿嗎？", "捨棄後不能復原。", "捨棄"))) return;
        writeForm(JSON.parse(initial));
        store.set(draftKey, null);
        document.getElementById("draft-note").innerHTML = "";
      });
    } catch { store.set(draftKey, null); }
  }
  if (copyId) copyFrom(copyId);

  document.getElementById("v-add").addEventListener("click", async () => {
    const name = document.getElementById("v-name").value.trim();
    const address = document.getElementById("v-address").value.trim();
    if (!name || !address) { toast("請填寫場館名稱與地址"); return; }
    try {
      const { venue_id } = await api("/api/venues", { method: "POST", body: JSON.stringify({ name, address, city_id: Number(document.getElementById("v-city").value) }) });
      venueList = await api("/api/venues");
      resetVenues();
      venueSelect.value = venue_id;
      saveDraft();
      document.getElementById("venue-new").open = false;
      showOverlap();
      toast("已新增場館");
    } catch (err) { toast(err.message); }
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = Object.fromEntries(new FormData(form));
    const body = {
      title: f.title, category_id: Number(f.category_id), venue_id: Number(f.venue_id),
      start_date: f.start_date, end_date: f.end_date, price: f.price === "" ? null : Number(f.price),
      url: f.url || null, description: f.description || null, sale_start: f.sale_start || null, image_url: f.image_url || null,
      discounts: [...box.querySelectorAll("[data-discount]")].map((row) => {
        const v = (name) => row.querySelector(`[name=${name}]`).value;
        return { discount_type_id: Number(v("d_type")), price: Number(v("d_price")), description: v("d_desc") || null,
                 start_date: v("d_start") || null, end_date: v("d_end") || null };
      }),
      sessions: [...sessionBox.querySelectorAll("[data-session]")].map((row) => ({
        start: row.querySelector("[name=s_start]").value, end: row.querySelector("[name=s_end]").value || null })),
    };
    // 太遠的日期可能是打錯年份，先請商家確認
    const limit = new Date();
    limit.setFullYear(limit.getFullYear() + 2);
    if (body.end_date > ymd(limit) && !(await askConfirm("日期正確嗎？", `活動結束日期是 ${body.end_date}，超過兩年後。`, "日期正確，繼續"))) return;
    const button = form.querySelector("button.btn-primary");
    button.disabled = true;
    try {
      // 送出前先檢查有沒有相似的活動（避免重複上架）；看過提醒、按「仍要送出審核」就不再擋
      const key = JSON.stringify([body.title, body.venue_id, body.start_date, body.end_date]);
      if (form.dataset.similarChecked !== key) {
        const similar = await api("/api/merchant/events/similar", { method: "POST", body: JSON.stringify({
          title: body.title, venue_id: body.venue_id, start_date: body.start_date, end_date: body.end_date,
          url: body.url, event_id: id ? Number(id) : null }) }).catch(() => []);
        if (similar.length) { showSimilarWarning(form, similar, key); return; }
      }
      if (id && e.EventStatus_FK === STATUS.LISTED && !(await askConfirm("要送出修改嗎？",
        "修改後要重新審核，審核通過前使用者會暫時看不到這場活動。", "儲存並送審"))) return;
      await api(id ? `/api/merchant/events/${id}` : "/api/merchant/events", { method: id ? "PUT" : "POST", body: JSON.stringify(body) });
      submitted = true;
      store.set(draftKey, null);
      toast(id ? "已儲存，等待管理員重新審核" : "已送出，等待管理員審核");
      merchant.status = String(STATUS.PENDING);
      location.hash = "#/merchant";
    } catch (err) {
      document.getElementById("form-error").textContent = err.message;
    } finally {
      button.disabled = false;
    }
  });
}

// 上傳活動圖片：請求內容直接是圖片檔，回傳存好的路徑（uploads/…）
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"];
async function uploadImage(file) {
  if (!IMAGE_TYPES.includes(file.type)) throw new Error("只能上傳 JPG、PNG、WebP 或 GIF 圖片");
  if (file.size > 5 * 1024 * 1024) throw new Error("圖片要在 5 MB 以內");
  const res = await fetch("/api/merchant/images", { method: "POST", body: file,
    headers: { "Content-Type": file.type, Authorization: `Bearer ${token}` } });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `上傳失敗（${res.status}）`);
  return data.url;
}

// 商家送出前的重複提醒：只列已上架的活動和自己的活動
function showSimilarWarning(form, list, key) {
  const box = document.getElementById("similar-warn");
  const likely = list.some((s) => s.Level === "很可能重複");
  box.innerHTML = `<div class="dup-warn ${likely ? "likely" : ""}" role="alert">
    <b>${icon("alert")} 系統裡已經有 ${list.length} 場${likely ? "很可能重複" : "相似"}的活動</b>，請確認不是重複上架（重複的活動會被管理員退回）：
    ${similarList(list)}
    <div class="filter-actions">
      <button type="button" class="btn-text" id="similar-back">回去修改</button>
      <button type="button" class="btn" id="similar-go">不是重複，仍要送出審核</button>
    </div></div>`;
  box.hidden = false;
  box.scrollIntoView({ block: "center", behavior: "smooth" });
  document.getElementById("similar-back").addEventListener("click", () => { box.hidden = true; form.elements.title.focus(); });
  document.getElementById("similar-go").addEventListener("click", () => {
    form.dataset.similarChecked = key;
    box.hidden = true;
    form.requestSubmit();
  });
}
