const TIMEOUT = 120000;

const SAY = {
  bad_input: ["We couldn't use that", "Check that the question and the book's answer are both filled in, then try again."],
  rate_limited: ["We've hit the free limit for now", "Overrule runs on free AI plans, and they only allow so many checks. Wait a minute and try again. If you still see this, today's checks are used up, so come back tomorrow. The saved examples still open, because they don't need the AI."],
  upstream: ["The solvers didn't answer", "Something failed on our side, so there is no verdict. Your question is still here to try again."],
  timeout: ["This one took too long", "We stopped waiting, so there is no verdict. A shorter question, or one part at a time, usually helps."],
  offline: ["You're offline", "Reconnect and try again. Your question is still here."],
  missing: ["The checker isn't available", "We couldn't reach it just now. The saved examples on the first page still work."],
};

export class ApiError extends Error {
  constructor(code, detail) {
    super(code);
    this.code = SAY[code] ? code : "upstream";
    [this.title, this.help] = SAY[this.code];
    // For bad input the server knows what was wrong, so pass its plain words on.
    if (this.code === "bad_input" && typeof detail === "string" && detail.trim()) this.help = detail.trim().slice(0, 300);
  }
}

// XMLHttpRequest because it reports when the upload has really finished.
export function send(path, body, { onSent, signal } = {}) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", path);
    x.timeout = TIMEOUT;
    if (typeof body === "string") x.setRequestHeader("Content-Type", "application/json");
    x.upload.onload = () => onSent && onSent();
    x.ontimeout = () => reject(new ApiError("timeout"));
    x.onerror = () => reject(new ApiError(navigator.onLine === false ? "offline" : "missing"));
    x.onabort = () => reject(new DOMException("Cancelled", "AbortError"));
    x.onload = () => {
      let data = null;
      try { data = JSON.parse(x.responseText); } catch { /* handled below */ }
      if (x.status >= 200 && x.status < 300 && data && typeof data === "object") return resolve(data);
      if (data && data.error && data.error.code) return reject(new ApiError(data.error.code, data.error.message));
      const byStatus = { 400: "bad_input", 404: "missing", 405: "missing", 413: "bad_input", 422: "bad_input", 429: "rate_limited", 504: "timeout" };
      reject(new ApiError(byStatus[x.status] || "upstream", x.status === 413 ? "The photo is too big. Crop it to the question and try again." : ""));
    };
    if (signal) signal.addEventListener("abort", () => x.abort(), { once: true });
    x.send(body);
  });
}
