const token = document.querySelector('input[name="reset_token"]');
if (window.location.hash) {
  token.value = window.location.hash.slice(1);
  history.replaceState(null, "", window.location.pathname);
}
token.form.querySelector("button").disabled = !token.value;
document.querySelector("#reset-link-error").hidden = Boolean(token.value);
