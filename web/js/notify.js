// 通知鈴鐺：收藏的活動「即將開賣、即將開始、即將結束」，在前一天通知（規則見 sql/notifications.sql）。
// 只有使用者帳號有收藏，所以鈴鐺只顯示給使用者。有未讀時鈴鐺右上角顯示色點（不顯示數字）；
// 點鈴鐺打開小視窗列出最近 7 天的通知，點一則就標為已讀並打開活動頁。
// 所有 js/*.js 是一般的 <script>，依 index.html 的順序載入，彼此共用最上層的變數與函式。

const notif = { items: [], loading: null };
const notifBox = document.getElementById("notif");
const notifBtn = document.getElementById("notif-btn");
const notifPanel = document.getElementById("notif-panel");

// 每種通知的圖示與動詞
const NOTIFY_VIEW = {
  [NOTIFY.SALE]: { icon: "ticket", verb: "開賣", label: "即將開賣" },
  [NOTIFY.START]: { icon: "calendar", verb: "開始", label: "即將開始" },
  [NOTIFY.END]: { icon: "clock", verb: "結束", label: "即將結束" },
};

const canNotify = () => me?.UserRole === ROLE.USER;

// 「明天開始」「明天 11:00 開賣」「今天結束」；前一天沒上網、之後才看到的寫「12/10（四）已開始」
function notifyWhen(n) {
  const v = NOTIFY_VIEW[n.NotifyType];
  const at = toDate(n.NotifyAt);
  const days = Math.round((new Date(at.toDateString()) - new Date(new Date().toDateString())) / 864e5);
  const time = n.NotifyType === NOTIFY.SALE ? ` ${fmtTime(n.NotifyAt).split(" ").pop()} ` : "";
  if (days >= 1) return `明天${time}${v.verb}`;
  if (days === 0) return `今天${time}${v.verb}`;
  return `${fmtDay(n.NotifyAt)}${time}已${v.verb}`;
}

// 重新讀取通知、更新色點（登入、換頁時呼叫）；不是使用者就把鈴鐺藏起來
async function refreshNotifications() {
  if (!canNotify()) { notifBox.hidden = true; setNotifyPanel(false); return; }
  notifBox.hidden = false;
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
      return `<button type="button" class="notif-item ${n.IsRead ? "" : "is-unread"} ${n.NotifyType === NOTIFY.END ? "is-end" : ""}"
        data-event="${n.EventID}" data-type="${n.NotifyType}">
        ${icon(v.icon)}<span class="notif-text"><span class="notif-what">${esc(notifyWhen(n))}</span>
          <span class="notif-title">${esc(n.EventTitle)}</span>
          <span class="muted small">${esc(v.label)}</span></span></button>`;
    }).join("") : '<div class="notif-empty">目前沒有通知。</div>'}
    <div class="notif-foot muted small">收藏的活動在開賣、開始、結束的前一天通知</div>`;
  notifPanel.querySelector("#notif-read-all")?.addEventListener("click", async () => {
    try {
      await api("/api/notifications/read-all", { method: "POST" });
    } catch (err) { toast(err.message); }
    refreshNotifications();
  });
  notifPanel.querySelectorAll("[data-event]").forEach((b) => b.addEventListener("click", async () => {
    const n = notif.items.find((x) => x.EventID === Number(b.dataset.event) && x.NotifyType === Number(b.dataset.type));
    setNotifyPanel(false);
    if (n && !n.IsRead) {
      // 先在畫面上標成已讀，不用等後端（後端記在這筆收藏的通知已讀時間，同一場活動的通知一起變已讀）
      notif.items.filter((x) => x.EventID === n.EventID).forEach((x) => { x.IsRead = true; });
      api("/api/notifications/read", { method: "POST", body: JSON.stringify({ event_id: n.EventID }) })
        .catch(() => {}).finally(refreshNotifications);
    }
    location.hash = `#/event/${b.dataset.event}`;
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
