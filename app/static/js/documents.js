const deletion = document.querySelector("[data-confirm-delete]");
deletion?.addEventListener("submit", event => {
  if (!window.confirm(deletion.dataset.confirmDelete || "Delete this document?")) event.preventDefault();
});

const form = document.querySelector("#upload-form");
if (form && window.XMLHttpRequest) {
  const zone = form.querySelector(".drop-zone");
  const input = zone.querySelector("input");
  const progress = form.querySelector("progress");
  const status = form.querySelector("[role=status]");
  const button = form.querySelector("button");

  zone.addEventListener("dragover", event => event.preventDefault());
  zone.addEventListener("drop", event => {
    event.preventDefault();
    if (event.dataTransfer.files.length === 1) input.files = event.dataTransfer.files;
  });

  form.addEventListener("submit", event => {
    event.preventDefault();
    const upload = new XMLHttpRequest();
    button.disabled = true;
    progress.hidden = false;
    progress.removeAttribute("value");
    status.hidden = false;
    status.textContent = "Uploading notes…";
    upload.open("POST", form.action);
    upload.upload.addEventListener("progress", event => {
      if (event.lengthComputable) {
        progress.max = event.total;
        progress.value = event.loaded;
      }
    });
    upload.addEventListener("load", () => {
      if (upload.status === 200 && upload.responseURL !== form.action) {
        window.location.assign(upload.responseURL);
        return;
      }
      const response = new DOMParser().parseFromString(upload.responseText, "text/html");
      status.textContent = response.querySelector("[role=alert]")?.textContent || "Upload failed.";
    });
    upload.addEventListener("error", () => { status.textContent = "Upload failed. Check your connection."; });
    upload.addEventListener("loadend", () => {
      button.disabled = false;
      progress.hidden = true;
    });
    upload.send(new FormData(form));
  });
}
