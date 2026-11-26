import axios from "axios";

export const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "";
export const api = axios.create({ baseURL: `${BACKEND_URL}/api`, withCredentials: true });

export const assetUrl = (url, shareToken) => {
  if (!url) return url;
  if (url.startsWith("/api")) return `${BACKEND_URL}${url}${shareToken ? `?share=${shareToken}` : ""}`;
  return url;
};

export const errMsg = (e, fallback = "Something went wrong") => {
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x.msg).join(", ");
  return e?.message || fallback;
};

export const downloadExport = async (pid, fmt) => {
  const res = await api.post(`/presentations/${pid}/export/${fmt}`, null, { responseType: "blob" });
  const cd = res.headers["content-disposition"] || "";
  const name = (cd.match(/filename="(.+)"/) || [])[1] || `presentation.${fmt}`;
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
  return res.headers["x-export-validation"];
};

export const fmtDate = (s) => (s ? new Date(s).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");
