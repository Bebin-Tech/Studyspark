const status = document.querySelector("#voice-status");

document.querySelectorAll("[data-copy]").forEach(button => {
  if (!navigator.clipboard) return;
  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.parentElement.querySelector(".message").textContent);
      status.textContent = "Answer copied.";
    } catch {
      status.textContent = "Clipboard access was unavailable.";
    }
  });
});

document.querySelectorAll("[data-read]").forEach(button => {
  if (!window.speechSynthesis) return;
  button.hidden = false;
  button.addEventListener("click", () => {
    const text = button.parentElement.querySelector(".message").textContent;
    const speech = new SpeechSynthesisUtterance(text);
    speech.lang = /[\u0B80-\u0BFF]/.test(text) ? "ta-IN" : "en-US";
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(speech);
  });
});

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Recognition) {
  const dictate = document.querySelector("#dictate");
  const language = document.querySelector("#voice-language");
  const question = document.querySelector("textarea");
  dictate.hidden = false;
  language.hidden = false;
  dictate.addEventListener("click", () => {
    const recognition = new Recognition();
    recognition.lang = language.querySelector("select").value;
    recognition.onresult = event => { question.value = event.results[0][0].transcript.slice(0, 2000); };
    recognition.onerror = () => { status.textContent = "Voice input was unavailable."; };
    recognition.onend = () => { dictate.disabled = false; };
    try {
      recognition.start();
      dictate.disabled = true;
    } catch {
      status.textContent = "Voice input was unavailable.";
    }
  });
}

document.querySelector("#clear-chat")?.addEventListener("submit", event => {
  if (!window.confirm("Clear this conversation?")) event.preventDefault();
});
