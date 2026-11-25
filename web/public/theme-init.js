try {
  const savedTheme = localStorage.getItem("campusmatch-theme");
  if (savedTheme === "light" || savedTheme === "dark" || savedTheme === "system") {
    document.documentElement.dataset.theme = savedTheme;
  }
} catch {
  document.documentElement.dataset.theme = "system";
}
