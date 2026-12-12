// Apply the saved preference before the first paint.
try {
  document.documentElement.dataset.theme = localStorage.getItem("netrag.theme") || "light";
} catch {
  document.documentElement.dataset.theme = "light";
}
