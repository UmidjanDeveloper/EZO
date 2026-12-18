type Report = {
  username: string;
  name: string;
  incoming: string;
  date: string;
  reply: string;
  sentAt: string;
  sentId: number;
};
type View = {
  status: string;
  busy: string;
  account?: string;
  qr?: string;
  two?: boolean;
  draft?: Report & { nonce: string };
  reports: Report[];
};
interface TelegramBridge {
  tg(action: string, args?: Record<string, string>): Promise<void>;
  onTelegram(cb: (v: View) => void, show: () => void): void;
}
export function initMessaging(api: TelegramBridge) {
  if (!api.tg) return;
  const el = (id: string) => document.getElementById(id)!;
  const input = (id: string) => el(id) as HTMLInputElement;
  const box = el("telegram") as HTMLDetailsElement;
  box.hidden = false;
  let nonce = "";
  const show = () => {
    box.open = true;
    box.scrollIntoView({ block: "start" });
  };
  const date = (value: string) => (value ? new Date(value).toLocaleString("uz-UZ") : "");
  function quote(d: Report) {
    return [d.name + " · @" + d.username, date(d.date), d.incoming || "Kiruvchi xabar yo‘q."].join("\n");
  }
  api.onTelegram((v) => {
    el("tgStatus").textContent = v.status;
    el("tgName").textContent = v.account || "";
    el("tgConnect").hidden = !!v.account || !!v.busy;
    el("tgLinked").hidden = !v.account;
    el("tgTwo").hidden = !v.two;
    const img = el("tgQr") as HTMLImageElement;
    img.hidden = !v.qr;
    if (v.qr) img.src = v.qr;
    else img.removeAttribute("src");
    for (const btn of box.querySelectorAll("button")) btn.disabled = !!v.busy && btn.id !== "tgVerify";
    el("tgDraft").hidden = !v.draft;
    if (v.draft) {
      el("tgIncoming").textContent = quote(v.draft);
      if (nonce !== v.draft.nonce) {
        input("tgReply").value = v.draft.reply;
        nonce = v.draft.nonce;
      }
      show();
    } else {
      nonce = "";
      input("tgReply").value = "";
      el("tgIncoming").textContent = "";
    }
    el("tgLog").replaceChildren(
      ...v.reports.map((d) => {
        const item = document.createElement("article");
        item.textContent = quote(d) + "\n\nJavobim · " + date(d.sentAt) + " · №" + d.sentId + "\n" + d.reply;
        return item;
      }),
    );
    el("tgCount").textContent = "Hisobot · " + v.reports.length;
  }, show);
  el("tgPair").onclick = () => {
    void api.tg("pair", { id: input("tgId").value.trim(), hash: input("tgHash").value.trim() });
    input("tgHash").value = "";
  };
  el("tgVerify").onclick = () => {
    void api.tg("password", { password: input("tgPassword").value });
    input("tgPassword").value = "";
  };
  el("tgPrepare").onclick = () =>
    void api.tg("prepare", { username: input("tgUser").value.trim().replace(/^@/, ""), reply: "" });
  el("tgSuggest").onclick = () => void api.tg("suggest", { nonce, reply: input("tgReply").value });
  el("tgSend").onclick = () => {
    if (nonce && input("tgReply").value.trim()) void api.tg("send", { nonce, reply: input("tgReply").value });
  };
  el("tgCancel").onclick = () => void api.tg("cancel");
  el("tgClear").onclick = () => {
    if (confirm("Mahalliy hisobotni tozalaysizmi?")) void api.tg("clear");
  };
  el("tgLogout").onclick = () => {
    if (confirm("Telegram ulanishi va mahalliy hisobot o‘chirilsinmi?")) void api.tg("logout");
  };
  void api.tg("status");
}
