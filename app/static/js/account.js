const toggle = document.querySelector(".password-toggle");
if (toggle) {
  const password = document.getElementById(toggle.getAttribute("aria-controls"));
  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const visible = password.type === "password";
    password.type = visible ? "text" : "password";
    toggle.textContent = visible ? "Hide password" : "Show password";
  });
}
