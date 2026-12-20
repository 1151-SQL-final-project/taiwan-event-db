// 通知鈴鐺：登入後顯示在最右邊（位置一直保留著，選單不會因為它出現而移動）。有未讀時鈴鐺右上角顯示色點（不顯示數字）。
//   使用者：收藏的活動「即將開賣、即將開始、即將結束」，在前一天通知（sql/notifications.sql）
//   商家：自己的活動「通過上架、被退回、違規下架」（sql/merchant/notifications.sql）
//   管理員：有活動在等審核（sql/admin/notifications.sql）
// 點鈴鐺打開小視窗，點一則就標為已讀並打開對應的頁面（商家、管理員的已讀記在帳號上，點一則就全部已讀）。
// 所有 js/*.js 是一般的 <script>，依 index.html 的順序載入，彼此共用最上層的變數與函式。

const notif = { items: [], loading: null };
const notifBox = document.getElementById("notif");
const notifBtn = document.getElementById("notif-btn");
const notifPanel = document.getElementById("notif-panel");

// 每種通知的圖示、動詞、點了之後去哪裡；warn = 用警告色
const NOTIFY_VIEW = {
  [NOTIFY.SALE]: { icon: "ticket", verb: "開賣", label: "即將開賣", go: (n) => `#/event/${n.EventID}` },
  [NOTIFY.START]: { icon: "calendar", verb: "開始", label: "即將開始", go: (n) => `#/event/${n.EventID}` },
  [NOTIFY.END]: { icon: "clock", verb: "結束", label: "即將結束", warn: true, go: (n) => `#/event/${n.EventID}` },
  [NOTIFY.APPROVED]: { icon: "check", label: "通過審核，已經上架", go: (n) => `#/event/${n.EventID}` },
  [NOTIFY.RETURNED]: { icon: "alert", label: "被退回，請依理由修改後重送", warn: true, go: (n) => `#/merchant/edit/${n.EventID}` },
  [NOTIFY.TAKEN_DOWN]: { icon: "alert", label: "被管理員下架", warn: true, go: () => "#/merchant" },
  [NOTIFY.PENDING]: { icon: "store", label: "等待審核", go: () => "#/admin" },
};
const NOTIFY_FOOT = {
  [ROLE.USER]: "收藏的活動在開賣、開始、結束的前一天通知",
  [ROLE.MERCHANT]: "活動通過上架、被退回或被下架時通知（最近 7 天）",
  [ROLE.ADMIN]: "商家送來等待審核的活動",
};

const canNotify = () => !!me;
const isSaveNotify = (n) => n.NotifyType <= NOTIFY.END;  // 使用者的收藏通知（已讀可以一場一場記）

// 收藏通知：「明天開始」「明天 11:00 開賣」「今天結束」；前一天沒上網、之後才看到的寫「12/10（四）已開始」
// 審核通知：狀態改變的時間「12/10（四）14:30」
function notifyWhen(n) {
  const v = NOTIFY_VIEW[n.NotifyType];
  if (!isSaveNotify(n)) return n.NotifyAt ? fmtTime(n.NotifyAt) : "";
  const at = toDate(n.NotifyAt);
  const days = Math.round((new Date(at.toDateString()) - new Date(new Date().toDateString())) / 864e5);
  const time = n.NotifyType === NOTIFY.SALE ? ` ${fmtTime(n.NotifyAt).split(" ").pop()} ` : "";
  if (days >= 1) return `明天${time}${v.verb}`;
  if (days === 0) return `今天${time}${v.verb}`;
  return `${fmtDay(n.NotifyAt)}${time}已${v.verb}`;
}

// 重新讀取通知、更新色點（登入、換頁時呼叫）；沒登入就把鈴鐺藏起來
async function refreshNotifications() {
  if (!canNotify()) { notifBtn.hidden = true; setNotifyPanel(false); return; }
  notifBtn.hidden = false;
  try {
    notif.loading ??= api("/api/notifications");
    const data = await notif.loading;
    notif.items = data.items;
    document.getElementById("notif-dot").hidden = !data.unread;
    notifBtn.setAttribute("aria-label", data.unread ? `通知（有 ${data.unread} 則未讀）` : "通知");
    if (!notifPanel.hidden) renderNotifications();
  } catch { /* 讀取失敗時保留原本的狀態，下次換頁再試 */ } finally {
    notif.loading = null;
  }
}

function renderNotifications() {
  const unread = notif.items.filter((n) => !n.IsRead).length;
  notifPanel.innerHTML = `
    <div class="notif-head"><b>通知</b>
      ${unread ? '<button type="button" class="btn-text small" id="notif-read-all">全部標為已讀</button>' : ""}</div>
    ${notif.items.length ? notif.items.map((n) => {
      const v = NOTIFY_VIEW[n.NotifyType];
      return `<button type="button" class="notif-item ${n.IsRead ? "" : "is-unread"} ${v.warn ? "is-warn" : ""}"
        data-event="${n.EventID}" data-type="${n.NotifyType}">
        ${icon(v.icon)}<span class="notif-text"><span class="notif-what">${esc(notifyWhen(n))}</span>
          <span class="notif-title">${esc(n.EventTitle)}</span>
          <span class="muted small">${esc(v.label)}</span>
          ${n.NotifyReason ? `<span class="notif-reason small">理由：${esc(n.NotifyReason)}</span>` : ""}</span></button>`;
    }).join("") : '<div class="notif-empty">目前沒有通知。</div>'}
    <div class="notif-foot muted small">${NOTIFY_FOOT[me.UserRole]}</div>`;
  notifPanel.querySelector("#notif-read-all")?.addEventListener("click", async () => {
    try {
      await api("/api/notifications/read-all", { method: "POST" });
    } catch (err) { toast(err.message); }
    refreshNotifications();
  });
  notifPanel.querySelectorAll("[data-event]").forEach((b) => b.addEventListener("click", async () => {
    const n = notif.items.find((x) => x.EventID === Number(b.dataset.event) && x.NotifyType === Number(b.dataset.type));
    setNotifyPanel(false);
    if (!n) return;
    if (!n.IsRead) {
      // 先在畫面上標成已讀，不用等後端。使用者：記在這筆收藏，同一場活動的通知一起變已讀；
      // 商家、管理員：記在帳號上，全部一起變已讀
      notif.items.filter((x) => !isSaveNotify(n) || x.EventID === n.EventID).forEach((x) => { x.IsRead = true; });
      document.getElementById("notif-dot").hidden = notif.items.every((x) => x.IsRead);
      api("/api/notifications/read", { method: "POST", body: JSON.stringify({ event_id: n.EventID }) })
        .catch(() => {}).finally(refreshNotifications);
    }
    const target = NOTIFY_VIEW[n.NotifyType].go(n);
    if (n.NotifyType === NOTIFY.PENDING) {  // 管理員後台直接選好這場活動（已經在後台時重畫一次）
      admin.tab = "review";
      admin.selectNext = n.EventID;
      if (routeNow() === target) { viewAdmin(); return; }
    }
    location.hash = target;
  }));
}

function setNotifyPanel(open) {
  notifPanel.hidden = !open;
  notifBtn.setAttribute("aria-expanded", String(open));
  if (open) { renderNotifications(); refreshNotifications(); }
}

notifBtn.addEventListener("click", () => setNotifyPanel(notifPanel.hidden));
// 點小視窗外面、按 Esc 就收起
document.addEventListener("click", (ev) => { if (!notifPanel.hidden && !notifBox.contains(ev.target)) setNotifyPanel(false); });
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !notifPanel.hidden) { setNotifyPanel(false); notifBtn.focus(); }
});
